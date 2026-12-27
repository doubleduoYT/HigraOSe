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
import tempfile
import json
import re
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
    def __init__(self, project: dict, patch_id: str = "", legacy_scenes: frozenset[str] = frozenset(),
                 aliases: dict[str, str] | None = None):
        self.project = project
        self.patch_id = patch_id
        # 도달하지 않는 예전 장면(v0.4.7e의 bootL·welcomeL). 블록 ID가 새 장면과 겹치므로
        # find()는 이 장면 밖의 블록을 먼저 고르고, 밖에 없을 때만 이 장면 안을 본다.
        self.legacy_scenes = frozenset(legacy_scenes)
        self.scenes = {s["id"]: s["name"] for s in project["scenes"]}
        self.scripts: list[Script] = []
        # aliases: 이 프로젝트의 "장면 › 오브젝트" → 패치가 쓰는 기준 버전 이름 (baseline.json)
        aliases = aliases or {}
        for o in project["objects"]:
            label = f"{self.scenes.get(o['scene'], '?')} › {o['name']}"
            self.scripts.append(Script(o, "script", aliases.get(label, label)))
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
        for o in self.project["objects"]:
            ids.add(o["id"])
            for res in (o.get("sprite") or {}).get("pictures", []) + (o.get("sprite") or {}).get("sounds", []):
                ids.add(res.get("id"))
        for m in self.project.get("messages") or []:
            ids.add(m["id"])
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
        if len(hits) > 1 and self.legacy_scenes:
            live = [h for h in hits if not self._is_legacy(h[3])]
            hits = live or hits
        self.expect(len(hits) == 1, f"블록 {block_id}: {len(hits)}개")
        b = hits[0][0]
        if type_ is not None:
            self.expect(b["type"] == type_, f"블록 {block_id}: 타입 {b['type']} != {type_}")
        return hits[0]

    def _is_legacy(self, script: "Script") -> bool:
        return script.key == "script" and self.scenes.get(script.owner["scene"]) in self.legacy_scenes

    def find_in(self, script: Script, block_id: str, type_: str | None = None) -> tuple[dict, list | None, int]:
        """한 오브젝트(또는 함수) 안에서만 블록 ID로 찾는다. 장면 복사로 ID가 겹친 프로젝트용."""
        hits = [(b, lst, i) for th in script.threads for b, lst, i in iter_blocks(th) if b["id"] == block_id]
        self.expect(len(hits) == 1, f"{script.label} 안의 블록 {block_id}: {len(hits)}개")
        if type_ is not None:
            self.expect(hits[0][0]["type"] == type_, f"블록 {block_id}: 타입 {hits[0][0]['type']} != {type_}")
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

    def add_list(self, template_name: str, name: str, items: list[Any]) -> dict:
        """로컬 리스트 추가 (템플릿: 로컬·비클라우드 리스트). 항목 값은 로그에 남기지 않는다."""
        self.expect(not any(v["name"] == name for v in self.project["variables"]), f"리스트 '{name}' 이미 있음")
        tpl = self.variable(template_name)
        self.expect(tpl.get("variableType") == "list" and not tpl.get("isCloud") and not tpl.get("isRealTime")
                    and not tpl.get("object"), f"템플릿 리스트 '{template_name}' 종류가 맞지 않음")
        v = copy.deepcopy(tpl)
        v.update(id=self.new_id(), name=name, array=[{"data": x} for x in items], visible=False)
        idx = self.project["variables"].index(tpl)
        self.project["variables"].insert(idx + 1, v)
        self.log.append({"patch": self.patch_id, "where": "variables", "action": "add_list", "block": v["id"],
                         "detail": f"{name} ({len(items)})"})
        return v

    def add_message(self, name: str) -> str:
        msgs = self.project.setdefault("messages", [])
        self.expect(not any(m["name"] == name for m in msgs), f"신호 '{name}' 이미 있음")
        mid = self.new_id()
        msgs.append({"id": mid, "name": name})
        self.log.append({"patch": self.patch_id, "where": "messages", "action": "add_message", "block": mid, "detail": name})
        return mid

    def message_id(self, name: str) -> str:
        hits = [m["id"] for m in self.project.get("messages") or [] if m["name"] == name]
        self.expect(len(hits) == 1, f"신호 '{name}': {len(hits)}개")
        return hits[0]

    def clone_object(self, scene: str, name: str, dest_scene: str, new_name: str,
                     keep_script: bool = False, before: str | None = None, **entity: Any) -> Script:
        """오브젝트를 복제해 dest_scene에 넣는다. 모양·소리 파일은 같은 자원을 쓰고 ID만 새로 준다.

        before: dest_scene 안에서 이 이름의 오브젝트 바로 앞(같은 장면의 그리기 순서). 없으면 장면의 마지막 오브젝트 뒤.
        entity: x, y, text 등 entity 필드 덮어쓰기 (존재하는 키만).
        """
        src = self.object(scene, name).owner
        dest_id = self.scene_id(dest_scene)
        self.expect(not any(o["scene"] == dest_id and o["name"] == new_name for o in self.project["objects"]),
                    f"{dest_scene} › {new_name} 이미 있음")
        obj = copy.deepcopy(src)
        obj["id"] = self.new_id()
        obj["name"] = new_name
        obj["scene"] = dest_id
        remap = {}
        for res in (obj.get("sprite") or {}).get("pictures", []) + (obj.get("sprite") or {}).get("sounds", []):
            nid = self.new_id()
            remap[res["id"]] = nid
            res["id"] = nid
        if obj.get("selectedPictureId") in remap:
            obj["selectedPictureId"] = remap[obj["selectedPictureId"]]
        for key, value in entity.items():
            self.expect(key in obj.get("entity", {}), f"entity 키 '{key}' 없음")
            obj["entity"][key] = value
        if keep_script:
            tree = P.loads_preserving((src.get("script") or "[]").encode("utf-8"))
            for th in tree:
                for b, _, _ in iter_blocks(th):
                    b["id"] = self.new_id()
                    b["params"] = [remap.get(x, x) if isinstance(x, str) else x for x in b.get("params") or []]
            obj["script"] = P.dumps_preserving(tree).decode("utf-8")
        else:
            obj["script"] = "[]"
        objs = self.project["objects"]
        in_scene = [i for i, o in enumerate(objs) if o["scene"] == dest_id]
        self.expect(bool(in_scene), f"장면 {dest_scene}에 오브젝트가 없음")
        if before is not None:
            hits = [i for i in in_scene if objs[i]["name"] == before]
            self.expect(len(hits) == 1, f"{dest_scene} › {before}: {len(hits)}개")
            pos = hits[0]
        else:
            pos = in_scene[-1] + 1
        objs.insert(pos, obj)
        script = Script(obj, "script", f"{dest_scene} › {new_name}")
        script.dirty = True
        self.scripts.append(script)
        self.log.append({"patch": self.patch_id, "where": f"{dest_scene} › {new_name}", "action": "clone_object",
                         "block": obj["id"], "detail": f"from {scene} › {name}"})
        return script

    def move_object(self, scene: str, name: str, dest_scene: str, *, new_name: str | None = None,
                    before: str | None = None, transform=None) -> Script:
        """오브젝트를 ID 그대로 다른 장면으로 옮긴다. 다른 스크립트의 오브젝트 참조는 그대로 유효하다.

        before: dest_scene 안에서 이 이름의 오브젝트 바로 앞. 없으면 장면의 마지막 오브젝트 뒤.
        transform(entity): entity를 고치는 함수 (창 좌표로 옮길 때).
        """
        script = self.object(scene, name)
        obj = script.owner
        dest_id = self.scene_id(dest_scene)
        new_name = new_name or name
        self.expect(not any(o["scene"] == dest_id and o["name"] == new_name for o in self.project["objects"]),
                    f"{dest_scene} › {new_name} 이미 있음")
        objs = self.project["objects"]
        objs.remove(obj)
        in_scene = [i for i, o in enumerate(objs) if o["scene"] == dest_id]
        self.expect(bool(in_scene), f"장면 {dest_scene}에 오브젝트가 없음")
        if before is not None:
            hits = [i for i in in_scene if objs[i]["name"] == before]
            self.expect(len(hits) == 1, f"{dest_scene} › {before}: {len(hits)}개")
            pos = hits[0]
        else:
            pos = in_scene[-1] + 1
        obj["scene"] = dest_id
        obj["name"] = new_name
        if transform is not None:
            transform(obj["entity"])
        objs.insert(pos, obj)
        script.label = f"{dest_scene} › {new_name}"
        script.dirty = True
        self.log.append({"patch": self.patch_id, "where": script.label, "action": "move_object",
                         "block": obj["id"], "detail": f"from {scene} › {name}"})
        return script

    def add_thread(self, script: Script, blocks: list[dict]) -> None:
        self.expect(bool(blocks) and (blocks[0]["type"].startswith("when_") or blocks[0]["type"] in
                                      ("mouse_clicked", "mouse_click_cancled")), "스레드는 이벤트 블록으로 시작해야 함")
        script.threads.append(blocks)
        self.touch(script, "add_thread", blocks[0]["id"], blocks[0]["type"])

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


