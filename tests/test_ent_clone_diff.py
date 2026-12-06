"""Synthetic tests for the read-only clone comparison tool; no project data."""
import gzip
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


def assets_for(objects):
    """Synthetic archive digests: every temp/ resource has content (same bytes per name)."""
    out = {}
    for obj in objects:
        for kind in ("pictures", "sounds"):
            for res in obj["sprite"][kind]:
                out[res["fileurl"]] = (cd._digest(res["name"]), 10)
    return out


def compare(objects, names=("MusicService",)):
    return cd.compare(project(objects), names, assets=assets_for(objects))


def write_ent(path, members):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tf:
        dirs = set()
        for name, kind, payload in members:
            # Real archives list each parent directory first; the bounded reader requires it.
            parts = name.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                parent = "/".join(parts[:i])
                if parent not in dirs:
                    dirs.add(parent)
                    entry = tarfile.TarInfo(parent)
                    entry.type, entry.mode = tarfile.DIRTYPE, 0o755
                    tf.addfile(entry)
            info = tarfile.TarInfo(name)
            if kind == "link":
                info.type, info.linkname = tarfile.LNKTYPE, payload
                tf.addfile(info)
            else:
                info.size = len(payload)
                tf.addfile(info, io.BytesIO(payload))
    path.write_bytes(gzip.compress(raw.getvalue()))


