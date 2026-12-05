"""[실제 원본 검증] GitHub Release `entry-originals` 의 .ent 로 도구 결과를 검증한다.

원본은 저장소에 없으므로 환경 변수로 위치를 알려줄 때만 실행된다 (없으면 skip).

    gh release download entry-originals -R doubleduoYT/HigraOSe -D /path/to/archives
    HIGRAOS_ARCHIVES=/path/to/archives python3 -m unittest tests.test_real_archives -v

여기서 확인하는 값은 Claude 가 2026-12-05 에 실제 원본으로 관측한 '정적 분석' 결과다.
엔트리에서 실행해 본 결과가 아니다.
"""
from __future__ import annotations

import hashlib
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import ent_dump  # noqa: E402
import ent_inspect  # noqa: E402

ARCHIVES = os.environ.get("HIGRAOS_ARCHIVES")
BASELINE = "HigraOS-Beta-v0.4.3e.ent"
BASELINE_SHA256 = "ca23cd1740eb48ccc877cd3b230aeb4144fbf34cc0a697253ae29036d32845df"
# 릴리스의 SHA256SUMS.txt 와 같은 값 (2026-12-05 확인)
EXPECTED = {
    "HG-OS-v1.5.7.ent": "e8cbd5026fb3c7656971fa99e652f8be6db4939f768d14196be7c03182afe200",
    "HG-OS-Plus-v1.7.3.ent": "246a8d95c233eeca66fc8a082b0b937a13a5114d5d0e40aa8c3e68642f48810d",
    "HG-OS-Advanced-v1.9.6.ent": "852fd0621a8f944684a7928fe7fd1568f0925f15a97c227df461de8fbae30000",
    "HG-OS-2-Beta-v2.0.6.ent": "3cff1aee69d36255e8bfdf8792d321af93af12effa177700f1441608a4c5748b",
    "HigraOS-Beta-v0.4.1e.ent": "da817d0b5c6fc183c0311251ebf0f3486285bbbd3d2670d76ccaed3bae244bcd",
    BASELINE: BASELINE_SHA256,
}


@unittest.skipUnless(ARCHIVES, "HIGRAOS_ARCHIVES 가 없어 실제 원본 검증을 건너뜀")
class RealArchiveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(ARCHIVES)
        cls.baseline = cls.dir / BASELINE
        cls.project = ent_inspect.load_project(cls.baseline)
        cls.report = ent_inspect.analyze(cls.project)

    def test_checksums(self):
        for name, sha in EXPECTED.items():
            path = self.dir / name
            if not path.exists():
                self.skipTest(f"{name} 없음")
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), sha, name)

    def test_baseline_summary(self):
        s = self.report["summary"]
        self.assertEqual((s["scenes"], s["objects"], s["functions"]), (17, 118, 6))
        self.assertEqual((s["variables"], s["lists"], s["messages"]), (126, 69, 22))
        self.assertEqual((s["threads"], s["blocks"]), (336, 17691))

    def test_baseline_has_no_reference_errors(self):
        errors = [f for f in self.report["findings"] if f["severity"] == "error"]
        self.assertEqual(errors, [])

    def test_baseline_known_findings(self):
        msgs = " ".join(f["message"] for f in self.report["findings"])
        self.assertIn("list '입력 버퍼'", msgs)
        self.assertIn("'opclAnim'(home): 이벤트 블록 없이", msgs)
        self.assertIn("'Background'(HGAI3): 이벤트 블록 없이", msgs)
        dup = {d["copies"]: d["blocks_each"] for d in self.report["duplicates"]}
        self.assertEqual(dup.get(15), 440)  # MusicService
        self.assertEqual(dup.get(16), 128)  # MusicSpectrumDriver

    def test_archive_hardlinks(self):
        arc = ent_inspect.inspect_archive(self.baseline)
        self.assertEqual(arc["hardlinks"], 60)
        self.assertEqual(arc["unsafe_paths"], [])

    def test_dump_renders_shell_function(self):
        text = ent_dump.dump(self.project)
        self.assertIn("=== [함수] 셸 명령 실행", text)
        self.assertIn("when_message_cast(!keyboard)", text)


if __name__ == "__main__":
    unittest.main()