def duplicate_block_ids(project: dict) -> set[str]:
    """이미 겹쳐 있는 블록 ID. 엔트리에서 오브젝트를 다른 장면으로 복사하면 블록 ID가
    그대로 남는다(v0.4.7e의 boot/bootL, welcome/welcomeL). 패치는 이 중복을 늘리지 않아야 한다."""
    seen: set[str] = set()
    dups: set[str] = set()
    sources = [o["script"] for o in project["objects"]] + [f["content"] for f in project.get("functions", [])]
    for src in sources:
        for th in json.loads(src):
            for b, _, _ in iter_blocks(th):
                (dups if b["id"] in seen else seen).add(b["id"])
    return dups


def load_baseline(path: str | Path | None) -> dict:
    """다른 기준 버전용 설정: legacy_scenes(도달하지 않는 예전 장면), aliases(오브젝트 이름 대응)."""
    if not path:
        return {"legacy_scenes": [], "aliases": {}}
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    unknown = set(cfg) - {"input_sha256", "legacy_scenes", "aliases", "note"}
    if unknown:
        raise PatchError(f"baseline 설정에 모르는 키: {sorted(unknown)}")
    cfg.setdefault("legacy_scenes", [])
    cfg.setdefault("aliases", {})
    return cfg


def check_baseline(project: dict, cfg: dict) -> None:
    labels = {f"{s['name']} › {o['name']}" for s in project["scenes"] for o in project["objects"] if o["scene"] == s["id"]}
    names = {s["name"] for s in project["scenes"]}
    for sc in cfg["legacy_scenes"]:
        if sc not in names:
            raise PatchError(f"baseline: 없는 장면 {sc}")
    for src, dst in cfg["aliases"].items():
        if src not in labels:
            raise PatchError(f"baseline: 없는 오브젝트 {src}")
        if dst in labels:
            raise PatchError(f"baseline: 별칭 {dst}가 실제 오브젝트와 겹침")


