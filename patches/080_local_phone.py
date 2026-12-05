"""Prepare native Entry scene state while retaining the existing navigation."""
ID = "local-phone-scene"
ISSUE = 22
TITLE = "Bind local phone state to Entry scene entry and exit"


def apply(ctx):
    contacts = ctx.variable("통신 가상 연락처")
    ctx.expect(contacts["variableType"] == "list" and not contacts.get("isCloud")
               and not contacts.get("isRealTime"), "fictional contact list is not local")
    enter = ctx.object("call", "opclAnim1")
    back = ctx.object("call", "backButton1")
    events = [thread[0] for thread in enter.threads
              if thread and thread[0]["type"] == "when_scene_start"]
    jumps = [block for thread in back.threads for block in thread if block["type"] == "start_scene"]
    ctx.expect(bool(events) and len(jumps) == 1, "existing navigation skeleton changed")
    template = ctx.find("kao9qjhg", "set_variable")[0]
    ctx.expect(len(template["params"]) >= 2 and template["params"][1]["type"] == "text",
               "Entry assignment template changed")
    variables = [ctx.add_variable("디버그 모드", f"통화 {label}", "")
                 for label in ("상대 ID", "키패드", "연결 상태")]

    def reset():
        blocks = []
        for record in variables:
            block = ctx.clone(template)
            block["params"][0] = record["id"]
            block["params"][1]["params"] = [""]
            blocks.append(block)
        return blocks

    event = ctx.clone(events[0])
    event["statements"] = []
    enter.threads.append([event, *reset()])
    ctx.touch(enter, "scene_state_init", event["id"])
    ctx.insert(jumps[0]["id"], reset(), after=False)
