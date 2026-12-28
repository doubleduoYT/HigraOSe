"""창 UI 4단계: 설정(more)을 창으로 (docs/WINDOW_SPEC.md §8).

2026-12-28: more의 원래 내용(예전 런처 화면)은 619가 먼저 지우고 새 설정 내용을 넣는다. 아래 설명은 처음 만들 때의 것.

- more 장면 내용 6개(아래에서 올라오는 독, 음악·HGAI 아이콘, 배경)를 home으로 옮겨 창 6으로 만든다.
  이름 앞에 "설정 ". `close` 신호는 more 오브젝트끼리만 주고받아 그대로 둔다.
- 음악 아이콘 애니메이션 끝(603이 `시작 창 = 2` + 장면 시작 home으로 바꿔 둔 것) → 숨기기 + `창 열기 2`.
- 독이 내려간 뒤 장면 시작(home) → `창 닫기 6`.
- HGAI 아이콘 끝 `장면 시작(hgai1)`은 HGAI가 창이 되는 608에서 바꾼다.
- home의 설정 아이콘 `장면 시작(more)` → `창 열기 6`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import make_window, replace_block  # noqa: E402

ID = "v047-window-settings"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 설정 창"

APP = 6
WINDOWED = {1, 2, 3, 4, 6}
HOME_ICON = "3g5jk927"   # home › moreIcon start_scene(more)


def apply(ctx):
    scene_id = next(sid for sid, n in ctx.scenes.items() if n == "more")
    # 619가 먼저 예전 런처 화면을 지우고 새 설정 내용을 넣었다 (그 개수는 619가 정함)
    w, moved = make_window(ctx, APP, "more", rename=lambda n: f"설정 {n}", windowed=WINDOWED,
                           before="셸 opclAnim3")
    replace_block(ctx, ctx.object("home", "moreIcon"), HOME_ICON, "start_scene", [w.cast("창 열기", APP)],
                  "start_scene(more) -> 창 열기 6", check=lambda blk, l, i: blk["params"][0] == scene_id)
