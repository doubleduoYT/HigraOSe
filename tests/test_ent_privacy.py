"""ent_privacy 단위 테스트 (합성 데이터 — 실제 사용자 데이터 아님, 도구 로직만 검증)."""
from __future__ import annotations

import contextlib
import gzip
import hashlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import ent_privacy  # noqa: E402

SECRET = "synthetic-nick-ZZQX"  # 출력에 나오면 안 되는 표식 문자열
EMAIL = "synthetic@example.invalid"


def project_bytes() -> bytes:
    # 원본 엔트리처럼 압축 JSON, 실수는 JS 표기(-0.000068) 를 그대로 둔다
    return (
        '{"objects":[{"id":"o1","name":"bot","script":"[]","sprite":{"pictures":[],"sounds":[{"id":"s1","name":"Song A (Remix)"}]}}],'
        '"scenes":[{"id":"s1","name":"main"}],'
        '"variables":['
        '{"id":"acc1","name":"accList","variableType":"list","isCloud":true,"array":[{"data":"' + SECRET + '"},{"data":""}]},'
        '{"id":"rt1","name":"계정","variableType":"list","isRealTime":true,"array":[{"data":"' + EMAIL + '"}]},'
        '{"id":"rt2","name":"클릭","variableType":"variable","isRealTime":true,"value":3},'
        '{"id":"w1","name":"V7_W","variableType":"list","array":[{"data":-0.000068},{"data":0.5},{"data":1e-7}]},'
        '{"id":"v1","name":"셸 사용자","variableType":"variable","value":"guest"},'
        '{"id":"rt3","name":"메시지 내용","variableType":"variable","isRealTime":true,"value":"' + SECRET + '-msg"},'
        '{"id":"pw","name":"PW","variableType":"variable","isCloud":true,"value":4321},'
        '{"id":"songs","name":"곡 리스트","variableType":"list","isRealTime":true,"array":[{"data":"Song A (Remix)"},{"data":"' + SECRET + '"},{"data":"Song A (Remix"}]}'
        '],"messages":[],"functions":[],"speed":60,"user":"u-synthetic","parent":"p","origin":"o"}'
    ).encode()


def write_ent(path: Path, data: bytes) -> None:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.GNU_FORMAT) as tar:
        for d in ("temp", "temp/ab", "temp/ab/cd", "temp/ab/cd/sound"):
            info = tarfile.TarInfo(d)
            info.type = tarfile.DIRTYPE
            tar.addfile(info)
        for name, content in (("temp/project.json", data), ("temp/ab/cd/sound/a.mp3", b"mp3-bytes")):
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
        link = tarfile.TarInfo("temp/ab/cd/sound/b.mp3")
        link.type = tarfile.LNKTYPE
        link.linkname = "temp/ab/cd/sound/a.mp3"
        tar.addfile(link)
    path.write_bytes(gzip.compress(raw.getvalue(), mtime=0))


def policy_for(path: Path, rules: dict, top: dict | None = None) -> dict:
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"version": 2, "archives": {sha: {"file": path.name, "variables": rules, "top_level": top or {}}}}


GOOD_RULES = {
    "acc1": {"name": "accList", "kind": "list", "action": "clear"},
    "rt1": {"name": "계정", "kind": "list", "action": "clear"},
    "rt2": {"name": "클릭", "kind": "variable", "action": "keep"},
    "rt3": {"name": "메시지 내용", "kind": "variable", "action": "clear", "reset": ""},
    "pw": {"name": "PW", "kind": "variable", "action": "clear", "reset": "", "allow_type_change": True},
    "songs": {"name": "곡 리스트", "kind": "list", "action": "keep_matching", "match": "sound_names"},
}


class PrivacyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = self.dir / "orig.ent"
        write_ent(self.src, project_bytes())
        self.src_bytes = self.src.read_bytes()

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = ent_privacy.main([str(a) for a in argv])
        return rc, out.getvalue() + err.getvalue()

    def write_policy(self, rules, top=None) -> Path:
        p = self.dir / "policy.json"
        p.write_text(json.dumps(policy_for(self.src, rules, top), ensure_ascii=False), encoding="utf-8")
        return p

    def test_json_roundtrip_preserves_number_text(self):
        raw = project_bytes()
        self.assertEqual(ent_privacy.dumps_preserving(ent_privacy.loads_preserving(raw)), raw)

    def test_audit_flags_without_values(self):
        rc, out = self.run_cli("audit", self.src)
        self.assertEqual(rc, 0)
        self.assertIn("acc1", out)
        self.assertIn("rt1", out)
        self.assertIn("email", out)  # 패턴 '개수'는 보고
        self.assertNotIn(SECRET, out)
        self.assertNotIn(EMAIL, out)

    def test_sanitize_and_verify(self):
        pol = self.write_policy(GOOD_RULES)
        out_ent = self.dir / "clean.ent"
        rc, out = self.run_cli("sanitize", self.src, out_ent, "--policy", pol, "--report", self.dir / "r.json")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.src.read_bytes(), self.src_bytes)  # 원본 불변
        for text in (out, (self.dir / "r.json").read_text(encoding="utf-8")):
            self.assertNotIn(SECRET, text)
            self.assertNotIn(EMAIL, text)
        clean = ent_privacy.read_project_bytes(out_ent)
        self.assertNotIn(SECRET.encode(), clean)
        self.assertNotIn(EMAIL.encode(), clean)
        self.assertIn(b'{"data":-0.000068}', clean)  # HGAI 가중치 같은 값과 표기 보존
        self.assertIn(b'"value":"guest"', clean)
        self.assertIn(b'"value":3', clean)  # keep 한 실시간 변수
        project = json.loads(clean)
        cleared = {v["id"]: v for v in project["variables"]}
        self.assertEqual(cleared["acc1"]["array"], [])
        self.assertEqual(cleared["rt3"]["value"], "")  # 문자 변수 → 빈 문자열
        self.assertEqual(cleared["pw"]["value"], "")  # 암호는 숫자 0 이 아니라 빈 문자열
        self.assertEqual([i["data"] for i in cleared["songs"]["array"]], ["Song A (Remix)", "Song A (Remix"])
        self.assertFalse(cleared["acc1"]["isCloud"])  # 정리 대상은 cloud: local (예전 클라우드 데이터와 분리)
        self.assertFalse(cleared["rt1"]["isRealTime"])
        self.assertTrue(cleared["rt2"]["isRealTime"])  # keep 은 그대로
        with tarfile.open(out_ent, "r:gz") as tar:
            link = tar.getmember("temp/ab/cd/sound/b.mp3")
            self.assertTrue(link.islnk())  # 하드링크 유지
        rc, out = self.run_cli("verify", self.src, out_ent, "--policy", pol)
        self.assertEqual(rc, 0, out)
        self.assertIn('"ok": true', out)

    def test_select_rows_and_cloud_rules(self):
        rules = dict(GOOD_RULES)
        rules["songs"] = {"name": "곡 리스트", "kind": "list", "action": "select_rows", "keep_rows": [0, 2]}
        rules["rt2"] = {"name": "클릭", "kind": "variable", "action": "keep", "cloud": "local"}
        pol = self.write_policy(rules)
        out_ent = self.dir / "rows.ent"
        rc, out = self.run_cli("sanitize", self.src, out_ent, "--policy", pol)
        self.assertEqual(rc, 0, out)
        project = json.loads(ent_privacy.read_project_bytes(out_ent))
        v = {x["id"]: x for x in project["variables"]}
        self.assertEqual([i["data"] for i in v["songs"]["array"]], ["Song A (Remix)", "Song A (Remix"])
        self.assertFalse(v["rt2"]["isRealTime"])
        self.assertEqual(v["rt2"]["value"], 3)
        rc, out = self.run_cli("verify", self.src, out_ent, "--policy", pol)
        self.assertEqual(rc, 0, out)
        # 다른 keep_rows 로 검증하면 실패
        rules["songs"]["keep_rows"] = [0]
        rc, _ = self.run_cli("verify", self.src, out_ent, "--policy", self.write_policy(rules))
        self.assertEqual(rc, 2)

    def test_policy_rejects_bad_cloud_and_rows(self):
        for bad in ({"action": "clear", "cloud": "keep"},
                    {"action": "select_rows", "keep_rows": [2, 0]},
                    {"action": "select_rows"}):
            rules = dict(GOOD_RULES)
            rules["acc1"] = {"name": "accList", "kind": "list", **bad}
            with self.assertRaises(ent_privacy.PrivacyError):
                ent_privacy.load_policy(self.write_policy(rules))

    def test_type_change_requires_flag_and_no_readers(self):
        rules = dict(GOOD_RULES)
        rules["pw"] = {"name": "PW", "kind": "variable", "action": "clear", "reset": "empty_text"}
        rc, out = self.run_cli("sanitize", self.src, self.dir / "t.ent", "--policy", self.write_policy(rules))
        self.assertEqual(rc, 3)
        self.assertIn("allow_type_change", out)
        project = json.loads(self.src_bytes and ent_privacy.read_project_bytes(self.src))
        read = {"id": "b", "type": "get_variable", "params": ["pw", None], "statements": []}
        project["objects"][0]["script"] = json.dumps([[read]])  # 이벤트 없이 떨어진 조각
        self.assertEqual(ent_privacy.readers(project, "pw"), {"live": 0, "detached": 1})
        head = {"id": "h", "type": "when_run_button_click", "params": [], "statements": []}
        project["objects"][0]["script"] = json.dumps([[head, read]])
        self.assertEqual(ent_privacy.readers(project, "pw"), {"live": 1, "detached": 0})
        self.assertEqual(ent_privacy.readers(project, "rt2"), {"live": 0, "detached": 0})

    def test_disable_nickname(self):
        script = [[{"id": "a", "x": 0, "y": 0, "type": "text_write", "params": [
            {"id": "n", "x": 0, "y": 0, "type": "get_nickname", "params": [], "statements": []}, None], "statements": []}]]
        project = {"objects": [{"script": json.dumps(script, separators=(",", ":"))}], "functions": []}
        self.assertEqual(ent_privacy.disable_nickname(project), 1)
        out = json.loads(project["objects"][0]["script"])
        self.assertEqual(out[0][0]["params"][0]["type"], "text")
        self.assertEqual(out[0][0]["params"][0]["params"], [""])
        self.assertEqual(out[0][0]["params"][0]["id"], "n")  # ID·위치는 유지

    def test_sanitize_is_deterministic(self):
        pol = self.write_policy(GOOD_RULES)
        a, b = self.dir / "a.ent", self.dir / "b.ent"
        self.assertEqual(self.run_cli("sanitize", self.src, a, "--policy", pol)[0], 0)
        self.assertEqual(self.run_cli("sanitize", self.src, b, "--policy", pol)[0], 0)
        self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_refuses_undecided_cloud_or_realtime(self):
        pol = self.write_policy({k: v for k, v in GOOD_RULES.items() if k != "rt1"})
        rc, out = self.run_cli("sanitize", self.src, self.dir / "x.ent", "--policy", pol)
        self.assertEqual(rc, 3)
        self.assertIn("rt1", out)
        self.assertFalse((self.dir / "x.ent").exists())

    def test_refuses_review(self):
        rules = dict(GOOD_RULES, rt2={"name": "클릭", "action": "review"})
        rc, _ = self.run_cli("sanitize", self.src, self.dir / "x.ent", "--policy", self.write_policy(rules))
        self.assertEqual(rc, 3)

    def test_refuses_unknown_archive_and_overwrite(self):
        pol = self.write_policy(GOOD_RULES)
        other = self.dir / "other.ent"
        write_ent(other, project_bytes().replace(b"guest", b"guest2"))
        self.assertEqual(self.run_cli("sanitize", other, self.dir / "y.ent", "--policy", pol)[0], 1)
        existing = self.dir / "exists.ent"
        existing.write_bytes(b"keep")
        self.assertEqual(self.run_cli("sanitize", self.src, existing, "--policy", pol)[0], 1)
        self.assertEqual(existing.read_bytes(), b"keep")
        self.assertEqual(self.run_cli("sanitize", self.src, self.src, "--policy", pol)[0], 1)

    def test_top_level_remove(self):
        pol = self.write_policy(GOOD_RULES, {"user": "remove"})
        out_ent = self.dir / "c.ent"
        self.assertEqual(self.run_cli("sanitize", self.src, out_ent, "--policy", pol)[0], 0)
        self.assertNotIn("user", json.loads(ent_privacy.read_project_bytes(out_ent)))
        self.assertEqual(self.run_cli("verify", self.src, out_ent, "--policy", pol)[0], 0)

    def test_verify_detects_untouched_change(self):
        pol = self.write_policy(GOOD_RULES)
        bad = self.dir / "bad.ent"
        write_ent(bad, project_bytes().replace(b'"value":"guest"', b'"value":"root!"'))
        rc, out = self.run_cli("verify", self.src, bad, "--policy", pol)
        self.assertEqual(rc, 2)
        self.assertNotIn(SECRET, out)

    def test_verify_ignores_member_order_and_link_direction(self):
        """다른 패키저(예: ent_package)가 순서를 바꾸고 하드링크 방향을 뒤집어도 내용이 같으면 통과."""
        pol = self.write_policy(GOOD_RULES)
        clean = self.dir / "clean.ent"
        self.assertEqual(self.run_cli("sanitize", self.src, clean, "--policy", pol)[0], 0)
        data = ent_privacy.read_project_bytes(clean)
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w") as tar:
            for d in ("temp", "temp/ab", "temp/ab/cd", "temp/ab/cd/sound"):
                info = tarfile.TarInfo(d)
                info.type = tarfile.DIRTYPE
                tar.addfile(info)
            for name, content in (("temp/ab/cd/sound/b.mp3", b"mp3-bytes"), ("temp/project.json", data)):
                info = tarfile.TarInfo(name)
                info.size = len(content)
                info.mtime = 12345
                tar.addfile(info, io.BytesIO(content))
            link = tarfile.TarInfo("temp/ab/cd/sound/a.mp3")
            link.type = tarfile.LNKTYPE
            link.linkname = "temp/ab/cd/sound/b.mp3"
            tar.addfile(link)
        other = self.dir / "other-packer.ent"
        other.write_bytes(gzip.compress(raw.getvalue()))
        rc, out = self.run_cli("verify", self.src, other, "--policy", pol)
        self.assertEqual(rc, 0, out)

    def test_variable_clear_requires_typed_reset(self):
        rules = dict(GOOD_RULES, rt3={"name": "메시지 내용", "kind": "variable", "action": "clear"})
        rc, _ = self.run_cli("sanitize", self.src, self.dir / "x.ent", "--policy", self.write_policy(rules))
        self.assertEqual(rc, 1)  # 정책 로드 단계에서 거부
        rules = dict(GOOD_RULES, rt3={"name": "메시지 내용", "kind": "variable", "action": "clear", "reset": "x"})
        self.assertEqual(self.run_cli("sanitize", self.src, self.dir / "y.ent", "--policy", self.write_policy(rules))[0], 1)

    def test_kind_mismatch_is_refused(self):
        rules = dict(GOOD_RULES, rt2={"name": "클릭", "kind": "list", "action": "keep"})
        self.assertEqual(self.run_cli("sanitize", self.src, self.dir / "x.ent", "--policy", self.write_policy(rules))[0], 3)

    def test_is_system_song(self):
        names = {"Song A (Remix)"}
        self.assertTrue(ent_privacy.is_system_song("Song A (Remix)", names))
        self.assertTrue(ent_privacy.is_system_song("Song A (Remix", names))
        self.assertFalse(ent_privacy.is_system_song("Song A", names))  # 너무 많이 잘림
        self.assertFalse(ent_privacy.is_system_song("So", {"So!"}))  # 너무 짧음
        self.assertFalse(ent_privacy.is_system_song("other", names))

    def test_rejects_unsafe_member(self):
        bad = self.dir / "evil.ent"
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w") as tar:
            info = tarfile.TarInfo("../escape")
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
        bad.write_bytes(gzip.compress(raw.getvalue()))
        self.assertEqual(self.run_cli("audit", bad)[0], 1)

