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

한계 (리포트에도 표시됨)
- 우연히 ID와 똑같은 문자열 리터럴이 있으면 참조로 오인할 수 있다.
- 문자열로 조합된 동적 참조(예: 이름을 계산해서 찾는 경우)는 잡지 못한다.
"""
from __future__ import annotations

import argparse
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


def parse_script(script: Any) -> list[list[dict]]:
    """object.script / function.content 는 JSON 문자열 또는 리스트다."""
    if script is None or script == "":
        return []
    if isinstance(script, str):
        try:
            script = json.loads(script)
        except json.JSONDecodeError:
            return []
    if not isinstance(script, list):
        return []
    threads = []
    for thread in script:
        if isinstance(thread, list):
            threads.append([b for b in thread if isinstance(b, dict)])
        elif isinstance(thread, dict):  # 일부 포맷은 스레드를 감싸지 않음
            threads.append([thread])
    return threads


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

    def scan(owner: Owner, threads: list[list[dict]]) -> None:
        label = f"{owner.kind}:{owner.name or owner.id}"
        owner.threads = len(threads)
        for thread in threads:
            if thread:
                head = thread[0].get("type", "")
                if is_event_block(head):
                    owner.events[head] += 1
            for block, depth in iter_blocks(thread):
                btype = block.get("type", "")
                owner.blocks += 1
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

    for o in objects_raw:
        ow = Owner("object", o.get("id"), o.get("name", ""), scene=o.get("scene"))
        scan(ow, parse_script(o.get("script")))
        owners.append(ow)
    for fid, f in functions.items():
        ow = Owner("function", fid, _function_name(f) or fid)
        scan(ow, parse_script(f.get("content")))
        owners.append(ow)

    # ── 정합성 점검 ──
    findings: list[dict] = []

    def add(kind: str, severity: str, msg: str) -> None:
        findings.append({"kind": kind, "severity": severity, "message": msg})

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
        if not var_refs.get(vid) and v["type"] in ("variable", "list"):
            add("variable", "info", f"{v['type']} '{v['name']}'({vid}): 블록에서 참조되지 않음")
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
        },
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
            }
            for o in owners
        ],
        "variables": {vid: {**v, "refs": dict(var_refs.get(vid, {}))} for vid, v in variables.items()},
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
def to_markdown(report: dict, title: str) -> str:
    out: list[str] = []
    w = out.append
    s = report["summary"]
    w(f"# ent_inspect 리포트: {title}\n")
    w("> 자동 생성된 정적 분석 결과다. '참조'는 ID 문자열 일치로 판정하므로 오탐/누락이 있을 수 있다.\n")
    w("## 요약\n")
    w("| 항목 | 개수 |\n|---|---|")
    for k, label in [("scenes", "장면"), ("objects", "오브젝트"), ("functions", "함수"),
                     ("variables", "변수"), ("lists", "리스트"), ("messages", "신호"),
                     ("threads", "스크립트 스레드"), ("blocks", "블록")]:
        w(f"| {label} | {s[k]} |")
    w("")

    w("## 장면별 오브젝트\n")
    for sc in report["scenes"]:
        objs = ", ".join(sc["objects"]) or "(없음)"
        w(f"- **{sc['name']}** (`{sc['id']}`): {objs}")
    w("")

    w("## 스크립트 소유자 (블록 수 내림차순)\n")
    w("| 종류 | 이름 | 장면 | 스레드 | 블록 | 최대 중첩 | 이벤트 |\n|---|---|---|---|---|---|---|")
    for o in sorted(report["owners"], key=lambda o: -o["blocks"]):
        ev = ", ".join(f"{k}×{v}" for k, v in o["events"].items())
        w(f"| {o['kind']} | {o['name']} | {o['scene'] or '-'} | {o['threads']} | {o['blocks']} | {o['max_depth']} | {ev} |")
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
    w("| 종류 | 이름 | 범위 | 클라우드 | 참조하는 곳 |\n|---|---|---|---|---|")
    for vid, v in report["variables"].items():
        refs = ", ".join(sorted(v["refs"])) or "-"
        w(f"| {v['type']} | {v['name']} | {v['scope']} | {'Y' if v['cloud'] else ''} | {refs} |")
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
    ap.add_argument("path", type=Path, help=".ent 파일 또는 project.json")
    ap.add_argument("--json", action="store_true", help="JSON 으로 출력")
    ap.add_argument("-o", "--output", type=Path, help="출력 파일 (기본: 표준 출력)")
    ap.add_argument("--strict", action="store_true", help="error 등급 점검 결과가 있으면 종료 코드 2")
    args = ap.parse_args(argv)

    try:
        project = load_project(args.path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1

    report = analyze(project)
    text = (json.dumps(report, ensure_ascii=False, indent=2) if args.json
            else to_markdown(report, args.path.name))
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    if args.strict and any(f["severity"] == "error" for f in report["findings"]):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
