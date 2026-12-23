"""Phone UI redesign: tabs (contacts / keypad / recent) and one screen per call state.

Display and entry points only. The call logic of phone-logic, phone-back-after-finish and
phone-music-last-action is unchanged: the same objects (same ids and names) keep their
click threads, and the only rewiring is

- 전화 발신 버튼: its click body moves to a `전화 발신 요청` handler on the same object and
  the click casts that signal, so a contact row can dial through the same path.
- 전화 상대 N: after copying the number into the keypad (unchanged), it casts `전화 발신 요청`.

`전화 화면` follows 전화 상태 (outgoing / incoming / connected) or, when idle, `전화 탭`.
A 0.05 s loop casts `전화 화면 갱신` only when it changes; each element shows or hides
itself on that signal. While 전화 상태 is "finishing" the screen does not change.
가상 수신 (a test trigger) shows only when 디버그 모드 = 1.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from _communications import label
from _ui import UIBlocks, Screen, TAB_SCENES, new_sprite, style, to_sprite

ID = "phone-ui-redesign"
ISSUE = 22
TITLE = "Phone tabs and state screens"

SCENE, HOST, OVERLAY = "call", "전화 제목", "opclAnim1"
STATE, TAB, SCREEN = "전화 상태", "전화 탭", "전화 화면"
NAME, START = "전화 상대 표시 이름", "전화 시작 시각"
HISTORY = ("전화 기록 상대", "전화 기록 방향", "전화 기록 결과", "전화 기록 시간")
CALLING = ("outgoing", "incoming", "connected")
KEYS = {"1": "1", "2": "2", "3": "3", "4": "4", "5": "5", "6": "6", "7": "7", "8": "8", "9": "9",
        "⌫": "back", "0": "0", "×": "clear"}
NAVY, RED = "#203454", "#e5484d"


def _thread(ctx, name, hat):
    threads = [t for t in ctx.object(SCENE, name).threads if t[0]["type"] == hat]
    ctx.expect(len(threads) == 1, f"{name} {hat} thread changed")
    return threads[0]


def apply(ctx):
    b = UIBlocks(ctx)
    ctx.add_variable("디버그 모드", TAB, "연락처")
    ctx.add_variable("디버그 모드", SCREEN, "")
    screen = Screen(ctx, SCENE, SCREEN, "전화 화면 갱신")
    dial = ctx.add_message("전화 발신 요청")

    # Dial path shared by the keypad call button and the contact rows.
    click = _thread(ctx, "전화 발신 버튼", "when_object_click")
    ctx.expect(len(click) == 2 and click[1]["type"] == "_if", "phone-logic dial thread changed")
    body = click.pop(1)
    click.append(b.block("message_cast", dial, None))
    ctx.add_thread(ctx.object(SCENE, "전화 발신 버튼"), [b.block("when_message_cast", None, dial), body])
    for index in (1, 2):
        row = _thread(ctx, f"전화 상대 {index}", "when_object_click")
        ctx.expect(len(row) == 2 and row[1]["type"] == "_if", "phone-logic contact thread changed")
        row[1]["statements"][0].append(b.block("message_cast", dial, None))

    # Layout. Initial visibility matches the contacts tab so the first frame does not flash.
    def text(name, value, x, y, *, colour=NAVY, bg="transparent", size=None, visible=False, button=False):
        label(ctx, SCENE, name, value, x, y, button=button, overlay=OVERLAY)
        style(ctx, SCENE, name, colour=colour, bg=bg, size=size, visible=visible)

    style(ctx, SCENE, HOST, visible=True)
    for i, tab in enumerate(TAB_SCENES):
        x = -80 + 80 * i
        # A painted background keeps the native hit area across the gaps between glyphs.
        text(f"전화 탭 {tab}", tab, x, 88, colour="#62718a", bg="#eef2f7",
             visible=tab != "연락처", button=True)
        text(f"전화 탭 {tab} 선택", f" {tab} ", x, 88, colour="#ffffff", bg=NAVY, visible=tab == "연락처",
             button=True)
    style(ctx, SCENE, "전화 상태 표시", y=62, visible=False)
    for i, (key, picture) in enumerate(KEYS.items()):
        to_sprite(ctx, SCENE, f"전화 키 {key}", f"key_{picture}", -58 + i % 3 * 58, 36 - i // 3 * 27, 52,
                  visible=False)
    to_sprite(ctx, SCENE, "전화 발신 버튼", "call_accept", 128, -4, 40, visible=False)
    style(ctx, SCENE, "전화 수신 버튼", x=-170, y=-100, visible=False)
    style(ctx, SCENE, "전화 상대 1", x=0, y=55, colour=NAVY, bg="#eef2f7", visible=True)
    style(ctx, SCENE, "전화 상대 2", x=0, y=25, colour=NAVY, bg="#eef2f7", visible=True)
    text("전화 연락처 안내", "이름을 누르면 바로 전화를 걸어요", 0, -15, colour="#7b8aa3", size=13, visible=True)
    style(ctx, SCENE, "전화 최근 표시", y=55, visible=False)
    text("전화 최근 2", "", 0, 28)
    text("전화 최근 3", "", 0, 1)
    text("전화 통화 이름", "", 0, 42, size=28)
    text("전화 통화 안내", "", 0, 12, colour="#5b6b84", size=16)
    new_sprite(ctx, SCENE, "전화 수신 물결", "call_ring", -70, -55, 56, before="전화 종료 버튼")
    to_sprite(ctx, SCENE, "전화 받기 버튼", "call_accept", -70, -55, 44, visible=False)
    to_sprite(ctx, SCENE, "전화 종료 버튼", "call_end", 0, -55, 44, visible=False)

    # Tabs.
    for tab in TAB_SCENES:
        for name in (f"전화 탭 {tab}", f"전화 탭 {tab} 선택"):
            b.click(SCENE, name, b.guard(b.state(STATE, "idle"), b.set(TAB, tab)))

    # Screen controller: only casts when the screen changes.
    idle_tab = b.guard(b.compare(b.get(SCREEN), "NOT_EQUAL", b.get(TAB)), b.set(SCREEN, b.get(TAB)), screen.cast())
    calling = b.guard(b.compare(b.get(SCREEN), "NOT_EQUAL", b.get(STATE)), b.set(SCREEN, b.get(STATE)), screen.cast())
    b.start(SCENE, HOST, b.set(SCREEN, ""), b.set(TAB, "연락처"),
            b.block("repeat_inf", None, None, bodies=([
                b.choose(b.state(STATE, "idle"), [idle_tab],
                         [b.guard(b.compare(b.get(STATE), "NOT_EQUAL", "finishing"), calling)]),
                b.block("wait_second", b.block("number", "0.05"), None)],)))
    b.boot(b.set(SCREEN, ""), b.set(TAB, "연락처"))

    tabs = TAB_SCENES
    screen.bind(HOST, tabs)
    for tab in TAB_SCENES:
        screen.bind(f"전화 탭 {tab}", [t for t in TAB_SCENES if t != tab])
        screen.bind(f"전화 탭 {tab} 선택", [tab])
    for name in ["전화 상태 표시", "전화 발신 버튼", *[f"전화 키 {key}" for key in KEYS]]:
        screen.bind(name, ["키패드"])
    for name in ("전화 상대 1", "전화 상대 2", "전화 연락처 안내"):
        screen.bind(name, ["연락처"])
    for name in ("전화 최근 표시", "전화 최근 2", "전화 최근 3"):
        screen.bind(name, ["최근"])
    screen.bind("전화 수신 버튼", tabs, extra=b.state("디버그 모드", 1), poll=True)
    for name in ("전화 통화 이름", "전화 통화 안내"):
        screen.bind(name, CALLING)
    screen.bind("전화 받기 버튼", ["incoming"])
    screen.bind("전화 종료 버튼", CALLING, moves=[(["incoming"], 70, -55), (["outgoing", "connected"], 0, -55)])
    screen.bind("전화 수신 물결", ["incoming"])

    # In-call texts.
    elapsed = b.calc(b.clock(), "MINUS", b.get(START))
    b.display(SCENE, "전화 통화 이름", b.write(b.get(NAME)))
    b.display(SCENE, "전화 통화 안내",
        b.choose(b.state(STATE, "connected"), [b.write(b.join("통화 중 · ", b.seconds(elapsed)))],
                 [b.choose(b.state(STATE, "incoming"), [b.write("수신 전화")],
                           [b.choose(b.state(STATE, "outgoing"), [b.write("전화를 거는 중…")], [])])]))

    # Recent rows 2 and 3 (the existing 전화 최근 표시 keeps the latest call); missed in red.
    def row(n):
        def index():
            return b.calc(b.size(HISTORY[0]), "MINUS", n - 1)

        def name(i):
            return b.write(b.join(b.item("통신 연락처 이름", i), b.join(" · ", b.join(
                b.item(HISTORY[2], index()), b.join(" · ", b.seconds(b.item(HISTORY[3], index())))))))
        return [b.choose(b.both(b.compare(b.get(STATE), "NOT_EQUAL", "finishing"),
                                b.compare(b.size(HISTORY[0]), "GREATER", n - 1)),
                         [b.choose(b.compare(b.item(HISTORY[0], index()), "EQUAL", b.item("통신 연락처 ID", 1)),
                                   [name(1)], [name(2)]),
                          b.choose(b.compare(b.item(HISTORY[2], index()), "EQUAL", "부재중"),
                                   [b.block("text_change_font_color", b.text(RED), None)],
                                   [b.block("text_change_font_color", b.text(NAVY), None)])],
                         [b.write("")])]
    b.display(SCENE, "전화 최근 2", *row(2))
    b.display(SCENE, "전화 최근 3", *row(3))
    b.display(SCENE, "전화 최근 표시", *[
        b.guard(b.both(b.compare(b.get(STATE), "NOT_EQUAL", "finishing"), b.compare(b.size(HISTORY[0]), "GREATER", 0)),
                b.choose(b.compare(b.item(HISTORY[2], b.size(HISTORY[0])), "EQUAL", "부재중"),
                         [b.block("text_change_font_color", b.text(RED), None)],
                         [b.block("text_change_font_color", b.text(NAVY), None)]))])

    # Incoming pulse around the accept button (HG OS 2 style ripple), only while ringing.
    steps = []
    for k in range(1, 9):
        steps += [b.block("set_scale_size", b.number(56 + 3 * k), None),
                  b.block("change_effect_amount", "transparency", b.number(10), None),
                  b.block("wait_second", b.block("number", "0.06"), None)]
    steps += [b.block("set_scale_size", b.number(56), None),
              b.block("change_effect_amount", "transparency", b.number(-80), None)]
    b.start(SCENE, "전화 수신 물결", b.block("repeat_inf", None, None, bodies=([
        b.choose(b.state(SCREEN, "incoming"), steps, [b.block("wait_second", b.block("number", "0.1"), None)])],)))
