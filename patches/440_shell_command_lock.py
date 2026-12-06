"""Run one shell command at a time: keyboard Enter and the mobile input box share a command lock.

Root cause (found by edge K7, local EntryJS 4.0.22): the output lock (#43, 420) serialises
printing only. A command is the whole sequence "set 셸 입력줄 → echo → 셸 명령 실행 → clear
셸 입력줄 → prompt", and 셸 명령 실행 parses 셸 입력줄 into the shared globals 셸 명령 / 셸 인수
and keeps using them across prints. The mobile handlers (shell › screen, bg1 click) set
셸 입력줄 to the answer and then wait for the output lock in the echo; meanwhile the keyboard
handler finishes its own command and clears 셸 입력줄, so the mobile command runs on an empty
line ("mkdir x" is echoed, nothing is created). Two commands can also interleave on 셸 명령.

Fix (new variable 셸 명령 잠금, 0 = free):
- keyboard handler (shell › shell `keyboard`): waits until the command lock is free before it
  handles any key, so typed keys never edit 셸 입력줄 under a running mobile command (with the
  key queue, 430, they stay queued in order). The Enter (10) branch takes the lock in the same
  step as that wait and releases it after the prompt.
- mobile handlers: after the answer is read, wait for the lock and take it; release it after
  the prompt. The input-box gate (셸 모바일 입력 열림) is now released at the very end, so a
  second box cannot overwrite 셸 모바일 대답 while the first command waits or runs.
- shell scene start and boot reset the lock (threads of a previous visit are stopped by the
  scene change, as for the output lock).

Acquire is atomic: wait_until_true returns in the same executor step when the condition holds,
and the following set runs in that step (verified for the output lock, K5).
"""
from _communications import Blocks, TEMPLATES

ID = "shell-command-lock"
ISSUE = 44
TITLE = "Shell commands from the keyboard and the mobile input box run one at a time"

SCENE = "shell"
LOCK = "셸 명령 잠금"
GATE, ANSWER = "셸 모바일 입력 열림", "셸 모바일 대답"
WAIT_TEMPLATE = "jwdxrg4k"
MOBILE = ("screen", "bg1")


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


def apply(ctx):
    b = _Blocks(ctx)
    ctx.add_variable("셸 키 누락 수", LOCK, 0)
    template = ctx.find(WAIT_TEMPLATE, "wait_until_true")[0]
    gate_id, answer_id = ctx.variable(GATE)["id"], ctx.variable(ANSWER)["id"]

    def wait_free():
        return dict(template, id=ctx.new_id(), params=[b.compare(b.get(LOCK), "EQUAL", 0), None], statements=[])

    # Keyboard handler: [when keyboard, _if(active, [if_else(key = 10, [Enter...], [...])])].
    shell = ctx.object(SCENE, "shell")
    handlers = [t for t in shell.threads if t[0]["type"] == "when_message_cast"
                and t[0]["params"][1] == ctx.message_id("keyboard")]
    ctx.expect(len(handlers) == 1 and len(handlers[0]) == 2 and handlers[0][1]["type"] == "_if",
               "keyboard handler changed")
    handler = handlers[0]
    branch = handler[1]["statements"][0]
    ctx.expect(len(branch) == 1 and branch[0]["type"] == "if_else", "keyboard handler body changed")
    enter = branch[0]["statements"][0]
    ctx.expect([x["type"] for x in enter][-1:] == ["_if"] and any(
        x["type"] == "func_5o8w" for x in enter), "keyboard Enter branch changed")
    handler.insert(1, wait_free())
    enter.insert(0, b.set(LOCK, 1))
    enter.append(b.set(LOCK, 0))
    ctx.touch(shell, "command_lock", handler[0]["id"], "keyboard")

    # Mobile handlers: ask → set 대답 → set gate "" → _if(대답 ≠ "", command) → set 대답 "".
    for name in MOBILE:
        script = ctx.object(SCENE, name)
        clicks = [t for t in script.threads if t[0]["type"] == "when_object_click"]
        ctx.expect(len(clicks) == 1 and len(clicks[0]) == 2 and clicks[0][1]["type"] == "_if",
                   f"{name} mobile handler changed")
        body = clicks[0][1]["statements"][0]
        kinds = [x["type"] for x in body]
        ctx.expect(kinds == ["set_variable", "ask_and_wait", "set_variable", "set_variable", "_if", "set_variable"],
                   f"{name} mobile handler layout changed")
        opened, ask, read, release, run, clear = body
        ctx.expect(release["params"][0] == gate_id and read["params"][0] == answer_id
                   and clear["params"][0] == answer_id, f"{name} mobile handler variables changed")
        body[:] = [opened, ask, read, wait_free(), b.set(LOCK, 1), run, clear, b.set(LOCK, 0), release]
        ctx.touch(script, "command_lock", clicks[0][0]["id"], name)

    starts = [t for t in shell.threads if t[0]["type"] == "when_scene_start"]
    ctx.expect(len(starts) == 1, "shell scene start changed")
    starts[0].insert(1, b.set(LOCK, 0))
    b.boot(b.set(LOCK, 0))
