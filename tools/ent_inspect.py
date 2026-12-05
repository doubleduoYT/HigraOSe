#!/usr/bin/env python3
"""ent_inspect — Entry(.ent) 프로젝트 정적 분석 도구.

HigraOSe 원본 프로젝트(.ent)를 열지 않고 블록 코드 구조를 정리한다.

    python3 tools/ent_inspect.py path/to/HigraOSe.ent            # Markdown 리포트
    python3 tools/ent_inspect.py path/to/HigraOSe.ent --json     # JSON 리포트
    python3 tools/ent_inspect.py path/to/project.json            # 압축 해제된 project.json
    python3 tools/ent_inspect.py path/to/HigraOSe.ent --strict   # error 가 있으면 종료 코드 2 (CI 용)

설계 원칙
- 아카이브를 디스크에 풀지 않는다. project.json 한 개만 메모리에서 읽는다.
- 블록의 파라미터 위치(params 인덱스)에 의존하지 않는다. 파라미터 트리 전체를
  훑어서 '알려진 ID(변수/리스트/신호/장면/함수/오브젝트)와 정확히 일치하는 문자열'을
  참조로 기록한다. 엔트리 버전에 따라 파라미터 순서가 달라져도 동작하게 하기 위함이다.
- 블록 타입 이름으로 판정하는 부분(신호 보내기/받기, 장면 전환, 함수 호출)은
  아래 상수에 모아 두었다. 실제 원본에서 다르면 여기만 고치면 된다.

검증 상태
- 판정 규칙은 HG OS v1.5.7 ~ HigraOS Beta v0.4.3e 실제 원본 6개로 확인했다 (2026-12-05).
  신호: message_cast/message_cast_wait 는 params[0], when_message_cast 는 params[1]
  장면: start_scene 는 params[0], 소리: get_sounds 는 params[0] 에 ID 가 있다.

한계 (리포트에도 표시됨)
- 우연히 ID와 똑같은 문자열 리터럴이 있으면 참조로 오인할 수 있다.
- 문자열로 조합된 동적 참조(예: 이름을 계산해서 찾는 경우)는 잡지 못한다.
- 모양(그림)은 '다음 모양', 변수 번호로도 바뀌므로 미사용 모양은 판정하지 않는다.
- 클라우드 변수/리스트의 '값'은 출력하지 않는다. 개수만 센다 (개인정보 보호).

여러 파일을 주면 버전 비교 표를 출력한다:
    python3 tools/ent_inspect.py a.ent b.ent c.ent --compare
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import tarfile
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator

# ── 블록 타입 판정 규칙 (엔트리 블록 이름 기준, 원본 확인 후 보정 필요) ──────────
MESSAGE_RECEIVE_TYPES = {"when_message_cast"}
MESSAGE_SEND_TYPES = {"message_cast", "message_cast_wait"}
SCENE_START_TYPES = {"start_scene"}
SCENE_RELATIVE_TYPES = {"start_neighbor_scene"}
FUNCTION_CALL_PREFIX = "func_"
# 스레드 첫 블록이 이벤트(모자) 블록인지 판정할 때 쓰는 접두사/이름
EVENT_PREFIXES = ("when_",)
EVENT_TYPES = {"mouse_clicked", "mouse_click_cancled", "mouse_click_canceled"}
# 변수/리스트 쓰기 판정 (이 블록의 '자기' 파라미터에 ID 가 있을 때)
VAR_WRITE_TYPES = {"set_variable"}
VAR_READ_WRITE_TYPES = {"change_variable"}
LIST_WRITE_TYPES = {"add_value_to_list", "remove_value_from_list", "insert_value_to_list",
                    "change_value_list_index"}
UI_ONLY_TYPES = {"show_variable", "hide_variable", "show_list", "hide_list"}
SOUND_REF_TYPES = {"get_sounds"}
# 블록 타입별로 '어느 파라미터에 어떤 종류의 ID 가 와야 하는가'.
# 실제 원본 6개(HG OS v1.5.7 ~ HigraOS v0.4.3e)에서 관측한 위치만 넣었다. 예외 없이 일정했다.
# 이 자리에 정의되지 않은 ID 가 있으면 error 로 진단한다.
REF_SLOTS: dict[str, tuple[int, str]] = {
    "message_cast": (0, "message"), "message_cast_wait": (0, "message"), "when_message_cast": (1, "message"),
    "start_scene": (0, "scene"),
    "get_variable": (0, "variable"), "set_variable": (0, "variable"), "change_variable": (0, "variable"),
    "add_value_to_list": (1, "list"), "remove_value_from_list": (1, "list"),
    "change_value_list_index": (0, "list"), "value_of_index_from_list": (1, "list"),
    "length_of_list": (1, "list"), "is_included_in_list": (1, "list"),
    "show_list": (0, "list"), "hide_list": (0, "list"),
}
# 같은 스크립트가 이 블록 수 이상으로 여러 오브젝트에 복제돼 있으면 보고
DUPLICATE_MIN_BLOCKS = 10

MAX_PROJECT_JSON_BYTES = 200 * 1024 * 1024  # 비정상적으로 큰 파일 방어


# ── 로딩 ─────────────────────────────────────────────────────────────────────
def load_project(path: Path) -> dict:
    """.ent(tar/tar.gz/zip) 또는 project.json 을 읽어 dict 로 돌려준다."""
    data = path.read_bytes()
    if data.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] in (b"{", b"["):
        return json.loads(data.decode("utf-8-sig"))

    if zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = [n for n in zf.namelist() if n.endswith("project.json")]
            if not names:
                raise ValueError("zip 안에 project.json 이 없음")
            info = zf.getinfo(sorted(names, key=len)[0])
            if info.file_size > MAX_PROJECT_JSON_BYTES:
                raise ValueError("project.json 이 너무 큼")
            return json.loads(zf.read(info).decode("utf-8-sig"))

    try:
        tf = tarfile.open(fileobj=io.BytesIO(data), mode="r:*")
    except tarfile.TarError as exc:
        raise ValueError(f"알 수 없는 파일 형식: {path}") from exc
    with tf:
        members = [m for m in tf.getmembers() if m.isfile() and m.name.endswith("project.json")]
        if not members:
            raise ValueError(".ent 안에 project.json 이 없음")
        member = sorted(members, key=lambda m: len(m.name))[0]
        if member.size > MAX_PROJECT_JSON_BYTES:
            raise ValueError("project.json 이 너무 큼")
        fh = tf.extractfile(member)
        assert fh is not None
        return json.loads(fh.read().decode("utf-8-sig"))


def inspect_archive(path: Path) -> dict | None:
    """아카이브 멤버 통계. 압축을 풀지 않고 헤더만 읽는다. tar 가 아니면 None."""
    data = path.read_bytes()
    try:
        tf = tarfile.open(fileobj=io.BytesIO(data), mode="r:*")
    except tarfile.TarError:
        return None
    with tf:
        members = tf.getmembers()
    exts: Counter = Counter()
    for m in members:
        if m.isfile():
            leaf = m.name.rsplit("/", 1)[-1]
            exts[leaf.rsplit(".", 1)[-1].lower() if "." in leaf else "(none)"] += 1
    unsafe = [m.name for m in members
              if m.name.startswith("/") or ".." in m.name.split("/")]
    return {
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "members": len(members),
        "files": sum(1 for m in members if m.isfile()),
        "dirs": sum(1 for m in members if m.isdir()),
        "hardlinks": sum(1 for m in members if m.islnk()),
        "symlinks": sum(1 for m in members if m.issym()),
        "other": sum(1 for m in members if not (m.isfile() or m.isdir() or m.islnk() or m.issym())),
        "unpacked_bytes": sum(m.size for m in members if m.isfile()),
        "unsafe_paths": unsafe[:10],
        "extensions": dict(exts.most_common()),
    }


def canonical_script(threads: list[list[dict]], alias: dict[str, str] | None = None) -> str:
    """블록 ID·좌표를 뺀 정규형. 복제 스크립트 탐지용.

    alias: 오브젝트마다 달라지는 리소스 ID(소리·모양)를 이름으로 바꿔 비교하기 위한 표.
    """
    alias = alias or {}

    def strip(node: Any) -> Any:
        if isinstance(node, str):
            return alias.get(node, node)
        if isinstance(node, dict) and "type" in node:
            return [node.get("type"), [strip(p) for p in node.get("params") or []],
                    [[strip(b) for b in st] for st in node.get("statements") or [] if isinstance(st, list)]]
        if isinstance(node, list):
            return [strip(x) for x in node]
        return node
    return json.dumps([[strip(b) for b in th] for th in threads], ensure_ascii=False, sort_keys=True)


def parse_script(script: Any) -> list[list[dict]]:
    """object.script / function.content 는 JSON 문자열 또는 리스트다. 실패하면 []."""
    return parse_script_checked(script)[0]


def parse_script_checked(script: Any) -> tuple[list[list[dict]], str | None]:
    """parse_script 와 같지만 파싱 실패 사유도 돌려준다 (빈 스크립트와 구분하기 위함)."""
    if script is None or script == "":
        return [], None
    if isinstance(script, str):
        try:
            script = json.loads(script)
        except json.JSONDecodeError as exc:
            return [], f"JSON 파싱 실패: {exc.msg} (위치 {exc.pos})"
    if not isinstance(script, list):
        return [], f"스크립트가 배열이 아님: {type(script).__name__}"
    threads = []
    for thread in script:
        if isinstance(thread, list):
            threads.append([b for b in thread if isinstance(b, dict)])
        elif isinstance(thread, dict):  # 일부 포맷은 스레드를 감싸지 않음
            threads.append([thread])
    return threads, None


# ── 블록 순회 ─────────────────────────────────────────────────────────────────
def iter_blocks(blocks: Iterable[dict], depth: int = 0) -> Iterator[tuple[dict, int]]:
    """블록과 그 안의 파라미터 블록, statements 를 깊이 우선으로 순회."""
    for block in blocks:
        if not isinstance(block, dict):
            continue
        yield block, depth
        for param in block.get("params") or []:
            yield from _iter_param_blocks(param, depth)
        for stmt in block.get("statements") or []:
            if isinstance(stmt, list):
                yield from iter_blocks(stmt, depth + 1)


def _iter_param_blocks(param: Any, depth: int) -> Iterator[tuple[dict, int]]:
    if isinstance(param, dict) and "type" in param:
        yield from iter_blocks([param], depth)
    elif isinstance(param, list):
        for p in param:
            yield from _iter_param_blocks(p, depth)


def iter_param_strings(block: dict) -> Iterator[str]:
    """블록 '자신'의 파라미터에 들어 있는 문자열만 (하위 블록 제외)."""
    stack = list(block.get("params") or [])
    while stack:
        p = stack.pop()
        if isinstance(p, str):
            yield p
        elif isinstance(p, list):
            stack.extend(p)
        # dict(하위 블록)는 iter_blocks 가 따로 방문하므로 건너뜀


def is_event_block(block_type: str) -> bool:
    return block_type.startswith(EVENT_PREFIXES) or block_type in EVENT_TYPES


# ── 분석 ─────────────────────────────────────────────────────────────────────
@dataclass
class Owner:
    """스크립트 소유자: 오브젝트 또는 함수."""

    kind: str  # "object" | "function"
    id: str
    name: str
    scene: str | None = None
    threads: int = 0
    blocks: int = 0
    max_depth: int = 0
    events: Counter = field(default_factory=Counter)
    block_types: Counter = field(default_factory=Counter)
    headless: int = 0
    pictures: int = 0
    sounds: int = 0
    script_hash: str = ""


def analyze(project: dict) -> dict:
    scenes = {s.get("id"): s.get("name", "") for s in project.get("scenes") or []}
    messages = {m.get("id"): m.get("name", "") for m in project.get("messages") or []}
    objects_raw = project.get("objects") or []
    functions_raw = project.get("functions") or []

    variables: dict[str, dict] = {}
    for v in project.get("variables") or []:
        variables[v.get("id")] = {
            "name": v.get("name", ""),
            "type": v.get("variableType", "variable"),
            "scope": v.get("object") or "global",
            "cloud": bool(v.get("isCloud")),
            "length": len(v.get("array") or []) if v.get("variableType") == "list" else None,
        }

    functions = {f.get("id"): f for f in functions_raw}
    object_names = {o.get("id"): o.get("name", "") for o in objects_raw}
    sounds: dict[str, tuple[str, str]] = {}  # sound id -> (object name, sound name)
    for o in objects_raw:
        for snd in (o.get("sprite") or {}).get("sounds") or []:
            if snd.get("id"):
                sounds[snd["id"]] = (o.get("name", ""), snd.get("name", ""))
    resource_alias: dict[str, str] = {}
    for o in objects_raw:
        sprite = o.get("sprite") or {}
        for snd in sprite.get("sounds") or []:
            if snd.get("id"):
                resource_alias[snd["id"]] = "sound:" + str(snd.get("name", ""))
        for pic in sprite.get("pictures") or []:
            if pic.get("id"):
                resource_alias[pic["id"]] = "picture:" + str(pic.get("name", ""))
    var_reads: Counter = Counter()
    var_writes: Counter = Counter()
    sound_refs: Counter = Counter()

    owners: list[Owner] = []
    # ref 종류별: id -> {owner_label: count}
    var_refs: dict[str, Counter] = defaultdict(Counter)
    msg_send: dict[str, Counter] = defaultdict(Counter)
    msg_recv: dict[str, Counter] = defaultdict(Counter)
    msg_other: dict[str, Counter] = defaultdict(Counter)
    scene_jumps: dict[str, Counter] = defaultdict(Counter)  # target scene -> owner
    relative_scene_jumps: Counter = Counter()
    func_calls: dict[str, Counter] = defaultdict(Counter)
    object_refs: dict[str, Counter] = defaultdict(Counter)
    total_types: Counter = Counter()

    id_kinds: dict[str, str] = {sid: "scene" for sid in scenes}
    id_kinds.update({mid: "message" for mid in messages})
    id_kinds.update({vid: ("list" if v["type"] == "list" else "variable") for vid, v in variables.items()})
    bad_refs: list[str] = []

    def scan(owner: Owner, threads: list[list[dict]]) -> None:
        label = f"{owner.kind}:{owner.name or owner.id}"
        owner.threads = len(threads)
        owner.script_hash = hashlib.sha1(canonical_script(threads, resource_alias).encode("utf-8")).hexdigest()[:12]
        for thread in threads:
            if thread:
                head = thread[0].get("type", "")
                if is_event_block(head):
                    owner.events[head] += 1
                elif owner.kind == "object":
                    owner.headless += 1
            for block, depth in iter_blocks(thread):
                btype = block.get("type", "")
                owner.blocks += 1
                slot = REF_SLOTS.get(btype)
                if slot:
                    params = block.get("params") or []
                    ref = params[slot[0]] if len(params) > slot[0] else None
                    kind = id_kinds.get(ref) if isinstance(ref, str) else None
                    if not isinstance(ref, str) or not ref:
                        bad_refs.append(f"{label}: {btype} 의 {slot[1]} 참조가 비어 있음")
                    elif kind is None:
                        bad_refs.append(f"{label}: {btype} 가 정의되지 않은 {slot[1]} ID '{ref}' 참조")
                    elif kind != slot[1]:
                        bad_refs.append(f"{label}: {btype} 가 {slot[1]} 자리에서 {kind} ID '{ref}' 참조")
                owner.max_depth = max(owner.max_depth, depth)
                owner.block_types[btype] += 1
                total_types[btype] += 1

                if btype.startswith(FUNCTION_CALL_PREFIX):
                    func_calls[btype[len(FUNCTION_CALL_PREFIX):]][label] += 1
                if btype in SCENE_RELATIVE_TYPES:
                    relative_scene_jumps[label] += 1

                for s in iter_param_strings(block):
                    if s in variables:
                        var_refs[s][label] += 1
                        if btype in VAR_WRITE_TYPES or btype in LIST_WRITE_TYPES:
                            var_writes[s] += 1
                        elif btype in VAR_READ_WRITE_TYPES:
                            var_writes[s] += 1
                            var_reads[s] += 1
                        elif btype not in UI_ONLY_TYPES:
                            var_reads[s] += 1
                    if s in sounds and btype in SOUND_REF_TYPES:
                        sound_refs[s] += 1
                    if s in messages:
                        if btype in MESSAGE_RECEIVE_TYPES:
                            msg_recv[s][label] += 1
                        elif btype in MESSAGE_SEND_TYPES:
                            msg_send[s][label] += 1
                        else:
                            msg_other[s][label] += 1
                    if s in scenes and btype in SCENE_START_TYPES:
                        scene_jumps[s][label] += 1
                    if s in object_names and s != owner.id:
                        object_refs[s][label] += 1

    parse_errors: list[str] = []
    for o in objects_raw:
        ow = Owner("object", o.get("id"), o.get("name", ""), scene=o.get("scene"))
        sprite = o.get("sprite") or {}
        ow.pictures = len(sprite.get("pictures") or [])
        ow.sounds = len(sprite.get("sounds") or [])
        threads, err = parse_script_checked(o.get("script"))
        if err:
            parse_errors.append(f"오브젝트 '{ow.name}'({ow.id}): {err}")
        scan(ow, threads)
        owners.append(ow)
    for fid, f in functions.items():
        ow = Owner("function", fid, _function_name(f) or fid)
        threads, err = parse_script_checked(f.get("content"))
        if err:
            parse_errors.append(f"함수 '{ow.name}'({fid}): {err}")
        scan(ow, threads)
        owners.append(ow)

    # ── 정합성 점검 ──
    findings: list[dict] = []

    def add(kind: str, severity: str, msg: str) -> None:
        findings.append({"kind": kind, "severity": severity, "message": msg})

    for msg in parse_errors:
        add("script", "error", msg)
    for msg in bad_refs:
        add("reference", "error", msg)
    for category in ("scenes", "objects", "variables", "messages", "functions"):
        ids = Counter(item.get("id") for item in project.get(category) or [] if isinstance(item, dict))
        for dup, n in ids.items():
            if n > 1:
                add("duplicate", "error", f"{category}: ID {dup} 가 {n}번 중복")

    for mid, name in messages.items():
        sent = bool(msg_send.get(mid)) or bool(msg_other.get(mid))
        recv = bool(msg_recv.get(mid))
        if sent and not recv:
            add("message", "warn", f"신호 '{name}'({mid}): 보내지만 받는 곳이 없음")
        elif recv and not sent:
            add("message", "info", f"신호 '{name}'({mid}): 받는 곳은 있지만 보내는 블록이 없음")
        elif not sent and not recv:
            add("message", "info", f"신호 '{name}'({mid}): 어디서도 사용되지 않음")
    for vid, v in variables.items():
        if v["type"] not in ("variable", "list"):
            continue
        if not var_refs.get(vid):
            add("variable", "info", f"{v['type']} '{v['name']}'({vid}): 블록에서 참조되지 않음")
        elif var_writes[vid] and not var_reads[vid]:
            add("variable", "info", f"{v['type']} '{v['name']}'({vid}): 값을 쓰기만 하고 읽는 곳이 없음")
        elif var_reads[vid] and not var_writes[vid] and v["type"] == "list" and not v["length"]:
            add("variable", "warn", f"list '{v['name']}'({vid}): 비어 있는데 읽기만 함 (채우는 블록 없음)")
        if v["cloud"]:
            add("privacy", "warn", f"클라우드 {v['type']} '{v['name']}'({vid}): 프로젝트에 저장된 항목 "
                f"{v['length'] if v['type'] == 'list' else 1}개 — 공개 전 내용 확인 필요")
        scope = v["scope"]
        if scope != "global" and scope not in object_names:
            add("variable", "warn", f"{v['type']} '{v['name']}'({vid}): 존재하지 않는 오브젝트 {scope} 소속")
    for fid in functions:
        if not func_calls.get(fid):
            add("function", "info", f"함수 '{_function_name(functions[fid]) or fid}': 호출되지 않음")
    for fid in func_calls:
        if fid not in functions:
            add("function", "error", f"정의되지 않은 함수 호출: func_{fid}")
    for ow in owners:
        if ow.kind == "object" and ow.scene and ow.scene not in scenes:
            add("object", "error", f"오브젝트 '{ow.name}': 존재하지 않는 장면 {ow.scene} 소속")
        if ow.kind == "object" and ow.blocks == 0:
            add("object", "info", f"오브젝트 '{ow.name}': 스크립트 없음")
        if ow.headless:
            add("thread", "warn", f"오브젝트 '{ow.name}'({scenes.get(ow.scene, ow.scene)}): "
                f"이벤트 블록 없이 시작하는 스레드 {ow.headless}개 (실행되지 않음)")
    groups: dict[str, list[Owner]] = defaultdict(list)
    for ow in owners:
        if ow.kind == "object" and ow.blocks >= DUPLICATE_MIN_BLOCKS:
            groups[ow.script_hash].append(ow)
    duplicates = []
    for h, grp in groups.items():
        if len(grp) > 1:
            duplicates.append({"hash": h, "copies": len(grp), "blocks_each": grp[0].blocks,
                               "objects": [f"{scenes.get(o.scene, o.scene)}/{o.name}" for o in grp]})
            add("duplicate-script", "info", f"같은 스크립트({grp[0].blocks}블록)가 {len(grp)}개 오브젝트에 복제: "
                + ", ".join(sorted({o.name for o in grp})))
    duplicates.sort(key=lambda d: -d["copies"] * d["blocks_each"])
    for sid, (oname, sname) in sounds.items():
        if not sound_refs[sid]:
            add("resource", "info", f"소리 '{sname}'({oname}): get_sounds 로 참조되지 않음")
    for sid, name in scenes.items():
        if not any(o.scene == sid for o in owners):
            add("scene", "info", f"장면 '{name}': 소속 오브젝트 없음")

    def counter_map(d: dict[str, Counter]) -> dict[str, dict[str, int]]:
        return {k: dict(v) for k, v in d.items()}

    return {
        "summary": {
            "scenes": len(scenes),
            "objects": len(objects_raw),
            "functions": len(functions),
            "variables": sum(1 for v in variables.values() if v["type"] == "variable"),
            "lists": sum(1 for v in variables.values() if v["type"] == "list"),
            "messages": len(messages),
            "blocks": sum(o.blocks for o in owners),
            "threads": sum(o.threads for o in owners),
            "pictures": sum(o.pictures for o in owners),
            "sounds": len(sounds),
            "duplicated_blocks": sum((d["copies"] - 1) * d["blocks_each"] for d in duplicates),
        },
        "duplicates": duplicates,
        "scenes": [
            {
                "id": sid,
                "name": name,
                "objects": [o.name for o in owners if o.kind == "object" and o.scene == sid],
            }
            for sid, name in scenes.items()
        ],
        "owners": [
            {
                "kind": o.kind,
                "id": o.id,
                "name": o.name,
                "scene": scenes.get(o.scene, o.scene) if o.scene else None,
                "threads": o.threads,
                "blocks": o.blocks,
                "max_depth": o.max_depth,
                "events": dict(o.events),
                "headless_threads": o.headless,
                "pictures": o.pictures,
                "sounds": o.sounds,
            }
            for o in owners
        ],
        "variables": {vid: {**v, "reads": var_reads[vid], "writes": var_writes[vid],
                            "refs": dict(var_refs.get(vid, {}))} for vid, v in variables.items()},
        "messages": {
            mid: {
                "name": name,
                "senders": dict(msg_send.get(mid, {})),
                "receivers": dict(msg_recv.get(mid, {})),
                "other_refs": dict(msg_other.get(mid, {})),
            }
            for mid, name in messages.items()
        },
        "scene_transitions": {
            scenes.get(k, k): dict(v) for k, v in scene_jumps.items()
        },
        "relative_scene_transitions": dict(relative_scene_jumps),
        "function_calls": counter_map(func_calls),
        "object_refs": {object_names.get(k, k): dict(v) for k, v in object_refs.items()},
        "block_types": dict(total_types.most_common()),
        "findings": findings,
    }


def _function_name(func: dict) -> str:
    """함수 정의 블록 안의 이름 조각(function_field_label)을 이어 붙여 추정."""
    if func.get("name"):
        return str(func["name"])
    parts: list[str] = []
    for thread in parse_script(func.get("content")):
        for block, _ in iter_blocks(thread):
            if block.get("type") == "function_field_label":
                params = block.get("params") or []
                if params and isinstance(params[0], str):
                    parts.append(params[0])
    return " ".join(parts)


# ── 출력 ─────────────────────────────────────────────────────────────────────
SUMMARY_FIELDS = [("scenes", "장면"), ("objects", "오브젝트"), ("functions", "함수"),
                  ("variables", "변수"), ("lists", "리스트"), ("messages", "신호"),
                  ("threads", "스크립트 스레드"), ("blocks", "블록"), ("pictures", "모양"),
                  ("sounds", "소리"), ("duplicated_blocks", "복제로 늘어난 블록")]


def compare_markdown(reports: list[tuple[str, dict]]) -> str:
    """여러 버전의 요약을 한 표로."""
    out = ["# ent_inspect 버전 비교\n", "| 항목 | " + " | ".join(n for n, _ in reports) + " |",
           "|---|" + "---|" * len(reports)]
    for k, label in SUMMARY_FIELDS:
        out.append(f"| {label} | " + " | ".join(str(r["summary"].get(k, "-")) for _, r in reports) + " |")
    for k, label in [("bytes", "파일 크기"), ("unpacked_bytes", "압축 해제 크기"), ("files", "파일 수"),
                     ("hardlinks", "하드링크")]:
        out.append(f"| {label} | " + " | ".join(
            f"{r['archive'][k]:,}" if r.get("archive") else "-" for _, r in reports) + " |")
    out.append("| error/warn/info | " + " | ".join(
        "/".join(str(sum(1 for f in r["findings"] if f["severity"] == s)) for s in ("error", "warn", "info"))
        for _, r in reports) + " |")
    return "\n".join(out) + "\n"


def to_markdown(report: dict, title: str) -> str:
    out: list[str] = []
    w = out.append
    s = report["summary"]
    w(f"# ent_inspect 리포트: {title}\n")
    w("> 자동 생성된 정적 분석 결과다. '참조'는 ID 문자열 일치로 판정하므로 오탐/누락이 있을 수 있다.\n")
    w("## 요약\n")
    w("| 항목 | 개수 |\n|---|---|")
    for k, label in SUMMARY_FIELDS:
        w(f"| {label} | {s.get(k, '-')} |")
    w("")
    arc = report.get("archive")
    if arc:
        w("## 아카이브\n")
        w(f"- 크기 {arc['bytes']:,} bytes, 압축 해제 {arc['unpacked_bytes']:,} bytes, SHA-256 `{arc['sha256']}`")
        w(f"- 멤버 {arc['members']} (파일 {arc['files']}, 디렉터리 {arc['dirs']}, 하드링크 {arc['hardlinks']}, "
          f"심볼릭 링크 {arc['symlinks']}, 기타 {arc['other']})")
        w(f"- 확장자: {', '.join(f'{k} {v}' for k, v in arc['extensions'].items())}")
        if arc["unsafe_paths"]:
            w(f"- ⚠️ 위험한 경로: {arc['unsafe_paths']}")
        w("")
    if report.get("duplicates"):
        w("## 복제된 스크립트\n")
        w("| 복제 수 | 블록/개 | 오브젝트 |\n|---|---|---|")
        for d in report["duplicates"]:
            w(f"| {d['copies']} | {d['blocks_each']} | {', '.join(d['objects'])} |")
        w("")

    w("## 장면별 오브젝트\n")
    for sc in report["scenes"]:
        objs = ", ".join(sc["objects"]) or "(없음)"
        w(f"- **{sc['name']}** (`{sc['id']}`): {objs}")
    w("")

    w("## 스크립트 소유자 (블록 수 내림차순)\n")
    w("| 종류 | 이름 | 장면 | 스레드 | 블록 | 최대 중첩 | 모양/소리 | 이벤트 |\n|---|---|---|---|---|---|---|---|")
    for o in sorted(report["owners"], key=lambda o: -o["blocks"]):
        ev = ", ".join(f"{k}×{v}" for k, v in o["events"].items())
        if o.get("headless_threads"):
            ev += f", (이벤트 없음)×{o['headless_threads']}"
        res = f"{o.get('pictures', 0)}/{o.get('sounds', 0)}" if o["kind"] == "object" else "-"
        w(f"| {o['kind']} | {o['name']} | {o['scene'] or '-'} | {o['threads']} | {o['blocks']} | {o['max_depth']} | {res} | {ev} |")
    w("")

    w("## 신호 흐름\n")
    w("| 신호 | 보내는 곳 | 받는 곳 |\n|---|---|---|")
    for mid, m in report["messages"].items():
        snd = ", ".join(sorted({**m["senders"], **m["other_refs"]})) or "-"
        rcv = ", ".join(sorted(m["receivers"])) or "-"
        w(f"| {m['name']} | {snd} | {rcv} |")
    w("")

    w("## 장면 전환\n")
    if report["scene_transitions"] or report["relative_scene_transitions"]:
        for target, srcs in report["scene_transitions"].items():
            w(f"- → **{target}**: {', '.join(sorted(srcs))}")
        for src, n in report["relative_scene_transitions"].items():
            w(f"- 이전/다음 장면 이동: {src} ×{n}")
    else:
        w("- (장면 전환 블록 없음)")
    w("")

    w("## 변수 / 리스트\n")
    w("| 종류 | 이름 | 범위 | 클라우드 | 초기 항목 | 읽기/쓰기 | 참조하는 곳 |\n|---|---|---|---|---|---|---|")
    for vid, v in report["variables"].items():
        refs = ", ".join(sorted(v["refs"])) or "-"
        if len(refs) > 120:
            refs = refs[:117] + "..."
        length = v["length"] if v["length"] is not None else ""
        w(f"| {v['type']} | {v['name']} | {v['scope']} | {'Y' if v['cloud'] else ''} | {length} "
          f"| {v.get('reads', 0)}/{v.get('writes', 0)} | {refs} |")
    w("")

    w("## 함수 호출\n")
    if report["function_calls"]:
        fnames = {o["id"]: o["name"] for o in report["owners"] if o["kind"] == "function"}
        for fid, callers in report["function_calls"].items():
            w(f"- {fnames.get(fid, '(정의 없음)')} `{fid}` ← {', '.join(f'{k}×{v}' for k, v in callers.items())}")
    else:
        w("- (함수 호출 없음)")
    w("")

    w("## 블록 타입 상위 30\n")
    for t, n in list(report["block_types"].items())[:30]:
        w(f"- `{t}`: {n}")
    w("")

    w("## 점검 결과\n")
    if not report["findings"]:
        w("- 발견된 항목 없음")
    for f in sorted(report["findings"], key=lambda f: ("error", "warn", "info").index(f["severity"])):
        w(f"- **[{f['severity']}]** {f['message']}")
    w("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Entry(.ent) 프로젝트 정적 분석")
    ap.add_argument("paths", type=Path, nargs="+", help=".ent 파일 또는 project.json (여러 개 가능)")
    ap.add_argument("--compare", action="store_true", help="여러 파일의 요약 비교 표만 출력")
    ap.add_argument("--json", action="store_true", help="JSON 으로 출력")
    ap.add_argument("-o", "--output", type=Path, help="출력 파일 (기본: 표준 출력)")
    ap.add_argument("--strict", action="store_true", help="error 등급 점검 결과가 있으면 종료 코드 2")
    args = ap.parse_args(argv)

    reports: list[tuple[str, dict]] = []
    for path in args.paths:
        try:
            project = load_project(path)
            archive = inspect_archive(path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"오류: {path}: {exc}", file=sys.stderr)
            return 1
        report = analyze(project)
        if archive:
            report["archive"] = archive
            if archive["hardlinks"] or archive["symlinks"]:
                report["findings"].append({"kind": "archive", "severity": "warn", "message":
                    f"아카이브에 하드링크 {archive['hardlinks']}개, 심볼릭 링크 {archive['symlinks']}개 — "
                    "엔트리 가져오기 호환성 확인 필요"})
            if archive["unsafe_paths"]:
                report["findings"].append({"kind": "archive", "severity": "error",
                                           "message": f"위험한 아카이브 경로: {archive['unsafe_paths']}"})
        reports.append((path.stem, report))

    if args.compare or len(reports) > 1:
        text = (json.dumps({n: r["summary"] for n, r in reports}, ensure_ascii=False, indent=2)
                if args.json else compare_markdown(reports))
    else:
        report = reports[0][1]
        text = (json.dumps(report, ensure_ascii=False, indent=2) if args.json
                else to_markdown(report, args.paths[0].name))
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    if args.strict and any(f["severity"] == "error" for _, r in reports for f in r["findings"]):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
