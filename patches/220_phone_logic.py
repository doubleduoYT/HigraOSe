"""Wire native call transitions, timeout, keypad and bounded history."""
from _communications import Blocks, install_reset

ID = "phone-logic"
ISSUE = 22
TITLE = "Native local call transitions"

STATE, PEER, DIRECTION = "전화 상태", "전화 상대", "전화 방향"
START, KEYS, FEEDBACK = "전화 시작 시각", "전화 키패드", "전화 안내"
PEER_NAME, RING_AT = "전화 상대 표시 이름", "전화 다음 벨소리 시각"
HISTORY = ("전화 기록 상대", "전화 기록 방향", "전화 기록 결과", "전화 기록 시간")
SCENE, HOST = "call", "전화 제목"


def apply(ctx):
    ctx.add_variable("디버그 모드", FEEDBACK, "")
    ctx.add_variable("디버그 모드", PEER_NAME, "")
    ctx.add_variable("디버그 모드", RING_AT, 0)
    b = Blocks(ctx)
    ringtone = ctx.object(SCENE, HOST).owner["sprite"]["sounds"][0]["id"]
    stop_ring = ctx.add_message("전화 벨소리 정지")
    pause = ctx.message_id("음악 일시정지")
    resume = ctx.message_id("음악 재생")
    resume_needed = "전화 음악 재개"
    b.receive(SCENE, HOST, "전화 벨소리 정지",
              b.block("sound_silent_all", "thisOnly", None), b.set(RING_AT, 0))

    def reset():
        return [b.set(STATE, "idle"), b.set(PEER, ""), b.set(DIRECTION, ""), b.set(START, 0), b.set(PEER_NAME, "")]

    def begin(direction, index):
        return [b.set(PEER, b.item("통신 연락처 ID", index)),
                b.set(PEER_NAME, b.item("통신 연락처 이름", index)), b.set(DIRECTION, direction),
                b.set(START, b.clock()), b.set(KEYS, ""), b.set(FEEDBACK, ""),
                b.set(STATE, direction), b.set(resume_needed, 0),
                b.guard(b.state("음악 상태", "playing"),
                        b.set(resume_needed, 1), b.block("message_cast_wait", pause, None))]

    def elapsed():
        return b.calc(b.clock(), "MINUS", b.get(START))

    def finish(result, *, connected=False):
        outcomes = {"declined": "거절", "cancelled": "발신 취소", "ended": "통화 종료",
                    "no_answer": "응답 없음", "missed": "부재중"}
        values = [b.get(PEER), b.get(DIRECTION), outcomes[result], elapsed() if connected else 0]
        return [b.set(STATE, "finishing"), *[b.append(name, value) for name, value in zip(HISTORY, values, strict=True)],
                b.guard(b.compare(b.size(HISTORY[0]), "GREATER", 20),
                        *[b.delete(name, 1) for name in HISTORY]),
                b.block("message_cast_wait", stop_ring, None),
                b.guard(b.both(b.state(resume_needed, 1), b.state("음악 상태", "paused")),
                        b.block("message_cast_wait", resume, None)),
                b.set(resume_needed, 0), b.set(FEEDBACK, outcomes[result]), *reset()]

    def end():
        return [b.guard(b.state(STATE, "incoming"), *finish("declined")),
                b.guard(b.state(STATE, "outgoing"), *finish("cancelled")),
                b.guard(b.state(STATE, "connected"), *finish("ended", connected=True))]

    def connect(expected):
        return b.guard(b.state(STATE, expected), b.set(START, b.clock()),
                       b.set(STATE, "connected"))

    for key in "1234567890":
        b.click(SCENE, f"전화 키 {key}", b.guard(
            b.both(b.state(STATE, "idle"), b.compare(b.length(b.get(KEYS)), "LESS", 12)),
            b.set(KEYS, b.join(b.get(KEYS), key)), b.set(FEEDBACK, "")))
    b.click(SCENE, "전화 키 ×", b.guard(b.state(STATE, "idle"), b.set(KEYS, ""), b.set(FEEDBACK, "")))
    b.click(SCENE, "전화 키 ⌫", b.guard(b.state(STATE, "idle"),
        b.choose(b.compare(b.length(b.get(KEYS)), "GREATER", 1),
                 [b.set(KEYS, b.block("substring", None, b.get(KEYS), None, b.number(1), None,
                                      b.calc(b.length(b.get(KEYS)), "MINUS", 1), None))],
                 [b.set(KEYS, "")]), b.set(FEEDBACK, "")))

    def dial_match(index):
        return b.compare(b.get(KEYS), "EQUAL", b.item("통신 연락처 번호", index))

    for index in (1, 2):
        b.start(SCENE, f"전화 상대 {index}", b.write(b.join(b.item("통신 연락처 이름", index),
                                                         b.join(" ", b.item("통신 연락처 번호", index)))))
        b.click(SCENE, f"전화 상대 {index}",
                b.guard(b.state(STATE, "idle"), b.set(KEYS, b.item("통신 연락처 번호", index))))
    b.click(SCENE, "전화 발신 버튼", b.guard(b.state(STATE, "idle"),
        b.choose(b.compare(b.length(b.get(KEYS)), "EQUAL", 3),
                 [b.choose(dial_match(1), begin("outgoing", 1),
                           [b.choose(dial_match(2), begin("outgoing", 2), [b.set(FEEDBACK, "없는 번호")])])],
                 [b.set(FEEDBACK, "없는 번호")])))
    b.click(SCENE, "전화 수신 버튼", b.block("message_cast", ctx.message_id("전화 수신"), None))
    b.receive(SCENE, HOST, "전화 수신", b.guard(b.state(STATE, "idle"), *begin("incoming", 1)))
    b.receive(SCENE, HOST, "전화 상대 수락", connect("outgoing"))
    b.receive(SCENE, HOST, "전화 종료", *end())
    b.click(SCENE, "전화 받기 버튼", connect("incoming"))
    b.click(SCENE, "전화 종료 버튼", *end())
    b.boot(*reset(), b.set(KEYS, ""), b.set(FEEDBACK, ""), b.set(RING_AT, 0), b.set(resume_needed, 0), *[b.clear_list(col) for col in HISTORY])
    b.start(SCENE, HOST, *reset(), b.set(KEYS, ""), b.set(FEEDBACK, ""))
    b.display(SCENE, HOST,
        b.choose(b.state(STATE, "incoming"),
                 [b.guard(b.compare(b.clock(), "GREATER_OR_EQUAL", b.get(RING_AT)),
                          b.set(RING_AT, b.calc(b.clock(), "PLUS", 4)),
                          b.block("sound_something_with_block", b.block("get_sounds", ringtone), None))],
                 [b.guard(b.compare(b.get(RING_AT), "GREATER", 0),
                          b.block("sound_silent_all", "thisOnly", None), b.set(RING_AT, 0))]))
    install_reset(ctx, [], SCENE, "backButton1", [*end(), b.set(KEYS, ""),
                                                   b.block("message_cast_wait", stop_ring, None)])
    b.display(SCENE, "전화 상태 표시",
        b.guard(b.both(b.state(STATE, "outgoing"), b.compare(elapsed(), "GREATER_OR_EQUAL", 30)),
                *finish("no_answer")),
        b.guard(b.both(b.state(STATE, "incoming"), b.compare(elapsed(), "GREATER_OR_EQUAL", 30)),
                *finish("missed")),
        b.guard(b.both(b.state(STATE, "outgoing"),
                       b.both(b.compare(b.get(PEER), "EQUAL", b.item("통신 연락처 ID", 1)),
                              b.compare(elapsed(), "GREATER_OR_EQUAL", 3))),
                connect("outgoing")),
        b.choose(b.state(STATE, "idle"), [b.write(b.join(b.get(KEYS), b.join("  ", b.get(FEEDBACK))))],
            [b.choose(b.state(STATE, "connected"),
                [b.write(b.join("통화 중 · ", b.join(b.get(PEER_NAME), b.join(" · ", b.seconds(elapsed())))))],
                [b.choose(b.state(STATE, "incoming"), [b.write(b.join("가상 수신 · ", b.get(PEER_NAME)))], [b.write(b.join("발신 중 · ", b.get(PEER_NAME)))])])]))
    def latest(column):
        return b.item(column, b.size(HISTORY[0]))

    b.display(SCENE, "전화 최근 표시",
        b.choose(b.both(b.compare(b.get(STATE), "NOT_EQUAL", "finishing"),
                        b.compare(b.size(HISTORY[0]), "GREATER", 0)),
            [b.choose(b.compare(latest(HISTORY[0]), "EQUAL", b.item("통신 연락처 ID", 1)),
                [b.write(b.join(b.item("통신 연락처 이름", 1),
                           b.join(" · ", b.join(latest(HISTORY[2]), b.join(" · ", b.seconds(latest(HISTORY[3])))))))],
                [b.write(b.join(b.item("통신 연락처 이름", 2),
                           b.join(" · ", b.join(latest(HISTORY[2]), b.join(" · ", b.seconds(latest(HISTORY[3])))))))])],
            [b.write("최근 통화 없음")]))
