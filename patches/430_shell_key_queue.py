"""Deliver shell keys in order through a bounded queue instead of one shared variable.

Root cause (#42 input loss, traced in EntryJS 4.0.22 and reproduced in this project):
every key thread in shell › keyb sets the global `키보드 입력` and then casts `keyboard` with
message_cast_wait. Entry does not drop a signal: raiseEvent starts a new executor for each
cast. But all key threads that fire before the same engine tick run in that tick: each one
overwrites `키보드 입력` before any `keyboard` handler reads it, and every handler then reads
the last value. Typing "abcdefgh" with no delay yields "adddhhhh": the count is kept, the
values of earlier keys in the tick are replaced by the last one. Keys 15 ms apart (less than
one 60 fps frame) collide only when two land in one tick, which is why the loss is intermittent.

Fix: each key thread appends its value(s) to `셸 키 대기열` (at most 64 pending; extra keys are
counted in `셸 키 누락 수`) instead of setting the variable and waiting. One consumer thread per
shell visit, started with the existing `start_kbd` signal, takes the first value, sets
`키보드 입력`, casts `keyboard` and waits for the handler, then takes the next. Enter (10, 13)
and Backspace (8, 127) keep their two values in order. The shell scene start empties the queue.
The handler, its guard (셸 활성화 / 타자기 모드) and func_fcgm are unchanged.
"""
from _communications import Blocks, TEMPLATES


class _Blocks(Blocks):
    """A listed template may be gone by this stage: fall back to the first block of that type."""

    def block(self, kind, *params, bodies=()):
        from ent_patch import iter_blocks

        if kind not in self.templates and TEMPLATES.get(kind):
            def find(test):
                return [x for script in self.ctx.scripts for thread in script.threads
                        for x, _, _ in iter_blocks(thread) if test(x)]
            if not find(lambda x: x["id"] == TEMPLATES[kind]):
                found = find(lambda x: x["type"] == kind)
                self.ctx.expect(bool(found), f"{kind} template missing")
                self.templates[kind] = found[0]
        return super().block(kind, *params, bodies=bodies)

ID = "shell-key-queue"
ISSUE = 42
TITLE = "Shell keys go through an ordered bounded queue"

SCENE, KEYB, SHELL = "shell", "keyb", "shell"
INPUT, SIGNAL, START = "키보드 입력", "keyboard", "start_kbd"
QUEUE, DROPPED, BOUND = "셸 키 대기열", "셸 키 누락 수", 64
WAIT_TEMPLATE = "jwdxrg4k"
SCENE_START_LOCK_RESET = "셸 출력 잠금"     # 420 inserts its reset first in the shell scene start


def apply(ctx):
    b = _Blocks(ctx)
    keyb = ctx.object(SCENE, KEYB)
    value_var = ctx.variable(INPUT)["id"]
    signal = ctx.message_id(SIGNAL)
    ctx.add_list("출력 버퍼", QUEUE, [])
    ctx.add_variable("셸 출력 i", DROPPED, 0)

    # Build the consumer first: its templates (message_cast_wait) are the key threads' casts.
    template = ctx.find(WAIT_TEMPLATE, "wait_until_true")[0]
    wait = dict(template, id=ctx.new_id(), params=[b.compare(b.size(QUEUE), "GREATER", 0), None], statements=[])
    consumer = [b.block("when_message_cast", None, ctx.message_id(START)),
                b.block("repeat_inf", None, None, bodies=([
                    wait, b.set(INPUT, b.item(QUEUE, 1)), b.delete(QUEUE, 1),
                    b.block("message_cast_wait", signal, None)],))]

    def push(value):
        return b.choose(b.compare(b.size(QUEUE), "LESS", BOUND),
                        [b.block("add_value_to_list", value, b.var(QUEUE), None)], [b.change(DROPPED, 1)])

    def is_set(block):
        return block["type"] == "set_variable" and block["params"][0] == value_var

    def is_cast(block):
        return block["type"] == "message_cast_wait" and block["params"][0] == signal

    converted = 0
    for thread in keyb.threads:
        if thread[0]["type"] != "when_some_key_pressed":
            continue
        body = thread[1:]
        if len(body) == 1 and body[0]["type"] == "if_else" and not any(is_set(x) for st in body[0]["statements"] for x in st):
            continue                                    # Caps Lock toggle: no key value
        new = []
        i = 0
        while i < len(body):
            block = body[i]
            nxt = body[i + 1] if i + 1 < len(body) else None
            ctx.expect(nxt is not None and is_cast(nxt), "keyb thread layout changed")
            if is_set(block):
                new.append(push(block["params"][1]))
            else:
                ctx.expect(block["type"] == "if_else" and all(
                    len(st) == 1 and is_set(st[0]) for st in block["statements"]), "keyb symbol thread changed")
                block["statements"] = [[push(st[0]["params"][1])] for st in block["statements"]]
                new.append(block)
            i += 2
        thread[1:] = new
        converted += 1
        ctx.touch(keyb, "key_queue", thread[0]["id"])
    ctx.expect(converted == 52, f"expected 52 key threads, found {converted}")

    ctx.add_thread(keyb, consumer)

    shell = ctx.object(SCENE, SHELL)
    starts = [t for t in shell.threads if t[0]["type"] == "when_scene_start"]
    ctx.expect(len(starts) == 1, "shell scene start changed")
    casts = [x for x in starts[0] if x["type"] == "message_cast" and x["params"][0] == ctx.message_id(START)]
    ctx.expect(len(casts) == 1, "shell scene start no longer casts start_kbd once")
    ctx.insert(casts[0]["id"], [b.clear_list(QUEUE), b.set(DROPPED, 0)], after=False)
    b.boot(b.clear_list(QUEUE), b.set(DROPPED, 0))
