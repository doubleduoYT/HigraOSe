"""Serialize phone/tablet prompts and validate entry state after the modal returns."""
ID = "mobile-shell-modal-guard"
ISSUE = 8
TITLE = "Guard mobile shell answer lifecycle"


def apply(ctx):
    from ent_patch import iter_blocks

    guard = ctx.find("j3h2pcag", "boolean_and_or")[0]
    compare = ctx.find("9p4bt5cw", "boolean_basic_operator")[0]
    assignment = ctx.find("kao9qjhg", "set_variable")[0]
    condition = ctx.find("al8y", "_if")[0]
    readers = [block for block, _, _ in iter_blocks([guard]) if block["type"] == "get_variable"]
    ctx.expect(bool(readers), "shell variable reporter template missing")
    busy = ctx.add_variable("디버그 모드", "셸 모바일 입력 열림", "")["id"]
    captured = ctx.add_variable("디버그 모드", "셸 모바일 대답", "")["id"]
    line = ctx.variable("셸 입력줄")["id"]

    def read(key):
        block = ctx.clone(readers[0])
        block["params"][0] = key
        return block

    def literal(value):
        block = ctx.clone(assignment["params"][1])
        block["params"] = [value]
        return block

    def set_value(key, value):
        block = ctx.clone(assignment)
        block["params"][0:2] = [key, value]
        return block

    def test(key, operator):
        block = ctx.clone(compare)
        block["params"] = [read(key), operator, literal("")]
        return block

    def both(left, right):
        block = ctx.clone(guard)
        block["params"] = [left, "AND", right]
        return block

    ctx.insert("2j1yp7xq", [set_value(busy, literal("")), set_value(captured, literal(""))])
    for handler, ask_id in (("al8y", "c8nn"), ("4n15", "dxns")):
        block, _, _, script = ctx.find(handler, "_if")
        body = block["statements"][0]
        ctx.expect(len(body) >= 4 and body[0]["id"] == ask_id
                   and body[1]["type"] == "set_variable" and body[1]["params"][0] == line
                   and body[2]["type"] == "func_fcgm",
                   "expected mobile answer patch must be applied first")
        original = body[1]["params"][1]
        ctx.expect(original["type"] == "get_canvas_input_value", "expected answer reporter")
        block["params"][0] = both(block["params"][0], test(busy, "EQUAL"))
        echo = body[2]
        echo["params"][0] = read(captured)
        accepted = ctx.clone(condition)
        accepted["params"] = [both(ctx.clone(guard), test(captured, "NOT_EQUAL"))]
        accepted["statements"] = [[set_value(line, read(captured)), echo, *body[3:]]]
        # Unlock before dispatch, since a shell command can leave the scene.
        block["statements"] = [[set_value(busy, literal("1")), body[0],
                                set_value(captured, original), set_value(busy, literal("")),
                                accepted, set_value(captured, literal(""))]]
        ctx.touch(script, "guard_mobile_modal", handler)
