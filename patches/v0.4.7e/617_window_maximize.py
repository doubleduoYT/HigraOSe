"""창 UI: 최대화·독 숨기기·음악 단추 누르기 (ROADMAP_NEXT W3·W5·D5, 사용자 요청 2026-12-28).

- 최대화(W3)는 _window.py에 있다: 제목 표시줄 두 번 누르기(0.4초 안) 또는 최대화한 창의 `창 복귀 N` 단추 → `창 최대화 N`.
  창 관리자가 `창 최대` 리스트를 뒤집고 창을 닫았다가 다시 연다(앱 부품은 열 때의 배율로 놓이고 틀은 정해진 크기라서).
  최대화한 창은 모바일 전체 화면(창 모드 1)과 같이 놓이고, 닫기·최소화·복귀 단추가 오른쪽 위에 남는다.
- 독 숨기기(W5): 앞의 창(활성 창)이 전체 화면(창 모드 1이거나 최대화)이면 독·독 아이콘·트레이·표시점을 숨긴다(창 아래쪽을
  가리지 않게). 그 창을 닫거나 최소화하거나 떠 있는 창을 앞으로 하면 다시 보인다. 런처(HG 로고)는 그대로 남아 창을 바꿀 수 있다.
  독과 아이콘의 원래 스크립트에는 보이기·숨기기가 없어 그대로 숨겨도 된다(확인). 트레이 부품의 반복은 `독 숨김`을 본다(616).
- 음악 창 일시정지 단추(D5): 원래 startStop은 그림의 투명한 곳(일시정지 두 막대 사이)을 누르면 안 눌렸다. 누르기 스레드를
  무대 누르기 + 단추 칸(지금 크기의 사각형) 안 + 음악 창이 앞(활성 창 2, 열림 1)일 때로 바꾼다. 하는 일(재생/일시정지)은 그대로.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import Window  # noqa: E402

ID = "v047-window-maximize"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 최대화·독 숨기기·음악 단추"

DOCK_PARTS = ["dock", "callIcon", "mesgIcon", "shellIcon", "moreIcon", "powerIcon", "트레이", "트레이 시각", "트레이 날짜"]


def apply(ctx):
    w = Window(ctx)
    w.ensure_state()
    b = w.b
    for name in ("독 숨기기", "독 보이기"):
        ctx.add_message(name)
    mid = ctx.message_id
    on = lambda name: b.block("when_message_cast", None, mid(name))  # noqa: E731
    cast = lambda name: b.block("message_cast", mid(name), None)  # noqa: E731
    num = b.number

    # ---- 독 숨기기 ----
    # 엔트리의 "그리고"는 양쪽을 다 계산한다: 활성 창 0이면 리스트 0번을 읽어 런타임 오류(Tess 확인) → 갈래를 나눈다.
    cover = lambda: b.both(  # noqa: E731
        b.compare(b.item("창 열림", b.get("활성 창")), "EQUAL", num(1)),
        b.either(b.state("창 모드", 1), b.compare(b.item("창 최대", b.get("활성 창")), "EQUAL", num(1))))
    hide_ = lambda: b.guard(b.state("독 숨김", 0), b.set("독 숨김", 1), cast("독 숨기기"))  # noqa: E731
    show_ = lambda: b.guard(b.state("독 숨김", 1), b.set("독 숨김", 0), cast("독 보이기"))  # noqa: E731
    ctl = ctx.object("home", "dock")
    ctx.add_thread(ctl, [b.block("when_scene_start", None), b.set("독 숨김", 0),
                         b.block("repeat_inf", None, None, bodies=([
                             b.choose(b.compare(b.get("활성 창"), "GREATER", num(0)),
                                      [b.choose(cover(), [hide_()], [show_()])], [show_()]),
                             b.block("wait_second", num(0.1), None)],))])
    for name in DOCK_PARTS:
        sc = ctx.object("home", name)
        ctx.add_thread(sc, [on("독 숨기기"), b.block("hide", None)])
        ctx.add_thread(sc, [on("독 보이기"), b.block("show", None)])

    # ---- 음악 창 일시정지 단추: 칸으로 누르기 ----
    sc = ctx.object("home", "음악 startStop")
    hats = [i for i, th in enumerate(sc.threads) if th and th[0]["type"] == "when_object_click_canceled"]
    ctx.expect(len(hats) == 1, f"음악 startStop 누르기 스레드 {len(hats)}개")
    th = sc.threads[hats[0]]
    body = th[1:]
    ctx.expect(len(body) == 1 and body[0]["type"] == "if_else", "음악 startStop 누르기 내용이 예상과 다름")
    me = lambda prop: b.block("coordinate_object", None, "self", None, prop)  # noqa: E731
    mouse = lambda axis: b.block("coordinate_mouse", None, axis, None)  # noqa: E731
    half = lambda: b.calc(me("size"), "DIVIDE", num(2))  # noqa: E731

    def near(axis):
        d = lambda: b.calc(mouse(axis), "MINUS", me(axis))  # noqa: E731
        return b.both(b.compare(d(), "LESS", half()), b.compare(d(), "GREATER", b.calc(num(0), "MINUS", half())))
    guard = b.both(b.both(b.state("활성 창", 2), w.state_is(2, 1)), b.both(near("x"), near("y")))
    new = [b.block("mouse_clicked", None), b.guard(guard, *body)]
    sc.threads[hats[0]] = new
    ctx.touch(sc, "script", sc.owner["id"], "누르기: 무대 누르기 + 단추 칸 안 (투명한 곳도)")