def apply_patches(project: dict, mods: list, legacy_scenes: frozenset[str] = frozenset(),
                  aliases: dict[str, str] | None = None) -> list[dict]:
    log: list[dict] = []
    allowed = duplicate_block_ids(project)
    for mod in mods:
        # NATIVE_NAMES = True: 이 버전의 실제 오브젝트 이름으로 쓴 패치라 별칭을 쓰지 않음
        ctx = Context(project, mod.ID, legacy_scenes, None if getattr(mod, "NATIVE_NAMES", False) else aliases)
        mod.apply(ctx)
        ctx.flush()
        log.extend(ctx.log)
    check_integrity(project, allowed)
    return log


def check_integrity(project: dict, allowed_dups: set[str] | frozenset = frozenset()) -> None:
    """패치 뒤 기본 무결성: 블록 ID 중복 없음(입력에 이미 있던 중복 `allowed_dups`만 허용),
    함수·변수·장면 참조가 존재."""
    funcs = {f["id"] for f in project.get("functions", [])}
    var_ids = {v["id"] for v in project["variables"]}
    scenes = {s["id"] for s in project["scenes"]}
    msgs = {m["id"] for m in project.get("messages") or []}
    obj_ids = [o["id"] for o in project["objects"]]
    if len(set(obj_ids)) != len(obj_ids):
        raise PatchError("오브젝트 ID 중복")
    for o in project["objects"]:
        if o["scene"] not in scenes:
            raise PatchError(f"오브젝트 {o['id']}: 없는 장면")
        pics = [p["id"] for p in (o.get("sprite") or {}).get("pictures", [])]
        if o.get("selectedPictureId") and o["selectedPictureId"] not in pics:
            raise PatchError(f"오브젝트 {o['id']}: 선택된 모양이 없음")
    seen: set[str] = set()
    sources = [o["script"] for o in project["objects"]] + [f["content"] for f in project.get("functions", [])]
    for src in sources:
        for th in json.loads(src):
            for b, _, _ in iter_blocks(th):
                if b["id"] in seen and b["id"] not in allowed_dups:
                    raise PatchError(f"블록 ID 중복: {b['id']}")
                seen.add(b["id"])
                t = b["type"]
                if t.startswith("func_") and t[5:] not in funcs:
                    raise PatchError(f"없는 함수 호출: {t}")
                if t in ("get_variable", "set_variable", "change_variable") and b["params"][0] not in var_ids:
                    raise PatchError(f"없는 변수 참조: {b['id']}")
                if t == "start_scene" and b["params"][0] not in scenes:
                    raise PatchError(f"없는 장면: {b['id']}")
                if t in ("message_cast", "message_cast_wait") and isinstance(b["params"][0], str) and b["params"][0] not in msgs:
                    raise PatchError(f"없는 신호 보냄: {b['id']}")
                if t == "when_message_cast" and isinstance(b["params"][1], str) and b["params"][1] not in msgs:
                    raise PatchError(f"없는 신호 받음: {b['id']}")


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
    previous = set()
    for stage in data["stages"]:
        if (not stage["patches"] or not stage["name"].isascii()
                or not stage["name"].isalpha()
                or not set(stage.get("requires", [])) <= previous):
            raise PatchError("pipeline.json 단계 또는 의존성 오류")
        previous.add(stage["name"])
    return data


