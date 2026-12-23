"""Attach local navigation, message input, read state and retention to mesg."""
from _communications import Blocks, install_reset

ID = "messages-logic"
ISSUE = 23
TITLE = "Native local conversations"

SCENE, HOST = "mesg", "문자 제목"
PEER, ROW, SCAN = "문자 선택 상대", "문자 표시 행", "문자 탐색 행"
DRAFT, BUSY, NEXT = "문자 임시 입력", "문자 입력 열림", "문자 다음 ID"
STATUS = "문자 안내"
PROMPT_PEER = "문자 입력 상대"
BOUND = "문자 탐색 기준"
GEN, PROMPT_GEN, MUTATION = "문자 대화 세대", "문자 모달 세대", "문자 갱신 중"
PENDING = "문자 도착 대기"
COLUMNS = ("문자 ID", "문자 상대", "문자 보낸 쪽", "문자 본문", "문자 시각", "문자 읽음")
IDS, OWNERS, SENDERS, BODIES, TIMES, READ = COLUMNS


def apply(ctx):
    for name, value in ((ROW, 0), (SCAN, 0), (DRAFT, ""), (STATUS, ""), (PROMPT_PEER, ""), (BOUND, 0), (GEN, 0), (PROMPT_GEN, 0), (MUTATION, ""), (PENDING, 0)):
        ctx.add_variable("디버그 모드", name, value)
    b = Blocks(ctx)

    def transaction(*blocks):
        return b.guard(b.state(MUTATION, ""), b.set(MUTATION, "1"), *blocks, b.set(MUTATION, ""))

    def selected():
        return b.compare(b.get(PEER), "NOT_EQUAL", "")

    def in_bounds(index):
        return b.both(b.compare(b.get(index), "GREATER", 0),
                      b.compare(b.get(index), "LESS_OR_EQUAL", b.size(IDS)))

    def owns_row():
        return b.compare(b.item(OWNERS, b.get(ROW)), "EQUAL", b.get(PEER))

    def with_row(*blocks):
        # Entry evaluates reporters eagerly inside AND; index only in a guarded body.
        return b.guard(in_bounds(ROW), b.guard(owns_row(), *blocks))

    def scan_rows(mark_read=False, direction=0):
        condition = b.compare(b.item(OWNERS, b.get(SCAN)), "EQUAL", b.get(PEER))
        if direction:
            order = "LESS" if direction < 0 else "GREATER"
            condition = b.both(condition, b.compare(b.get(SCAN), order, b.get(BOUND)))
        set_row = b.set(ROW, b.get(SCAN))
        matches = [set_row]
        if mark_read:
            matches.append(b.update(READ, b.get(SCAN), 1))
        return [b.set(BOUND, b.get(ROW)), b.set(SCAN, b.size(IDS) if direction > 0 else 1),
                b.block("repeat_basic", b.size(IDS), None, bodies=(
                    [b.guard(in_bounds(SCAN), b.guard(condition, *matches)), b.change(SCAN, -1 if direction > 0 else 1)],))]

    def refresh():
        return [b.set(ROW, 0), *scan_rows(mark_read=True)]

    def close():
        return [b.change(GEN, 1), b.set(PEER, ""), b.set(ROW, 0), b.set(DRAFT, ""), b.set(STATUS, "")]

    def accept(sender, *, inbound=False):
        peer = b.item("통신 연락처 ID", 1) if inbound else b.get(PEER)
        read = 0 if inbound else 1
        values = [b.get(NEXT), peer, sender, "가상 안내 메시지" if inbound else b.get(DRAFT),
                  b.clock(), read]
        added = [b.append(name, value) for name, value in zip(COLUMNS, values, strict=True)]
        added += [b.change(NEXT, 1), b.guard(b.compare(b.size(IDS), "GREATER", 100),
                   *[b.delete(name, 1) for name in COLUMNS],
                   b.guard(b.compare(b.get(ROW), "GREATER", 0), b.change(ROW, -1)))]
        condition = b.compare(b.get(PEER), "EQUAL", b.item("통신 연락처 ID", 1)) if inbound else selected()
        return [*added, b.guard(condition, b.update(READ, b.size(IDS), 1), b.set(ROW, b.size(IDS)))]

    def open_contact(index):
        return [b.change(GEN, 1), b.set(PEER, b.item("통신 연락처 ID", index)), b.set(STATUS, ""), *refresh()]

    for index in (1, 2):
        b.click(SCENE, f"문자 상대 {index}", b.guard(b.state(BUSY, ""), transaction(*open_contact(index))))
    b.receive(SCENE, HOST, "문자 대화 열기", b.guard(b.both(b.state(BUSY, ""), selected()), transaction(*refresh())))
    b.receive(SCENE, HOST, "문자 대화 닫기", transaction(*close()))
    b.click(SCENE, "문자 닫기 버튼", b.block("message_cast", ctx.message_id("문자 대화 닫기"), None))
    b.click(SCENE, "문자 수신 버튼", b.block("message_cast", ctx.message_id("문자 도착"), None))
    b.receive(SCENE, HOST, "문자 도착",
              b.guard(b.compare(b.get(PENDING), "LESS", 100), b.change(PENDING, 1)))
    b.display(SCENE, HOST, b.guard(b.compare(b.get(PENDING), "GREATER", 0),
        transaction(b.change(PENDING, -1), *accept("system", inbound=True))))
    b.click(SCENE, "문자 이전 버튼", transaction(with_row(*scan_rows(direction=-1))))
    b.click(SCENE, "문자 다음 버튼", transaction(with_row(*scan_rows(direction=1))))
    b.click(SCENE, "문자 삭제 버튼", b.guard(b.state(BUSY, ""), transaction(with_row(
        *[b.delete(name, b.get(ROW)) for name in COLUMNS], *refresh()))))
    without_spaces = b.block("replace_string", None, b.get(DRAFT), None, b.text(" "), None, b.text(""), None)
    # The Entry runtime reports a blank submission as numeric 0. Treat that
    # sentinel as cancellation (literal zero is rejected in this test build).
    cleaned = b.block("replace_string", None, without_spaces, None, b.text("\n"), None, b.text(""), None)
    valid = b.both(b.both(b.compare(b.get(DRAFT), "NOT_EQUAL", "0"),
                           b.compare(b.get(DRAFT), "NOT_EQUAL", "/취소")),
                   b.both(b.compare(b.length(cleaned), "GREATER", 0),
                          b.compare(b.length(b.get(DRAFT)), "LESS_OR_EQUAL", 100)))
    current_prompt = b.both(selected(), b.compare(b.get(GEN), "EQUAL", b.get(PROMPT_GEN)))
    b.click(SCENE, "문자 작성 버튼", b.guard(b.both(b.state(BUSY, ""), selected()),
        b.set(BUSY, "1"), b.set(PROMPT_PEER, b.get(PEER)), b.set(PROMPT_GEN, b.get(GEN)),
        b.block("ask_and_wait", b.text("메시지 (100자 이내 · /취소)"), None),
        b.set(DRAFT, b.block("get_canvas_input_value", None)),
        b.guard(current_prompt, transaction(b.choose(valid, [*accept("self"), b.set(STATUS, "")],
                                      [b.set(STATUS, "취소 · 빈 메시지 또는 길이 초과")]))),
        b.set(DRAFT, ""), b.set(PROMPT_PEER, ""), b.set(BUSY, "")))
    welcome = tuple(ctx.variable(col)["array"][0]["data"] for col in COLUMNS)
    b.boot(b.set(MUTATION, "1"), *close(), b.set(BUSY, ""), b.set(SCAN, 0), b.set(BOUND, 0),
           b.set(PROMPT_PEER, ""), b.set(PROMPT_GEN, 0), b.set(GEN, 0), b.set(PENDING, 0), b.set(NEXT, 2),
           *[b.clear_list(col) for col in COLUMNS],
           *[b.append(col, value) for col, value in zip(COLUMNS, welcome, strict=True)],
           b.set(MUTATION, ""))
    b.start(SCENE, HOST, *close(), b.set(BUSY, ""), b.set(MUTATION, ""))
    install_reset(ctx, [], SCENE, "backButton2", [*close()])
    b.display(SCENE, "문자 말풍선", b.choose(b.both(b.state(MUTATION, ""), in_bounds(ROW)),
        [b.choose(owns_row(),
            [b.write(b.join(b.item(SENDERS, b.get(ROW)), b.join(" · ", b.join(b.seconds(b.item(TIMES, b.get(ROW))),
                      b.join("\n", b.item(BODIES, b.get(ROW)))))))],
            [b.write("")])], [b.write("")]))
    def status(index):
        return b.write(b.join(b.item("통신 연락처 이름", index), b.join(" · ", b.get(STATUS))))
    b.display(SCENE, "문자 상태 표시", b.choose(selected(),
        [b.choose(b.compare(b.get(PEER), "EQUAL", b.item("통신 연락처 ID", 1)),
                  [status(1)], [status(2)])], [b.write("대화를 선택하세요")]))
    # The counters use independent local scratch variables so render loops cannot interfere.
    for index in (1, 2):
        cursor, unread = f"문자 상대 {index} 탐색", f"문자 상대 {index} 미확인"
        for name in (cursor, unread):
            ctx.add_variable("디버그 모드", name, 0)
        b.boot(b.set(cursor, 0), b.set(unread, 0))
        b.display(SCENE, f"문자 상대 {index}", b.set(cursor, 1), b.set(unread, 0),
            b.block("repeat_basic", b.size(IDS), None, bodies=([b.guard(b.both(b.state(MUTATION, ""), in_bounds(cursor)), b.guard(
                b.both(b.compare(b.item(OWNERS, b.get(cursor)), "EQUAL", b.item("통신 연락처 ID", index)),
                       b.compare(b.item(READ, b.get(cursor)), "EQUAL", 0)),
                b.change(unread, 1))), b.change(cursor, 1)],)),
            b.write(b.join(b.item("통신 연락처 이름", index), b.join(" · ", b.get(unread)))))
