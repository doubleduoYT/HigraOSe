"""창 UI: 시스템 트레이·알림·음악 미니 플레이어·독 표시점 (ROADMAP_NEXT F1·F2·F7·W1, 사용자 요청 2026-12-28).

상단 상태 표시줄(F2)은 창이 무대 위 끝까지 차 있어(셸 제목 표시줄 위 끝 ≈ 135.6) 창을 덮게 되므로, 독 오른쪽의 빈 곳에
트레이로 둔다(작업 표시줄의 알림 영역처럼). 그림은 assets/window-round/build.py가 theme 값으로 그린다.

- 트레이(`트레이`, theme `tray`): 둥근 판 + 시계(`트레이 시각`: 오전/오후 h:mm, 잠금 화면 시계와 같은 식) + 날짜
  (`트레이 날짜`: M월 D일). 0.5초마다 갱신.
- 음악 미니 플레이어(F7): 음악이 한 번 시작된 뒤(`음악 시작됨` = 1) 트레이 왼쪽에 음악 앱의 원래 단추(이전·재생/일시정지·다음)를
  작게 복제해 둔다. MusicService의 기존 신호 `음악 이전`·`음악 재생`·`음악 일시정지`·`음악 다음`을 보낸다(음악 창이 닫혀 있어도 동작: 전화 수신도 같은 신호를 씀).
- 알림(F1, theme `toast`): `문자 도착`·`전화 수신`이 왔는데 그 창이 앞에 열려 있지 않으면 오른쪽 위에 알림이 미끄러져
  들어와 3초 뒤 나간다. 누르면 그 앱을 독 아이콘과 같은 방법으로 연다. 보인 알림 수는 트레이 왼쪽 위 빨간 점(`트레이 알림 수`)에
  쌓이고, 알림이나 그 점을 누르면 0. 알림 시간은 한 반복(0.1초 단위 `알림 남은`)이 센다.
- 독 표시점(W1, theme `dock_dot`): 독 아이콘(셸·전화·문자·설정·전원) 아래 작은 점. 창이 열려 있으면 보이고, 최소화면 흐리게.
- 층: 창이 앞으로 올 때 독이 맨 앞으로 가는 `독 앞으로`(611)에 이어 트레이 → 글자·점 → (보이면) 알림 순으로 맨 앞.
  글상자에는 투명도 효과를 쓰지 않는다(EntryJS 4.0.22 런타임 오류, 614 참고).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FONT, ROUND_MANIFEST, THEME, VAR_TEMPLATE, Window  # noqa: E402

ID = "v047-window-system-tray"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 트레이·알림·미니 플레이어·독 표시점"

TR, TO, DOT = THEME["tray"], THEME["toast"], THEME["dock_dot"]
TEXT = THEME["launcher"]["colors"]["text"]
TEMPLATE = ("home", "창 제목 1")              # 글상자 템플릿 (602가 만든 창 틀)
SPRITE_TEMPLATE = ("home", "0001_0.png9")
DOCK_APPS = {"callIcon": 3, "mesgIcon": 4, "shellIcon": 1, "moreIcon": 6, "powerIcon": 7}
NOTIFY = {  # 신호: (앱, 제목, 본문 종류, 여는 방법 = 독 아이콘과 같은 lastApp·신호)
    "문자 도착": (4, "새 문자", "mesg", ("mesg", "openMesg")),
    "전화 수신": (3, "전화가 왔어요", "call", ("call", "openCall")),
    "타이머 끝": (9, "타이머", "timer", None),  # 618 시계 앱. 여는 방법 없음 = 창 열기 9
}
VARS = ("알림 남은", "알림 보임", "알림 앱", "알림 제목", "알림 본문", "트레이 알림 수", "독 숨김")  # 독 숨김: 617
MSGS = ("알림 보이기", "알림 들어오기", "알림 나가기", "알림 글", "알림 앞으로", "알림 앞으로 2", "트레이 앞으로 2", "알림 열기")


def apply(ctx):
    w = Window(ctx)
    b = w.b
    for name in VARS:
        ctx.add_variable(VAR_TEMPLATE, name, 0)
    for name in MSGS:
        ctx.add_message(name)
    mid = ctx.message_id
    on = lambda name: b.block("when_message_cast", None, mid(name))  # noqa: E731
    cast = lambda name: b.block("message_cast", mid(name), None)  # noqa: E731
    cast_wait = lambda name: b.block("message_cast_wait", mid(name), None)  # noqa: E731
    num, calc, text = b.number, b.calc, b.text
    pictures = json.loads(ROUND_MANIFEST.read_text(encoding="utf-8"))["pictures"]
    start = lambda: b.block("when_scene_start", None)  # noqa: E731
    forever = lambda *body: b.block("repeat_inf", None, None, bodies=(list(body),))  # noqa: E731
    wait = lambda s: b.block("wait_second", num(s), None)  # noqa: E731
    write = lambda value: b.block("text_write", value, None)  # noqa: E731
    date = lambda part: b.block("get_date", None, part, None)  # noqa: E731
    # 누르기: 스프라이트는 뗄 때(when_object_click_canceled), 글상자는 누를 때(when_object_click). 글상자의 뗄 때
    # 이벤트는 Tess(EntryJS 4.0.22)에서 오지 않았다(2026-12-28 실행). 창 닫기 단추(글상자)도 when_object_click.
    click = lambda: b.block("when_object_click_canceled", None)  # noqa: E731
    tap = lambda: b.block("when_object_click", None)  # noqa: E731

    def sprite(name, pic, x, y, visible=True):
        spec = pictures[pic]
        sc = ctx.new_object_from(*SPRITE_TEMPLATE, "home", name, before="dock", x=x, y=y, scaleX=0.5, scaleY=0.5,
                                 visible=visible, picture={f: spec[f] for f in ("filename", "width", "height")})
        sc.owner["sprite"]["sounds"] = []
        return sc

    def textbox(name, x, y, width, height, value, size, bg="transparent", visible=True, wrap=False):
        sc = ctx.clone_object(*TEMPLATE, "home", name, before="dock")
        obj = sc.owner
        ctx.expect(obj["objectType"] == "textBox", "트레이 템플릿이 글상자가 아님")
        obj["entity"].update(x=x, y=y, width=width, height=height, text=value, visible=visible, bgColor=bg,
                             colour=TEXT, lineBreak=wrap, fontSize=size, font=f"bold {size}px {FONT}",
                             scaleX=1, scaleY=1)
        obj["text"] = value
        obj["sprite"]["sounds"] = []
        return sc

    # ---- 트레이 ----
    # 그리기 순서: before="dock"은 독 바로 앞에 넣으므로 먼저 만든 것이 앞에 그려진다. 판(트레이·알림)은 부품을 다 만든 뒤에
    # 만들어 부품 뒤에 둔다(판이 앞이면 글자·단추 누르기를 가로챈다: Tess 실행 2026-12-28).
    cx, cw, ty = TR["clock_x"], TR["clock_w"], TR["y"]
    clock = textbox("트레이 시각", cx, ty + 5, cw, 14, " ", TR["time_font"])
    day = textbox("트레이 날짜", cx, ty - 7, cw, 11, " ", TR["date_font"])
    # 음악 단추: 음악 앱의 원래 단추(이전·재생/일시정지·다음)를 복제해 작게 (사용자 요청)
    def music_button(src, name, x):
        sc = ctx.clone_object("home", src, "home", name, before="dock", x=x, y=ty, visible=False)
        e = sc.owner["entity"]
        k = TR["button_size"] / max(e["width"], e["height"])
        e.update(scaleX=k, scaleY=k)
        sc.owner["sprite"]["sounds"] = []
        return sc
    prev = music_button("음악 prevButton", "트레이 이전", TR["prev_x"])
    play = music_button("음악 startStop", "트레이 재생", TR["play_x"])
    nxt = music_button("음악 nextButton", "트레이 다음", TR["next_x"])
    shape = {pic["name"]: pic["id"] for pic in play.owner["sprite"]["pictures"]}
    ctx.expect({"resu", "play"} <= set(shape), "음악 startStop 모양(resu, play)이 예상과 다름")
    bx, by, bs = TR["badge"]
    # 줄 바꿈 글상자라야 정한 크기를 지킨다(아니면 글 너비로 줄어듦)
    badge = textbox("트레이 알림 수", bx, by, bs, bs, " ", 9, bg=TR["badge_color"], visible=False, wrap=True)
    tray = sprite("트레이", "tray", TR["x"], TR["y"])

    # 시각 글: 잠금 화면 시계와 같은 규칙(0시 = 오전 12, 12시 = 오후 12). 분이 10 미만이면 앞에 0. 변수 없이 갈래로 바로 쓴다.
    def clock_body():
        lt10 = lambda: b.compare(date("MINUTE"), "LESS", num(10))  # noqa: E731
        h24 = lambda pad: write(b.join(date("HOUR"), b.join(text(":0" if pad else ":"), date("MINUTE"))))  # noqa: E731
        return [b.choose(b.state("시계 24시간", 1),  # 설정 › 24시간 시계 (619)
                         [b.choose(lt10(), [h24(True)], [h24(False)])],
                         [b.choose(lt10(), [write_time(True)], [write_time(False)])])]

    def write_time(pad):
        mm = lambda: b.join(text(":0"), date("MINUTE")) if pad else b.join(text(":"), date("MINUTE"))  # noqa: E731
        return b.choose(
            b.compare(date("HOUR"), "LESS", num(12)),
            [b.choose(b.compare(date("HOUR"), "EQUAL", num(0)),
                      [write(b.join(text("오전 12"), mm()))],
                      [write(b.join(b.join(text("오전 "), date("HOUR")), mm()))])],
            [b.choose(b.compare(date("HOUR"), "EQUAL", num(12)),
                      [write(b.join(text("오후 12"), mm()))],
                      [write(b.join(b.join(text("오후 "), calc(date("HOUR"), "MINUS", num(12))), mm()))])])

    ctx.add_thread(clock, [start(), forever(*clock_body(), wait(0.5))])
    ctx.add_thread(day, [start(), forever(write(b.join(b.join(date("MONTH"), text("월 ")),
                                                         b.join(date("DAY"), text("일")))), wait(0.5))])

    # 음악 미니 플레이어
    started = lambda: b.both(b.state("음악 시작됨", 1), b.state("독 숨김", 0))  # noqa: E731  (독을 숨기면 같이, 617)
    playing = lambda: b.compare(b.get("음악 상태"), "EQUAL", text("playing"))  # noqa: E731
    look = lambda pid: b.block("change_to_some_shape", b.block("get_pictures", pid), None)  # noqa: E731
    ctx.add_thread(play, [start(), forever(  # 음악 앱 startStop과 같은 규칙: 재생 중이면 resu(일시정지 모양), 아니면 play
        b.choose(started(), [b.choose(playing(), [look(shape["resu"])], [look(shape["play"])]), b.block("show", None)],
                 [b.block("hide", None)]), wait(0.2))])
    for sc in (prev, nxt):
        ctx.add_thread(sc, [start(), forever(
            b.choose(started(), [b.block("show", None)], [b.block("hide", None)]), wait(0.2))])
    # 누르기는 단추 칸(한 변 button_size + 4) 안이면: 그림의 투명한 곳(일시정지 두 막대 사이 등)은 엔트리가 누른 것으로
    # 치지 않아 가운데를 눌러도 안 됐다(Tess 실행 2026-12-28). 무대 누르기 + 마우스 자리로 판단한다.
    mouse = lambda axis: b.block("coordinate_mouse", None, axis, None)  # noqa: E731
    half = TR["button_size"] / 2 + 2

    def within(x):
        near = lambda axis, c: b.both(b.compare(mouse(axis), "GREATER", num(c - half)),  # noqa: E731
                                      b.compare(mouse(axis), "LESS", num(c + half)))
        return b.both(near("x", x), near("y", ty))
    ctx.add_thread(play, [b.block("mouse_clicked", None), b.guard(
        started(),
        b.guard(within(TR["play_x"]), b.choose(playing(), [cast("음악 일시정지")], [cast("음악 재생")])),
        b.guard(within(TR["prev_x"]), cast("음악 이전")),
        b.guard(within(TR["next_x"]), cast("음악 다음")))])

    # 알림 수 점
    ctx.add_thread(badge, [start(), b.set("트레이 알림 수", 0), forever(
        b.choose(b.both(b.compare(b.get("트레이 알림 수"), "GREATER", num(0)), b.state("독 숨김", 0)),
                 [write(b.get("트레이 알림 수")), b.block("show", None)], [b.block("hide", None)]), wait(0.2))])
    ctx.add_thread(badge, [tap(), cast("알림 열기")])

    # ---- 독 표시점 ----
    dots = []
    for icon, app in DOCK_APPS.items():
        e = ctx.object("home", icon).owner["entity"]
        dot = sprite(f"독 표시점 {app}", "dock_dot", e["x"], e["y"] + DOT["dy"], visible=False)
        state = lambda v, app=app: w.state_is(app, v)  # noqa: E731
        ctx.add_thread(dot, [start(), forever(
            b.choose(b.both(state(1), b.state("독 숨김", 0)), [b.block("change_effect_amount", "transparency", num(0), None), b.block("show", None)],
                     [b.choose(b.both(state(2), b.state("독 숨김", 0)), [b.block("change_effect_amount", "transparency",
                                                  num(DOT["minimized_transparency"]), None), b.block("show", None)],
                               [b.block("hide", None)])]), wait(0.1))])
        dots.append(dot)

    # ---- 알림 ----
    tx, ty2 = TO["x"], TO["y"]
    off = 240 + TO["width"] / 2 + 4 - tx       # 무대 오른쪽 밖으로 나가는 거리
    title = textbox("알림 제목", tx, ty2 + 8, TO["width"] - 12, 14, " ", TO["title_font"], visible=False)
    body = textbox("알림 본문", tx, ty2 - 8, TO["width"] - 12, 13, " ", TO["body_font"], visible=False)
    toast = sprite("알림", "toast", tx + off, ty2, visible=False)  # 글 뒤 (위 그리기 순서)
    toast_parts = [(toast, ty2), (title, ty2 + 8), (body, ty2 - 8)]
    for sc, y in toast_parts:
        ctx.add_thread(sc, [on("알림 들어오기"), b.block("locate_xy", num(tx + off), num(y), None), b.block("show", None),
                            b.block("repeat_basic", num(TO["in_steps"]), None, bodies=([
                                b.block("move_x", calc(calc(num(tx), "MINUS",
                                                            b.block("coordinate_object", None, "self", None, "x")),
                                                       "DIVIDE", num(4)), None)],)),
                            b.block("locate_xy", num(tx), num(y), None)])
        ctx.add_thread(sc, [on("알림 나가기"),
                            b.block("repeat_basic", num(TO["out_steps"]), None, bodies=([
                                b.block("move_x", calc(calc(num(tx + off + 10), "MINUS",
                                                            b.block("coordinate_object", None, "self", None, "x")),
                                                       "DIVIDE", num(3)), None)],)),
                            b.block("hide", None)])
    for sc, var in ((title, "알림 제목"), (body, "알림 본문")):
        ctx.add_thread(sc, [on("알림 글"), write(b.get(var))])
        ctx.add_thread(sc, [on("알림 앞으로 2"), w.front()])
        ctx.add_thread(sc, [tap(), cast("알림 열기")])
    ctx.add_thread(toast, [click(), cast("알림 열기")])

    # 알림 열기: 알림을 닫고 그 앱을 연다 (독 아이콘과 같은 신호)
    opening = []
    for signal, (app, _, _, how) in NOTIFY.items():
        opening.append(b.guard(b.state("알림 앱", app), *([b.set("lastApp", how[0]),
                                                          b.block("message_cast", mid(how[1]), None)]
                                                         if how else [w.cast("창 열기", app)])))
    ctx.add_thread(toast, [on("알림 열기"), b.set("트레이 알림 수", 0),
                           b.guard(b.state("알림 보임", 1), b.set("알림 남은", 0), b.set("알림 보임", 0),
                                   cast("알림 나가기")), *opening])

    # 알림 보이기: 글을 바꾸고, 안 보이면 들어오게, 3초(show_ticks × 0.1초) 동안 둔다
    ctx.add_thread(toast, [on("알림 보이기"), b.change("트레이 알림 수", 1), cast_wait("알림 글"),
                           cast_wait("알림 앞으로"),
                           b.guard(b.state("알림 보임", 0), b.set("알림 보임", 1), cast("알림 들어오기")),
                           b.set("알림 남은", TO["show_ticks"])])
    ctx.add_thread(toast, [start(), b.set("알림 보임", 0), b.set("알림 남은", 0), b.set("알림 앱", 0),
                           b.block("hide", None),
                           forever(b.guard(b.compare(b.get("알림 남은"), "GREATER", num(0)),
                                           b.change("알림 남은", -1),
                                           b.guard(b.state("알림 남은", 0), b.set("알림 보임", 0), cast("알림 나가기"))),
                                   wait(0.1))])
    # 신호를 받아 알림: 그 창이 앞에 열려 있으면(활성 창이고 열림 1) 알리지 않는다
    contact = lambda: b.item("통신 연락처 이름", num(1))  # noqa: E731  (문자·전화 수신 모두 연락처 1번에서 온다)
    for signal, (app, head, kind, _) in NOTIFY.items():
        front_open = b.both(b.state("활성 창", app), w.state_is(app, 1))
        body_text = (b.join(contact(), text(": 가상 안내 메시지")) if kind == "mesg" else
                     text("시간이 다 됐어요") if kind == "timer" else contact())
        ctx.add_thread(toast, [on(signal),
                               b.choose(front_open, [],
                                        [b.set("알림 앱", app), b.set("알림 제목", text(head)), b.set("알림 본문", body_text),
                                         cast("알림 보이기")])])

    # ---- 층: 독 앞으로(611) 다음에 트레이 → 글자·점 → 알림 ----
    ctx.add_thread(tray, [on("독 앞으로"), w.front(), cast_wait("트레이 앞으로 2"),
                          b.guard(b.state("알림 보임", 1), cast_wait("알림 앞으로"))])
    for sc in (clock, day, prev, play, nxt, badge, *dots):
        ctx.add_thread(sc, [on("트레이 앞으로 2"), w.front()])
    ctx.add_thread(toast, [on("알림 앞으로"), w.front(), cast_wait("알림 앞으로 2")])
