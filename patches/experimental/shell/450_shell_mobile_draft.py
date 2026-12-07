"""Preserve the unfinished keyboard line when a mobile shell command runs."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _communications import Blocks

ID = "shell-mobile-draft"
ISSUE = 44
TITLE = "Restore the unfinished keyboard line after a mobile command"

SCENE, LINE, DRAFT = "shell", "셸 입력줄", "셸 보관 입력줄"
LOCK = "셸 명령 잠금"


def apply(ctx):
    b = Blocks(ctx)
    ctx.add_variable(LINE, DRAFT, "")
    for name in ("screen", "bg1"):
        script = ctx.object(SCENE, name)
        handlers = [thread for thread in script.threads if thread[0]["type"] == "when_object_click"]
        ctx.expect(len(handlers) == 1 and len(handlers[0]) == 2, f"{name} click changed")
        body = handlers[0][1]["statements"][0]
        ctx.expect([x["type"] for x in body] == [
            "set_variable", "ask_and_wait", "set_variable", "wait_until_true", "set_variable",
            "_if", "set_variable", "set_variable", "set_variable",
        ] and all(body[i]["params"][0] == b.var(LOCK) for i in (4, 7)),
            f"{name} command lock layout changed")
        command = body[5]["statements"][0]
        ctx.expect([x["type"] for x in command] == [
            "set_variable", "func_fcgm", "set_variable", "func_fcgm", "func_5o8w", "set_variable", "_if",
        ] and command[0]["params"][0] == b.var(LINE), f"{name} command layout changed")
        finish = command[-1]["statements"][0]
        ctx.expect([x["type"] for x in finish] == ["func_4r2h"], f"{name} prompt layout changed")
        # Insert a line break before echoing the mobile command if there was a keyboard draft.
        # The normal shell prompt and its scene guard also govern when the draft is rendered.
        echo, newline = command[1], command[3]
        command[:0] = [
            b.set(DRAFT, b.get(LINE)),
            b.guard(b.compare(b.get(DRAFT), "NOT_EQUAL", ""), ctx.clone(newline)),
        ]
        restore_output = ctx.clone(echo)
        restore_output["params"][0] = b.get(DRAFT)
        finish.extend([
            b.set(LINE, b.get(DRAFT)),
            b.guard(b.compare(b.get(DRAFT), "NOT_EQUAL", ""), restore_output),
        ])
        body.insert(6, b.set(DRAFT, ""))
        ctx.touch(script, "preserve_mobile_draft", handlers[0][0]["id"], name)

    shell = ctx.object(SCENE, "shell")
    starts = [thread for thread in shell.threads if thread[0]["type"] == "when_scene_start"]
    ctx.expect(len(starts) == 1, "shell scene start changed")
    starts[0].insert(1, b.set(DRAFT, ""))
    ctx.touch(shell, "clear_mobile_draft_on_scene_start", starts[0][0]["id"])
    b.boot(b.set(DRAFT, ""))