def stage_mods(mods: list, ids: list[str]) -> tuple[list, list[str]]:
    """단계의 ID 순서대로 모듈을 고른다. (있는 모듈, 이 브랜치에 없는 ID)"""
    by_id = {m.ID: m for m in mods}
    return [by_id[i] for i in ids if i in by_id], [i for i in ids if i not in by_id]


def _apply_bytes(raw: bytes, mods: list, cfg: dict | None = None) -> tuple[bytes, list[dict]]:
    project = P.loads_preserving(raw)
    if P.dumps_preserving(project) != raw:
        raise PatchError("project.json 왕복 직렬화가 바이트 단위로 같지 않음")
    cfg = cfg or {"legacy_scenes": [], "aliases": {}}
    check_baseline(project, cfg)
    log = apply_patches(project, mods, frozenset(cfg["legacy_scenes"]), cfg["aliases"])
    return P.dumps_preserving(project), log


def picture_paths(filename: str) -> tuple[str, str]:
    """Entry stores a picture at temp/aa/bb/image/<name>.png with a thumbnail beside it."""
    base = f"temp/{filename[:2]}/{filename[2:4]}"
    return f"{base}/image/{filename}.png", f"{base}/thumb/{filename}.png"


def load_pictures(patch_dir: Path, manifest: str) -> dict:
    """Read a stage's picture manifest (repository-relative) and check every file's SHA-256."""
    path = (patch_dir.parent / manifest).resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    pictures, owners = {}, {}
    for name, spec in data["pictures"].items():
        if not re.fullmatch(r"[0-9a-f]{32}", spec["filename"]) or "/" in spec["source"]:
            raise PatchError(f"그림 manifest 항목이 올바르지 않음: {name}")
        if spec["filename"] in owners:
            # Two entries on one filename would share temp/aa/bb/{image,thumb}: the later pair would
            # silently replace the earlier one in the archive.
            raise PatchError(f"그림 manifest filename 중복: {owners[spec['filename']]}, {name}")
        owners[spec["filename"]] = name
        raw = (path.parent / spec["source"]).read_bytes()
        if len(raw) != spec["bytes"] or hashlib.sha256(raw).hexdigest() != spec["sha256"]:
            raise PatchError(f"그림 SHA-256 또는 크기가 다름: {name}")
        pictures[name] = dict(spec, data=raw)
    return pictures


def merge_assets(*groups: dict) -> dict:
    """Join extra archive files from several sources; one path may not carry two contents."""
    merged = {}
    for group in groups:
        for path, data in group.items():
            if path in merged and merged[path] != data:
                raise PatchError(f"추가 리소스 경로 충돌: {path}")
            merged[path] = data
    return merged


def picture_assets(patch_dir: Path, stage: dict) -> dict:
    if not stage.get("pictures"):
        return {}
    files = {}
    for spec in load_pictures(patch_dir, stage["pictures"]).values():
        image, thumb = picture_paths(spec["filename"])
        files[image] = files[thumb] = spec["data"]
    return files