def raw_ent(path: Path, members: list[tuple[str, str, bytes | str]]) -> None:
    """Synthetic .ent: (name, kind, payload) with kind file/dir/link (payload = link target)."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for name, kind, payload in members:
            info = tarfile.TarInfo(name)
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                tar.addfile(info)
            elif kind == "link":
                info.type = tarfile.LNKTYPE
                info.linkname = payload
                tar.addfile(info)
            else:
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))
    path.write_bytes(gzip.compress(raw.getvalue()))


class DuplicateMemberTest(unittest.TestCase):
    """A path may appear once: tar lets a later member override an earlier one."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def read_all(self, members):
        path = self.dir / "x.ent"
        raw_ent(path, members)
        return list(ent_privacy.iter_members(path))

    def test_valid_hardlink_and_directories(self):
        items = self.read_all([("temp", "dir", b""), ("temp/a.mp3", "file", b"bytes"),
                               ("temp/b.mp3", "link", "temp/a.mp3"), ("temp/project.json", "file", b"{}")])
        self.assertEqual([m.name for m, _ in items], ["temp", "temp/a.mp3", "temp/b.mp3", "temp/project.json"])
        self.assertEqual(ent_privacy.member_digest(self.dir / "x.ent")["link_groups"], [["temp/a.mp3", "temp/b.mp3"]])

    def test_duplicate_project_rejected(self):
        with self.assertRaisesRegex(ent_privacy.PrivacyError, "중복"):
            self.read_all([("temp", "dir", b""), ("temp/project.json", "file", b"{}"),
                           ("temp/project.json", "file", b'{"a":1}')])
        with self.assertRaisesRegex(ent_privacy.PrivacyError, "중복"):
            ent_privacy.read_project_bytes(self.dir / "x.ent")

    def test_duplicate_asset_rejected(self):
        with self.assertRaisesRegex(ent_privacy.PrivacyError, "중복"):
            self.read_all([("temp", "dir", b""), ("temp/a.mp3", "file", b"one"),
                           ("temp/project.json", "file", b"{}"), ("temp/a.mp3", "file", b"two")])

    def test_cross_type_collision_rejected(self):
        for members in ([("temp", "dir", b""), ("temp/a", "dir", b""), ("temp/a", "file", b"x")],
                        [("temp", "dir", b""), ("temp/a", "file", b"x"), ("temp/b", "file", b"y"),
                         ("temp/b", "link", "temp/a")]):
            with self.subTest(members=[(n, k) for n, k, _ in members]):
                with self.assertRaisesRegex(ent_privacy.PrivacyError, "중복"):
                    self.read_all(members)

    def test_case_folded_collision_rejected(self):
        with self.assertRaisesRegex(ent_privacy.PrivacyError, "중복"):
            self.read_all([("temp", "dir", b""), ("temp/Song.mp3", "file", b"a"), ("temp/song.MP3", "file", b"b")])

    def test_parent_must_be_an_earlier_directory(self):
        for members in ([("temp", "dir", b""), ("temp/x/a.mp3", "file", b"a")],          # no directory entry
                        [("temp", "dir", b""), ("temp/x", "file", b"f"), ("temp/x/a.mp3", "file", b"a")],
                        [("temp/a.mp3", "file", b"a")]):                                 # temp itself missing
            with self.subTest(members=[(n, k) for n, k, _ in members]):
                with self.assertRaisesRegex(ent_privacy.PrivacyError, "상위 디렉터리"):
                    self.read_all(members)

    def test_windows_unsafe_names_rejected(self):
        for name in ("temp/a:b", "temp/CON", "temp/a.", "temp/a ", "temp/a\\b", "temp/a/"):
            with self.subTest(name=name):
                with self.assertRaisesRegex(ent_privacy.PrivacyError, "허용하지 않는"):
                    self.read_all([("temp", "dir", b""), (name, "file", b"x")])

    def test_truncated_and_corrupt_gzip_rejected(self):
        path = self.dir / "x.ent"
        raw_ent(path, [("temp", "dir", b""), ("temp/project.json", "file", b"{}" * 2000)])
        good = path.read_bytes()
        for label, data in (("truncated", good[:-12]), ("crc", good[:-8] + bytes(8)),
                            ("garbage", good + b"not-gzip")):
            with self.subTest(label=label):
                path.write_bytes(data)
                with self.assertRaisesRegex(ent_privacy.PrivacyError, "읽기 오류|잘린"):
                    list(ent_privacy.iter_members(path))
                with self.assertRaises(ent_privacy.PrivacyError):
                    ent_privacy.read_project_bytes(path)

    def test_decompressed_stream_is_bounded(self):
        path = self.dir / "x.ent"
        raw_ent(path, [("temp", "dir", b""), ("temp/project.json", "file", b"{}"),
                       ("temp/big.bin", "file", bytes(300_000))])
        old = ent_privacy.MAX_STREAM
        ent_privacy.MAX_STREAM = 100_000
        try:
            with self.assertRaisesRegex(ent_privacy.PrivacyError, "상한"):
                list(ent_privacy.iter_members(path))
        finally:
            ent_privacy.MAX_STREAM = old


if __name__ == "__main__":
    unittest.main()
