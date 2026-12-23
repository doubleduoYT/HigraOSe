"""Let Back wait for an in-progress call finish before leaving the call scene.

Found by integration/entryjs-edge.mjs P5/P5b: when 종료 and Back fire in the same
frame, the 종료 thread yields inside finish() (stop ringtone / resume music
message_cast_wait), the Back thread sees "finishing", skips end() and changes
scene, which stops the 종료 thread. 전화 상태 then stays "finishing" and music
paused by the call is never resumed. The fix waits on the existing Back thread
until the single owner of finish() completes; it adds no state.
"""
from _communications import Blocks

ID = "phone-back-after-finish"
ISSUE = 22
TITLE = "Back waits for an in-progress call finish"

SCENE, BACK, STATE = "call", "backButton1", "전화 상태"
WAIT_TEMPLATE = "jwdxrg4k"


def apply(ctx):
    b = Blocks(ctx)
    back = ctx.object(SCENE, BACK)
    threads = [t for t in back.threads if any(x["type"] == "start_scene" for x in t)]
    ctx.expect(len(threads) == 1, "existing Back navigation changed")
    thread = threads[0]
    jump = next(i for i, x in enumerate(thread) if x["type"] == "start_scene")
    # phone-logic inserts [end() x3 guards, set keys, stop ring] before the jump.
    first = thread[jump - 5]
    cond = first["params"][0] if first["type"] == "_if" else None
    ctx.expect(cond is not None and cond.get("type") == "boolean_basic_operator"
               and cond["params"][0].get("params", [None])[0] == b.var(STATE)
               and cond["params"][2].get("params") == ["incoming"],
               "phone-logic Back reset layout changed")
    template = ctx.find(WAIT_TEMPLATE, "wait_until_true")[0]
    wait = dict(template, id=ctx.new_id(),
                params=[b.compare(b.get(STATE), "NOT_EQUAL", "finishing"), None], statements=[])
    ctx.insert(first["id"], [wait], after=False)
