"""Count arrivals dropped by the 100-entry pending bound and show the count.

320 keeps at most 100 pending local arrivals and silently ignores the rest
(EDGE M2). The bound is kept; an ignored arrival now increments a local
session counter, and the title shows "문자 · 놓친 메시지 N건" while it is
non-zero. Tapping the title dismisses it; a fresh boot resets it.
"""
from _communications import Blocks

ID = "messages-overflow-notice"
ISSUE = 23
TITLE = "Show the number of arrivals dropped by the pending bound"

SCENE, HOST = "mesg", "문자 제목"
PENDING, DROPPED = "문자 도착 대기", "문자 누락 수"


def apply(ctx):
    ctx.add_variable("디버그 모드", DROPPED, 0)
    b = Blocks(ctx)
    host = ctx.object(SCENE, HOST)
    arrival = ctx.message_id("문자 도착")
    threads = [t for t in host.threads
               if t[0]["type"] == "when_message_cast" and t[0]["params"][1] == arrival]
    ctx.expect(len(threads) == 1, "arrival receiver changed")
    thread = threads[0]
    ctx.expect(len(thread) == 2 and thread[1]["type"] == "_if", "arrival receiver layout changed")
    bound = thread[1]
    cond = bound["params"][0]
    ctx.expect(cond["type"] == "boolean_basic_operator" and cond["params"][1] == "LESS"
               and cond["params"][0]["params"][0] == b.var(PENDING)
               and cond["params"][2]["params"] == ["100"], "pending bound changed")
    thread[1] = b.choose(cond, list(bound["statements"][0]), [b.change(DROPPED, 1)])
    ctx.touch(host, "overflow_count", thread[1]["id"])

    b.display(SCENE, HOST, b.choose(b.compare(b.get(DROPPED), "GREATER", 0),
        [b.write(b.join("문자 · 놓친 메시지 ", b.join(b.get(DROPPED), "건")))],
        [b.write("문자")]))
    b.click(SCENE, HOST, b.set(DROPPED, 0))
    b.boot(b.set(DROPPED, 0))