class CloneDiffTests(unittest.TestCase):
    def test_ids_coordinates_and_resource_ids_are_ignored(self):
        report = compare([service("A", "1"), service("B", "22")])
        entry = report["objects"]["MusicService"]
        self.assertEqual((entry["clones"], len(entry["variants"])), (2, 1))
        self.assertTrue(report["all_identical"])

    def test_extra_thread_block_is_reported_by_type(self):
        report = compare([service("A", "1"), service("B", "2"), service("C", "3", extra=True)])
        entry = report["objects"]["MusicService"]
        self.assertEqual(len(entry["variants"]), 2)
        variant = entry["variants"][1]
        self.assertEqual((variant["scenes"], variant["differs_in"]), (["music"], ["script"]))
        changed = variant["script_diff"]["changed_threads"]
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0]["head"], {"type": "when_scene_start", "refs": []})
        self.assertIn("_if", changed[0]["changed_types"])
        self.assertFalse(report["all_identical"])

    def test_parameter_value_change_is_flagged_but_not_printed(self):
        report = compare([service("A", "1", text="secret-value-1"), service("B", "2", text="secret-value-2")])
        variant = report["objects"]["MusicService"]["variants"][1]
        self.assertTrue(variant["script_diff"]["changed_threads"][0]["only_parameter_values_differ"])
        rendered = json.dumps(report, ensure_ascii=False) + cd.to_text(report)
        self.assertNotIn("secret-value", rendered)

    def test_asset_content_and_hard_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.ent"
            data = b"same-bytes"
            write_ent(path, [("temp/s1.mp3", "file", data), ("temp/s2.mp3", "link", "temp/s1.mp3"),
                             ("temp/s3.mp3", "file", b"other"), ("temp/project.json", "file", b"{}"),
                             *[(f"temp/p{i}.png", "file", b"png") for i in (1, 2)]])
            assets = cd.asset_digests(path)
            self.assertEqual(assets["temp/s2.mp3"], (assets["temp/s1.mp3"][0], 0))
            same = cd.compare(project([service("A", "1", sound_url="temp/s1.mp3"),
                                       service("B", "2", sound_url="temp/s2.mp3")]), ("MusicService",), assets=assets)
            self.assertTrue(same["all_identical"])
            copies = same["objects"]["MusicService"]["asset_copies"]
            # one sound content (second path is a hard link: 0 payload bytes) + one picture content stored twice
            self.assertEqual((copies["distinct_contents"], copies["stored_bytes"], copies["distinct_content_bytes"]),
                             (2, len(data) + 6, len(data) + 3))
            differ = cd.compare(project([service("A", "1", sound_url="temp/s1.mp3"),
                                         service("B", "2", sound_url="temp/s3.mp3")]), ("MusicService",), assets=assets)
            self.assertEqual(differ["objects"]["MusicService"]["variants"][1]["differs_in"], ["resources"])

    def test_cli_strict_expect_and_wildcard(self):
        with tempfile.TemporaryDirectory() as tmp:
            objects = [service("A", "1"), service("B", "2"), service("C", "3", extra=True)]
            for obj, n in zip(objects, "123"):
                obj["sprite"]["pictures"][0]["fileurl"] = f"temp/p{n}.png"
                obj["sprite"]["sounds"][0]["fileurl"] = f"temp/s{n}.mp3"
            path = Path(tmp) / "x.ent"
            write_ent(path, [("temp/project.json", "file", json.dumps(project(objects)).encode()),
                             *[(f"temp/{k}{n}.{e}", "file", b"same") for n in "123" for k, e in (("p", "png"), ("s", "mp3"))]])
            sink, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(err):
                self.assertEqual(cd.main([str(path)]), 0)
                self.assertEqual(cd.main([str(path), "--strict"]), 1)
                self.assertEqual(cd.main([str(path), "--names", "MusicService", "--expect", "MusicService=3:2"]), 0)
                self.assertEqual(cd.main([str(path), "--expect", "MusicService=3:1"]), 1)
                self.assertEqual(cd.main([str(path), "--expect", "MusicService=3:2", "--expect", "Absent=2:1"]), 1)
                self.assertEqual(cd.main([str(path), "--names", "*", "--json"]), 0)
            self.assertIn("MusicService", sink.getvalue())
            # project.json alone: archive contents unknown -> evidence incomplete -> gates fail.
            json_path = Path(tmp) / "project.json"
            json_path.write_text(json.dumps(project(objects[:2])), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cd.main([str(json_path), "--strict"]), 1)
                self.assertEqual(cd.main([str(json_path), "--expect", "MusicService=2:1"]), 1)

    def test_missing_or_single_clone_fails_closed(self):
        single = compare([service("A", "1")])
        self.assertEqual(single["objects"]["MusicService"]["evidence"], "incomplete: single clone")
        self.assertFalse(single["all_identical"])
        missing = compare([])
        self.assertEqual(missing["objects"]["MusicService"]["evidence"], "incomplete: missing")
        self.assertEqual(cd.check_expectations(missing, [("MusicService", 0, 0)]), ["MusicService"])

    def test_missing_archive_content_and_unparsable_script(self):
        objects = [service("A", "1"), service("B", "2")]
        partial = assets_for(objects)
        del partial[objects[1]["sprite"]["sounds"][0]["fileurl"]]
        report = cd.compare(project(objects), ("MusicService",), assets=partial)
        self.assertEqual(report["objects"]["MusicService"]["evidence"], "incomplete: resource content missing")
        self.assertFalse(report["all_identical"])
        objects[1]["script"] = "[not json"
        report = compare(objects)
        self.assertIn("unparsable script", report["objects"]["MusicService"]["evidence"])
        # A built-in library picture outside temp/ is not archive content and is not missing.
        objects = [service("A", "1"), service("B", "2")]
        for obj in objects:
            obj["sprite"]["pictures"][0]["fileurl"] = "./lib/entry-js/images/_1x1.png"
        self.assertTrue(compare(objects)["all_identical"])

    def test_entity_difference_is_a_variant(self):
        objects = [service("A", "1"), service("B", "2")]
        objects[1]["entity"] = {"x": 5, "y": 0}
        variant = compare(objects)["objects"]["MusicService"]["variants"][1]
        self.assertEqual(variant["differs_in"], ["entity"])

    def test_surplus_threads_are_counted_per_instance(self):
        def obj(scene, suffix, texts):
            o = service(scene, suffix)
            o["script"] = json.dumps([[block(f"h{suffix}{i}", "when_message_cast", [None, "msg1"]),
                                       block(f"t{suffix}{i}", "set_variable", ["v1", block(f"x{suffix}{i}", "text", [t])])]
                                      for i, t in enumerate(texts)])
            return o
        # reference A,A,B vs variant A,B,B: one A is surplus in the reference and one B in the variant.
        report = compare([obj("A", "1", "aab"), obj("B", "2", "aab"), obj("C", "3", "abb")])
        diff = report["objects"]["MusicService"]["variants"][1]["script_diff"]
        self.assertEqual(diff["common_threads"], 2)
        self.assertEqual((len(diff["changed_threads"]), diff["only_in_reference"], diff["only_in_variant"]), (1, [], []))
        self.assertTrue(diff["changed_threads"][0]["only_parameter_values_differ"])

    def test_ambiguous_reference_counted_in_scope(self):
        objects = [service("A", "1"), service("B", "2")]
        self.assertEqual(compare(objects)["objects"]["MusicService"]["ambiguous_references"], 0)
        twin = dict(objects[1]["sprite"]["sounds"][0], id="sndX")
        objects[1]["sprite"]["sounds"].append(twin)  # two sounds named "Song" in one object
        self.assertEqual(compare(objects)["objects"]["MusicService"]["ambiguous_references"], 1)

    def test_redacted_report_has_no_names_or_hashes(self):
        marker = "개인정보-이름-ZQX"
        objects = [service("A", "1"), service("C", "3", extra=True)]
        for obj in objects:
            obj["name"] = f"{marker}-object"
            obj["sprite"]["sounds"][0]["name"] = f"{marker}-sound"
            obj["sprite"]["pictures"][0]["name"] = f"{marker}-pic"
        proj = project(objects)
        proj["scenes"] = [dict(s, name=f"{marker}-scene-{s['id']}") for s in proj["scenes"]]
        report = cd.compare(proj, names=(f"{marker}-object",), assets=assets_for(objects))
        hidden = cd.redact(report)
        rendered = json.dumps(hidden, ensure_ascii=False) + cd.to_text(hidden)
        self.assertNotIn(marker, rendered)
        self.assertNotIn(report["objects"][f"{marker}-object"]["variants"][0]["script_hash"], rendered)
        self.assertIn("object-1", rendered)
        self.assertEqual(len(hidden["objects"]["object-1"]["variants"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.ent"
            write_ent(path, [("temp/project.json", "file", json.dumps(proj, ensure_ascii=False).encode()),
                             *[(f"temp/{k}{n}.{e}", "file", b"same") for n in "13" for k, e in (("p", "png"), ("s", "mp3"))]])
            sink = io.StringIO()
            with contextlib.redirect_stdout(sink):
                self.assertEqual(cd.main([str(path), "--names", "*", "--redact"]), 0)
                self.assertEqual(cd.main([str(path), "--names", "*", "--redact", "--json"]), 0)
            self.assertNotIn(marker, sink.getvalue())

    def test_bad_archives_stop_with_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases = {
                "truncated.ent": None,
                "duplicate.ent": [("temp/project.json", "file", b"{}"), ("temp/project.json", "file", b"{}")],
                "noproject.ent": [("temp/a.mp3", "file", b"x")],
            }
            for name, members in cases.items():
                path = Path(tmp) / name
                if members is None:
                    write_ent(path, [("temp/project.json", "file", b"{}")])
                    path.write_bytes(path.read_bytes()[:20])
                else:
                    write_ent(path, members)
                err = io.StringIO()
                with self.subTest(name=name), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    self.assertEqual(cd.main([str(path)]), 2)
                    self.assertNotIn(tmp, err.getvalue())
                    with self.assertRaises(cd.CloneDiffError):
                        cd.load_archive(path)


class AdversarialInputTests(unittest.TestCase):
    """Malformed or hostile projects: fixed diagnostics, exit 2, no input values echoed."""
    MARKER = "개인정보-ZQX"

    def run_cli(self, proj, *args):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.json"
            path.write_text(json.dumps(proj, ensure_ascii=False) if not isinstance(proj, str) else proj,
                            encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cd.main([str(path), *args])
            return code, out.getvalue(), err.getvalue()

    def test_wrong_shapes_rejected_with_fixed_reason(self):
        good = project([service("A", "1"), service("B", "2")])
        cases = {
            "top-level list": [good],
            "objects not list": dict(good, objects={"x": 1}),
            "object not dict": dict(good, objects=[self.MARKER]),
            "name not text": dict(good, objects=[dict(service("A", "1"), name=[self.MARKER])]),
            "sprite not dict": dict(good, objects=[dict(service("A", "1"), sprite=self.MARKER)]),
            "sounds not list": dict(good, objects=[dict(service("A", "1"), sprite={"sounds": self.MARKER})]),
            "fileurl not text": dict(good, objects=[dict(service("A", "1"), sprite={"sounds": [{"fileurl": [1]}]})]),
            "scene name not text": dict(good, scenes=[{"id": "A", "name": {"x": self.MARKER}}]),
        }
        for name, proj in cases.items():
            with self.subTest(name):
                code, out, err = self.run_cli(proj)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("project shape not supported", err)
                self.assertNotIn(self.MARKER, err)

    def test_deep_nesting_and_odd_blocks_fail_closed(self):
        code, out, err = self.run_cli("[" * 100000 + "]" * 100000)
        self.assertEqual((code, out), (2, ""))
        self.assertNotIn("Traceback", err)
        depth = 20000
        deep = '[[' + '{"id":"n","type":"x","statements":[],"params":[' * depth + ']}' * depth + ']]'
        code, out, err = self.run_cli(project([dict(service("A", "1"), script=deep), service("B", "2")]))
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err.strip(), "error: report could not be built: RecursionError")
        odd = service("A", "1")
        odd["script"] = json.dumps([[{"id": "h", "type": 5, "params": 7, "statements": "x"}]])
        code, out, err = self.run_cli(project([odd, service("B", "2")]))
        self.assertIn(code, (0, 2))
        self.assertTrue(err == "" or err.startswith("error: report could not be built:"))

    def test_redaction_allowlists_block_types(self):
        weird = f"{self.MARKER}\u202e<type>"
        objects = [service("A", "1"), service("C", "3")]
        threads = json.loads(objects[1]["script"])
        threads.append([block("h9", weird), block("f9", "func_abc123")])
        objects[1]["script"] = json.dumps(threads)
        report = cd.compare(project(objects), ("MusicService",), assets=assets_for(objects))
        hidden = cd.redact(report)
        rendered = json.dumps(hidden, ensure_ascii=False) + cd.to_text(hidden)
        self.assertNotIn(self.MARKER, rendered)
        self.assertNotIn("func_abc123", rendered)
        self.assertIn("type-1", rendered)
        # Known Entry types stay readable; a user function block inside a changed thread is labelled.
        plain = [service("A", "1"), service("C", "3", extra=True)]
        threads = json.loads(plain[1]["script"])
        threads[0].append(block("f8", "func_abc123"))
        plain[1]["script"] = json.dumps(threads)
        shown = json.dumps(cd.redact(cd.compare(project(plain), ("MusicService",), assets=assets_for(plain))))
        self.assertIn("when_scene_start", shown)
        self.assertIn("function-1", shown)
        self.assertNotIn("func_abc123", shown)
        # Unredacted text output escapes control and bidi characters.
        text = cd.to_text(report)
        self.assertNotIn("\u202e", text)
        self.assertIn("\\u202e", text)

    def test_zero_selected_objects_rejected(self):
        proj = project([dict(service("A", "1"), name="Only")])
        for args in (("--names", "*"), ("--names", " , ")):
            with self.subTest(args):
                code, out, err = self.run_cli(proj, *args)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("no objects selected", err)


if __name__ == "__main__":
    unittest.main()
