"""Do not silently drop a composed message while another list mutation runs.

Found by integration/entryjs-edge.mjs M3b/M3d: a scan (이전/다음/open) holds
"문자 갱신 중" for ~1.6-2 s over 100 rows, and the 작성 thread's transaction
guard is skipped if the user submits during that time. The message is lost
without feedback. The fix waits for the lock in the same thread, then rechecks
the existing conversation-generation guard, so stale replies are still refused.
"""
from _communications import Blocks

ID = "messages-submit-waits-for-lock"
ISSUE = 23
TITLE = "Compose waits for the message lock"

SCENE, BUTTON, MUTATION = "mesg", "문자 작성 버튼", "문자 갱신 중"
WAIT_TEMPLATE = "jwdxrg4k"


def apply(ctx):
    b = Blocks(ctx)
    button = ctx.object(SCENE, BUTTON)
    threads = [t for t in button.threads if any(x["type"] == "_if" for x in t)]
    ctx.expect(len(threads) == 1, "compose thread changed")
    body = threads[0][1]["statements"][0]
    kinds = [x["type"] for x in body]
    ctx.expect(kinds[:6] == ["set_variable", "set_variable", "set_variable", "ask_and_wait",
                             "set_variable", "_if"], f"compose layout changed: {kinds}")
    ctx.expect(body[4]["params"][1].get("type") == "get_canvas_input_value", "compose answer capture changed")
    template = ctx.find(WAIT_TEMPLATE, "wait_until_true")[0]
    wait = dict(template, id=ctx.new_id(), params=[b.state(MUTATION, ""), None], statements=[])
    ctx.insert(body[5]["id"], [wait], after=False)
