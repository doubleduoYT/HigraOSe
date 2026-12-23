"""[실제 원본 검증] GitHub Release `entry-originals` 의 .ent 로 도구 결과를 검증한다.

원본은 저장소에 없으므로 환경 변수로 위치를 알려줄 때만 실행된다 (없으면 skip).

    gh release download entry-originals -R doubleduoYT/HigraOSe -D /path/to/archives
    HIGRAOS_ARCHIVES=/path/to/archives python3 -m unittest tests.test_real_archives -v

릴리스는 2026-12-23 부터 draft 라 위 다운로드에는 푸시 권한이 필요하다 (#19).
비인증 CI 러너에서는 받을 수 없으므로 아카이브가 없으면 그대로 skip 된다.

여기서 확인하는 값은 Claude 가 2026-12-05 에 실제 원본으로 관측한 '정적 분석' 결과다.
엔트리에서 실행해 본 결과가 아니다.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import ent_dump  # noqa: E402
import ent_inspect  # noqa: E402
import tarfile
import ent_sanitize
import ent_patch  # noqa: E402
import ent_privacy  # noqa: E402

POLICY = Path(__file__).resolve().parent.parent / "privacy" / "policy.json"
# privacy/policy.json(v2)으로 만든 정리본의 SHA-256 (후보, 공개 승인 전). 정책이 바뀌면 이 값도 함께 바꾼다.
SANITIZED = {
    "HG-OS-v1.5.7.ent": "2bb6130f15010ddb94fdbaf7e0d2854e5e7895967e1cb59a19fb4ae9bfa1e4ba",
    "HG-OS-Plus-v1.7.3.ent": "1d348e670bc8397b6209d096dbab10db43bb7d30987a004a853ff32f8300fd53",
    "HG-OS-Advanced-v1.9.6.ent": "8d8f49bcfb485ed666263169a393ef7c25965ea6ec4f3d04c7644ea1fbc4b82a",
    "HG-OS-2-Beta-v2.0.6.ent": "5b9823fffd40e12bc5acf46fbe8d782fec9d1dea839532631b564de84b90520f",
    "HigraOS-Beta-v0.4.1e.ent": "533570441c321b796dc0cfe48cf0a99e05919cddc383c9834ff9a8cdd587b9ae",
    "HigraOS-Beta-v0.4.3e.ent": "0c4950d7d08d932ff72b1c8cf1b6cacf012891a4f0686c5b792869f5d2fc384e",
}

# ent_privacy 참조 정리본(0.4.3e)에 셸 패치 5개만 적용한 결과 (공개 후보 아님, 회귀 고정값)
SHELL_PATCH_ARGS = [a for p in ("ki004-mobile-shell-input", "ki009-debug-overlay", "ki005-keyboard-modifiers",
                                 "ki008-lock-command", "ki006-dedupe-and-version") for a in ("--patch", p)]
SHELL_PATCHED = "9b0c9cc017e0d7cbc4768ce86efe013f3a9273d1cb409d0e25881cb48fdec16c"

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

    def test_privacy_sanitize_and_verify(self):
        """정리본을 임시 폴더에 만들고 검증한다. 값은 출력하지 않는다 (stdout 캡처 후 버림)."""
        with tempfile.TemporaryDirectory() as tmp:
            for name, expected in SANITIZED.items():
                src = self.dir / name
                if not src.exists():
                    continue
                out = Path(tmp) / name
                sink = io.StringIO()
                with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                    rc = ent_privacy.main(["sanitize", str(src), str(out), "--policy", str(POLICY)])
                self.assertEqual(rc, 0, name)
                self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(), expected, name)
                with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                    rc = ent_privacy.main(["verify", str(src), str(out), "--policy", str(POLICY)])
                self.assertEqual(rc, 0, name)
            clean = ent_inspect.load_project(Path(tmp) / BASELINE)
            acc = [v for v in clean["variables"] if v["id"] == "xgsl"][0]
            self.assertEqual(acc["array"], [])
            self.assertIn("user", clean)  # 공통 정책: user 유지 (#18 A1 가져오기 확인 전까지)
            self.assertIn("parent", clean)
            self.assertIn("origin", clean)
            report = ent_inspect.analyze(clean)
            self.assertEqual(report["summary"]["blocks"], 17691)
            self.assertEqual([f for f in report["findings"] if f["severity"] == "error"], [])

    def test_shell_patches_on_sanitized_baseline(self):
        """정리본 0.4.3e + patches/ 셸 수정. 정적 확인만 (엔트리 실행 아님)."""
        sink = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            clean = Path(tmp) / "clean.ent"
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                self.assertEqual(ent_privacy.main(["sanitize", str(self.baseline), str(clean), "--policy", str(POLICY)]), 0)
            outs = []
            for i in range(2):
                out = Path(tmp) / f"patched{i}.ent"
                with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                    self.assertEqual(ent_patch.main(["apply", str(clean), str(out)] + SHELL_PATCH_ARGS), 0)
                outs.append(out)
            digest = hashlib.sha256(outs[0].read_bytes()).hexdigest()
            self.assertEqual(digest, hashlib.sha256(outs[1].read_bytes()).hexdigest())  # 결정적
            self.assertEqual(digest, SHELL_PATCHED)
            self.assertEqual(ent_privacy.member_digest(clean), ent_privacy.member_digest(outs[0]))  # project.json 말고는 같음
            before = ent_inspect.load_project(clean)
            after = ent_inspect.load_project(outs[0])
            report = ent_inspect.analyze(after)
            self.assertEqual(report["summary"]["blocks"], 17711)
            self.assertEqual([f for f in report["findings"] if f["severity"] == "error"], [])
            # 바뀐 스크립트는 패치 대상 4개 오브젝트와 셸 명령 실행 함수뿐
            changed = {o["name"] for o, b in zip(after["objects"], before["objects"]) if o["script"] != b["script"]}
            self.assertEqual(changed, {"screen", "bg1", "ovlay", "keyb"})
            changed_f = {f["id"] for f, b in zip(after["functions"], before["functions"]) if f["content"] != b["content"]}
            self.assertEqual(changed_f, {"5o8w"})
            # 변수: 디버그 모드 값과 새 OS 버전 말고는 그대로 (클라우드·리스트 포함)
            bv = {v["id"]: v for v in before["variables"]}
            diff = [v["name"] for v in after["variables"] if bv.get(v["id"]) != v]
            self.assertEqual(sorted(diff), sorted(["디버그 모드", "OS 버전"]))
            self.assertEqual({k: v for k, v in after.items() if k not in ("objects", "functions", "variables")},
                             {k: v for k, v in before.items() if k not in ("objects", "functions", "variables")})

    def test_privacy_stage_pipeline(self):
        """정리본 → patches 개인정보 단계. 수집 블록 삭제 + Guest 판정 변경만, 원본 클라우드 변수 쓰기 0개 (정적)."""
        sink = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            clean, out = Path(tmp) / "clean.ent", Path(tmp) / "pipe"
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                ent_sanitize.sanitize(self.baseline, POLICY, clean)
                ringtone = Path(tmp) / "ringtone.mp3"
                with tarfile.open(self.dir / "HG-OS-2-Beta-v2.0.6.ent") as legacy:
                    ringtone.write_bytes(legacy.extractfile("temp/b9/74/sound/b974b67cmlwc92ct0006a2c943544mdp.mp3").read())
                self.assertEqual(ent_patch.main(["pipeline", str(clean), str(out), "--ringtone", str(ringtone)]), 0)
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["stages"][0]["stage"], "privacy")
            before = ent_inspect.load_project(clean)
            after = ent_inspect.load_project(out / "only-privacy.ent")
            changed = {o["name"] for o, b in zip(after["objects"], before["objects"]) if o["script"] != b["script"]}
            self.assertEqual(changed, {"startButton", "{사용자}님, 반가워요!"})
            self.assertEqual(after["variables"], before["variables"])
            self.assertEqual({k: v for k, v in after.items() if k not in ("objects",)},
                             {k: v for k, v in before.items() if k not in ("objects",)})
            original = ent_inspect.load_project(self.baseline)
            cloud = {v["id"] for v in original["variables"] if v.get("isCloud") or v.get("isRealTime")}
            writes = 0
            for src in [o["script"] for o in after["objects"]] + [f["content"] for f in after["functions"]]:
                for th in json.loads(src):
                    for b, _, _ in ent_patch.iter_blocks(th):
                        if b["type"] in ("add_value_to_list", "insert_value_to_list", "change_value_list_index",
                                         "remove_value_from_list", "set_variable", "change_variable") and cloud & {
                                p for p in b["params"] if isinstance(p, str)}:
                            writes += 1
            self.assertEqual(writes, 0)
            self.assertEqual(ent_inspect.analyze(after)["summary"]["blocks"], 17691 - 6 + 3)
            self.assertEqual([f for f in ent_inspect.analyze(after)["findings"] if f["severity"] == "error"], [])

    def test_phase3_edge_fix_patches(self):
        """230/330: Back waits for an in-progress finish; compose waits for the message lock (static)."""
        sink = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            clean, out = Path(tmp) / "clean.ent", Path(tmp) / "pipe"
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                ent_sanitize.sanitize(self.baseline, POLICY, clean)
                ringtone = Path(tmp) / "ringtone.mp3"
                with tarfile.open(self.dir / "HG-OS-2-Beta-v2.0.6.ent") as legacy:
                    ringtone.write_bytes(legacy.extractfile("temp/b9/74/sound/b974b67cmlwc92ct0006a2c943544mdp.mp3").read())
                self.assertEqual(ent_patch.main(["pipeline", str(clean), str(out), "--ringtone", str(ringtone)]), 0)
            project = ent_inspect.load_project(out / "06-system.ent")
            self.assertEqual([f for f in ent_inspect.analyze(project)["findings"] if f["severity"] == "error"], [])
            scenes = {s["name"]: s["id"] for s in project["scenes"]}
            names = {v["id"]: v["name"] for v in project["variables"]}

            def thread_with(scene, name, kind):
                obj = next(o for o in project["objects"] if o["scene"] == scenes[scene] and o["name"] == name)
                return [t for t in json.loads(obj["script"]) if any(b["type"] == kind for b in t)]

            back = thread_with("call", "backButton1", "start_scene")
            self.assertEqual(len(back), 1)
            kinds = [b["type"] for b in back[0]]
            jump = kinds.index("start_scene")
            self.assertEqual(kinds[jump - 6:jump], ["wait_until_true", "_if", "_if", "_if", "set_variable", "message_cast_wait"])
            wait = back[0][jump - 6]["params"][0]
            self.assertEqual((names[wait["params"][0]["params"][0]], wait["params"][1], wait["params"][2]["params"][0]),
                             ("전화 상태", "NOT_EQUAL", "finishing"))

            compose = thread_with("mesg", "문자 작성 버튼", "_if")
            self.assertEqual(len(compose), 1)
            body = compose[0][1]["statements"][0]
            self.assertEqual([b["type"] for b in body[3:7]], ["ask_and_wait", "set_variable", "wait_until_true", "_if"])
            lock = body[5]["params"][0]
            self.assertEqual((names[lock["params"][0]["params"][0]], lock["params"][1], lock["params"][2]["params"][0]),
                             ("문자 갱신 중", "EQUAL", ""))

    def test_followup_patches(self):
        """240: own music casts bracketed + manual receivers; 340: bound counts overflow (static)."""
        sink = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            clean, out = Path(tmp) / "clean.ent", Path(tmp) / "pipe"
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                ent_sanitize.sanitize(self.baseline, POLICY, clean)
                ringtone = Path(tmp) / "ringtone.mp3"
                with tarfile.open(self.dir / "HG-OS-2-Beta-v2.0.6.ent") as legacy:
                    ringtone.write_bytes(legacy.extractfile("temp/b9/74/sound/b974b67cmlwc92ct0006a2c943544mdp.mp3").read())
                self.assertEqual(ent_patch.main(["pipeline", str(clean), str(out), "--ringtone", str(ringtone)]), 0)
            project = ent_inspect.load_project(out / "06-system.ent")
            scenes = {s["name"]: s["id"] for s in project["scenes"]}
            names = {v["id"]: v["name"] for v in project["variables"]}
            messages = {m["id"]: m["name"] for m in project["messages"]}
            marker = next(v["id"] for v in project["variables"] if v["name"] == "전화 음악 자체 조작")
            bracketed = receivers = 0
            for obj in project["objects"]:
                if obj["scene"] != scenes["call"]:
                    continue
                for thread in json.loads(obj["script"]):
                    head = thread[0]
                    if head["type"] == "when_message_cast" and messages.get(head["params"][1], "").startswith("음악 ") \
                            and obj["name"] == "전화 제목":
                        receivers += 1
                    for block, lst, i in ent_patch.iter_blocks(thread):
                        if block["type"] == "message_cast_wait" and messages[block["params"][0]] in ("음악 재생", "음악 일시정지"):
                            self.assertEqual((lst[i - 1]["params"][0], lst[i + 1]["params"][0]), (marker, marker))
                            bracketed += 1
            self.assertEqual((bracketed, receivers), (14, 4))

            host = next(o for o in project["objects"] if o["scene"] == scenes["mesg"] and o["name"] == "문자 제목")
            arrival = next(k for k, v in messages.items() if v == "문자 도착")
            thread = next(t for t in json.loads(host["script"])
                          if t[0]["type"] == "when_message_cast" and t[0]["params"][1] == arrival)
            self.assertEqual([b["type"] for b in thread], ["when_message_cast", "if_else"])
            dropped = thread[1]["statements"][1]
            self.assertEqual([(b["type"], names[b["params"][0]]) for b in dropped], [("change_variable", "문자 누락 수")])

    def test_shell_print_lock_patch(self):
        """420 (#42): func_fcgm waits for and takes the print lock, releases it last; scene start clears it (static)."""
        sink = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            clean, out = Path(tmp) / "clean.ent", Path(tmp) / "pipe"
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                ent_sanitize.sanitize(self.baseline, POLICY, clean)
                ringtone = Path(tmp) / "ringtone.mp3"
                with tarfile.open(self.dir / "HG-OS-2-Beta-v2.0.6.ent") as legacy:
                    ringtone.write_bytes(legacy.extractfile("temp/b9/74/sound/b974b67cmlwc92ct0006a2c943544mdp.mp3").read())
                self.assertEqual(ent_patch.main(["pipeline", str(clean), str(out), "--ringtone", str(ringtone)]), 0)
            project = ent_inspect.load_project(out / "06-system.ent")
            self.assertEqual([f for f in ent_inspect.analyze(project)["findings"] if f["severity"] == "error"], [])
            names = {v["id"]: v["name"] for v in project["variables"]}
            lock = [v for v in project["variables"] if v["name"] == "셸 출력 잠금"]
            self.assertEqual([(v["variableType"], v["value"]) for v in lock], [("variable", 0)])
            fcgm = next(f for f in project["functions"] if f["id"] == "fcgm")
            body = json.loads(fcgm["content"])[0][0]["statements"][0]
            self.assertEqual([b["type"] for b in body[:3]], ["wait_until_true", "set_variable", "set_variable"])
            wait = body[0]["params"][0]
            self.assertEqual((names[wait["params"][0]["params"][0]], wait["params"][1], str(wait["params"][2]["params"][0])),
                             ("셸 출력 잠금", "EQUAL", "0"))
            self.assertEqual((names[body[1]["params"][0]], str(body[1]["params"][1]["params"][0])), ("셸 출력 잠금", "1"))
            self.assertEqual([b["type"] for b in body[-2:]], ["message_cast", "set_variable"])
            self.assertEqual((names[body[-1]["params"][0]], str(body[-1]["params"][1]["params"][0])), ("셸 출력 잠금", "0"))
            shell_scene = next(s["id"] for s in project["scenes"] if s["name"] == "shell")
            shell = next(o for o in project["objects"] if o["scene"] == shell_scene and o["name"] == "shell")
            start = next(t for t in json.loads(shell["script"]) if t[0]["type"] == "when_scene_start")
            self.assertEqual((names[start[1]["params"][0]], str(start[1]["params"][1]["params"][0])), ("셸 출력 잠금", "0"))

    def test_music_clone_report(self):
        """Static: MusicService clones differ only in the music scene; MusicSpectrumDriver is uniform."""
        import ent_clone_diff
        project, assets = ent_clone_diff.load_archive(self.baseline)
        report = ent_clone_diff.compare(project, assets=assets)
        self.assertTrue(report["evidence_complete"])
        self.assertEqual(ent_clone_diff.check_expectations(
            report, [("MusicService", 16, 2), ("MusicSpectrumDriver", 16, 1)]), [])
        service = report["objects"]["MusicService"]
        self.assertEqual((service["clones"], service["ambiguous_references"]), (16, 0))
        self.assertEqual([v["scenes"] for v in service["variants"][1:]], [["music"]])
        self.assertEqual(service["variants"][1]["differs_in"], ["script"])
        diff = service["variants"][1]["script_diff"]
        self.assertEqual((diff["common_threads"], diff["only_in_reference"], diff["only_in_variant"]), (4, [], []))
        self.assertEqual([c["head"]["type"] for c in diff["changed_threads"]], ["when_scene_start"])
        self.assertEqual(service["asset_copies"]["distinct_contents"], 4)
        driver = report["objects"]["MusicSpectrumDriver"]
        self.assertEqual((driver["clones"], len(driver["variants"])), (16, 1))


if __name__ == "__main__":
    unittest.main()
