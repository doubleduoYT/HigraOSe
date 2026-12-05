"""ent_inspect 단위 테스트.

[합성 데이터 테스트] 아래 픽스처는 손으로 만든 데이터다. HigraOSe 원본에서
추출한 것이 아니며 프로젝트 동작을 검증하지 않는다. 도구 로직만 검증한다.
블록 파라미터 배치(params 위치)는 실제 원본 6개에서 확인한 형태를 따른다.
실제 원본 검증은 tests/test_real_archives.py 참고.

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

    def test_read_write_classification(self):
        v = self.report["variables"]
        self.assertGreater(v["vBoot"]["writes"], 0)
        self.assertEqual(v["lLog"]["reads"], 0)  # add_value_to_list 만 있음
        msgs = " ".join(f["message"] for f in self.report["findings"])
        self.assertIn("'syslog'(lLog): 값을 쓰기만 하고", msgs)

    def test_new_findings(self):
        project = make_project()
        # 이벤트 없는 스레드, 비어 있는데 읽기만 하는 리스트, 클라우드 리스트
        desk = json.loads(project["objects"][1]["script"])
        desk.append([blk("move_x", [blk("number", ["1"])])])
        desk.append([blk("when_scene_start"), blk("set_variable", ["vBoot", blk("length_of_list", ["lEmpty"])])])
        project["objects"][1]["script"] = json.dumps(desk)
        project["variables"].append({"id": "lEmpty", "name": "empty", "variableType": "list",
                                     "object": None, "array": []})
        project["variables"].append({"id": "lCloud", "name": "acc", "variableType": "list",
                                     "object": None, "isCloud": True, "array": [{"data": "secret"}]})
        report = ent_inspect.analyze(project)
        msgs = " ".join(f["message"] for f in report["findings"])
        self.assertIn("이벤트 블록 없이 시작하는 스레드 1개", msgs)
        self.assertIn("'empty'(lEmpty): 비어 있는데 읽기만 함", msgs)
        self.assertIn("클라우드 list 'acc'", msgs)
        self.assertNotIn("secret", json.dumps(report, ensure_ascii=False))  # 클라우드 값은 출력 금지

    def test_duplicate_scripts_ignore_resource_ids(self):
        project = make_project()
        script = [[blk("when_scene_start")] + [blk("move_x", [blk("number", ["1"])])] * 5
                  + [blk("play_bgm", [blk("get_sounds", ["SND"])])]]
        for i in range(3):
            sid = f"snd{i}"
            body = json.loads(json.dumps(script).replace("SND", sid))
            project["objects"].append({"id": f"oM{i}", "name": "Music", "scene": "sBoot",
                                       "script": json.dumps(body),
                                       "sprite": {"sounds": [{"id": sid, "name": "bgm"}]}})
        report = ent_inspect.analyze(project)
        self.assertEqual(report["duplicates"][0]["copies"], 3)
        self.assertEqual(report["summary"]["duplicated_blocks"], 2 * report["duplicates"][0]["blocks_each"])
        self.assertEqual(report["summary"]["sounds"], 3)

    def test_archive_stats_and_compare(self):
        with tempfile.TemporaryDirectory() as d:
            ent = Path(d) / "a.ent"
            raw = json.dumps(make_project()).encode()
            with tarfile.open(ent, "w:gz") as tf:
                info = tarfile.TarInfo("temp/project.json")
                info.size = len(raw)
                tf.addfile(info, io.BytesIO(raw))
                link = tarfile.TarInfo("temp/copy.json")
                link.type = tarfile.LNKTYPE
                link.linkname = "temp/project.json"
                tf.addfile(link)
            arc = ent_inspect.inspect_archive(ent)
            self.assertEqual((arc["files"], arc["hardlinks"]), (1, 1))
            out = Path(d) / "cmp.md"
            self.assertEqual(ent_inspect.main([str(ent), str(ent), "-o", str(out)]), 0)
            text = out.read_text(encoding="utf-8")
            self.assertIn("버전 비교", text)
            self.assertIn("| 하드링크 | 1 | 1 |", text)

    def test_undefined_reference_and_parse_error(self):
        project = make_project()
        project["objects"].append({"id": "oBad", "name": "Broken", "scene": "sBoot", "script": "[[{oops"})
        desk = json.loads(project["objects"][1]["script"])
        desk.append([blk("when_scene_start"), blk("message_cast", ["mGone", None]),
                     blk("start_scene", ["vBoot", None])])  # 장면 자리에 변수 ID
        project["objects"][1]["script"] = json.dumps(desk)
        report = ent_inspect.analyze(project)
        errors = [f["message"] for f in report["findings"] if f["severity"] == "error"]
        self.assertTrue(any("정의되지 않은 message ID 'mGone'" in m for m in errors))
        self.assertTrue(any("scene 자리에서 variable ID 'vBoot'" in m for m in errors))
        self.assertTrue(any("'Broken'" in m and "JSON 파싱 실패" in m for m in errors))
        # 정상 픽스처에는 참조 오류가 없어야 한다
        self.assertFalse([f for f in self.report["findings"] if f["severity"] == "error"])

    def test_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "bad.ent"
            bad.write_bytes(b"not an archive")
            self.assertEqual(ent_inspect.main([str(bad)]), 1)


if __name__ == "__main__":
    unittest.main()