def cmd_pipeline(args) -> int:
    """baseline → 단계별 누적 파일과, 단계 하나만 적용한 단독 파일을 만든다."""
    patch_dir = Path(args.patch_dir)
    pipe = load_pipeline(patch_dir)
    # "base": 이 폴더의 패치에 더해 쓸 기준 버전 패치 폴더(상대 경로). 그림 manifest도 그 기준으로 찾는다.
    base_dir = (patch_dir / pipe["base"]).resolve() if pipe.get("base") else patch_dir
    cfg = load_baseline(patch_dir / pipe["baseline_config"]) if pipe.get("baseline_config") else None
    src, out = Path(args.src), Path(args.outdir)
    digest = P.sha256_file(src)
    if digest != pipe["baseline"]["sha256"]:
        raise PatchError("입력이 pipeline.json 의 기준 SHA-256과 다름")
    mods = load_patches(patch_dir) + (load_patches(base_dir) if base_dir != patch_dir else [])
    if len({m.ID for m in mods}) != len(mods):
        raise PatchError("패치 ID 중복")
    listed = {i for st in pipe["stages"] for i in st["patches"]}
    present = {m.ID for m in mods}
    # "skipped": {패치 ID: 이유} — 이 버전에서 빼는 기준 버전 패치. 이유를 꼭 적는다.
    skipped = set(pipe.get("skipped", {}))
    if listed & skipped or listed | skipped != present:
        raise PatchError(f"필수/미등록 패치 불일치: missing={sorted((listed | skipped) - present)}, "
                         f"extra={sorted(present - listed - skipped)}")
    if out.exists() or out.is_symlink():
        raise PatchError("출력 디렉터리가 이미 있음")
    assets = {}
    if specification := pipe.get("ringtone"):
        if args.ringtone is None:
            raise PatchError("승인된 HG OS 2 벨소리 파일이 필요함 (--ringtone)")
        with Path(args.ringtone).open("rb") as soundtrack:
            data = soundtrack.read(specification["bytes"] + 1)
        if len(data) != specification["bytes"] or hashlib.sha256(data).hexdigest() != specification["sha256"]:
            raise PatchError("HG OS 2 벨소리 SHA-256 또는 크기가 다름")
        assets[specification["file"]] = data
    base_raw = P.read_project_bytes(src)
    manifest = {"input": {"sha256": digest, "matches_baseline": digest == pipe["baseline"]["sha256"]},
                "stages": []}
    cur_raw, cur_src = base_raw, src
    names = {stage["name"]: stage for stage in pipe["stages"]}
    with tempfile.TemporaryDirectory(dir=out.parent) as staging:
        output = Path(staging) / "candidate"
        output.mkdir(mode=0o700)
        for number, st in enumerate(pipe["stages"], 1):
            sm, _ = stage_mods(mods, st["patches"])
            cum = output / f"{number:02d}-{st['name']}.ent"
            new_raw, log = _apply_bytes(cur_raw, sm, cfg)
            stage_assets = merge_assets(assets if st["name"] == "phone" else {}, picture_assets(base_dir, st))
            P.write_archive(cur_src, cum, new_raw, assets=stage_assets or None)
            alone = output / f"only-{st['name']}.ent"
            prerequisite_ids = [patch for name in st.get("requires", []) for patch in names[name]["patches"]]
            independent, _ = stage_mods(mods, prerequisite_ids + st["patches"])
            alone_raw, _ = _apply_bytes(base_raw, independent, cfg)
            alone_assets = merge_assets(assets if "phone" in [st["name"], *st.get("requires", [])] else {},
                                        *[picture_assets(base_dir, names[name]) for name in st.get("requires", [])],
                                        picture_assets(base_dir, st))
            P.write_archive(src, alone, alone_raw, assets=alone_assets or None)
            manifest["stages"].append({
                "stage": st["name"], "patches": st["patches"], "requires": st.get("requires", []),
                "input_sha256": P.sha256_file(cur_src), "output": cum.name, "output_sha256": P.sha256_file(cum),
                "only_output": alone.name, "only_sha256": P.sha256_file(alone), "changes": len(log),
            })
            cur_src, cur_raw = cum, new_raw
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        out.mkdir(mode=0o700)
        try:
            for candidate in output.iterdir():
                candidate.rename(out / candidate.name)
        except OSError:
            for candidate in out.iterdir():
                candidate.unlink()
            out.rmdir()
            raise
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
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
    cfg = load_baseline(args.baseline)
    if cfg.get("input_sha256") and cfg["input_sha256"] != P.sha256_file(src):
        raise PatchError("baseline 설정의 input_sha256과 입력 파일이 다름")
    check_baseline(project, cfg)
    log = apply_patches(project, mods, frozenset(cfg["legacy_scenes"]) | frozenset(args.legacy_scene or ()),
                        cfg["aliases"])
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
    a.add_argument("--baseline", help="다른 기준 버전 설정 JSON (예: patches/v0.4.7e/baseline.json)")
    a.add_argument("--legacy-scene", action="append",
                   help="도달하지 않는 예전 장면 이름 (여러 번). 블록 ID가 겹칠 때 이 장면 밖을 먼저 고름")
    pp = sub.add_parser("pipeline", help="patches/pipeline.json 순서로 단계별 후보 생성")
    pp.add_argument("src")
    pp.add_argument("outdir")
    pp.add_argument("--ringtone", type=Path)
    args = ap.parse_args(argv)
    try:
        return {"list": cmd_list, "apply": cmd_apply, "pipeline": cmd_pipeline}[args.cmd](args)
    except (PatchError, P.PrivacyError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
