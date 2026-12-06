#!/usr/bin/env python3
"""ent_privacy — 엔트리 원본의 사용자 데이터를 찾고, 정리된 '복사본'을 만들고, 검증한다 (Issue #19).

    python3 tools/ent_privacy.py audit    ORIGINAL.ent [--policy privacy/policy.json] [--json]
    python3 tools/ent_privacy.py sanitize ORIGINAL.ent OUT.ent --policy privacy/policy.json [--report r.json]
    python3 tools/ent_privacy.py verify   ORIGINAL.ent OUT.ent --policy privacy/policy.json

원칙
- 원본은 읽기만 한다. 출력 파일이 이미 있으면 거부하고, 입력과 같은 경로도 거부한다.
- **값은 절대 출력하지 않는다.** 화면·보고서에는 ID, 이름, 종류, 항목 수, 모양(숫자/문자/빈 값)만 나온다.
  값의 해시도 남기지 않는다 (닉네임처럼 짧은 값은 해시로 역추적할 수 있다).
- 정책에 없는 아카이브(SHA-256 불일치)는 정리하지 않는다. 정책은 원본 해시마다 따로 둔다.
- 클라우드(isCloud)·실시간(isRealTime) 변수·리스트는 정책에서 하나하나 결정해야 한다. 결정이 없거나
  `review`로 남은 항목이 있으면 정리를 거부한다.
- 바뀌는 것은 `temp/project.json`의 지정된 값뿐이다. 다른 tar 멤버(이미지·소리·하드링크·디렉터리)는
  바이트와 순서를 그대로 복사한다. project.json의 나머지 부분은 숫자 표기까지 그대로 다시 쓴다.
- 결과는 결정적이다: 같은 원본 + 같은 정책 → 같은 바이트 (gzip 파일명·시각 비움).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import ntpath
import os
import re
import sys
import tarfile
import tempfile
import zlib
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Iterator

PROJECT = "temp/project.json"
MAX_STREAM = 512 * 1024 * 1024
MAX_PROJECT = 64 * 1024 * 1024
MAX_MEMBERS = 50_000
ACTIONS = {"clear", "keep", "review", "keep_matching", "select_rows"}
RESETS = ("", 0)  # 변수 초기화 값: 문자 변수는 "", 숫자 변수는 0
RESET_TOKENS = {"empty_text": "", "zero": 0, "false": False}  # Codex ent_sanitize 와 같은 표기도 받는다
CLOUD_MODES = {"keep", "local"}
NICKNAME_MODES = {"keep", "disable"}
MATCHES = {"sound_names"}
PREFIX_TOLERANCE = 2  # 소리 이름 끝의 2글자 이내(예: 닫는 괄호)가 잘린 항목까지 같은 곡으로 본다


def is_system_song(item: str, names: set[str]) -> bool:
    """item 이 같은 프로젝트의 소리 이름과 같거나, 소리 이름의 앞부분이고 끝 2글자 이내만 짧으면 True."""
    if item in names:
        return True
    return len(item) >= 4 and any(n.startswith(item) and len(n) - len(item) <= PREFIX_TOLERANCE for n in names)
TOP_ACTIONS = {"keep", "remove"}

SENSITIVE_NAME = re.compile(r"계정|메시지|메세지|acc|pw|password|비번|비밀|닉네임|nickname|요청|발신|수신|채팅|방명록|감사", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?:\+?82[- ]?)?0\d{1,2}-\d{3,4}-\d{4}")
URL = re.compile(r"https?://", re.I)


class PrivacyError(Exception):
    pass


# ── 숫자 표기를 보존하는 JSON 입출력 ─────────────────────────────────────────

class RawFloat(float):
    """원본 JSON의 실수 표기를 그대로 기억한다 (-0.000068 이 -6.8e-05 로 바뀌지 않게)."""

    def __new__(cls, text: str):
        obj = super().__new__(cls, text)
        obj.text = text
        return obj


def loads_preserving(raw: bytes) -> Any:
    return json.loads(raw.decode("utf-8"), parse_float=RawFloat)


def _dump(value: Any, out: list[str]) -> None:
    if isinstance(value, dict):
        out.append("{")
        first = True
        for k, v in value.items():
            if not first:
                out.append(",")
            first = False
            out.append(json.dumps(k, ensure_ascii=False))
            out.append(":")
            _dump(v, out)
        out.append("}")
    elif isinstance(value, list):
        out.append("[")
        for i, v in enumerate(value):
            if i:
                out.append(",")
            _dump(v, out)
        out.append("]")
    elif isinstance(value, RawFloat):
        out.append(value.text)
    else:
        out.append(json.dumps(value, ensure_ascii=False))


def dumps_preserving(value: Any) -> bytes:
    out: list[str] = []
    _dump(value, out)
    return "".join(out).encode("utf-8")


# ── 아카이브 읽기/쓰기 ────────────────────────────────────────────────────

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# 경로 규칙은 Codex tools/ent_package.py member_path 와 같게 맞춘다 (Windows/macOS 에서도 같은 뜻이 되도록).
_UNSAFE_CHARS = re.compile(r'[\\:*?"<>|\x00-\x1f\x7f]')
_is_reserved = getattr(ntpath, "isreserved", lambda part: PureWindowsPath(part).is_reserved())
CHUNK = 1 << 20


def _check_name(name: str) -> None:
    parts = name.split("/") if isinstance(name, str) else [""]
    if (parts[0] != "temp"
            or any(x in ("", ".", "..") for x in parts)
            or _UNSAFE_CHARS.search(name)
            or any(x.endswith((".", " ")) or _is_reserved(x) for x in parts)
            or len(name.encode("utf-8")) > 1024
            or len(parts) > 32):
        raise PrivacyError(f"허용하지 않는 아카이브 경로: {name!r}")


class _BoundedReader:
    """압축을 푼 tar 스트림 전체(헤더 포함)를 MAX_STREAM 바이트로 제한한다."""

    def __init__(self, source):
        self.source = source
        self.remaining = MAX_STREAM

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = CHUNK
        data = self.source.read(min(size, self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise PrivacyError("압축 해제 크기 상한 초과")
        return data


def iter_members(path: Path) -> Iterator[tuple[tarfile.TarInfo, bytes | None]]:
    """_iter_members 와 같지만 gzip/tar/입출력 오류를 고정 문구의 PrivacyError 로 바꾼다."""
    try:
        yield from _iter_members(path)
    except PrivacyError:
        raise
    except (OSError, EOFError, tarfile.TarError, zlib.error, ValueError) as error:
        raise PrivacyError(f"아카이브 읽기 오류 ({type(error).__name__})") from None


def _iter_members(path: Path) -> Iterator[tuple[tarfile.TarInfo, bytes | None]]:
    """(멤버, 데이터) 를 순서대로 낸다. 일반 파일·디렉터리·앞선 일반 파일을 가리키는 하드링크만 허용.

    - 같은 경로가 두 번 나오면(종류·대소문자가 달라도) 거부한다. tar 는 나중 멤버가 앞의 것을
      덮어쓰고, 대소문자를 무시하는 파일 시스템에서는 다른 이름도 같은 파일이 되기 때문이다.
    - 멤버의 상위 경로는 앞서 나온 디렉터리여야 한다(파일 아래 파일, 디렉터리 없는 경로 거부).
    - 압축 해제 스트림 전체를 상한으로 제한하고, 마지막까지 읽어 gzip CRC·길이를 확인한다.
      호출자가 중간에 멈추면 끝까지 검증되지 않으므로, 전체가 필요하면 끝까지 소비해야 한다.
    """
    regular: set[str] = set()
    dirs: set[str] = set()
    folded: set[str] = set()
    total = 0
    count = 0
    with gzip.open(path, "rb") as compressed:
        reader = _BoundedReader(compressed)
        try:
            tar = tarfile.open(fileobj=reader, mode="r|")
        except tarfile.TarError as error:
            raise PrivacyError("tar 형식 오류") from error
        for m in tar:
            count += 1
            if count > MAX_MEMBERS:
                raise PrivacyError("멤버 수 상한 초과")
            _check_name(m.name)
            key = m.name.casefold()
            if key in folded:
                raise PrivacyError(f"중복 아카이브 경로: {m.name!r}")
            folded.add(key)
            parent = m.name.rpartition("/")[0]
            if parent and parent not in dirs:
                raise PrivacyError(f"상위 디렉터리가 앞에 없는 경로: {m.name!r}")
            if m.name == "temp" and not m.isdir():
                raise PrivacyError("temp 는 디렉터리여야 함")
            if m.isdir():
                dirs.add(m.name)
                yield m, None
            elif m.islnk():
                _check_name(m.linkname)
                if m.linkname not in regular or m.name == PROJECT:
                    raise PrivacyError(f"허용하지 않는 하드링크: {m.name!r}")
                yield m, None
            elif m.isreg() and m.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and not m.issparse():
                limit = MAX_PROJECT if m.name == PROJECT else MAX_STREAM
                total += m.size
                if m.size > limit or total > MAX_STREAM:
                    raise PrivacyError(f"크기 상한 초과: {m.name!r}")
                f = tar.extractfile(m)
                data = f.read() if f else b""
                if len(data) != m.size:
                    raise PrivacyError(f"잘린 멤버: {m.name!r}")
                regular.add(m.name)
                yield m, data
            else:
                raise PrivacyError(f"지원하지 않는 멤버 종류: {m.name!r}")
        # tar 끝 표시 뒤의 나머지와 gzip 트레일러(CRC·길이)까지 읽어 검증한다.
        while reader.read(CHUNK):
            pass


def read_project_bytes(path: Path) -> bytes:
    """project.json 바이트. 아카이브 전체를 검사한 뒤에 돌려준다(뒤쪽 중복·잘못된 멤버도 거부)."""
    found = None
    for m, data in iter_members(path):
        if m.name == PROJECT and data is not None:
            found = data
    if found is None:
        raise PrivacyError(f"{PROJECT} 없음")
    return found


def member_digest(path: Path) -> dict:
    """순서와 무관한 멤버 요약: 디렉터리 집합, 경로별 내용 해시(하드링크는 대상 내용으로), 하드링크 묶음.

    tar 순서나 어느 경로가 '원본'이고 어느 경로가 링크인지는 패키저마다 다를 수 있으므로 비교하지 않는다.
    project.json 은 따로 비교하므로 내용 대신 표시만 남긴다.
    """
    dirs: set[str] = set()
    content: dict[str, str] = {}
    link_of: dict[str, str] = {}
    for m, data in iter_members(path):
        if m.isdir():
            dirs.add(m.name)
        elif m.islnk():
            link_of[m.name] = m.linkname
        else:
            content[m.name] = "PROJECT" if m.name == PROJECT else hashlib.sha256(data or b"").hexdigest()
    groups: dict[str, set[str]] = {}
    for name, target in link_of.items():
        content[name] = content[target]
        groups.setdefault(target, {target}).add(name)
    return {"dirs": dirs, "content": content, "link_groups": sorted(sorted(g) for g in groups.values())}


def write_archive(src: Path, dest: Path, project_bytes: bytes, *, assets=None) -> None:
    if os.path.lexists(dest):
        raise PrivacyError(f"출력 파일이 이미 있음: {dest}")
    if dest.resolve() == src.resolve():
        raise PrivacyError("입력과 출력이 같음")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp) / "out.ent"
        with out.open("xb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz, \
                tarfile.open(fileobj=gz, mode="w|", format=tarfile.GNU_FORMAT) as tar:
            names = set()
            for m, data in iter_members(src):
                names.add(m.name.casefold())
                info = m  # 원본 헤더(이름·모드·시각·소유자)를 그대로 유지
                if m.name == PROJECT:
                    info.size = len(project_bytes)
                    tar.addfile(info, io.BytesIO(project_bytes))
                elif m.isreg():
                    tar.addfile(info, io.BytesIO(data or b""))
                else:
                    tar.addfile(info)
            for name, data in (assets or {}).items():
                _check_name(name)
                if name.casefold() in names:
                    raise PrivacyError("추가 리소스 경로 충돌")
                parts = name.split("/")
                for depth in range(1, len(parts)):
                    directory = "/".join(parts[:depth])
                    if directory.casefold() not in names:
                        folder = tarfile.TarInfo(directory)
                        folder.type = tarfile.DIRTYPE
                        folder.mode = 0o755
                        tar.addfile(folder)
                        names.add(directory.casefold())
                member = tarfile.TarInfo(name)
                member.size = len(data)
                tar.addfile(member, io.BytesIO(data))
        os.link(out, dest)


# ── 분류와 정책 ──────────────────────────────────────────────────────────

def _values(var: dict) -> list[Any]:
    if var.get("variableType") == "list":
        return [item.get("data") for item in var.get("array") or [] if isinstance(item, dict)]
    return [var.get("value")]


def _shape(values: list[Any]) -> dict[str, int]:
    shape = {"empty": 0, "number": 0, "text": 0}
    for v in values:
        s = "" if v is None else str(v)
        if s == "":
            shape["empty"] += 1
        elif re.fullmatch(r"-?\d+(\.\d+)?([eE][-+]?\d+)?", s):
            shape["number"] += 1
        else:
            shape["text"] += 1
    return {k: n for k, n in shape.items() if n}


def classify(project: dict) -> list[dict]:
    """값 없이 변수/리스트마다 개인정보 관련 신호를 돌려준다."""
    rows = []
    for var in project.get("variables") or []:
        vals = _values(var)
        texts = [str(v) for v in vals if v is not None]
        reasons = []
        if var.get("isCloud"):
            reasons.append("cloud")
        if var.get("isRealTime"):
            reasons.append("realtime")
        if SENSITIVE_NAME.search(str(var.get("name", ""))):
            reasons.append("name")
        pattern = {
            "email": sum(bool(EMAIL.search(t)) for t in texts),
            "phone": sum(bool(PHONE.search(t)) for t in texts),
            "url": sum(bool(URL.search(t)) for t in texts),
        }
        if any(pattern.values()):
            reasons.append("pattern")
        rows.append({
            "id": var.get("id"),
            "name": var.get("name"),
            "kind": var.get("variableType"),
            "cloud": bool(var.get("isCloud")),
            "realtime": bool(var.get("isRealTime")),
            "items": len(vals) if var.get("variableType") == "list" else None,
            "shape": _shape(vals),
            "pattern": {k: n for k, n in pattern.items() if n},
            "reasons": reasons,
            "must_decide": bool(var.get("isCloud") or var.get("isRealTime")),
        })
    return rows


def load_policy(path: Path) -> dict:
    policy = json.loads(path.read_text(encoding="utf-8"))
    if policy.get("version") not in (1, 2) or not isinstance(policy.get("archives"), dict):
        raise PrivacyError("정책 형식 오류 (version 1 공통 스키마 또는 2, archives 객체 필요)")
    for digest, entry in policy["archives"].items():
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise PrivacyError(f"정책 키는 SHA-256 이어야 함: {digest!r}")
        for vid, rule in (entry.get("variables") or {}).items():
            if rule.get("action") not in ACTIONS:
                raise PrivacyError(f"{entry.get('file')}: {vid} 의 action 이 잘못됨")
            if rule["action"] == "clear" and rule.get("kind") == "variable":
                try:
                    reset_value(rule)
                except PrivacyError:
                    raise PrivacyError(f"{entry.get('file')}: {vid} 변수 clear 에는 reset(\"\" / 0 / empty_text / zero / false)이 필요함")
            if rule.get("cloud", "local") not in CLOUD_MODES or (rule["action"] in ("clear", "keep_matching", "select_rows")
                                                                  and rule.get("cloud", "local") != "local"):
                raise PrivacyError(f"{entry.get('file')}: {vid} 정리 대상은 cloud: local 이어야 함")
            if rule.get("verified_by") not in (None, *MATCHES):
                raise PrivacyError(f"{entry.get('file')}: {vid} verified_by 가 잘못됨")
            if rule["action"] == "select_rows":
                rows = rule.get("keep_rows")
                if not isinstance(rows, list) or any(type(r) is not int or r < 0 for r in rows) or rows != sorted(set(rows)):
                    raise PrivacyError(f"{entry.get('file')}: {vid} select_rows 에는 오름차순 keep_rows 가 필요함")
            if rule["action"] == "keep_matching" and rule.get("match") not in MATCHES:
                raise PrivacyError(f"{entry.get('file')}: {vid} keep_matching 에는 match 가 필요함")
        if entry.get("nickname", "keep") not in NICKNAME_MODES:
            raise PrivacyError(f"{entry.get('file')}: nickname 은 keep 또는 disable")
        for key, action in (entry.get("top_level") or {}).items():
            if action not in TOP_ACTIONS:
                raise PrivacyError(f"{entry.get('file')}: top_level.{key} 의 action 이 잘못됨")
    return policy


def reset_value(rule: dict) -> Any:
    """정책의 reset 을 실제 값으로. 리터럴("" / 0) 또는 토큰(empty_text / zero / false)."""
    r = rule.get("reset", None)
    if isinstance(r, str) and r in RESET_TOKENS:
        return RESET_TOKENS[r]
    if r in RESETS and type(r) in (str, int):
        return r
    raise PrivacyError(f"reset 값이 잘못됨: {rule.get('name')}")


def cloud_mode(rule: dict) -> str:
    """정리·선별 대상은 기본 local(클라우드·실시간 끔), keep 은 기본 keep."""
    return rule.get("cloud", "keep" if rule["action"] == "keep" else "local")


EVENT_HEADS = {"mouse_clicked", "mouse_click_cancled", "function_create", "function_create_value"}


def is_live_head(block: dict) -> bool:
    """이벤트 블록이나 함수 정의로 시작하는 스레드만 실행된다 (엔트리 규칙, 런타임 🧪)."""
    t = block.get("type", "")
    return t.startswith("when_") or t in EVENT_HEADS


def readers(project: dict, vid: str) -> dict:
    """이 변수를 파라미터로 쓰는 블록 중 set_variable 이 아닌 것의 수: 실행되는 스레드(live)와 떨어진 조각(detached)."""
    out = {"live": 0, "detached": 0}
    sources = [o.get("script") or "[]" for o in project.get("objects") or []] + \
              [f.get("content") or "[]" for f in project.get("functions") or []]
    for src in sources:
        for th in json.loads(src):
            if not th:
                continue
            key = "live" if is_live_head(th[0]) else "detached"
            stack = list(th)
            while stack:
                node = stack.pop()
                if isinstance(node, list):
                    stack.extend(node)
                elif isinstance(node, dict):
                    if "type" in node and vid in (node.get("params") or []) and node["type"] != "set_variable":
                        out[key] += 1
                    stack.extend(node.get("params") or [])
                    stack.extend(node.get("statements") or [])
    return out


def disable_nickname(project: dict) -> int:
    """get_nickname 보고 블록을 빈 문자 블록으로 바꾼다 (Codex ent_sanitize 의 nickname: disable 과 같은 결과)."""
    count = 0
    for owner, key in [(o, "script") for o in project.get("objects") or []] + \
                      [(f, "content") for f in project.get("functions") or []]:
        raw = owner.get(key)
        if not raw or "get_nickname" not in raw:
            continue
        tree = loads_preserving(raw.encode("utf-8"))
        stack, hit = [tree], 0
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                if node.get("type") == "get_nickname":
                    if node.get("params") != [] or node.get("statements") != []:
                        raise PrivacyError("get_nickname 블록 형태가 예상과 다름")
                    node["type"], node["params"] = "text", [""]
                    hit += 1
                    continue
                stack.extend(node.get("params") or [])
                stack.extend(node.get("statements") or [])
        if hit:
            owner[key] = dumps_preserving(tree).decode("utf-8")
            count += hit
    return count


def policy_entry(policy: dict, digest: str) -> dict:
    entry = policy["archives"].get(digest)
    if entry is None:
        raise PrivacyError("정책에 이 원본(SHA-256)이 없음 — 정리하지 않음")
    return entry


def plan(project: dict, entry: dict) -> tuple[list[dict], list[str]]:
    """정리 계획과 막는 문제 목록."""
    rules = entry.get("variables") or {}
    rows = classify(project)
    by_id = {r["id"]: r for r in rows}
    by_var = {v.get("id"): v for v in project.get("variables") or []}
    problems = []
    for vid in rules:
        if vid not in by_id:
            problems.append(f"정책의 변수 ID {vid} 가 프로젝트에 없음")
    for r in rows:
        rule = rules.get(r["id"])
        if rule and rule.get("name") not in (None, r["name"]):
            problems.append(f"{r['id']}: 정책 이름과 프로젝트 이름이 다름")
        if rule and rule.get("kind") not in (None, r["kind"]):
            problems.append(f"{r['id']}: 정책 종류(kind)와 프로젝트 종류가 다름")
        if rule and rule["action"] == "clear" and r["kind"] != "list":
            try:
                value = reset_value(rule)
            except PrivacyError:
                problems.append(f"{r['id']}: 변수 clear 에 reset 값이 없음")
                value = None
            cur = by_var[r["id"]].get("value")
            if value is not None and type(cur) is not type(value):
                # 자료형을 바꾸는 초기화는 명시 허용 + 읽는 블록 0개일 때만 (예: 숫자로 저장된 레거시 암호)
                if not rule.get("allow_type_change"):
                    problems.append(f"{r['id']}: reset 자료형이 저장값과 다름 (allow_type_change 필요)")
                elif readers(project, r["id"])["live"]:
                    problems.append(f"{r['id']}: 자료형을 바꾸려는 변수를 실행되는 스레드에서 읽음")
        if rule and rule["action"] in ("keep_matching", "select_rows") and r["kind"] != "list":
            problems.append(f"{r['id']}: {rule['action']} 은 리스트에만 쓸 수 있음")
        if rule and rule["action"] == "select_rows" and any(i >= (r["items"] or 0) for i in rule.get("keep_rows") or []):
            problems.append(f"{r['id']}: keep_rows 가 항목 수를 넘음")
        if rule and rule["action"] == "select_rows" and rule.get("verified_by") == "sound_names":
            if rule.get("keep_rows") != matching_rows(project, by_var[r["id"]]):
                problems.append(f"{r['id']}: keep_rows 가 소리 이름 규칙으로 고른 행과 다름")
        if r["must_decide"] and not rule:
            problems.append(f"{r['id']} ({r['kind']}): 클라우드/실시간인데 정책 결정 없음")
        if rule and rule["action"] == "review":
            problems.append(f"{r['id']} ({r['kind']}): 결정 대기(review)")
        if r["pattern"] and not rule:
            problems.append(f"{r['id']} ({r['kind']}): 이메일/전화/URL 형태 값이 있는데 정책 결정 없음")
        r["action"] = rule["action"] if rule else "keep"
    return rows, problems


def matching_rows(project: dict, var: dict) -> list[int]:
    names = sound_names(project)
    return [i for i, item in enumerate(var.get("array") or []) if is_system_song(str(item.get("data")), names)]


def sound_names(project: dict) -> set[str]:
    """프로젝트에 실제로 들어 있는 소리 이름 (시스템 음악 데이터 판정 근거)."""
    return {str(snd.get("name")) for obj in project.get("objects") or []
            for snd in (obj.get("sprite") or {}).get("sounds") or [] if snd.get("name")}


def apply(project: dict, entry: dict) -> list[dict]:
    rules = entry.get("variables") or {}
    changes = []
    for var in project.get("variables") or []:
        rule = rules.get(var.get("id"))
        if not rule:
            continue
        local = []
        if cloud_mode(rule) == "local":
            for flag in ("isCloud", "isRealTime"):
                if var.get(flag) is True:
                    var[flag] = False
                    local.append(flag)
        if rule["action"] not in ("clear", "keep_matching", "select_rows"):
            if local:
                changes.append({"id": var.get("id"), "name": var.get("name"), "kind": var.get("variableType"),
                                "action": rule["action"], "made_local": local})
            continue
        before = len(var.get("array") or []) if var.get("variableType") == "list" else None
        if rule["action"] == "keep_matching":
            allowed = sound_names(project)
            var["array"] = [item for item in var.get("array") or [] if is_system_song(str(item.get("data")), allowed)]
        elif rule["action"] == "select_rows":
            var["array"] = [var["array"][i] for i in rule["keep_rows"]]
        elif var.get("variableType") == "list":
            var["array"] = []
        else:
            value = reset_value(rule)
            if type(var.get("value")) is not type(value):
                local.append({"type_changed": True, "readers": readers(project, var.get("id"))})
            var["value"] = value
        after = len(var["array"]) if before is not None else None
        changes.append({"id": var.get("id"), "name": var.get("name"), "kind": var.get("variableType"),
                        "action": rule["action"], "items_before": before, "items_after": after,
                        "made_local": local,
                        **({"reset_to": {str: "text_empty", int: "number_zero", bool: "false"}[type(reset_value(rule))]}
                           if before is None else {})})
    if entry.get("nickname", "keep") == "disable":
        changes.append({"nickname": "disable", "reporters_replaced": disable_nickname(project)})
    for key, action in (entry.get("top_level") or {}).items():
        if action == "remove" and key in project:
            del project[key]
            changes.append({"top_level": key, "action": "remove"})
    return changes


# ── 명령 ──────────────────────────────────────────────────────────────────

def cmd_audit(args) -> int:
    raw = read_project_bytes(args.archive)
    project = json.loads(raw)
    digest = sha256_file(args.archive)
    entry = None
    if args.policy:
        entry = load_policy(args.policy)["archives"].get(digest)
    if entry is not None:
        rows, problems = plan(project, entry)
    else:
        rows, problems = classify(project), []
    flagged = [r for r in rows if r["reasons"]]
    top = {k: ("present" if project.get(k) else "absent") for k in ("user", "parent", "origin")}
    result = {"archive": args.archive.name, "sha256": digest, "policy": "matched" if entry else "none",
              "flagged": flagged, "top_level_ids": top, "problems": problems}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"# {args.archive.name}  sha256={digest[:12]}…  정책={result['policy']}")
        print("| ID | 이름 | 종류 | 클라우드 | 실시간 | 항목 | 모양 | 패턴 | 이유 | 정책 |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for r in flagged:
            print(f"| {r['id']} | {r['name']} | {r['kind']} | {'Y' if r['cloud'] else ''} | {'Y' if r['realtime'] else ''} | "
                  f"{'' if r['items'] is None else r['items']} | {r['shape']} | {r['pattern'] or ''} | {','.join(r['reasons'])} | {r.get('action', '-')} |")
        print(f"\n최상위 ID 필드: {top}")
        for p in problems:
            print(f"- 문제: {p}")
    return 3 if problems else 0


def cmd_sanitize(args) -> int:
    digest = sha256_file(args.archive)
    entry = policy_entry(load_policy(args.policy), digest)
    raw = read_project_bytes(args.archive)
    project = loads_preserving(raw)
    if dumps_preserving(project) != raw:
        raise PrivacyError("project.json 을 바이트 그대로 다시 쓸 수 없음 — 정리 중단")
    _, problems = plan(json.loads(raw), entry)
    if problems:
        for p in problems:
            print(f"거부: {p}", file=sys.stderr)
        return 3
    changes = apply(project, entry)
    new_raw = dumps_preserving(project)
    write_archive(args.archive, args.output, new_raw)
    report = {
        "source": {"file": args.archive.name, "sha256": digest},
        "output": {"file": args.output.name, "sha256": sha256_file(args.output)},
        "policy_file": entry.get("file"),
        "changes": changes,
        "note": "값과 값의 해시는 기록하지 않음",
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        if os.path.lexists(args.report):
            raise PrivacyError(f"보고서 파일이 이미 있음: {args.report}")
        args.report.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


def cmd_verify(args) -> int:
    digest = sha256_file(args.original)
    entry = policy_entry(load_policy(args.policy), digest)
    errors: list[str] = []
    a = member_digest(args.original)
    b = member_digest(args.sanitized)
    if a != b:
        errors.append("project.json 외 tar 멤버(이름·종류·내용·하드링크)가 원본과 다름")
    orig = json.loads(read_project_bytes(args.original))
    san = json.loads(read_project_bytes(args.sanitized))
    rules = entry.get("variables") or {}
    removed = {k for k, v in (entry.get("top_level") or {}).items() if v == "remove"}
    nick_off = entry.get("nickname", "keep") == "disable"
    if nick_off:
        expected = json.loads(read_project_bytes(args.original))
        disable_nickname(expected)
        for key in ("objects", "functions"):
            if expected.get(key) != san.get(key):
                errors.append(f"최상위 {key}: nickname 비활성화 말고 다른 것이 바뀜")
        if "get_nickname" in json.dumps([san.get("objects"), san.get("functions")], ensure_ascii=False):
            errors.append("get_nickname 블록이 남아 있음")
    for key in set(orig) | set(san):
        if key == "variables" or (nick_off and key in ("objects", "functions")):
            continue
        if key in removed:
            if key in san:
                errors.append(f"최상위 {key} 가 남아 있음")
        elif orig.get(key) != san.get(key):
            errors.append(f"최상위 {key} 가 바뀜")
    ov = {v["id"]: v for v in orig.get("variables") or []}
    sv = {v["id"]: v for v in san.get("variables") or []}
    if list(ov) != list(sv):
        errors.append("변수 ID 목록/순서가 다름")
    cleared = 0
    for vid, o in ov.items():
        s = sv.get(vid)
        if s is None:
            continue
        rule = rules.get(vid)
        if rule and cloud_mode(rule) == "local":
            if s.get("isCloud") is True or s.get("isRealTime") is True:
                errors.append(f"{vid}: cloud: local 인데 클라우드·실시간 표시가 남아 있음")
            o = dict(o)
            for flag in ("isCloud", "isRealTime"):
                if o.get(flag) is True:
                    o[flag] = False
        if rule and rule["action"] == "select_rows":
            cleared += 1
            want = [(o.get("array") or [])[i] for i in rule.get("keep_rows") or [] if i < len(o.get("array") or [])]
            if s.get("array") != want:
                errors.append(f"{vid}: select_rows 결과가 keep_rows 와 다름")
            if rule.get("verified_by") == "sound_names" and rule.get("keep_rows") != matching_rows(orig, o):
                errors.append(f"{vid}: keep_rows 가 소리 이름 규칙으로 고른 행과 다름")
            if {k: v for k, v in o.items() if k != "array"} != {k: v for k, v in s.items() if k != "array"}:
                errors.append(f"{vid}: 값 외 필드가 바뀜")
        elif rule and rule["action"] == "keep_matching":
            cleared += 1
            allowed = sound_names(san)
            orig_items = [str(i.get("data")) for i in o.get("array") or []]
            kept = [str(i.get("data")) for i in s.get("array") or []]
            if kept != [x for x in orig_items if is_system_song(x, allowed)]:
                errors.append(f"{vid}: 남긴 항목이 '프로젝트 소리 이름과 같은 원본 항목'과 다름")
            if {k: v for k, v in o.items() if k != "array"} != {k: v for k, v in s.items() if k != "array"}:
                errors.append(f"{vid}: 값 외 필드가 바뀜")
        elif rule and rule["action"] == "clear":
            cleared += 1
            rest_o = {k: v for k, v in o.items() if k not in ("array", "value")}
            rest_s = {k: v for k, v in s.items() if k not in ("array", "value")}
            if rest_o != rest_s:
                errors.append(f"{vid}: 값 외 필드가 바뀜")
            if s.get("variableType") == "list" and s.get("array"):
                errors.append(f"{vid}: 리스트가 비어 있지 않음")
            if s.get("variableType") != "list" and (s.get("value") != reset_value(rule) or
                                                    type(s.get("value")) is not type(reset_value(rule))):
                errors.append(f"{vid}: 값이 정책의 reset 값으로 초기화되지 않음")
        elif o != s:
            errors.append(f"{vid}: 정리 대상이 아닌데 바뀜")
    # 원본의 정리 대상 문자열(3자 이상, 숫자 아님)이 정리본 어디에도 남지 않았는지 — 개수만 보고
    secrets = set()
    for vid, rule in rules.items():
        if rule["action"] in ("clear", "keep_matching", "select_rows") and vid in ov:
            keep_ok = sound_names(orig) if rule["action"] == "keep_matching" else set()
            values = _values(ov[vid])
            if rule["action"] == "select_rows":
                keep = set(rule.get("keep_rows") or [])
                values = [v for i, v in enumerate(values) if i not in keep]  # 버린 행의 값만 찾는다
            for v in values:
                if keep_ok and is_system_song(str(v), keep_ok):
                    continue
                s = "" if v is None else str(v)
                if len(s) >= 3 and not re.fullmatch(r"-?\d+(\.\d+)?", s):
                    secrets.add(s)
    san_text = read_project_bytes(args.sanitized).decode("utf-8")
    leftover = sum(1 for s in secrets if s in san_text or json.dumps(s, ensure_ascii=False)[1:-1] in san_text)
    if leftover:
        errors.append(f"정리한 값 {leftover}개가 정리본의 다른 곳에 남아 있음 (위치는 audit 로 확인)")
    for e in errors:
        print(f"실패: {e}", file=sys.stderr)
    print(json.dumps({"original_sha256": digest, "sanitized_sha256": sha256_file(args.sanitized),
                      "cleared": cleared, "members_identical": a == b, "leftover_values": leftover,
                      "ok": not errors}, ensure_ascii=False))
    return 0 if not errors else 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="엔트리 원본 개인정보 점검·정리 (값 비공개)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("audit")
    p.add_argument("archive", type=Path)
    p.add_argument("--policy", type=Path)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("sanitize")
    p.add_argument("archive", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--policy", type=Path, required=True)
    p.add_argument("--report", type=Path)
    p = sub.add_parser("verify")
    p.add_argument("original", type=Path)
    p.add_argument("sanitized", type=Path)
    p.add_argument("--policy", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        return {"audit": cmd_audit, "sanitize": cmd_sanitize, "verify": cmd_verify}[args.cmd](args)
    except (PrivacyError, OSError, tarfile.TarError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
