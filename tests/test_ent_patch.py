"""ent_patch 단위 테스트 (합성 프로젝트 — 실제 데이터 아님, 도구 로직만 검증)."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import ent_patch  # noqa: E402
import ent_privacy  # noqa: E402


def blk(id_, type_, params=None, statements=None):
    return {"id": id_, "x": 0, "y": 0, "type": type_, "params": params or [], "statements": statements or []}


def project() -> dict:
    t1 = [
        blk("h1", "when_run_button_click"),
        blk("if1", "if_else", [blk("c1", "boolean_basic_operator", [blk("g1", "get_variable", ["v1", None]), "EQUAL", blk("t1", "text", ["a"])]), None, None],
            [[blk("s1", "set_variable", ["v1", blk("t2", "text", ["x"]), None])],
             [blk("if2", "if_else", [blk("c2", "boolean_basic_operator", [blk("g2", "get_variable", ["v1", None]), "EQUAL", blk("t3", "text", ["a"])]), None, None],
                  [[blk("s2", "set_variable", ["v1", blk("t4", "text", ["dup"]), None])],
                   [blk("s3", "set_variable", ["v1", blk("t5", "text", ["else 0.3.5e!"]), None])]])]]),
        blk("go", "start_scene", ["sc1", None]),
    ]
    return {
        "scenes": [{"id": "sc1", "name": "main"}, {"id": "sc2", "name": "lock"}],
        "objects": [{"id": "o1", "name": "bot", "scene": "sc1", "script": json.dumps([t1], ensure_ascii=False, separators=(",", ":"))},
                    {"id": "o2", "name": "other", "scene": "sc2", "script": "[[{\"id\":\"z1\",\"x\":-0.000068,\"y\":0,\"type\":\"when_run_button_click\",\"params\":[],\"statements\":[]}]]"}],
        "functions": [],
        "variables": [{"id": "v1", "name": "상태", "variableType": "variable", "isCloud": False, "isRealTime": False, "value": 1, "visible": True},
                      {"id": "cl", "name": "cloud", "variableType": "variable", "isCloud": True, "isRealTime": False, "value": ""}],
    }


class PatchToolTest(unittest.TestCase):
    def setUp(self):
        self.p = project()
        self.ctx = ent_patch.Context(self.p, "test")

    def test_find_and_untouched_bytes(self):
        before = self.p["objects"][1]["script"]
        self.ctx.set_param("go", 0, "sc1", "sc2", "start_scene")
        self.ctx.flush()
        self.assertEqual(self.p["objects"][1]["script"], before)  # 안 바꾼 스크립트는 바이트 그대로
        self.assertIn('"sc2"', self.p["objects"][0]["script"])

    def test_precondition_failure(self):
        with self.assertRaises(ent_patch.PatchError):
            self.ctx.set_param("go", 0, "nope", "sc2")
        with self.assertRaises(ent_patch.PatchError):
            self.ctx.find("t1", "number")
        with self.assertRaises(ent_patch.PatchError):
            self.ctx.remove("t1")  # 식 블록은 구문 리스트에 없음

    def test_clone_ids_unique_and_deterministic(self):
        a = self.ctx.clone(self.ctx.find("if1")[0])
        b = ent_patch.Context(project(), "test").clone(ent_patch.Context(project(), "test").find("if1")[0])
        ids = [x["id"] for x, _, _ in ent_patch.iter_blocks([a])]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(set(ids).isdisjoint(self.ctx._all_ids() - set(ids)))
        self.assertEqual(ids, [x["id"] for x, _, _ in ent_patch.iter_blocks([b])])

    def test_unwrap_else_and_contains(self):
        self.assertTrue(self.ctx.contains("if1", "if2", branch=1))
        self.assertFalse(self.ctx.contains("if1", "if2", branch=0))
        self.ctx.unwrap_else("if2")
        self.ctx.flush()
        th = json.loads(self.p["objects"][0]["script"])[0]
        self.assertEqual([b["id"] for b in th[1]["statements"][1]], ["s3"])

    def test_replace_expr_and_text(self):
        self.ctx.replace_in_text("t5", "0.3.5e", "X")
        self.ctx.replace_expr("t2", self.ctx.clone(self.ctx.find("g1")[0]))
        with self.assertRaises(ent_patch.PatchError):
            self.ctx.replace_in_text("t4", "zz", "y")
        self.ctx.flush()
        s = self.p["objects"][0]["script"]
        self.assertIn("else X!", s)
        self.assertNotIn('"t2"', s)

    def test_variables(self):
        self.ctx.set_variable_value("상태", 1, 0)
        self.assertEqual(self.p["variables"][0]["value"], 0)
        with self.assertRaises(ent_patch.PatchError):
            self.ctx.set_variable_value("상태", "1", 0)  # 타입이 다르면 거부
        with self.assertRaises(ent_patch.PatchError):
            self.ctx.set_variable_value("cloud", "", "x")  # 클라우드 변수는 건드리지 않음
        v = self.ctx.add_variable("상태", "버전", "1.0")
        self.assertFalse(v["visible"])
        self.assertEqual(self.p["variables"][1]["id"], v["id"])
        with self.assertRaises(ent_patch.PatchError):
            self.ctx.add_variable("cloud", "x", "")

    def test_integrity(self):
        self.ctx.set_param("go", 0, "sc1", "missing")
        self.ctx.flush()
        with self.assertRaises(ent_patch.PatchError):
            ent_patch.check_integrity(self.p)

    def test_window_move_remaps_native_slots_and_preserves_identity(self):
        self.p["scenes"][0]["metadata"] = {"editor": ["synthetic"]}
        self.p["objects"][0]["entity"] = {"x": 20}
        self.p["variables"][0]["object"] = "o1"
        target = blk("coord", "coordinate_object", [None, "o2", None, "x"])
        tagged = blk("count", "get_block_count", ["scene-sc1"])
        literal = blk("raw", "text", ["o2"])
        self.ctx.add_thread(self.ctx.object("main", "bot"), [
            self.ctx.clone(self.ctx.find("h1")[0]), blk("display", "test_reporters", [target, tagged, literal]),
        ])
        desktop = self.ctx.add_scene("desktop", template="main", before="lock")
        self.assertEqual([s["name"] for s in self.p["scenes"]], ["main", "desktop", "lock"])
        self.assertEqual(self.p["scenes"][1]["metadata"], self.p["scenes"][0]["metadata"])
        self.assertIsNot(self.p["scenes"][1]["metadata"], self.p["scenes"][0]["metadata"])
        moved = self.ctx.move_object("main", "bot", "desktop", new_name="shell",
                                    scene_refs={"sc1": desktop}, object_refs={"o2": "o1"},
                                    transform=lambda entity: entity.update(x=10))
        self.ctx.delete_scene("main")
        self.ctx.flush()
        ent_patch.check_integrity(self.p)
        self.assertEqual(moved.owner["id"], self.p["variables"][0]["object"])
        self.assertEqual(moved.owner["entity"]["x"], 10)
        self.assertIs(self.ctx.object("desktop", "shell"), moved)
        self.assertEqual(self.ctx.find("go")[0]["params"][0], desktop)
        self.assertEqual(target["params"][1], "o1")
        self.assertEqual(tagged["params"][0], "scene-" + desktop)
        self.assertEqual(literal["params"][0], "o2")

    def test_window_removal_rejects_references_and_requires_empty_scene(self):
        with self.assertRaises(ent_patch.PatchError):
            self.ctx.delete_scene("main")
        self.ctx.move_object("main", "bot", "lock", before="other")
        self.assertEqual([o["name"] for o in self.p["objects"]], ["bot", "other"])
        self.ctx.delete_scene("main")
        self.ctx.flush()
        with self.assertRaisesRegex(ent_patch.PatchError, "go"):
            ent_patch.check_integrity(self.p)

    def test_window_removal_rejects_object_target_and_scoped_list(self):
        self.p["variables"][0]["object"] = "o2"
        with self.assertRaises(ent_patch.PatchError):
            self.ctx.remove_object("lock", "other")
        del self.p["variables"][0]["object"]
        self.ctx.add_thread(self.ctx.object("main", "bot"), [
            self.ctx.clone(self.ctx.find("h1")[0]),
            blk("aim", "locate", ["o2", None]),
        ])
        self.ctx.remove_object("lock", "other")
        self.ctx.flush()
        with self.assertRaisesRegex(ent_patch.PatchError, "aim"):
            ent_patch.check_integrity(self.p)

    def test_new_object_targets_and_native_sentinels(self):
        self.ctx.add_thread(self.ctx.object("main", "bot"), [
            self.ctx.clone(self.ctx.find("h1")[0]),
            blk("mouse", "locate", ["mouse", None]),
            blk("self", "create_clone", ["self", None]),
            blk("tag", "get_block_count", ["object-o2"]),
        ])
        self.ctx.flush()
        ent_patch.check_integrity(self.p)
        self.ctx.find("tag")[0]["params"][0] = "object-missing"
        self.ctx.flush()
        with self.assertRaisesRegex(ent_patch.PatchError, "tag"):
            ent_patch.check_integrity(self.p)
        # Previously broken dropdowns survive old patches, while new occurrences fail.
        ent_patch.apply_patches(self.p, [])
        class AddInvalid:
            ID = "new-broken-reference"

            @staticmethod
            def apply(ctx):
                ctx.add_thread(ctx.object("lock", "other"), [
                    ctx.clone(ctx.find("h1")[0]), ctx.clone(ctx.find("tag")[0]),
                ])
        with self.assertRaises(ent_patch.PatchError):
            ent_patch.apply_patches(self.p, [AddInvalid])

    def test_clone_textbox_into_empty_scene_preserves_native_shape(self):
        template = self.p["objects"][0]
        template.update(objectType="textBox", text="old", entity={"text": "old", "x": 0, "fontSize": 16})
        scene = self.ctx.add_scene("desktop", template="main")
        clone = self.ctx.clone_textbox("main", "bot", "desktop", "title", text="Shell", x=5)
        self.assertEqual(clone.owner["scene"], scene)
        self.assertEqual(clone.owner["entity"], {"text": "Shell", "x": 5, "fontSize": 16})
        self.assertEqual(clone.owner["text"], "Shell")
        self.assertEqual(clone.threads, [])
        self.assertEqual(template["text"], "old")

    def test_window_manifest_clone_uses_existing_sprite_format(self):
        template = self.p["objects"][0]
        template.update(objectType="sprite", entity={"width": 10, "height": 12, "regX": 5, "regY": 6})
        template["sprite"] = {"pictures": [{"id": "old", "filename": "old", "dimension": {"scaleX": 1}}]}
        template["selectedPictureId"] = "old"
        pictures = ent_patch.load_pictures(ent_patch.PATCH_DIR, "assets/window-ui/manifest.json")
        clone = self.ctx.new_object_from("main", "bot", "lock", "frame", picture=pictures["frame"])
        sprite, = clone.owner["sprite"]["pictures"]
        self.assertEqual(sprite["id"], clone.owner["selectedPictureId"])
        self.assertEqual(sprite["dimension"], {"width": 800, "height": 460, "scaleX": 1})
        self.assertEqual(clone.owner["entity"]["regX"], 400)
        self.assertEqual(template["selectedPictureId"], "old")
        self.ctx.flush()
        ent_patch.check_integrity(self.p)

    def test_window_stage_names_support_underscores_and_reject_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pipeline.json"
            stage = {"name": "music_window", "patches": ["music"]}
            path.write_text(json.dumps({"stages": [stage]}))
            self.assertEqual(ent_patch.load_pipeline(path.parent)["stages"], [stage])
            stage["name"] = "../music"
            path.write_text(json.dumps({"stages": [stage]}))
            with self.assertRaises(ent_patch.PatchError):
                ent_patch.load_pipeline(path.parent)

    def test_template_copies_a_block_from_the_project(self):
        original = self.ctx.find("if1")[0]
        clone = self.ctx.template("if_else")
        self.assertNotEqual(original["id"], clone["id"])
        self.assertNotEqual(original["params"][0]["id"], clone["params"][0]["id"])
        with self.assertRaises(ent_patch.PatchError):
            self.ctx.template("unknown_block")

    def test_external_template_drops_source_params_and_checks_hash(self):
        from unittest.mock import patch

        source = Path("synthetic-template.ent")
        original = blk("front", "change_object_index", ["FRONT", None])
        fixture = project()
        fixture["objects"][0]["script"] = json.dumps([[original]])
        with patch.object(ent_privacy, "sha256_file", return_value="wrong"):
            with self.assertRaisesRegex(ent_patch.PatchError, "SHA-256"):
                self.ctx.template("change_object_index", source=source)
        with patch.object(ent_privacy, "sha256_file", return_value=ent_patch.WINDOW_TEMPLATE_SHA256), \
             patch.object(ent_privacy, "read_project_bytes", return_value=json.dumps(fixture).encode()) as read:
            first = self.ctx.template("change_object_index", source=source)
            second = self.ctx.template("change_object_index", source=source)
            read.assert_called_once_with(source)
        self.assertEqual(first["params"], [None, None])
        self.assertNotEqual(first["id"], second["id"])
        self.assertNotEqual(first["id"], original["id"])

    def test_patch_modules_load(self):
        mods = ent_patch.load_patches()
        self.assertEqual(len({m.ID for m in mods}), len(mods))
        self.assertTrue(all(isinstance(m.ISSUE, int) for m in mods))

    def test_baseline_mismatch_writes_nothing(self):
        """실제 패치를 다른 프로젝트에 적용하면 전제 조건에서 멈추고 출력 파일을 만들지 않는다."""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "p.json"
            src.write_bytes(ent_privacy.dumps_preserving(project()))
            dest = Path(tmp) / "out.json"
            import contextlib, io
            with contextlib.redirect_stderr(io.StringIO()):
                rc = ent_patch.main(["apply", str(src), str(dest)])
            self.assertEqual(rc, 2)
            self.assertFalse(dest.exists())

    def test_pipeline_stages_and_baseline_check(self):
        import contextlib, io
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            pdir = tmp / "patches"
            pdir.mkdir()
            (pdir / "010_a.py").write_text('ID="a"\nISSUE=1\nTITLE="a"\ndef apply(ctx):\n    ctx.set_param("go", 0, "sc1", "sc2", "start_scene")\n', encoding="utf-8")
            (pdir / "110_b.py").write_text('ID="b"\nISSUE=2\nTITLE="b"\ndef apply(ctx):\n    ctx.replace_in_text("t5", "0.3.5e", "X")\n', encoding="utf-8")
            src = tmp / "p.json"
            src.write_bytes(ent_privacy.dumps_preserving(project()))
            pipe = {"baseline": {"sha256": ent_privacy.sha256_file(src)},
                    "stages": [{"name": "privacy", "issues": [1], "patches": ["a"]}, {"name": "shell", "issues": [2], "patches": ["b", "zz"]}]}
            (pdir / "pipeline.json").write_text(json.dumps(pipe), encoding="utf-8")
            # .json 입력은 write_archive 를 쓸 수 없으므로 load 단계만: 다른 입력은 거부되는지 확인
            other = tmp / "o.json"
            other.write_bytes(src.read_bytes() + b" ")
            with contextlib.redirect_stderr(io.StringIO()):
                rc = ent_patch.main(["--patch-dir", str(pdir), "pipeline", str(other), str(tmp / "out")])
            self.assertEqual(rc, 2)
            self.assertFalse((tmp / "out").exists())
            with contextlib.redirect_stderr(io.StringIO()) as diagnostic:
                rc = ent_patch.main(["--patch-dir", str(pdir), "pipeline", str(src), str(tmp / "out")])
            self.assertEqual(rc, 2)
            self.assertIn("zz", diagnostic.getvalue())
            self.assertFalse((tmp / "out").exists())
            mods = ent_patch.load_patches(pdir)
            self.assertEqual(ent_patch.stage_mods(mods, ["a"]), ([mods[0]], []))
            found, missing = ent_patch.stage_mods(mods, ["b", "zz"])
            self.assertEqual(([m.ID for m in found], missing), (["b"], ["zz"]))

    def _with_assets(self):
        p = project()
        p["objects"][0]["sprite"] = {"pictures": [{"id": "pic1", "filename": "f1", "name": "a"}], "sounds": []}
        p["objects"][0]["selectedPictureId"] = "pic1"
        p["objects"][0]["entity"] = {"x": 0, "y": 0, "text": ""}
        p["messages"] = [{"id": "m1", "name": "열기"}]
        p["variables"].append({"id": "l1", "name": "버퍼", "variableType": "list", "isCloud": False,
                               "isRealTime": False, "object": None, "array": [{"data": "x"}]})
        return p

    def test_clone_object_add_list_message(self):
        p = self._with_assets()
        ctx = ent_patch.Context(p, "t")
        s = ctx.clone_object("main", "bot", "lock", "bot2", keep_script=True, x=10)
        mid = ctx.add_message("전화 울림")
        lst = ctx.add_list("버퍼", "가상", ["a", "b"])
        head = ctx.clone(ctx.find("h1")[0])
        head["type"], head["params"] = "when_message_cast", [None, mid]
        ctx.add_thread(s, [head])
        ctx.flush()
        ent_patch.check_integrity(p)
        new = [o for o in p["objects"] if o["name"] == "bot2"][0]
        self.assertEqual(new["scene"], "sc2")
        self.assertEqual(new["entity"]["x"], 10)
        self.assertNotEqual(new["sprite"]["pictures"][0]["id"], "pic1")
        self.assertEqual(new["sprite"]["pictures"][0]["filename"], "f1")  # 같은 자원 파일
        self.assertEqual(new["selectedPictureId"], new["sprite"]["pictures"][0]["id"])
        self.assertEqual(len(json.loads(new["script"])), 2)  # 복제 스레드 1 + 추가 1
        self.assertFalse(lst["isCloud"])
        self.assertEqual([i["data"] for i in lst["array"]], ["a", "b"])
        with self.assertRaises(ent_patch.PatchError):
            ctx.add_message("전화 울림")
        with self.assertRaises(ent_patch.PatchError):
            ctx.add_list("cloud", "x", [])
        with self.assertRaises(ent_patch.PatchError):
            ctx.add_thread(s, [ctx.clone(ctx.find("go")[0])])  # 이벤트 없이 시작하는 스레드 거부

    def test_integrity_catches_missing_message(self):
        p = self._with_assets()
        ctx = ent_patch.Context(p, "t")
        ctx.set_param("go", 0, "sc1", "sc2", "start_scene")
        b = ctx.find("go")[0]
        b["type"], b["params"] = "message_cast", ["nope", None]
        ctx.flush()
        with self.assertRaises(ent_patch.PatchError):
            ent_patch.check_integrity(p)


    def test_preexisting_duplicate_ids_allowed_but_not_new_ones(self):
        """장면 복사로 이미 겹친 블록 ID는 허용하되, 패치가 새로 만든 중복은 막는다."""
        p = project()
        p["objects"].append({"id": "o3", "name": "bot", "scene": "sc2", "script": p["objects"][0]["script"]})
        dups = ent_patch.duplicate_block_ids(p)
        self.assertIn("if1", dups)
        with self.assertRaises(ent_patch.PatchError):
            ent_patch.check_integrity(p)
        ent_patch.check_integrity(p, dups)
        ctx = ent_patch.Context(p, "t")
        with self.assertRaises(ent_patch.PatchError):
            ctx.find("t1")  # 두 오브젝트에 있음
        s = ctx.object("lock", "bot")
        b, lst, i = ctx.find_in(s, "go", "start_scene")
        self.assertEqual(b["params"][0], "sc1")
        b2, _, _ = ctx.find_in(ctx.object("lock", "other"), "z1")
        lst.append(copy.deepcopy(b2))  # 새 중복
        ctx.touch(s, "insert", "z1")
        ctx.flush()
        with self.assertRaises(ent_patch.PatchError):
            ent_patch.check_integrity(p, dups)


    def test_legacy_scene_and_aliases(self):
        """v0.4.7e 방식: 예전 장면 복사본은 뒤로 미루고, 바뀐 오브젝트 이름은 별칭으로 맞춘다."""
        p = project()
        p["scenes"].append({"id": "sc3", "name": "mainL"})
        p["objects"].append({"id": "o3", "name": "bot", "scene": "sc3", "script": p["objects"][0]["script"]})
        p["objects"][0]["name"] = "bot1"
        cfg = {"legacy_scenes": ["mainL"], "aliases": {"main › bot1": "main › bot"}}
        ent_patch.check_baseline(p, cfg)
        ctx = ent_patch.Context(p, "t", frozenset(cfg["legacy_scenes"]), cfg["aliases"])
        b, _, _, s = ctx.find("go", "start_scene")
        self.assertEqual(s.label, "main › bot")      # 별칭 이름
        self.assertIs(s.owner, p["objects"][0])     # 예전 장면(mainL)이 아닌 새 오브젝트
        self.assertEqual(ctx.object("main", "bot").owner["id"], "o1")
        native = ent_patch.Context(p, "t", frozenset(cfg["legacy_scenes"]))
        self.assertEqual(native.object("main", "bot1").owner["id"], "o1")
        with self.assertRaises(ent_patch.PatchError):
            ent_patch.check_baseline(p, {"legacy_scenes": [], "aliases": {"main › nope": "main › x"}})
        with self.assertRaises(ent_patch.PatchError):
            ent_patch.check_baseline(p, {"legacy_scenes": [], "aliases": {"main › bot1": "lock › other"}})
        with self.assertRaises(ent_patch.PatchError):
            ent_patch.check_baseline(p, {"legacy_scenes": ["nope"], "aliases": {}})

    def test_native_names_module_skips_aliases(self):
        p = project()
        p["objects"][0]["name"] = "bot1"
        seen = []

        class Base:
            ID, ISSUE, TITLE = "base", 0, "t"

            @staticmethod
            def apply(ctx):
                seen.append(ctx.object("main", "bot").label)

        class Native(Base):
            ID, NATIVE_NAMES = "native", True

            @staticmethod
            def apply(ctx):
                seen.append(ctx.object("main", "bot1").label)

        ent_patch.apply_patches(p, [Base, Native], frozenset(), {"main › bot1": "main › bot"})
        self.assertEqual(seen, ["main › bot", "main › bot1"])


    def test_move_object_keeps_id_and_references(self):
        p = self._with_assets()
        ctx = ent_patch.Context(p, "t")
        s = ctx.move_object("main", "bot", "lock", new_name="bot2", before="other",
                            transform=lambda e: e.update(x=e["x"] + 5))
        ctx.flush()
        ent_patch.check_integrity(p)
        obj = s.owner
        self.assertEqual((obj["id"], obj["scene"], obj["name"]), ("o1", "sc2", "bot2"))
        names = [o["name"] for o in p["objects"] if o["scene"] == "sc2"]
        self.assertEqual(names, ["bot2", "other"])
        self.assertEqual(s.label, "lock › bot2")
        self.assertEqual(ctx.object("lock", "bot2").owner["id"], "o1")
        with self.assertRaises(ent_patch.PatchError):
            ctx.move_object("lock", "bot2", "lock", new_name="other")


if __name__ == "__main__":
    unittest.main()


class PictureManifestTest(unittest.TestCase):
    """Synthetic manifest: the pipeline adds only files whose SHA-256 matches."""

    def build(self, root: Path, tamper: bool = False, name: str = "0" * 32) -> dict:
        import hashlib
        (root / "patches").mkdir()
        (root / "pics").mkdir()
        data = b"synthetic-picture"
        (root / "pics" / "a.png").write_bytes(data + (b"!" if tamper else b""))
        manifest = {"pictures": {"a": {"source": "a.png", "filename": name,
                                       "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                                       "width": 1, "height": 1}}}
        (root / "pics" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return {"name": "ui", "pictures": "pics/manifest.json"}

    def test_paths_and_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.build(Path(tmp))
            files = ent_patch.picture_assets(Path(tmp) / "patches", stage)
            self.assertEqual(set(files), {"temp/00/00/image/" + "0" * 32 + ".png",
                                          "temp/00/00/thumb/" + "0" * 32 + ".png"})
        self.assertEqual(ent_patch.picture_assets(Path("."), {"name": "x"}), {})

    def test_tampered_or_malformed_rejected(self):
        for kwargs in ({"tamper": True}, {"name": "../x"}, {"name": "A" * 32}):
            with self.subTest(**kwargs), tempfile.TemporaryDirectory() as tmp:
                stage = self.build(Path(tmp), **kwargs)
                with self.assertRaises(ent_patch.PatchError):
                    ent_patch.picture_assets(Path(tmp) / "patches", stage)

    def test_duplicate_filename_rejected(self):
        """Two manifest entries on one filename would overwrite each other's image/thumb pair."""
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stage = self.build(root)
            other = b"other-picture"
            (root / "pics" / "b.png").write_bytes(other)
            manifest = json.loads((root / "pics" / "manifest.json").read_text(encoding="utf-8"))
            manifest["pictures"]["b"] = {"source": "b.png", "filename": "0" * 32,
                                         "sha256": hashlib.sha256(other).hexdigest(), "bytes": len(other),
                                         "width": 1, "height": 1}
            (root / "pics" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ent_patch.PatchError, "filename 중복"):
                ent_patch.picture_assets(root / "patches", stage)

    def test_merge_assets_rejects_conflicting_paths(self):
        self.assertEqual(ent_patch.merge_assets({"a": b"1"}, {"a": b"1", "b": b"2"}), {"a": b"1", "b": b"2"})
        with self.assertRaises(ent_patch.PatchError):
            ent_patch.merge_assets({"a": b"1"}, {"a": b"2"})

