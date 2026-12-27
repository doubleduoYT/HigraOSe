"""ent_dump 단위 테스트 (합성 데이터, 도구 로직만 검증)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import ent_dump  # noqa: E402
from test_ent_inspect import make_project  # noqa: E402


class EntDumpTest(unittest.TestCase):
    def setUp(self):
        self.text = ent_dump.dump(make_project())

    def test_names_resolved(self):
        self.assertIn("message_cast(!boot_done)", self.text)
        self.assertIn("when_message_cast(!boot_done)", self.text)
        self.assertIn("start_scene(#Desktop)", self.text)
        self.assertIn("set_variable($boot_stage, 1)", self.text)
        self.assertIn("add_value_to_list(\"kernel\", @syslog)", self.text)  # 짧은 식별자는 그대로

    def test_text_masked_by_default(self):
        project = make_project()
        project["objects"][0]["script"] = json.dumps([[
            {"id": "a1", "type": "when_run_button_click", "params": [], "statements": []},
            {"id": "a2", "type": "dialog", "params": [
                {"id": "a3", "type": "text", "params": ["비밀 닉네임 hello"]}, "speak"], "statements": []},
        ]])
        masked = ent_dump.dump(project)
        self.assertNotIn("비밀 닉네임", masked)
        self.assertIn("‹문자 12자›", masked)
        self.assertIn('"speak"', masked)
        self.assertIn("비밀 닉네임", ent_dump.dump(project, reveal_text=True))

    def test_comment_shown_as_memo(self):
        project = make_project()
        project["objects"][0]["script"] = json.dumps([[
            {"id": "c1", "type": "comment", "value": "임시로 제거함 -개발자", "x": 0, "y": 0},
        ]])
        masked = ent_dump.dump(project)
        self.assertIn("# 메모: ‹문자 12자›", masked)
        self.assertIn('# 메모: "임시로 제거함 -개발자"', ent_dump.dump(project, reveal_text=True))

    def test_structure(self):
        self.assertIn("=== [Boot] BootLoader", self.text)
        self.assertIn("call log()", self.text)
        self.assertIn("=== [함수] log", self.text)
        # if_else 의 두 번째 분기는 else: 로, 빈 분기는 표시
        self.assertIn("else:", self.text)
        self.assertIn("(비어 있음)", self.text)
        # 블록 ID 와 좌표는 출력하지 않는다
        self.assertNotIn('"id"', self.text)

    def test_filters(self):
        only = ent_dump.dump(make_project(), scene="Desktop")
        self.assertIn("Wallpaper", only)
        self.assertNotIn("BootLoader", only)
        one = ent_dump.dump(make_project(), obj="BootLoader")
        self.assertIn("BootLoader", one)
        self.assertNotIn("Wallpaper", one)


if __name__ == "__main__":
    unittest.main()
