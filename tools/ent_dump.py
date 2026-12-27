#!/usr/bin/env python3
"""ent_dump — 엔트리 블록 스크립트를 읽을 수 있는 의사코드 텍스트로 출력한다.

    python3 tools/ent_dump.py HigraOS.ent                       # 전체
    python3 tools/ent_dump.py HigraOS.ent --scene shell          # 장면 하나
    python3 tools/ent_dump.py HigraOS.ent --object MusicService  # 이름이 같은 오브젝트 전부
    python3 tools/ent_dump.py HigraOS.ent -o dump.txt

용도
- 사람이 블록 코드를 리뷰하기 위한 '파생 뷰'다. 패키징 입력으로 쓰지 않는다.
- 두 버전의 덤프를 diff 하면 블록 단위 변경을 줄 단위로 볼 수 있다.

표기
- 블록: `타입(인자, ...)`, 문장 블록 안쪽은 들여쓰기
- ID 는 이름으로 바꿔 표시: 변수 `$이름`, 리스트 `@이름`, 신호 `!이름`, 장면 `#이름`,
  오브젝트 `&이름`, 소리 `♪이름`, 모양 `▣이름`, 함수 호출 `call 함수이름(...)`
- 숫자/문자 블록은 리터럴로, 변수 읽기는 `$이름`으로 줄여 표시
- 블록 좌표(x, y)와 블록 ID 는 출력하지 않는다 (diff 잡음 제거)

개인정보 (Issue #19)
- 기본 출력은 문자 리터럴과 자유 문자열 파라미터를 `‹문자 N자›` 로 가린다. 스크립트 안에
  닉네임·메시지 같은 값이 하드코딩돼 있어도 덤프·로그·CI 로 새지 않게 하기 위해서다.
  연산자·드롭다운 같은 짧은 ASCII 식별자(`EQUAL`, `x`, `round`)와 숫자는 그대로 둔다.
- 비공개 로컬 리뷰에서만 `--reveal-text` 로 원문을 본다. 그 출력은 커밋·공유하지 않는다.
- 변수·리스트에 저장된 값은 어떤 모드에서도 출력하지 않는다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ent_inspect import _function_name, load_project, parse_script  # noqa: E402


IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,15}")


def mask(text: str) -> str:
    return f"‹문자 {len(text)}자›"


class Names:
    def __init__(self, project: dict, reveal_text: bool = False) -> None:
        self.reveal_text = reveal_text
        self.map: dict[str, str] = {}
        for s in project.get("scenes") or []:
            self.map[s["id"]] = f"#{s.get('name', '')}"
        for m in project.get("messages") or []:
            self.map[m["id"]] = f"!{m.get('name', '')}"
        for o in project.get("objects") or []:
            self.map[o["id"]] = f"&{o.get('name', '')}"
            sprite = o.get("sprite") or {}
            for p in sprite.get("pictures") or []:
                if p.get("id"):
                    self.map.setdefault(p["id"], f"▣{p.get('name', '')}")
            for snd in sprite.get("sounds") or []:
                if snd.get("id"):
                    self.map.setdefault(snd["id"], f"♪{snd.get('name', '')}")
        for v in project.get("variables") or []:
            sigil = "@" if v.get("variableType") == "list" else "$"
            self.map[v["id"]] = f"{sigil}{v.get('name', '')}"
        self.funcs = {f["id"]: (_function_name(f).strip() or f["id"]) for f in project.get("functions") or []}

    def resolve(self, s: str) -> str:
        return self.map.get(s, s)

    def literal(self, s: str) -> str:
        """이름으로 풀리지 않은 문자열: 식별자·숫자는 그대로, 나머지는 기본적으로 가린다."""
        if self.reveal_text or s == "" or IDENT.fullmatch(s) or re.fullmatch(r"-?\d+(\.\d+)?", s):
            return json.dumps(s, ensure_ascii=False)
        return mask(s)


def render_value(p: Any, names: Names) -> str:
    if p is None:
        return "_"
    if isinstance(p, dict) and "type" in p:
        return render_expr(p, names)
    if isinstance(p, str):
        resolved = names.resolve(p)
        return resolved if resolved != p else names.literal(p)
    if isinstance(p, list):
        return "[" + ", ".join(render_value(x, names) for x in p) + "]"
    return json.dumps(p, ensure_ascii=False)


def render_expr(block: dict, names: Names) -> str:
    btype = block.get("type", "?")
    params = [p for p in (block.get("params") or [])]
    if btype in ("number", "text", "angle") and params:
        v = params[0]
        if btype != "text":
            return str(v)
        return names.literal(str(v)) if not names.reveal_text else json.dumps(v, ensure_ascii=False)
    if btype == "comment":
        # 엔트리 메모. 개발자 설명이 들어 있으니 눈에 띄게. 글은 다른 문자열처럼 --reveal-text일 때만 보인다.
        v = str(block.get("value") or "")
        return "# 메모: " + (json.dumps(v, ensure_ascii=False) if names.reveal_text else mask(v))
    if btype == "True":
        return "true"
    if btype == "False":
        return "false"
    if btype == "get_variable" and params and isinstance(params[0], str):
        return names.resolve(params[0])
    if btype.startswith("func_"):
        fid = btype[5:]
        args = ", ".join(render_value(p, names) for p in params if p is not None)
        return f"call {names.funcs.get(fid, fid)}({args})"
    if btype.startswith("stringParam_") or btype.startswith("booleanParam_"):
        return f"arg:{btype.split('_', 1)[1]}"
    args = ", ".join(render_value(p, names) for p in params if p is not None)
    return f"{btype}({args})"


def render_thread(thread: list[dict], names: Names, indent: int = 0) -> list[str]:
    lines: list[str] = []
    pad = "    " * indent
    for block in thread:
        if not isinstance(block, dict):
            continue
        lines.append(pad + render_expr(block, names))
        stmts = block.get("statements") or []
        for i, stmt in enumerate(stmts):
            if not isinstance(stmt, list):
                continue
            if i > 0:
                lines.append(pad + "else:" if block.get("type") == "if_else" else pad + f"--- {i}:")
            lines.extend(render_thread(stmt, names, indent + 1) or [pad + "    (비어 있음)"])
    return lines


def dump(project: dict, scene: str | None = None, obj: str | None = None, reveal_text: bool = False) -> str:
    names = Names(project, reveal_text)
    scenes = {s["id"]: s.get("name", "") for s in project.get("scenes") or []}
    out: list[str] = []
    for o in project.get("objects") or []:
        sname = scenes.get(o.get("scene"), o.get("scene"))
        if scene and sname != scene:
            continue
        if obj and o.get("name") != obj:
            continue
        threads = parse_script(o.get("script"))
        out.append(f"=== [{sname}] {o.get('name')} ({o.get('objectType')}, id={o.get('id')}, 스레드 {len(threads)})")
        for i, th in enumerate(threads, 1):
            out.append(f"--- 스레드 {i}")
            out.extend(render_thread(th, names, 1))
        out.append("")
    if not scene and not obj:
        for f in project.get("functions") or []:
            out.append(f"=== [함수] {names.funcs.get(f['id'])} (id={f['id']})")
            for th in parse_script(f.get("content")):
                out.extend(render_thread(th, names, 1))
            out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="엔트리 스크립트 의사코드 덤프")
    ap.add_argument("path", type=Path)
    ap.add_argument("--scene", help="장면 이름으로 필터")
    ap.add_argument("--object", help="오브젝트 이름으로 필터")
    ap.add_argument("-o", "--output", type=Path)
    ap.add_argument("--reveal-text", action="store_true",
                    help="문자 리터럴 원문 표시 (비공개 로컬 리뷰 전용, 출력을 커밋·공유하지 말 것)")
    args = ap.parse_args(argv)
    try:
        project = load_project(args.path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    text = dump(project, args.scene, args.object, args.reveal_text)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
