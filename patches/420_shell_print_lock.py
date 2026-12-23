"""Serialize the shell's character printer so concurrent calls cannot crash the project.

Found by integration/entryjs-edge.mjs K1/K3 with real Playwright keyboard events:
func_fcgm prints one character per frame using the global loop index 셸 출력 i and the
global 셸 문자. When Enter (or another key echo) calls it while an earlier call is still
printing (the start banner, or a command's output), the second call resets the shared
index; the first call's next char_at reads past its string, Entry raises a runtime error
and the whole project stops (Entry.engine.state = "stop").

The fix adds one lock variable. func_fcgm waits until the lock is free, takes it in the
same frame (Entry runs blocks until one yields), prints, and releases it after its
existing final signal. The shell scene start clears the lock, because a scene change
stops a printing thread without releasing it; func_fcgm is only called in the shell scene.
No existing block is removed or reordered.
"""
from _communications import Blocks

ID = "shell-print-lock"
ISSUE = 42
TITLE = "Serialize the shell character printer"

FUNCTION, LOCK, INDEX = "fcgm", "셸 출력 잠금", "셸 출력 i"
FIRST, LAST = "x885cbef", "59d3t3lb"          # set 셸 출력 i 1 / final message_cast
SCENE, OBJECT, START = "shell", "shell", "mh132bx6"
WAIT_TEMPLATE = "jwdxrg4k"


def apply(ctx):
    from ent_patch import iter_blocks

    body = ctx.function(FUNCTION)
    ctx.expect(len(body.threads) == 1, "func_fcgm layout changed")
    head = body.threads[0][0]
    ctx.expect(head["type"] == "function_create", "func_fcgm layout changed")
    top = head["statements"][0]
    first = ctx.find(FIRST, "set_variable")
    ctx.expect(first[0]["params"][0] == ctx.variable(INDEX)["id"] and first[1] is top and first[2] == 0,
               "func_fcgm no longer starts by resetting 셸 출력 i")
    ctx.expect(top[-1]["id"] == LAST and top[-1]["type"] == "message_cast",
               "func_fcgm no longer ends with its final signal")
    for script in ctx.scripts:
        for thread in script.threads:
            for block, _, _ in iter_blocks(thread):
                if block["type"] == "func_fcgm":
                    ctx.expect(script.key == "content" or script.owner["scene"] == ctx.scene_id(SCENE),
                               "func_fcgm is called outside the shell scene")
    start = ctx.object(SCENE, OBJECT)
    hat = ctx.find(START, "when_scene_start")
    ctx.expect(hat[3] is start, "shell scene start thread changed")

    ctx.add_variable(INDEX, LOCK, 0)
    b = Blocks(ctx)
    template = ctx.find(WAIT_TEMPLATE, "wait_until_true")[0]
    wait = dict(template, id=ctx.new_id(),
                params=[b.compare(b.get(LOCK), "EQUAL", 0), None], statements=[])
    ctx.insert(FIRST, [wait, b.set(LOCK, 1)], after=False)
    ctx.insert(LAST, [b.set(LOCK, 0)], after=True)
    ctx.insert(START, [b.set(LOCK, 0)], after=True)
