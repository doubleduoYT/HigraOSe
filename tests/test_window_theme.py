"""창 UI 디자인 값(patches/v0.4.7e/theme.json)과 화면 비교 도구 시험. 프로젝트 데이터 없음."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patches"))
sys.path.insert(0, str(ROOT / "integration"))
import _window as W  # noqa: E402

STAGE_W, STAGE_H = 240, 135   # 무대 반 너비·반 높이. 경계 비교는 1 단위(1픽셀 미만) 허용
DOCK_IMAGE_H = 86             # 613 이전 독 높이 (414×86)
DOCK_IMAGE_W = 414


class ThemeTest(unittest.TestCase):
    def setUp(self):
        self.theme = W.load_theme()

    def test_module_uses_theme(self):
        self.assertEqual(W.TITLE_H, self.theme["window"]["title_h"])
        self.assertEqual(W.COLORS, self.theme["window"]["colors"])
        self.assertEqual(set(W.FLOAT), set(W.APPS))

    def test_floating_windows_fit_between_top_and_dock(self):
        dock_top = self.theme["dock"]["y"] + DOCK_IMAGE_H * self.theme["dock"]["scale"] / 2
        for app, (fx, fy, k) in W.FLOAT.items():
            hw, hh = 240 * k + 2, 135 * k + 2
            with self.subTest(app=W.APPS[app]):
                self.assertLessEqual(fy + hh + W.TITLE_H, STAGE_H + 1, "제목 표시줄이 무대 위로 나감")
                self.assertGreaterEqual(fy - hh, dock_top - 1, "창 아래가 독에 가림")
                self.assertLessEqual(abs(fx) + hw, STAGE_W + 1, "창이 무대 옆으로 나감")

    def test_launcher_quarter_menu(self):
        import importlib.util
        L = self.theme["launcher"]
        spec = importlib.util.spec_from_file_location("launcher", ROOT / "patches" / "v0.4.7e" / "614_window_launcher.py")
        mod = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str(ROOT / "tools"))
        spec.loader.exec_module(mod)
        cx, cy, R, c = *L["corner"], L["radius"], L["circle"]
        self.assertEqual((cx, cy), (-STAGE_W, -STAGE_H), "사분원 중심은 무대 왼쪽 아래 모서리")
        self.assertEqual(sorted(a for _, apps in L["rings"] for a in apps), sorted(W.APPS))
        dock_left = -DOCK_IMAGE_W * self.theme["dock"]["scale"] / 2
        self.assertLess(cx + R, dock_left - 5, "사분원이 독에 닿음")
        pos = mod.ring_positions()
        for app, (x, y) in pos.items():
            with self.subTest(app=W.APPS[app]):
                self.assertLess(((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 + c / 2, R, "단추가 판 밖")
                self.assertGreaterEqual(y - c / 2, -STAGE_H - 0.5, "단추가 무대 아래로")
                self.assertGreaterEqual(x - c / 2, -STAGE_W - 0.5, "단추가 무대 옆으로")
                # 런처 버튼(HG 로고 사분원, 누를 때 logo_pop까지 커짐)과 안 겹침
                self.assertGreater(((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 - c / 2, L["logo_pop"] + 2, "로고와 겹침")
        items = list(pos.values())
        for i, (x1, y1) in enumerate(items):
            for x2, y2 in items[i + 1:]:
                self.assertGreaterEqual(((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5, c - 0.5, "단추끼리 겹침")

    def test_tray_and_toast_on_stage(self):
        tr, to = self.theme["tray"], self.theme["toast"]
        dock_right = DOCK_IMAGE_W * self.theme["dock"]["scale"] / 2
        self.assertGreater(tr["x"] - tr["width"] / 2, dock_right + 2, "트레이가 독에 닿음")
        self.assertLessEqual(tr["x"] + tr["width"] / 2, STAGE_W)
        self.assertGreaterEqual(tr["y"] - tr["height"] / 2, -STAGE_H)
        half = tr["button_size"] / 2 + 2
        xs = [tr["prev_x"], tr["play_x"], tr["next_x"]]
        for a, b in zip(xs, xs[1:]):
            self.assertGreaterEqual(b - a, 2 * half, "음악 단추 누르는 칸이 겹침")
        self.assertGreater(tr["clock_x"] - tr["clock_w"] / 2, xs[-1] + half, "시계가 단추와 겹침")
        self.assertGreater(tr["prev_x"] - half, tr["x"] - tr["width"] / 2, "단추가 트레이 밖")
        self.assertLessEqual(to["x"] + to["width"] / 2, STAGE_W)
        self.assertLessEqual(to["y"] + to["height"] / 2, STAGE_H)

    def test_widgets_on_stage_clear_of_dock_and_tray(self):
        wd, tr = self.theme["widgets"], self.theme["tray"]
        dock_top = self.theme["dock"]["y"] + DOCK_IMAGE_H * self.theme["dock"]["scale"] / 2
        tray_top = tr["y"] + tr["height"] / 2
        for name in ("clock", "weather"):
            x, y, w, h = wd[name]
            with self.subTest(widget=name):
                self.assertLessEqual(abs(x) + w / 2, STAGE_W)
                self.assertLessEqual(y + h / 2, STAGE_H)
                self.assertGreater(y - h / 2, max(dock_top, tray_top), "위젯이 독·트레이에 닿음")
        (_, cy, _, ch), (_, wy, _, wh) = wd["clock"], wd["weather"]
        self.assertGreaterEqual(cy - ch / 2, wy + wh / 2, "위젯 카드끼리 겹침")

    def test_colors_are_hex(self):
        colors = {**self.theme["window"]["colors"], **self.theme["launcher"]["colors"]}
        for name, value in colors.items():
            with self.subTest(name=name):
                self.assertRegex(value, r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")  # 8자리 = 알파 포함

    def test_missing_key_is_rejected(self):
        bad = json.loads(W.THEME_PATH.read_text(encoding="utf-8"))
        del bad["window"]["title_h"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "theme.json"
            path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                W.load_theme(path)


class RoundedFrameTest(unittest.TestCase):
    def test_pictures_match_theme(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow 없음")
        import subprocess
        build = ROOT / "assets" / "window-round" / "build.py"
        result = subprocess.run([sys.executable, str(build), "--check"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_manifest_covers_rounded_apps(self):
        theme = W.load_theme()
        rounded = theme["window"].get("rounded", {})
        pictures = json.loads(W.ROUND_MANIFEST.read_text(encoding="utf-8"))["pictures"]
        for app in rounded.get("apps", []):
            with self.subTest(app=app):
                self.assertIn(app, W.APPS)
                w, h = 2 * (240 * W.FLOAT[app][2] + 2), 2 * (135 * W.FLOAT[app][2] + 2) + W.TITLE_H
                spec = pictures[f"frame_{round(2 * w)}x{round(2 * h)}"]
                self.assertEqual((spec["width"], spec["height"]), (round(2 * w), round(2 * h)))
        names = [spec["filename"] for spec in pictures.values()]
        self.assertEqual(len(names), len(set(names)), "그림 filename 중복")
        self.assertLess(rounded.get("button_inset", 0) + theme["window"]["close_offset"] + 10, 60)


class CompareTest(unittest.TestCase):
    def test_threshold(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow 없음")
        import window_compare as wc

        with tempfile.TemporaryDirectory() as tmp:
            base, same, moved = (Path(tmp) / n for n in ("base", "same", "moved"))
            for d in (base, same, moved):
                d.mkdir()
            img = Image.new("RGB", (960, 640), (20, 30, 40))
            img.save(base / "01-a.png")
            img.save(same / "01-a.png")
            changed = img.copy()
            changed.paste((255, 255, 255), (100, 100, 400, 300))  # 무대의 약 11%
            changed.save(moved / "01-a.png")
            self.assertEqual(wc.main([str(base), str(same), "--json"]), 0)
            self.assertEqual(wc.main([str(base), str(moved), "--json"]), 1)
            self.assertEqual(wc.main([str(base), str(moved), "--json", "--threshold", "20"]), 0)


if __name__ == "__main__":
    unittest.main()
