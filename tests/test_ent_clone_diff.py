"""Synthetic tests for the read-only clone comparison tool; no project data."""
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
import contextlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ent_clone_diff as cd


def block(id_, type_, params=(), statements=(), x=0, y=0):
    return {"id": id_, "x": x, "y": y, "type": type_, "params": list(params), "statements": list(statements)}


def service(scene, suffix, extra=False, text="a", sound_url=None):
    threads = [[block(f"h{suffix}", "when_scene_start", x=10 + len(suffix)),
                block(f"s{suffix}", "sound_something_with_block",
                      [block(f"g{suffix}", "get_sounds", [f"snd{suffix}"])])],
               [block(f"m{suffix}", "when_message_cast", [None, "msg1"]),
                block(f"t{suffix}", "set_variable", ["v1", block(f"x{suffix}", "text", [text])])]]
    if extra:
        threads[0].append(block(f"e{suffix}", "_if", [block(f"c{suffix}", "True")], [[block(f"w{suffix}", "wait_second", [block(f"n{suffix}", "number", ["1"])])]]))
    return {"id": f"o{suffix}", "name": "MusicService", "scene": scene, "objectType": "sprite",
            "lock": False, "rotateMethod": "free", "selectedPictureId": f"p{suffix}",
            "entity": {"x": 0, "y": 0}, "script": json.dumps(threads),
            "sprite": {"pictures": [{"id": f"p{suffix}", "name": "pic", "fileurl": f"temp/p{suffix}.png"}],
                       "sounds": [{"id": f"snd{suffix}", "name": "Song", "ext": ".mp3", "duration": 1.5,
                                   "fileurl": sound_url or f"temp/s{suffix}.mp3"}]}}


def project(objects):
    return {"scenes": [{"id": "A", "name": "home"}, {"id": "B", "name": "lock"}, {"id": "C", "name": "music"}],
            "objects": objects, "messages": [{"id": "msg1", "name": "음악 재생"}], "variables": []}


class CloneDiffTests(unittest.TestCase):
    def test_ids_coordinates_and_resource_ids_are_ignored(self):
        report = cd.compare(project([service("A", "1"), service("B", "22")]))
        entry = report["objects"]["MusicService"]
        self.assertEqual((entry["clones"], len(entry["variants"])), (2, 1))
        self.assertTrue(report["all_identical"])

    def test_extra_thread_block_is_reported_by_type(self):
        report = cd.compare(project([service("A", "1"), service("B", "2"), service("C", "3", extra=True)]))
        entry = report["objects"]["MusicService"]
        self.assertEqual(len(entry["variants"]), 2)
        variant = entry["variants"][1]
        self.assertEqual((variant["scenes"], variant["differs_in"]), (["music"], ["script"]))
        changed = variant["script_diff"]["changed_threads"]
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0]["head"], "when_scene_start")
        self.assertIn("_if", changed[0]["changed_types"])
        self.assertFalse(report["all_identical"])

    def test_parameter_value_change_is_flagged_but_not_printed(self):
        report = cd.compare(project([service("A", "1", text="secret-value-1"), service("B", "2", text="secret-value-2")]))
        variant = report["objects"]["MusicService"]["variants"][1]
        self.assertTrue(variant["script_diff"]["changed_threads"][0]["only_parameter_values_differ"])
        rendered = json.dumps(report, ensure_ascii=False) + cd.to_text(report)
        self.assertNotIn("secret-value", rendered)

    def test_asset_content_and_hard_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.ent"
            data = b"same-bytes"
            with tarfile.open(path, "w:gz") as tf:
                info = tarfile.TarInfo("temp/s1.mp3")
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
                link = tarfile.TarInfo("temp/s2.mp3")
                link.type = tarfile.LNKTYPE
                link.linkname = "temp/s1.mp3"
                tf.addfile(link)
                other = tarfile.TarInfo("temp/s3.mp3")
                other.size = 5
                tf.addfile(other, io.BytesIO(b"other"))
            assets = cd.asset_digests(path)
            self.assertEqual(assets["temp/s2.mp3"], (assets["temp/s1.mp3"][0], 0))
            same = cd.compare(project([service("A", "1", sound_url="temp/s1.mp3"),
                                       service("B", "2", sound_url="temp/s2.mp3")]), assets=assets)
            self.assertTrue(same["all_identical"])
            copies = same["objects"]["MusicService"]["asset_copies"]
            self.assertEqual((copies["distinct_contents"], copies["stored_bytes"]), (1, len(data)))
            differ = cd.compare(project([service("A", "1", sound_url="temp/s1.mp3"),
                                         service("B", "2", sound_url="temp/s3.mp3")]), assets=assets)
            self.assertEqual(differ["objects"]["MusicService"]["variants"][1]["differs_in"], ["resources"])

    def test_cli_strict_and_wildcard(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.json"
            path.write_text(json.dumps(project([service("A", "1"), service("C", "3", extra=True)])), encoding="utf-8")
            sink = io.StringIO()
            with contextlib.redirect_stdout(sink):
                self.assertEqual(cd.main([str(path)]), 0)
                self.assertEqual(cd.main([str(path), "--strict"]), 1)
                self.assertEqual(cd.main([str(path), "--names", "*", "--json"]), 0)
            self.assertIn("MusicService", sink.getvalue())


if __name__ == "__main__":
    unittest.main()
