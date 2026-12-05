"""Synthetic tests for the private delivery verifier; no personal data."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import verify_usertest as verifier


CATALOG = {
    "sim-info": {"label": "가상 안내", "dial": "001"},
    "sim-test": {"label": "가상 테스트", "dial": "002"},
}


def fixture():
    variables = [
        {"name": name, "variableType": "variable", "value": value,
         "isCloud": False, "isRealTime": False}
        for name, value in verifier.INITIAL_SCALARS.items()
    ]
    variables += [
        {"name": name, "variableType": "list",
         "array": [{"data": value} for value in values],
         "isCloud": False, "isRealTime": False}
        for name, values in verifier.initial_lists(CATALOG).items()
    ]
    return {"variables": variables}


def record(project, name):
    return next(v for v in project["variables"] if v["name"] == name)


class CleanStateTests(unittest.TestCase):
    def test_clean(self):
        verifier.check_session_state(fixture(), CATALOG)

    def test_dirty_scalar(self):
        for name in ("문자 임시 입력", "전화 키패드", "셸 모바일 대답"):
            with self.subTest(name=name):
                project = fixture()
                record(project, name)["value"] = "synthetic"
                with self.assertRaises(verifier.VerificationError):
                    verifier.check_session_state(project, CATALOG)

    def test_dirty_list(self):
        for name in ("accList", "전화 기록 상대", "문자 본문"):
            with self.subTest(name=name):
                project = fixture()
                record(project, name)["array"].append({"data": "synthetic"})
                with self.assertRaises(verifier.VerificationError):
                    verifier.check_session_state(project, CATALOG)

    def test_seed_changed(self):
        project = fixture()
        record(project, "문자 본문")["array"][0]["data"] = "synthetic"
        with self.assertRaises(verifier.VerificationError):
            verifier.check_session_state(project, CATALOG)

    def test_shared_flag_on_unrelated_variable(self):
        for flag in ("isCloud", "isRealTime"):
            project = fixture()
            project["variables"].append({"name": "unrelated", flag: True})
            with self.assertRaises(verifier.VerificationError):
                verifier.check_session_state(project, CATALOG)

    def test_missing_duplicate_unreviewed(self):
        for operation in ("missing", "duplicate", "unreviewed"):
            with self.subTest(operation=operation):
                project = fixture()
                if operation == "missing":
                    project["variables"].pop()
                elif operation == "duplicate":
                    project["variables"].append(copy.deepcopy(project["variables"][0]))
                else:
                    project["variables"].append({"name": "문자 미검토"})
                with self.assertRaises(verifier.VerificationError):
                    verifier.check_session_state(project, CATALOG)

    def test_exact_type(self):
        project = fixture()
        record(project, "전화 시작 시각")["value"] = False
        with self.assertRaises(verifier.VerificationError):
            verifier.check_session_state(project, CATALOG)

    def test_extra_row_key(self):
        project = fixture()
        record(project, "문자 본문")["array"][0]["other"] = "synthetic"
        with self.assertRaises(verifier.VerificationError):
            verifier.check_session_state(project, CATALOG)

    def test_hash_mismatch_rejected_before_archive_read(self):
        pipeline = {"baseline": {"sha256": "a" * 64}}
        with patch.object(Path, "read_text", return_value=json.dumps(pipeline)), \
             patch.object(verifier.ent_privacy, "sha256_file", side_effect=["a" * 64, "b" * 64]), \
             patch.object(verifier.ent_privacy, "read_project_bytes") as read:
            with self.assertRaisesRegex(verifier.VerificationError, "candidate SHA-256 mismatch"):
                verifier.verify(Path("baseline.ent"), Path("candidate.ent"), expected_sha256="c" * 64)
            read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
