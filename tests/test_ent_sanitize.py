"""Exercise privacy behavior using only synthetic archives and policies."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

from tools import ent_package

SCRIPT = Path(ent_package.__file__).with_name("ent_sanitize.py")
SENTINEL = "SYNTHETIC-PRIVATE-VALUE"
TARGET = b'[ {"data":"SYNTHETIC-PRIVATE-VALUE"} ]'
PROJECT = (
    b'\xef\xbb\xbf { "variables": [{"id":"target", "variableType":"list", "value":0, "array":'
    + TARGET
    + b', "isCloud":true}, {"id":"model", "variableType":"list","array":[1.234567890123456789e-20]}],'
      b' "objects":[] }\r\n'
)


class EntrySanitizeTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.archive = self.root / "original.ent"
        self.policy = self.root / "policy.json"
        self.output = self.root / "candidate.ent"
        self.make_archive(PROJECT)

    def make_archive(self, data, *, alias=False):
        with tarfile.open(self.archive, "w:gz") as archive:
            for name, payload in (("temp", None), ("temp/empty", None),
                                  (ent_package.PROJECT, data), ("temp/resource", b"asset")):
                item = tarfile.TarInfo(name)
                if payload is None:
                    item.type = tarfile.DIRTYPE
                    archive.addfile(item)
                else:
                    item.size = len(payload)
                    archive.addfile(item, io.BytesIO(payload))
            link = tarfile.TarInfo("temp/duplicate")
            link.type = tarfile.LNKTYPE
            link.linkname = ent_package.PROJECT if alias else "temp/resource"
            archive.addfile(link)

    def run_cleanup(self, ids, *, digest=None, output=None):
        self.policy.write_text(json.dumps({
            "source_sha256": digest or hashlib.sha256(self.archive.read_bytes()).hexdigest(),
            "clear_list_ids": ids,
        }), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, SCRIPT, self.archive, self.policy, output or self.output],
            text=True, capture_output=True,
        )
        self.assertNotIn(SENTINEL, result.stdout + result.stderr)
        return result

    def test_private_copy_changes_only_approved_json_span(self):
        original = self.archive.read_bytes()
        result = self.run_cleanup(["target"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Rows removed: 1", result.stdout)
        links = {}
        entries, data = ent_package.read_archive(self.output, capture_project=True, links=links)
        self.assertEqual(data, PROJECT.replace(TARGET, b"[]").replace(b'"isCloud":true', b'"isCloud":false'))
        self.assertIn("temp/empty", entries)
        self.assertEqual(links, {"temp/duplicate": "temp/resource"})
        self.assertEqual(self.archive.read_bytes(), original)

    def test_policy_fails_closed(self):
        for ids, digest in ((["missing"], None), (["target", "target"], None),
                            ([], None), (["target"], "0" * 64)):
            with self.subTest(ids=ids), self.assertRaises(FileNotFoundError):
                self.assertEqual(self.run_cleanup(ids, digest=digest).returncode, 1)
                self.output.stat()

    def test_existing_output_is_not_overwritten(self):
        original = self.archive.read_bytes()
        self.assertEqual(self.run_cleanup(["target"], output=self.archive).returncode, 1)
        self.assertEqual(self.archive.read_bytes(), original)

    def test_ambiguous_target_wrong_type_and_archive_alias(self):
        for data, alias in (
            (PROJECT.replace(b'"model"', b'"target"'), False),
            (PROJECT.replace(b'"list"', b'"variable"', 1), False),
            (PROJECT, True),
        ):
            with self.subTest(alias=alias):
                self.make_archive(data, alias=alias)
                self.assertEqual(self.run_cleanup(["target"]).returncode, 1)
                self.assertFalse(self.output.exists())

    def test_shared_policy_resets_scalar_and_keeps_reviewed_song_rows(self):
        original = {
            "variables": [
                {"id": "pass", "variableType": "variable", "value": SENTINEL, "isRealTime": True},
                {"id": "songs", "variableType": "list", "array": ["song-fixture", SENTINEL]},
                {"id": "model", "variableType": "list", "array": [1, 2]},
            ],
            "parent": "fixture-parent",
            "origin": "fixture-origin",
            "objects": [{"script": json.dumps([[{"id": "n", "type": "get_nickname",
                                                "params": [], "statements": []}]])}],
        }
        self.make_archive(json.dumps(original).encode())
        digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        entry = {
            "variables": {
                "pass": {"action": "clear", "category": "credential", "reset": "empty_text"},
                "songs": {"action": "select_rows", "keep_rows": [0]},
            },
            "top_level": {"parent": "keep", "origin": "keep"},
            "nickname": "disable",
        }
        policy = {"version": 1, "archives": {digest: entry}}

        def run():
            self.policy.write_text(json.dumps(policy), encoding="utf-8")
            return subprocess.run([sys.executable, SCRIPT, self.archive, self.policy, self.output],
                                  capture_output=True, text=True)

        entry["variables"]["songs"]["action"] = "review"
        self.assertEqual(run().returncode, 1)
        self.assertFalse(self.output.exists())
        entry["variables"]["songs"]["action"] = "select_rows"
        result = run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(SENTINEL, result.stdout + result.stderr)
        _, data = ent_package.read_archive(self.output, capture_project=True)
        cleaned = json.loads(data)
        self.assertEqual(cleaned["variables"][0]["value"], "")
        self.assertIs(cleaned["variables"][0]["isRealTime"], False)
        self.assertEqual(cleaned["variables"][1]["array"], ["song-fixture"])
        self.assertEqual(cleaned["variables"][2], original["variables"][2])
        self.assertEqual(cleaned["origin"], original["origin"])
        self.assertEqual(cleaned["parent"], original["parent"])
        block = json.loads(cleaned["objects"][0]["script"])[0][0]
        self.assertEqual((block["id"], block["type"], block["params"]), ("n", "text", [""]))

    def test_validation_errors_do_not_echo_json_keys(self):
        self.make_archive(b'{"SYNTHETIC-PRIVATE-VALUE":1,"SYNTHETIC-PRIVATE-VALUE":2}')
        self.assertEqual(self.run_cleanup(["target"]).returncode, 1)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
