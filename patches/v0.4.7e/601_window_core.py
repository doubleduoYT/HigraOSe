"""창 UI 1단계: 창 상태·신호와 창 관리자 (docs/WINDOW_SPEC.md §3–§5).

home 장면(데스크톱)에 보이지 않는 `windowManager`를 만든다. home이 시작될 때 모든 창을 닫힘으로 두고,
`창 모드`를 정한다(모바일·태블릿이면 전체 화면). 앱별 창 열기·닫기 스레드는 각 앱 패치가 붙인다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import APPS, Window  # noqa: E402

ID = "v047-window-core"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 상태·신호·창 관리자 (home)"

MANAGER = "windowManager"
HOST_TEMPLATE = ("home", "0001_0.png9")  # home의 숨긴 스프라이트. 모양만 빌림 (스크립트는 복사하지 않음)


def apply(ctx):
    w = Window(ctx)
    w.ensure_state()
    tpl = ctx.object(*HOST_TEMPLATE).owner
    ctx.expect(tpl["entity"]["visible"] is False, "관리자 템플릿 오브젝트가 보임")
    s = ctx.clone_object(*HOST_TEMPLATE, "home", MANAGER)
    s.owner["entity"]["visible"] = False
    b = w.b
    init = [b.block("when_scene_start", None)] + w.manager_init()
    for a in APPS:
        init.append(w.cast("앱 닫기", a, wait=True))
    init.append(w.cast("창 보이기", wait=True))
    ctx.add_thread(s, init)
