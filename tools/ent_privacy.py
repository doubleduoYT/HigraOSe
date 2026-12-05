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
import os
import re
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

PROJECT = "temp/project.json"
MAX_STREAM = 512 * 1024 * 1024
MAX_PROJECT = 64 * 1024 * 1024
MAX_MEMBERS = 50_000
ACTIONS = {"clear", "keep", "review", "keep_matching"}
RESETS = ("", 0)  # 변수 초기화 값: 문자 변수는 "", 숫자 변수는 0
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


def _check_name(name: str) -> None:
    p = PurePosixPath(name)
    if p.is_absolute() or not p.parts or p.parts[0] != "temp" or any(x in ("", ".", "..") for x in name.split("/")):
        raise PrivacyError(f"허용하지 않는 아카이브 경로: {name!r}")


def iter_members(path: Path) -> Iterator[tuple[tarfile.TarInfo, bytes | None]]:
    """(멤버, 데이터) 를 순서대로 낸다. 일반 파일·디렉터리·앞선 일반 파일을 가리키는 하드링크만 허용."""
    regular: set[str] = set()
    total = 0
    count = 0
    with tarfile.open(path, "r:gz") as tar:
        for m in tar:
            count += 1
            if count > MAX_MEMBERS:
                raise PrivacyError("멤버 수 상한 초과")
            _check_name(m.name)
            if m.isdir():
                yield m, None
            elif m.islnk():
                _check_name(m.linkname)
                if m.linkname not in regular or m.name == PROJECT:
                    raise PrivacyError(f"허용하지 않는 하드링크: {m.name!r}")
                yield m, None
            elif m.isreg():
                limit = MAX_PROJECT if m.name == PROJECT else MAX_STREAM
                total += m.size
                if m.size > limit or total > MAX_STREAM:
                    raise PrivacyError(f"크기 상한 초과: {m.name!r}")
                f = tar.extractfile(m)
                data = f.read() if f else b""
                regular.add(m.name)
                yield m, data
            else:
                raise PrivacyError(f"지원하지 않는 멤버 종류: {m.name!r}")


def read_project_bytes(path: Path) -> bytes:
    for m, data in iter_members(path):
        if m.name == PROJECT and data is not None:
            return data
    raise PrivacyError(f"{PROJECT} 없음")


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


def write_archive(src: Path, dest: Path, project_bytes: bytes) -> None:
    if os.path.lexists(dest):
        raise PrivacyError(f"출력 파일이 이미 있음: {dest}")
    if dest.resolve() == src.resolve():
        raise PrivacyError("입력과 출력이 같음")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp) / "out.ent"
        with out.open("xb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz, \
                tarfile.open(fileobj=gz, mode="w|", format=tarfile.GNU_FORMAT) as tar:
            for m, data in iter_members(src):
                info = m  # 원본 헤더(이름·모드·시각·소유자)를 그대로 유지
                if m.name == PROJECT:
                    info.size = len(project_bytes)
                    tar.addfile(info, io.BytesIO(project_bytes))
                elif m.isreg():
                    tar.addfile(info, io.BytesIO(data or b""))
                else:
                    tar.addfile(info)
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
    if policy.get("version") != 2 or not isinstance(policy.get("archives"), dict):
        raise PrivacyError("정책 형식 오류 (version 2, archives 객체 필요)")
    for digest, entry in policy["archives"].items():
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise PrivacyError(f"정책 키는 SHA-256 이어야 함: {digest!r}")
        for vid, rule in (entry.get("variables") or {}).items():
            if rule.get("action") not in ACTIONS:
                raise PrivacyError(f"{entry.get('file')}: {vid} 의 action 이 잘못됨")
            if rule["action"] == "clear" and rule.get("kind") == "variable" and rule.get("reset", None) not in RESETS:
                raise PrivacyError(f"{entry.get('file')}: {vid} 변수 clear 에는 reset(\"\" 또는 0)이 필요함")
            if rule["action"] == "keep_matching" and rule.get("match") not in MATCHES:
                raise PrivacyError(f"{entry.get('file')}: {vid} keep_matching 에는 match 가 필요함")
        for key, action in (entry.get("top_level") or {}).items():
            if action not in TOP_ACTIONS:
                raise PrivacyError(f"{entry.get('file')}: top_level.{key} 의 action 이 잘못됨")
    return policy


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
        if rule and rule["action"] == "clear" and r["kind"] != "list" and rule.get("reset", None) not in RESETS:
            problems.append(f"{r['id']}: 변수 clear 에 reset 값(\"\" 또는 0)이 없음")
        if rule and rule["action"] == "keep_matching" and r["kind"] != "list":
            problems.append(f"{r['id']}: keep_matching 은 리스트에만 쓸 수 있음")
        if r["must_decide"] and not rule:
            problems.append(f"{r['id']} ({r['kind']}): 클라우드/실시간인데 정책 결정 없음")
        if rule and rule["action"] == "review":
            problems.append(f"{r['id']} ({r['kind']}): 결정 대기(review)")
        if r["pattern"] and not rule:
            problems.append(f"{r['id']} ({r['kind']}): 이메일/전화/URL 형태 값이 있는데 정책 결정 없음")
        r["action"] = rule["action"] if rule else "keep"
    return rows, problems


def sound_names(project: dict) -> set[str]:
    """프로젝트에 실제로 들어 있는 소리 이름 (시스템 음악 데이터 판정 근거)."""
    return {str(snd.get("name")) for obj in project.get("objects") or []
            for snd in (obj.get("sprite") or {}).get("sounds") or [] if snd.get("name")}


def apply(project: dict, entry: dict) -> list[dict]:
    rules = entry.get("variables") or {}
    changes = []
    for var in project.get("variables") or []:
        rule = rules.get(var.get("id"))
        if not rule or rule["action"] not in ("clear", "keep_matching"):
            continue
        before = len(var.get("array") or []) if var.get("variableType") == "list" else None
        if rule["action"] == "keep_matching":
            allowed = sound_names(project)
            var["array"] = [item for item in var.get("array") or [] if is_system_song(str(item.get("data")), allowed)]
        elif var.get("variableType") == "list":
            var["array"] = []
        else:
            var["value"] = rule["reset"]
        after = len(var["array"]) if before is not None else None
        changes.append({"id": var.get("id"), "name": var.get("name"), "kind": var.get("variableType"),
                        "action": rule["action"], "items_before": before, "items_after": after,
                        **({"reset_to": "text_empty" if rule["reset"] == "" else "number_zero"}
                           if before is None else {})})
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
    for key in set(orig) | set(san):
        if key == "variables":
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
        if rule and rule["action"] == "keep_matching":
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
            if s.get("variableType") != "list" and (s.get("value") != rule.get("reset") or
                                                    type(s.get("value")) is not type(rule.get("reset"))):
                errors.append(f"{vid}: 값이 정책의 reset 값으로 초기화되지 않음")
        elif o != s:
            errors.append(f"{vid}: 정리 대상이 아닌데 바뀜")
    # 원본의 정리 대상 문자열(3자 이상, 숫자 아님)이 정리본 어디에도 남지 않았는지 — 개수만 보고
    secrets = set()
    for vid, rule in rules.items():
        if rule["action"] in ("clear", "keep_matching") and vid in ov:
            keep_ok = sound_names(orig) if rule["action"] == "keep_matching" else set()
            for v in _values(ov[vid]):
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
