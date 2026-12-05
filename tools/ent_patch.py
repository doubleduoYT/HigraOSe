#!/usr/bin/env python3
"""엔트리 프로젝트 블록 패치 도구.

원본(또는 정리본) `.ent`를 읽기만 하고, `patches/` 의 패치 모듈을 순서대로 적용해 **새 파일**을 만든다.

- 패치는 블록 ID·타입·파라미터를 먼저 확인하고(전제 조건), 다르면 아무것도 쓰지 않고 멈춘다.
- 바꾸지 않은 스크립트 문자열은 바이트 그대로 둔다. 바꾼 스크립트만 같은 규칙으로 다시 직렬화한다.
- 새 블록은 기존 블록을 복제해 만들고, 결정적인 새 ID를 붙인다(같은 입력이면 같은 출력).
- 값(변수·리스트 내용)은 출력하지 않는다. 보고서에는 블록 ID, 타입, 개수만 있다.

사용:
  python3 tools/ent_patch.py list
  python3 tools/ent_patch.py apply IN.ent OUT.ent [--patch ID ...] [--report r.json]
  python3 tools/ent_patch.py apply IN.json OUT.json ...
  python3 tools/ent_patch.py pipeline BASELINE.ent OUTDIR    # patches/pipeline.json 순서, 단계별 누적·단독 후보
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ent_privacy as P  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PATCH_DIR = ROOT / "patches"
ID_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"


class PatchError(Exception):
    pass


def _walk(b: dict, lst: list | None, i: int) -> Iterator[tuple[dict, list | None, int]]:
    yield b, lst, i
    for p in b.get("params") or []:
        if isinstance(p, dict) and "type" in p:
            yield from _walk(p, None, -1)  # 식 블록: 구문 리스트 자리 없음
    for st in b.get("statements") or []:
        if isinstance(st, list):
            yield from iter_blocks(st)


def iter_blocks(blocks: list) -> Iterator[tuple[dict, list | None, int]]:
    """(block, 담긴 구문 리스트 또는 None, 위치)를 깊이 우선으로. 파라미터 안의 식 블록도 포함."""
    for i, b in enumerate(blocks):
        if isinstance(b, dict) and "type" in b:
            yield from _walk(b, blocks, i)


class Script:
    """오브젝트 script 또는 함수 content 하나."""

    def __init__(self, owner: dict, key: str, label: str):
        self.owner, self.key, self.label = owner, key, label
        self.raw = owner[key]
        self.threads = P.loads_preserving(self.raw.encode("utf-8"))
        self.dirty = False

    def flush(self) -> None:
        if self.dirty:
            self.owner[self.key] = P.dumps_preserving(self.threads).decode("utf-8")


class Context:
    def __init__(self, project: dict, patch_id: str = ""):
        self.project = project
        self.patch_id = patch_id
        self.scenes = {s["id"]: s["name"] for s in project["scenes"]}
        self.scripts: list[Script] = []
        for o in project["objects"]:
            self.scripts.append(Script(o, "script", f"{self.scenes.get(o['scene'], '?')} › {o['name']}"))
        for f in project.get("functions", []):
            self.scripts.append(Script(f, "content", f"func_{f['id']}"))
        self._counter = 0
        self.log: list[dict] = []
        self._ids = self._all_ids()

    # ---- 찾기 -------------------------------------------------------------
    def _all_ids(self) -> set[str]:
        ids = set()
        for s in self.scripts:
            for th in s.threads:
                for b, _, _ in iter_blocks(th):
                    ids.add(b["id"])
        for v in self.project["variables"]:
            ids.add(v["id"])
        return ids

    def object(self, scene: str, name: str) -> Script:
        hits = [s for s in self.scripts if s.key == "script" and s.label == f"{scene} › {name}"]
        self.expect(len(hits) == 1, f"오브젝트 {scene} › {name}: {len(hits)}개")
        return hits[0]

    def function(self, fid: str) -> Script:
        hits = [s for s in self.scripts if s.key == "content" and s.owner["id"] == fid]
        self.expect(len(hits) == 1, f"함수 {fid}: {len(hits)}개")
        return hits[0]

    def find(self, block_id: str, type_: str | None = None) -> tuple[dict, list | None, int, Script]:
        """블록 ID로 찾는다. 구문 블록이면 담긴 리스트와 위치도 준다."""
        hits = []
        for s in self.scripts:
            for th in s.threads:
                for b, lst, i in iter_blocks(th):
                    if b["id"] == block_id:
                        hits.append((b, lst, i, s))
        self.expect(len(hits) == 1, f"블록 {block_id}: {len(hits)}개")
        b = hits[0][0]
        if type_ is not None:
            self.expect(b["type"] == type_, f"블록 {block_id}: 타입 {b['type']} != {type_}")
        return hits[0]

    def variable(self, name: str) -> dict:
        hits = [v for v in self.project["variables"] if v["name"] == name]
        self.expect(len(hits) == 1, f"변수 '{name}': {len(hits)}개")
        return hits[0]

    def scene_id(self, name: str) -> str:
        hits = [k for k, v in self.scenes.items() if v == name]
        self.expect(len(hits) == 1, f"장면 '{name}': {len(hits)}개")
        return hits[0]

    # ---- 바꾸기 -----------------------------------------------------------
    def expect(self, cond: bool, msg: str) -> None:
        if not cond:
            raise PatchError(f"[{self.patch_id}] 전제 조건 실패: {msg}")

    def new_id(self) -> str:
        while True:
            self._counter += 1
            h = hashlib.sha256(f"{self.patch_id}:{self._counter}".encode()).digest()
            nid = "".join(ID_ALPHABET[x % 36] for x in h[:8])
            if nid not in self._ids:
                self._ids.add(nid)
                return nid

    def clone(self, block: dict) -> dict:
        """깊은 복사 + 블록마다 새 ID."""
        c = copy.deepcopy(block)
        for b, _, _ in iter_blocks([c]):
            b["id"] = self.new_id()
        return c

    def touch(self, script: Script, action: str, block_id: str, detail: str = "") -> None:
        script.dirty = True
        self.log.append({"patch": self.patch_id, "where": script.label, "action": action,
                         "block": block_id, "detail": detail})

    def set_param(self, block_id: str, index: int, old: Any, new: Any, type_: str | None = None) -> None:
        b, _, _, s = self.find(block_id, type_)
        cur = b["params"][index]
        self.expect(cur == old, f"블록 {block_id} p{index}: 현재 값이 예상과 다름")
        b["params"][index] = new
        self.touch(s, "set_param", block_id, f"p{index}")

    def replace_in_text(self, block_id: str, old: str, new: str) -> None:
        """text 블록 리터럴 안의 부분 문자열을 정확히 한 번 바꾼다."""
        b, _, _, s = self.find(block_id, "text")
        cur = b["params"][0]
        self.expect(isinstance(cur, str) and cur.count(old) == 1, f"text {block_id}: 바꿀 부분이 정확히 1번 있지 않음")
        b["params"][0] = cur.replace(old, new)
        self.touch(s, "replace_text", block_id)

    def remove(self, block_id: str, type_: str | None = None) -> dict:
        b, lst, i, s = self.find(block_id, type_)
        self.expect(lst is not None, f"블록 {block_id}: 구문 리스트 안에 있지 않음")
        del lst[i]
        self.touch(s, "remove", block_id, b["type"])
        return b

    def unwrap_else(self, block_id: str) -> None:
        """if_else 블록을 else 쪽 구문들로 바꾼다 (조건이 항상 거짓인 분기 제거용)."""
        b, lst, i, s = self.find(block_id, "if_else")
        self.expect(lst is not None, f"블록 {block_id}: 구문 리스트 안에 있지 않음")
        else_body = b["statements"][1]
        lst[i:i + 1] = else_body
        self.touch(s, "unwrap_else", block_id)

    def insert(self, anchor_id: str, blocks: list[dict], after: bool = True) -> None:
        _, lst, i, s = self.find(anchor_id)
        self.expect(lst is not None, f"블록 {anchor_id}: 구문 리스트 안에 있지 않음")
        pos = i + 1 if after else i
        lst[pos:pos] = blocks
        for nb in blocks:
            self.touch(s, "insert", nb["id"], nb["type"])

    def replace_expr(self, block_id: str, new_block: dict) -> None:
        """식 블록(다른 블록의 파라미터)을 새 블록으로 바꾼다."""
        hits = []
        for s in self.scripts:
            for th in s.threads:
                for b, _, _ in iter_blocks(th):
                    for j, p in enumerate(b.get("params") or []):
                        if isinstance(p, dict) and p.get("id") == block_id:
                            hits.append((b, j, s))
        self.expect(len(hits) == 1, f"식 블록 {block_id}의 부모: {len(hits)}개")
        parent, j, s = hits[0]
        parent["params"][j] = new_block
        self.touch(s, "replace_expr", block_id, new_block["type"])

    def contains(self, root_id: str, block_id: str, branch: int | None = None) -> bool:
        """root 블록(또는 그 branch번째 구문 묶음) 안에 block_id가 있는지."""
        root, _, _, _ = self.find(root_id)
        bodies = root.get("statements") or []
        if branch is not None:
            bodies = [bodies[branch]]
        return any(b["id"] == block_id for body in bodies for b, _, _ in iter_blocks(body))

    def set_variable_value(self, name: str, old: Any, new: Any) -> None:
        v = self.variable(name)
        self.expect(not v.get("isCloud") and not v.get("isRealTime"), f"변수 '{name}'가 클라우드·실시간임")
        self.expect(type(v.get("value")) is type(old) and v.get("value") == old, f"변수 '{name}' 저장값이 예상과 다름")
        v["value"] = new
        self.log.append({"patch": self.patch_id, "where": "variables", "action": "set_value", "block": v["id"], "detail": name})

    def add_variable(self, template_name: str, name: str, value: Any) -> dict:
        self.expect(not any(v["name"] == name for v in self.project["variables"]), f"변수 '{name}' 이미 있음")
        tpl = self.variable(template_name)
        self.expect(not tpl.get("isCloud") and not tpl.get("isRealTime") and tpl.get("variableType") == "variable",
                    f"템플릿 변수 '{template_name}' 종류가 맞지 않음")
        v = copy.deepcopy(tpl)
        v["id"] = self.new_id()
        v["name"] = name
        v["value"] = value
        v["visible"] = False
        idx = self.project["variables"].index(tpl)
        self.project["variables"].insert(idx + 1, v)
        self.log.append({"patch": self.patch_id, "where": "variables", "action": "add_variable", "block": v["id"], "detail": name})
        return v

    def flush(self) -> None:
        for s in self.scripts:
            s.flush()


# ---- 패치 모듈 ---------------------------------------------------------------
def load_patches(directory: Path = PATCH_DIR) -> list:
    mods = []
    for path in sorted(directory.glob("*.py")):
        if path.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(f"higra_patch_{path.stem}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for attr in ("ID", "ISSUE", "TITLE", "apply"):
            if not hasattr(mod, attr):
                raise PatchError(f"{path.name}: {attr} 없음")
        mods.append(mod)
    ids = [m.ID for m in mods]
    if len(ids) != len(set(ids)):
        raise PatchError("패치 ID 중복")
    return mods


def apply_patches(project: dict, mods: list) -> list[dict]:
    log: list[dict] = []
    for mod in mods:
        ctx = Context(project, mod.ID)
        mod.apply(ctx)
        ctx.flush()
        log.extend(ctx.log)
    check_integrity(project)
    return log


def check_integrity(project: dict) -> None:
    """패치 뒤 기본 무결성: 블록 ID 중복 없음, 함수·변수·장면 참조가 존재."""
    funcs = {f["id"] for f in project.get("functions", [])}
    var_ids = {v["id"] for v in project["variables"]}
    scenes = {s["id"] for s in project["scenes"]}
    seen: set[str] = set()
    sources = [o["script"] for o in project["objects"]] + [f["content"] for f in project.get("functions", [])]
    for src in sources:
        for th in json.loads(src):
            for b, _, _ in iter_blocks(th):
                if b["id"] in seen:
                    raise PatchError(f"블록 ID 중복: {b['id']}")
                seen.add(b["id"])
                t = b["type"]
                if t.startswith("func_") and t[5:] not in funcs:
                    raise PatchError(f"없는 함수 호출: {t}")
                if t in ("get_variable", "set_variable", "change_variable") and b["params"][0] not in var_ids:
                    raise PatchError(f"없는 변수 참조: {b['id']}")
                if t == "start_scene" and b["params"][0] not in scenes:
                    raise PatchError(f"없는 장면: {b['id']}")


def select(mods: list, ids: list[str] | None) -> list:
    if not ids:
        return mods
    by_id = {m.ID: m for m in mods}
    unknown = [i for i in ids if i not in by_id]
    if unknown:
        raise PatchError(f"알 수 없는 패치: {unknown}")
    return [m for m in mods if m.ID in ids]  # 항상 파일 순서대로


def load_pipeline(patch_dir: Path) -> dict:
    data = json.loads((patch_dir / "pipeline.json").read_text(encoding="utf-8"))
    names = [st["name"] for st in data["stages"]]
    ids = [i for st in data["stages"] for i in st["patches"]]
    if len(set(names)) != len(names) or len(set(ids)) != len(ids):
        raise PatchError("pipeline.json 단계 이름·패치 ID 중복")
    return data


def stage_mods(mods: list, ids: list[str]) -> tuple[list, list[str]]:
    """단계의 ID 순서대로 모듈을 고른다. (있는 모듈, 이 브랜치에 없는 ID)"""
    by_id = {m.ID: m for m in mods}
    return [by_id[i] for i in ids if i in by_id], [i for i in ids if i not in by_id]


def _apply_bytes(raw: bytes, mods: list) -> tuple[bytes, list[dict]]:
    project = P.loads_preserving(raw)
    if P.dumps_preserving(project) != raw:
        raise PatchError("project.json 왕복 직렬화가 바이트 단위로 같지 않음")
    log = apply_patches(project, mods)
    return P.dumps_preserving(project), log


def cmd_pipeline(args) -> int:
    """baseline → 단계별 누적 파일과, 단계 하나만 적용한 단독 파일을 만든다."""
    patch_dir = Path(args.patch_dir)
    pipe = load_pipeline(patch_dir)
    src, out = Path(args.src), Path(args.outdir)
    digest = P.sha256_file(src)
    if digest != pipe["baseline"]["sha256"] and not args.allow_other_input:
        raise PatchError("입력이 pipeline.json 의 baseline SHA-256 과 다름 (--allow-other-input 으로만 진행)")
    out.mkdir(parents=True, exist_ok=False)
    mods = load_patches(patch_dir)
    listed = {i for st in pipe["stages"] for i in st["patches"]}
    stray = sorted(m.ID for m in mods if m.ID not in listed)
    if stray:
        raise PatchError(f"pipeline.json 어느 단계에도 없는 패치: {stray}")
    base_raw = P.read_project_bytes(src)
    manifest = {"input": {"file": src.name, "sha256": digest,
                          "matches_baseline": digest == pipe["baseline"]["sha256"]}, "stages": []}
    cur_src, cur_raw, n = src, base_raw, 0
    for st in pipe["stages"]:
        sm, missing = stage_mods(mods, st["patches"])
        if not sm:
            manifest["stages"].append({"stage": st["name"], "skipped": True, "missing": missing})
            continue
        n += 1
        cum = out / f"{n:02d}-{st['name']}.ent"
        new_raw, log = _apply_bytes(cur_raw, sm)
        P.write_archive(cur_src, cum, new_raw)
        alone = out / f"only-{st['name']}.ent"
        alone_raw, _ = _apply_bytes(base_raw, sm)
        P.write_archive(src, alone, alone_raw)
        manifest["stages"].append({
            "stage": st["name"], "issues": st["issues"], "patches": [m.ID for m in sm], "missing": missing,
            "input_sha256": P.sha256_file(cur_src), "output": cum.name, "output_sha256": P.sha256_file(cum),
            "only_output": alone.name, "only_sha256": P.sha256_file(alone), "changes": len(log),
        })
        cur_src, cur_raw = cum, new_raw
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for st in manifest["stages"]:
        if st.get("skipped"):
            print(f"{st['stage']}: 건너뜀 (이 브랜치에 패치 없음)")
            continue
        print(f"{st['stage']}: 패치 {len(st['patches'])}개, 변경 {st['changes']}건, 누적 {st['output_sha256'][:12]}…, 단독 {st['only_sha256'][:12]}…")
    return 0


def cmd_list(args) -> int:
    for m in load_patches(Path(args.patch_dir)):
        print(f"{m.ID}\t#{m.ISSUE}\t{m.TITLE}")
    return 0


def cmd_apply(args) -> int:
    src, dest = Path(args.src), Path(args.dest)
    if dest.exists():
        raise PatchError(f"출력 파일이 이미 있음: {dest}")
    is_json = src.suffix == ".json"
    raw = src.read_bytes() if is_json else P.read_project_bytes(src)
    project = P.loads_preserving(raw)
    if P.dumps_preserving(project) != raw:
        raise PatchError("project.json 왕복 직렬화가 바이트 단위로 같지 않음")
    mods = select(load_patches(Path(args.patch_dir)), args.patch)
    log = apply_patches(project, mods)
    out = P.dumps_preserving(project)
    if is_json:
        dest.write_bytes(out)
    else:
        P.write_archive(src, dest, out)
    report = {
        "input_sha256": P.sha256_file(src),
        "output_sha256": P.sha256_file(dest),
        "patches": [{"id": m.ID, "issue": m.ISSUE, "title": m.TITLE} for m in mods],
        "changes": log,
    }
    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for m in mods:
        n = sum(1 for c in log if c["patch"] == m.ID)
        print(f"{m.ID}: 변경 {n}건")
    print(f"출력 {dest} sha256={report['output_sha256']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="엔트리 블록 패치 (원본 보존, 새 파일 출력)")
    ap.add_argument("--patch-dir", default=str(PATCH_DIR))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    a = sub.add_parser("apply")
    a.add_argument("src")
    a.add_argument("dest")
    a.add_argument("--patch", action="append", help="적용할 패치 ID (여러 번). 없으면 전부")
    a.add_argument("--report")
    pp = sub.add_parser("pipeline", help="patches/pipeline.json 순서로 단계별 후보 생성")
    pp.add_argument("src")
    pp.add_argument("outdir")
    pp.add_argument("--allow-other-input", action="store_true")
    args = ap.parse_args(argv)
    try:
        return {"list": cmd_list, "apply": cmd_apply, "pipeline": cmd_pipeline}[args.cmd](args)
    except (PatchError, P.PrivacyError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
