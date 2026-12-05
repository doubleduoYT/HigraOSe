"""Remove only the unused list append from the boot animation."""
ID = "boot-scratch"
ISSUE = 14
TITLE = "Stop boot-only unused list growth"


def apply(ctx):
    block, _, _, script = ctx.find("hff91thq", "add_value_to_list")
    ctx.expect(script.label == "boot › (1)엔트리봇" and block["params"][1] == "0scv",
               "boot-only list append changed")
    ctx.remove(block["id"], "add_value_to_list")
