"""Messages UI redesign: conversation list, four chat bubbles, input bar, select and delete.

Display and entry points only. The data, transactions (문자 갱신 중), compose generation
guard (320), the lock wait (330) and the overflow notice (340) are unchanged. Rewiring:

- 문자 작성 버튼: its click body moves to a `문자 작성 요청` handler on the same object and
  the click casts that signal, so the input bar opens the same compose path.
- 문자 상대 N: the row text shows the name only; the unread count moves to a red badge.

Bubbles: four fixed slots show the selected conversation's rows ending at 문자 표시 행
(the existing page anchor). ▲▼ are the existing 이전/다음 scans (one message per step).
Tapping a bubble moves the anchor to it and enters selection; 삭제 is the existing delete
transaction, 취소 re-opens the conversation through the existing 문자 대화 열기 refresh.
가상 도착 (a test trigger) shows only when 디버그 모드 = 1.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from _communications import label
from _ui import UIBlocks, Screen, style, to_sprite

ID = "messages-ui-redesign"
ISSUE = 23
TITLE = "Conversation list, chat bubbles and input bar"

SCENE, HOST, OVERLAY = "mesg", "문자 제목", "opclAnim2"
PEER, ROW, MUTATION, BUSY = "문자 선택 상대", "문자 표시 행", "문자 갱신 중", "문자 입력 열림"
SCREEN, SELECT = "문자 화면", "문자 선택 모드"
IDS, OWNERS, SENDERS, BODIES = "문자 ID", "문자 상대", "문자 보낸 쪽", "문자 본문"
SLOTS = 4
SLOT_Y = (62, 32, 2, -28)          # oldest .. newest (anchor)
NAVY, GREY, RED, MUTED = "#203454", "#eef2f7", "#e5484d", "#7b8aa3"
CUT = 22                            # characters shown in a bubble or a preview


def _thread(ctx, name, hat):
    threads = [t for t in ctx.object(SCENE, name).threads if t[0]["type"] == hat]
    ctx.expect(len(threads) == 1, f"{name} {hat} thread changed")
    return threads[0]


def apply(ctx):
    b = UIBlocks(ctx)
    for name, value in ((SCREEN, ""), (SELECT, 0)):
        ctx.add_variable("디버그 모드", name, value)
    slots = [f"문자 칸 {k}" for k in range(1, SLOTS + 1)]
    # Row each bubble last drew (0 = none): a tap selects what the person saw, even when the
    # slot has moved on and the bubble's own 0.1 s redraw has not caught up yet. One per bubble:
    # after paging, the received and the sent bubble of a slot can both be up for a few ticks.
    # Hiding keeps the value: a tap is handled on the next tick, possibly after the bubble's own
    # loop hid it, and must still select what was shown. Only delete (cleared below) and the
    # 100-row trim (360 shifts them) move rows under it.
    drawn = {(k, side): f"문자 {side} 말풍선 {k} 행" for k in range(1, SLOTS + 1) for side in ("받은", "보낸")}
    for name in slots + list(drawn.values()) + ["문자 칸 탐색", "문자 칸 남은 수", "문자 미리보기 1 탐색", "문자 미리보기 2 탐색"]:
        ctx.add_variable("디버그 모드", name, 0)
    screen = Screen(ctx, SCENE, SCREEN, "문자 화면 갱신")
    compose = ctx.add_message("문자 작성 요청")

    def in_bounds(name):
        return b.both(b.compare(b.get(name), "GREATER", 0), b.compare(b.get(name), "LESS_OR_EQUAL", b.size(IDS)))

    def short(value_fn):
        return b.choose(b.compare(b.length(value_fn()), "GREATER", CUT),
                        [b.write(b.join(b.block("substring", None, value_fn(), None, b.number(1), None,
                                                b.number(CUT - 1), None), "…"))],
                        [b.write(value_fn())])

    # Compose path shared by the send button and the input bar.
    click = _thread(ctx, "문자 작성 버튼", "when_object_click")
    ctx.expect(len(click) == 2 and click[1]["type"] == "_if", "messages-logic compose thread changed")
    body = click.pop(1)
    click.append(b.block("message_cast", compose, None))
    ctx.add_thread(ctx.object(SCENE, "문자 작성 버튼"), [b.block("when_message_cast", None, compose), body])

    # Row text: name only (the count moves to the badge).
    for index in (1, 2):
        writes = [blk for thread in ctx.object(SCENE, f"문자 상대 {index}").threads
                  for loop in thread if loop["type"] == "repeat_inf"
                  for blk in loop["statements"][0] if blk["type"] == "text_write"]
        ctx.expect(len(writes) == 1, "messages-logic row display changed")
        writes[0]["params"][0] = b.item("통신 연락처 이름", index)

    # Header: "이름 · 안내" without a dangling separator when there is no notice.
    joins = []
    def walk(block):
        if isinstance(block, dict):
            if block.get("type") == "combine_something":
                text = block["params"][1]
                if isinstance(text, dict) and text.get("type") == "text" and text["params"] == [" · "]:
                    joins.append(text)
            for param in block.get("params") or []:
                walk(param)
            for stack in block.get("statements") or []:
                for inner in stack or []:
                    walk(inner)
    for thread in ctx.object(SCENE, "문자 상태 표시").threads:
        for block in thread:
            walk(block)
    ctx.expect(len(joins) == 2, "messages-logic header display changed")
    for text in joins:
        text["params"] = ["  "]

    # Layout. Initial visibility matches the list screen.
    def text(name, value, x, y, *, colour=NAVY, bg="transparent", size=None, visible=False, button=False):
        label(ctx, SCENE, name, value, x, y, button=button, overlay=OVERLAY)
        style(ctx, SCENE, name, colour=colour, bg=bg, size=size, visible=visible)

    style(ctx, SCENE, HOST, visible=True)
    style(ctx, SCENE, "문자 상대 1", x=-60, y=72, colour=NAVY, bg=GREY, visible=True)
    style(ctx, SCENE, "문자 상대 2", x=-60, y=22, colour=NAVY, bg=GREY, visible=True)
    text("문자 미리보기 1", "", -40, 52, colour=MUTED, size=13, visible=True)
    text("문자 미리보기 2", "", -40, 2, colour=MUTED, size=13, visible=True)
    text("문자 배지 1", "", 130, 72, colour="#ffffff", bg=RED, size=14, button=True)
    text("문자 배지 2", "", 130, 22, colour="#ffffff", bg=RED, size=14, button=True)
    style(ctx, SCENE, "문자 상태 표시", y=113, visible=False)
    style(ctx, SCENE, "문자 닫기 버튼", x=-195, y=113, colour=NAVY, bg=GREY, visible=False)
    style(ctx, SCENE, "문자 말풍선", visible=False)
    for k in range(1, SLOTS + 1):
        text(f"문자 받은 말풍선 {k}", "", -120, SLOT_Y[k - 1], colour=NAVY, bg=GREY, size=16, button=True)
        text(f"문자 보낸 말풍선 {k}", "", 120, SLOT_Y[k - 1], colour="#ffffff", bg=NAVY, size=16, button=True)
    style(ctx, SCENE, "문자 이전 버튼", x=212, y=62, colour=MUTED, bg=GREY, visible=False)
    style(ctx, SCENE, "문자 다음 버튼", x=212, y=-28, colour=MUTED, bg=GREY, visible=False)
    text("문자 입력창", "  메시지 입력…                              ", -25, -100, colour=MUTED, bg=GREY,
         size=16, button=True)
    to_sprite(ctx, SCENE, "문자 작성 버튼", "send", 150, -100, 30, visible=False)
    style(ctx, SCENE, "문자 삭제 버튼", x=-40, y=-62, colour="#ffffff", bg=RED, visible=False)
    text("문자 선택 취소", " 취소 ", 40, -62, colour=NAVY, bg=GREY, button=True)
    style(ctx, SCENE, "문자 수신 버튼", x=-170, y=-100, visible=False)
    for name, value in (("문자 이전 버튼", "▲"), ("문자 다음 버튼", "▼"), ("문자 삭제 버튼", " 삭제 "),
                        ("문자 닫기 버튼", "‹ 목록")):
        ctx.object(SCENE, name).owner["entity"]["text"] = value
        ctx.object(SCENE, name).owner["text"] = value

    # Screen controller.
    target = b.choose(b.state(PEER, ""), [b.set(SELECT, 0), b.guard(b.compare(b.get(SCREEN), "NOT_EQUAL", "목록"),
                                                                     b.set(SCREEN, "목록"), screen.cast())],
                      [b.choose(b.state(SELECT, 1),
                                [b.guard(b.compare(b.get(SCREEN), "NOT_EQUAL", "선택"), b.set(SCREEN, "선택"), screen.cast())],
                                [b.guard(b.compare(b.get(SCREEN), "NOT_EQUAL", "대화"), b.set(SCREEN, "대화"), screen.cast())])])
    b.start(SCENE, HOST, b.set(SCREEN, ""), b.set(SELECT, 0),
            b.block("repeat_inf", None, None, bodies=([target, b.block("wait_second", b.block("number", "0.05"), None)],)))
    b.boot(b.set(SCREEN, ""), b.set(SELECT, 0), *[b.set(name, 0) for name in slots])

    chat = ("대화", "선택")
    screen.bind(HOST, ["목록"])
    for name in ("문자 상대 1", "문자 상대 2", "문자 미리보기 1", "문자 미리보기 2"):
        screen.bind(name, ["목록"])
    for name in ("문자 상태 표시", "문자 닫기 버튼", "문자 이전 버튼", "문자 다음 버튼"):
        screen.bind(name, chat)
    for name in ("문자 입력창", "문자 작성 버튼"):
        screen.bind(name, ["대화"])
    for name in ("문자 삭제 버튼", "문자 선택 취소"):
        screen.bind(name, ["선택"])
    screen.bind("문자 수신 버튼", ["목록", "대화"], extra=b.state("디버그 모드", 1), poll=True)

    # Preview lines open the conversation too (#45 review): each row's click body moves to a
    # `문자 상대 N 열기` handler on the row, and the row and its preview line cast it. A white
    # background (the page colour) gives the preview a hit area across glyph gaps.
    for index in (1, 2):
        row = _thread(ctx, f"문자 상대 {index}", "when_object_click")
        ctx.expect(len(row) == 2 and row[1]["type"] == "_if", "messages-logic row thread changed")
        body = row.pop(1)
        opened = ctx.add_message(f"문자 상대 {index} 열기")
        row.append(b.block("message_cast", opened, None))
        ctx.add_thread(ctx.object(SCENE, f"문자 상대 {index}"), [b.block("when_message_cast", None, opened), body])
        style(ctx, SCENE, f"문자 미리보기 {index}", bg="#ffffff")
        b.click(SCENE, f"문자 미리보기 {index}", b.block("message_cast", opened, None))

    # Entry points.
    b.click(SCENE, "문자 입력창", b.block("message_cast", compose, None))
    b.click(SCENE, "문자 선택 취소", b.set(SELECT, 0),
            b.block("message_cast", ctx.message_id("문자 대화 열기"), None))
    b.receive(SCENE, HOST, "문자 대화 닫기", b.set(SELECT, 0))
    # Delete is the only mutation that shifts rows: forget the drawn rows before it starts.
    b.click(SCENE, "문자 삭제 버튼", b.set(SELECT, 0), *[b.set(name, 0) for name in drawn.values()])
    for k in range(1, SLOTS + 1):
        for side in ("받은", "보낸"):
            b.click(SCENE, f"문자 {side} 말풍선 {k}", b.guard(
                b.both(b.both(b.state(MUTATION, ""), b.state(BUSY, "")), in_bounds(drawn[k, side])),
                b.set(ROW, b.get(drawn[k, side])), b.set(SELECT, 1)))

    # Slots: the anchor row and up to three earlier rows of the same conversation.
    def owned(name):
        return b.compare(b.item(OWNERS, b.get(name)), "EQUAL", b.get(PEER))

    cursor, left = "문자 칸 탐색", "문자 칸 남은 수"
    # Entry runs one loop iteration per tick, so the scan walks back only until the slots are
    # full and writes each slot once (no reset to 0 first, which made bubbles blink and ignore
    # taps). Rows are indexed only in the body, where 1 ≤ cursor < 표시 행 holds.
    def clear():
        return [b.set(name, 0) for name in slots]
    def searching():
        return b.both(b.compare(b.get(left), "GREATER", 0), b.compare(b.get(cursor), "GREATER", 0))
    def step():
        return b.guard(searching(), b.guard(owned(cursor),
                *[b.guard(b.state(left, k), b.set(slots[k - 1], b.get(cursor))) for k in range(1, SLOTS)],
                b.change(left, -1)),
            b.change(cursor, -1))
    # Unrolled: one conversation's slots settle in the tick the anchor moves.
    walk = b.block("repeat_while_true", searching(), "while", None, bodies=([step() for _ in range(SLOTS)],))
    fill = [b.choose(b.both(b.state(MUTATION, ""), in_bounds(ROW)), [b.choose(owned(ROW), [
                b.set(slots[-1], b.get(ROW)), b.set(cursor, b.calc(b.get(ROW), "MINUS", 1)), b.set(left, SLOTS - 1),
                walk,
                *[b.guard(b.compare(b.get(left), "GREATER", k - 1), b.set(slots[k - 1], 0)) for k in range(1, SLOTS)]],
                clear())], clear())]
    # Every tick (no wait): the slots follow 표시 행 at once; bubbles redraw on their own loops.
    b.start(SCENE, "문자 받은 말풍선 1", b.block("repeat_inf", None, None, bodies=([
        b.guard(b.compare(b.get(SCREEN), "NOT_EQUAL", "목록"), *fill)],)))

    for k in range(1, SLOTS + 1):
        slot = slots[k - 1]
        y = SLOT_Y[k - 1]
        for side, mine in (("받은", False), ("보낸", True)):
            def body():
                return b.item(BODIES, b.get(slot))
            def place(chars, mine=mine, y=y):
                width = b.calc(b.calc(chars, "MULTI", 8), "PLUS", 10)
                x = b.calc(180, "MINUS", width) if mine else b.calc(-200, "PLUS", width)
                return b.block("locate_xy", x, b.number(y), None)
            sender = b.compare(b.item(SENDERS, b.get(slot)), "EQUAL", "self")
            if not mine:
                sender = b.compare(b.item(SENDERS, b.get(slot)), "NOT_EQUAL", "self")
            selected = b.both(b.state(SELECT, 1), b.compare(b.get(slot), "EQUAL", b.get(ROW)))
            b.start(SCENE, f"문자 {side} 말풍선 {k}", b.block("repeat_inf", None, None, bodies=([
                b.choose(b.both(b.compare(b.get(SCREEN), "NOT_EQUAL", "목록"),
                                b.both(b.state(MUTATION, ""), in_bounds(slot))),
                         [b.choose(sender,
                                   [short(body),
                                    b.choose(b.compare(b.length(body()), "GREATER", CUT), [place(b.number(CUT))],
                                             [place(b.length(body()))]),
                                    b.choose(selected, [b.block("text_change_font_color", b.text(RED if not mine else "#ff8a8a"), None)],
                                             [b.block("text_change_font_color", b.text("#ffffff" if mine else NAVY), None)]),
                                    b.block("show", None), b.set(drawn[k, side], b.get(slot))],
                                   [b.block("hide", None)])],
                         [b.block("hide", None)]),
                b.block("wait_second", b.block("number", "0.1"), None)],)))

    # List: last message preview and unread badge per contact.
    for index in (1, 2):
        scan = f"문자 미리보기 {index} 탐색"
        contact = b.item("통신 연락처 ID", index)
        found = b.compare(b.item(OWNERS, b.get(scan)), "EQUAL", contact)
        b.display(SCENE, f"문자 미리보기 {index}", b.guard(b.state(SCREEN, "목록"), b.guard(b.state(MUTATION, ""),
            b.set(scan, b.size(IDS)),
            b.block("repeat_basic", b.size(IDS), None, bodies=([
                b.guard(in_bounds(scan), b.choose(found, [b.set(scan, b.calc(0, "MINUS", b.get(scan)))],
                                                  [b.change(scan, -1)]))],)),
            # The scan spans one tick per row: a delete (or arrival trim) can shrink the list
            # meanwhile, so the found row is read only while it is still in range.
            b.choose(b.compare(b.get(scan), "LESS", 0),
                     [b.set(scan, b.calc(0, "MINUS", b.get(scan))),
                      b.guard(in_bounds(scan), short(lambda: b.item(BODIES, b.get(scan))))],
                     [b.write("대화가 없어요")]))))
        unread = f"문자 상대 {index} 미확인"
        b.display(SCENE, f"문자 배지 {index}", b.choose(
            b.both(b.state(SCREEN, "목록"), b.compare(b.get(unread), "GREATER", 0)),
            [b.write(b.join(" ", b.join(b.get(unread), " "))), b.block("show", None)], [b.block("hide", None)]))
