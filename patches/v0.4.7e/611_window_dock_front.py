"""창 UI: 독을 창보다 앞에 (런타임 확인 2026-12-27).

Tess(EntryJS 4.0.22)로 실행해 보니 셸 창(높이 0.8배)이 독을 덮어, 그 위에서 전화 아이콘을 누르면 셸 창이 눌렸다.
흔한 데스크톱처럼 독과 독 아이콘을 늘 창 앞에 둔다.

- 창 관리자가 창을 앞으로 가져올 때 마지막에 보내는 `창 층 올리기`(층 9, WINDOW_SPEC §5)를 독이 받아 맨 앞으로.
  이어서 `독 앞으로`(기다림)를 보내 아이콘 5개가 독 위로 온다(같은 신호 안에서는 실행 순서를 정할 수 없어서 둘로 나눔).
- 열기·닫기 애니메이션(opclAnim)은 시작할 때 맨 앞으로 오므로 독 위에서 보인다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import LAYER_TOP, Window  # noqa: E402

ID = "v047-window-dock-front"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 독을 창 앞에"

DOCK = "dock"
ICONS = ["callIcon", "mesgIcon", "shellIcon", "moreIcon", "powerIcon"]


def apply(ctx):
    w = Window(ctx)
    b = w.b
    ctx.add_message("독 앞으로")
    dock = ctx.object("home", DOCK)
    ctx.add_thread(dock, [w.on("창 층 올리기"),
                          b.guard(b.compare(b.get("창 층 대상"), "EQUAL", str(LAYER_TOP)),
                                  w.front(), b.block("message_cast_wait", ctx.message_id("독 앞으로"), None))])
    for name in ICONS:
        ctx.add_thread(ctx.object("home", name), [b.block("when_message_cast", None, ctx.message_id("독 앞으로")), w.front()])
