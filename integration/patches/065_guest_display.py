"""Keep the existing Guest branch for an empty or single-space display name."""
ID = "guest-display"
ISSUE = 19
TITLE = "Guest display fallback"


def apply(ctx):
    comparison, _, _, script = ctx.find("9p4bt5cw", "boolean_basic_operator")
    ctx.expect(script.label.startswith("welcome › "), "unexpected display object")
    nickname, operator, whitespace = comparison["params"]
    ctx.expect(nickname["type"] == "get_nickname" and whitespace["type"] == "text"
               and whitespace["params"] == [" "] and operator == "EQUAL", "unexpected greeting condition")
    empty = ctx.clone(comparison)
    empty["params"][2]["params"] = [""]
    condition = ctx.clone(ctx.find("j3h2pcag", "boolean_and_or")[0])
    condition["params"] = [comparison, "OR", empty]
    ctx.replace_expr(comparison["id"], condition)
