"""patches/README.md ↔ pipeline.json ↔ docs/RUNTIME_MATRIX.md 일치 검사 (아카이브 불필요).

실제로 26개 중 19개가 표에서 빠진 적이 있어서, 새 패치를 넣고 문서를 안 고치면
여기서 실패하게 한다. 블록 내용은 보지 않고 목록과 ID만 본다.
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import ent_patch  # noqa: E402

RUNTIME_ID = re.compile(r"^[A-Z]\d+[a-z]?$")


def readme_rows() -> dict[str, dict]:
    """patches/README.md의 패치 표를 {파일명: {stage, issue, runtime}}로 읽는다."""
    rows: dict[str, dict] = {}
    stage = None
    for line in (ROOT / "patches" / "README.md").read_text(encoding="utf-8").splitlines():
        heading = re.match(r"^###\s+(\S+)", line)
        if heading:
            stage = heading.group(1)
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
        if len(cells) != 4:
            continue
        name = re.fullmatch(r"`(\d{3}_\w+\.py)`", cells[0])
        if not name:
            continue
        issue = re.fullmatch(r"#(\d+)", cells[1])
        rows[name.group(1)] = {
            "stage": stage,
            "issue": int(issue.group(1)) if issue else None,
            "runtime": [t for t in re.split(r"[,\s]+", re.sub(r"\([^)]*\)|`[^`]*`", " ", cells[3])) if RUNTIME_ID.fullmatch(t)],
        }
    return rows


class PatchDocsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mods = ent_patch.load_patches()
        cls.by_file = {Path(m.__file__).name: m for m in cls.mods}
        cls.pipeline = json.loads((ROOT / "patches" / "pipeline.json").read_text(encoding="utf-8"))
        cls.stage_of = {pid: st["name"] for st in cls.pipeline["stages"] for pid in st["patches"]}
        cls.rows = readme_rows()

    def test_pipeline_covers_every_module(self):
        self.assertEqual(sorted(self.stage_of), sorted(m.ID for m in self.mods))

    def test_readme_lists_every_module(self):
        self.assertEqual(sorted(self.rows), sorted(self.by_file))

    def test_readme_issue_matches_module(self):
        for name, row in self.rows.items():
            with self.subTest(name):
                self.assertEqual(row["issue"], self.by_file[name].ISSUE)

    def test_readme_section_matches_pipeline_stage(self):
        for name, row in self.rows.items():
            with self.subTest(name):
                self.assertEqual(row["stage"], self.stage_of[self.by_file[name].ID])

    def test_readme_section_order_matches_pipeline(self):
        order = [st["name"] for st in self.pipeline["stages"]]
        seen = [s for s in dict.fromkeys(r["stage"] for r in self.rows.values())]
        self.assertEqual(seen, [s for s in order if s in seen])

    def test_runtime_ids_exist_in_matrix(self):
        text = (ROOT / "docs" / "RUNTIME_MATRIX.md").read_text(encoding="utf-8")
        known = {m.group(1) for m in re.finditer(r"^\|\s*([A-Z]\d+[a-z]?)\s*\|", text, re.M)}
        self.assertIn("A1", known)
        for name, row in self.rows.items():
            with self.subTest(name):
                self.assertTrue(row["runtime"], "런타임 확인 칸이 비어 있다")
                self.assertEqual(sorted(set(row["runtime"]) - known), [])


if __name__ == "__main__":
    unittest.main()
