"""ent_inspect 단위 테스트.

주의: 아래 픽스처는 엔트리 project.json 의 일반적인 형태를 본떠 손으로 만든
'합성' 데이터다. HigraOSe 원본에서 추출한 것이 아니다. 원본 .ent 가 저장소에
들어오면 실제 파일로 회귀 테스트를 추가할 것.

    python3 -m unittest discover -s tests
"""
from __future__ import annotations

import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import ent_inspect  # noqa: E402


def blk(btype, params=None, statements=None):
    return {"id": btype[:4], "type": btype, "params": params or [], "statements": statements or []}


def make_project() -> dict:
    boot_script = [
        [
            blk("when_run_button_click"),
            blk("set_variable", ["vBoot", blk("number", ["1"])]),
            blk("add_value_to_list", [blk("text", ["kernel"]), "lLog"]),
            blk("message_cast", ["mBootDone", None]),
        ],
        [
            blk("when_message_cast", [None, "mBootDone"]),
            blk("repeat_basic", [blk("number", ["3"])], [[
                blk("if_else", [blk("True")], [[blk("func_fA")], []]),
            ]]),
            blk("start_scene", ["sDesk"]),
        ],
    ]
    desk_script = [
        [blk("when_scene_start"), blk("message_cast", ["mOrphan", None])],
        [blk("when_message_cast", [None, "mNeverSent"]), blk("hide")],
    ]
    func_content = [[
        blk("function_create", [blk("function_field_label", ["log", None])]),
        blk("change_variable", ["vBoot", blk("number", ["1"])]),
    ]]
    return {
        "scenes": [{"id": "sBoot", "name": "Boot"}, {"id": "sDesk", "name": "Desktop"},
                   {"id": "sEmpty", "name": "Empty"}],
        "messages": [{"id": "mBootDone", "name": "boot_done"}, {"id": "mOrphan", "name": "orphan"},
                     {"id": "mNeverSent", "name": "never_sent"}, {"id": "mUnused", "name": "unused"}],
        "variables": [
            {"id": "vBoot", "name": "boot_stage", "variableType": "variable", "object": None},
            {"id": "lLog", "name": "syslog", "variableType": "list", "object": None, "array": [{"data": "x"}]},
            {"id": "vDead", "name": "dead", "variableType": "variable", "object": "oBoot"},
        ],
        "functions": [{"id": "fA", "content": json.dumps(func_content)},
                      {"id": "fUnused", "content": "[]"}],
        "objects": [
            {"id": "oBoot", "name": "BootLoader", "scene": "sBoot", "script": json.dumps(boot_script)},
            {"id": "oDesk", "name": "Desktop", "scene": "sDesk", "script": json.dumps(desk_script)},
            {"id": "oBg", "name": "Wallpaper", "scene": "sDesk", "script": "[]"},
        ],
    }


def write_ent(project: dict, path: Path) -> None:
    raw = json.dumps(project).encode()
    with tarfile.open(path, "w:gz") as tf:
        info = tarfile.TarInfo("temp/project.json")
        info.size = len(raw)
        tf.addfile(info, io.BytesIO(raw))


class EntInspectTest(unittest.TestCase):
    def setUp(self):
        self.report = ent_inspect.analyze(make_project())

    def test_summary(self):
        s = self.report["summary"]
        self.assertEqual((s["scenes"], s["objects"], s["functions"]), (3, 3, 2))
        self.assertEqual((s["variables"], s["lists"], s["messages"]), (2, 1, 4))

    def test_message_flow(self):
        m = self.report["messages"]["mBootDone"]
        self.assertIn("object:BootLoader", m["senders"])
        self.assertIn("object:BootLoader", m["receivers"])

    def test_nested_blocks_counted(self):
        boot = next(o for o in self.report["owners"] if o["name"] == "BootLoader")
        self.assertGreaterEqual(boot["max_depth"], 2)
        self.assertEqual(boot["events"], {"when_run_button_click": 1, "when_message_cast": 1})

    def test_scene_transition_and_function_call(self):
        self.assertIn("object:BootLoader", self.report["scene_transitions"]["Desktop"])
        self.assertIn("object:BootLoader", self.report["function_calls"]["fA"])

    def test_variable_refs_include_functions(self):
        refs = self.report["variables"]["vBoot"]["refs"]
        self.assertIn("object:BootLoader", refs)
        self.assertIn("function:log", refs)

    def test_findings(self):
        msgs = " ".join(f["message"] for f in self.report["findings"])
        for needle in ["'orphan'", "'never_sent'", "'unused'", "'dead'", "fUnused",
                       "Wallpaper", "'Empty'"]:
            self.assertIn(needle, msgs)
        self.assertNotIn("'boot_done'", msgs)

    def test_load_ent_and_cli(self):
        with tempfile.TemporaryDirectory() as d:
            ent = Path(d) / "sample.ent"
            write_ent(make_project(), ent)
            self.assertEqual(len(ent_inspect.load_project(ent)["objects"]), 3)
            out = Path(d) / "r.md"
            self.assertEqual(ent_inspect.main([str(ent), "-o", str(out)]), 0)
            self.assertIn("신호 흐름", out.read_text(encoding="utf-8"))
            pj = Path(d) / "project.json"
            pj.write_text(json.dumps(make_project()), encoding="utf-8")
            self.assertEqual(ent_inspect.main([str(pj), "--json", "-o", str(out)]), 0)
            json.loads(out.read_text(encoding="utf-8"))

    def test_duplicate_ids_and_strict(self):
        project = make_project()
        project["messages"].append({"id": "mOrphan", "name": "orphan2"})
        report = ent_inspect.analyze(project)
        self.assertTrue(any(f["kind"] == "duplicate" and f["severity"] == "error"
                            for f in report["findings"]))
        with tempfile.TemporaryDirectory() as d:
            pj = Path(d) / "project.json"
            out = Path(d) / "r.md"
            pj.write_text(json.dumps(project), encoding="utf-8")
            self.assertEqual(ent_inspect.main([str(pj), "--strict", "-o", str(out)]), 2)
            pj.write_text(json.dumps(make_project()), encoding="utf-8")
            self.assertEqual(ent_inspect.main([str(pj), "--strict", "-o", str(out)]), 0)

    def test_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "bad.ent"
            bad.write_bytes(b"not an archive")
            self.assertEqual(ent_inspect.main([str(bad)]), 1)


if __name__ == "__main__":
    unittest.main()
