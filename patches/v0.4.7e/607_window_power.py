"""창 UI 4단계: 전원 메뉴(powermenu)를 창으로 (docs/WINDOW_SPEC.md §8).

- powermenu 내용 5개(잠금·다시 시작·끄기·뒤로·배경)를 home으로 옮겨 창 7로 만든다. 이름 앞에 "전원 ".
- 잠금·다시 시작·끄기는 lock·boot·poweroff 장면으로 그대로 간다(KEEP_SCENES). 뒤로 → `창 닫기 7`.
- home의 전원 아이콘 `장면 시작(powermenu)` → `창 열기 7`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import make_window, replace_block  # noqa: E402

ID = "v047-window-power"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 전원 창"

APP = 7
WINDOWED = {1, 2, 3, 4, 6, 7}
HOME_ICON = "7wctsjns"   # home › powerIcon start_scene(powermenu)


def apply(ctx):
    scene_id = next(sid for sid, n in ctx.scenes.items() if n == "powermenu")
    w, moved = make_window(ctx, APP, "powermenu", rename=lambda n: f"전원 {n}", windowed=WINDOWED,
                           before="셸 opclAnim3", expect_count=5)
    replace_block(ctx, ctx.object("home", "powerIcon"), HOME_ICON, "start_scene", [w.cast("창 열기", APP)],
                  "start_scene(powermenu) -> 창 열기 7", check=lambda blk, l, i: blk["params"][0] == scene_id)
