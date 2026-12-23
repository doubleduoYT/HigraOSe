"""Normalize Entry VFS paths and preserve the three aligned filesystem lists."""
from _communications import Blocks

ID = "vfs-paths"
ISSUE = 11
TITLE = "Normalize Entry VFS paths and update existing files in place"

TARGET, CURRENT, HOME = "셸 대상 경로", "셸 현재 경로", "셸 홈"
SOURCE, CURSOR, PART, BAD = "셸 경로 원문", "셸 경로 위치", "셸 경로 조각", "셸 경로 무효"
FOUND = "셸 찾은 번호"
PATHS, KINDS, CONTENTS = "셸 FS 경로", "셸 FS 종류", "셸 FS 내용"
INVALID = "/\u0000/\u0000"


def apply(ctx):
    for name, initial in ((SOURCE, ""), (CURSOR, 0), (PART, ""), (BAD, 0)):
        ctx.add_variable("디버그 모드", name, initial)
    b = Blocks(ctx)
    param = ctx.find("1ame75cf", "stringParam_tde5")[0]
    resolver = ctx.function("jdsg")
    root = resolver.threads[0][0]
    ctx.expect(root["id"] == "81om7sku" and root["type"] == "function_create",
               "path resolver schema changed")

    def char(value, index):
        template = ctx.clone(ctx.find("8pkexor0", "char_at")[0])
        template["params"] = [None, b.atom(value), None, b.atom(index), None]
        return template

    def substring(start, end):
        return b.block("substring", None, b.get(SOURCE), None, b.atom(start), None, b.atom(end), None)

    def unresolved():
        return b.set(BAD, 1)

    def consume_component():
        # A file or missing path may be a final operand, never a parent.
        rest = substring(b.calc(b.get(CURSOR), "PLUS", 1), b.length(b.get(SOURCE)))
        meaningful = b.block("replace_string", None, rest, None, b.text("/"), None, b.text(""), None)
        return b.choose(b.state(PART, ".."),
            [b.block_alias("envi", b.get(TARGET)), b.set(TARGET, b.get("셸 부모 경로"))],
            [b.guard(b.both(b.compare(b.get(PART), "NOT_EQUAL", ""), b.compare(b.get(PART), "NOT_EQUAL", ".")),
                b.choose(b.state(TARGET, "/"),
                    [b.set(TARGET, b.join("/", b.get(PART)))],
                    [b.set(TARGET, b.join(b.get(TARGET), b.join("/", b.get(PART))))]),
                b.guard(b.compare(b.get(CURSOR), "LESS", b.length(b.get(SOURCE))),
                    b.guard(b.compare(b.length(meaningful), "GREATER", 0),
                        b.block_alias("ytu9", b.get(TARGET)),
                        b.choose(b.state(FOUND, 0), [unresolved()],
                            [b.guard(b.compare(b.item(KINDS, b.get(FOUND)), "NOT_EQUAL", "d"),
                                     unresolved())]))) )])

    root["statements"][0] = [
        b.set(SOURCE, b.join(ctx.clone(param), "/")), b.set(PART, ""), b.set(BAD, 0),
        b.set(CURSOR, 1), b.set(TARGET, b.get(CURRENT)),
        b.guard(b.compare(char(b.get(SOURCE), 1), "EQUAL", "/"),
                b.guard(b.compare(b.length(b.get(SOURCE)), "GREATER", 1), b.set(TARGET, "/"))),
        b.guard(b.compare(char(b.get(SOURCE), 1), "EQUAL", "~"),
                b.guard(b.compare(char(b.get(SOURCE), 2), "EQUAL", "/"),
                        b.set(TARGET, b.get(HOME)), b.set(CURSOR, 2))),
        b.block("repeat_basic", b.length(b.get(SOURCE)), None, bodies=([
            b.guard(b.both(b.state(BAD, 0), b.compare(b.get(CURSOR), "LESS_OR_EQUAL", b.length(b.get(SOURCE)))),
                b.choose(b.compare(char(b.get(SOURCE), b.get(CURSOR)), "EQUAL", "/"),
                    [consume_component(), b.set(PART, "")],
                    [b.set(PART, b.join(b.get(PART), char(b.get(SOURCE), b.get(CURSOR))))])),
            b.change(CURSOR, 1)],)),
        b.guard(b.state(BAD, 1), b.set(TARGET, INVALID)),
        b.set(SOURCE, ""), b.set(PART, ""), b.set(CURSOR, 0),
    ]
    ctx.touch(resolver, "normalize_path", root["id"])

    for anchor, end in (("k5a5srl4", "35cmsnv2"), ("xstemg23", "b49xj31m")):
        _, siblings, start, script = ctx.find(anchor, "remove_value_from_list")
        ctx.expect(siblings[start + 5]["id"] == end, "write/append layout changed")
        siblings[start:start + 6] = [b.update(CONTENTS, b.get(FOUND), b.get("셸 임시2"))]
        ctx.touch(script, "overwrite_in_place", anchor)

    # Entry evaluates the OR reporters eagerly. Do not read list index 0.
    for block_id in ("7knmmdbv", "mm0te1kz", "08egnegh", "8d3ykz6a"):
        branch, _, _, script = ctx.find(block_id, "if_else")
        cond = branch["params"][0]
        ctx.expect(cond["type"] == "boolean_and_or" and cond["params"][1] == "OR",
                   "parent validation layout changed")
        left, _, right = cond["params"]
        error, success = branch["statements"]
        branch["params"][0] = left
        branch["statements"][1] = [b.choose(right, [ctx.clone(item) for item in error], success)]
        ctx.touch(script, "guard_missing_parent", block_id)

    # Stop all lookups on a corrupt parallel list instead of enabling mutation.
    loop, group, index, function = ctx.find("9wwjj7uj", "repeat_basic")
    aligned = b.both(b.compare(b.size(PATHS), "EQUAL", b.size(KINDS)),
                     b.compare(b.size(PATHS), "EQUAL", b.size(CONTENTS)))
    group[index] = b.guard(aligned, loop)
    ctx.touch(function, "guard_parallel_lists", loop["id"])
