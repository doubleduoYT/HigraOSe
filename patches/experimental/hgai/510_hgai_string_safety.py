"""Keep HGAI search ordering and text assembly independent of numeric coercion."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _communications import Blocks
from ent_patch import iter_blocks

ID = "hgai-string-safety"
ISSUE = 16
TITLE = "Compare HGAI search keys as text and preserve digits in answers"

SEARCHES = {
    "사용자 입력": ("원본 질문 ", 11),
    "V7_NORM": ("정규화 키 ", 7),
    "V7_CANON": ("의미 키 ", 7),
    "V7_DELVAR": ("오타 키 ", 46),
}
JOINS = {"V7_STREAM": 5, "V7_DELVAR": 1}


def apply(ctx):
    script = ctx.object("HGAI4", "HGAI2")
    blocks = Blocks(ctx)
    key_names = {blocks.var(name): name for name in SEARCHES}
    join_names = {blocks.var(name): name for name in JOINS}
    list_names = {var["id"]: var["name"] for var in ctx.project["variables"]}
    prefix_id, stream_id = blocks.var("V7_PREFIX"), blocks.var("V7_STREAM")
    compare_counts, join_counts = Counter(), Counter()
    display_joins = 0

    # Snapshot before editing so the newly inserted children are not visited.
    existing = [block for thread in script.threads for block, _, _ in iter_blocks(thread)]
    for block in existing:
        if block["type"] == "boolean_basic_operator":
            left, operator, right = block["params"]
            if not isinstance(left, dict) or left["type"] != "get_variable":
                continue
            name = key_names.get(left["params"][0])
            if name is None or not isinstance(right, dict):
                continue
            prefix, _ = SEARCHES[name]
            if right["type"] == "value_of_index_from_list":
                if not list_names.get(right["params"][1], "").startswith(prefix):
                    continue
                ctx.expect(operator in {"EQUAL", "LESS", "GREATER"}, "HGAI lookup operator changed")
            elif right["type"] != "text" or operator != "LESS_OR_EQUAL":
                continue
            # Entry converts numeric-looking operands before comparing. A
            # shared nonnumeric prefix preserves lexical order and equality.
            block["params"] = [blocks.join("key:", left), operator, blocks.join("key:", right)]
            ctx.touch(script, "compare_search_text", block["id"], name)
            compare_counts[name] += 1
        elif block["type"] == "calc_basic":
            left, operator, right = block["params"]
            if not all(isinstance(operand, dict) and operand["type"] == "get_variable"
                       for operand in (left, right)):
                continue
            if (left["params"][0], right["params"][0]) != (prefix_id, stream_id):
                continue
            ctx.expect(operator == "PLUS", "HGAI display assembly operator changed")
            block_id = block["id"]
            replacement = blocks.join(left, right)
            block.clear()
            block.update(replacement, id=block_id)
            ctx.touch(script, "join_display_text", block_id, "V7_STREAM")
            display_joins += 1
        elif block["type"] == "set_variable":
            name = join_names.get(block["params"][0])
            reporter = block["params"][1]
            if name is None or not isinstance(reporter, dict) or reporter["type"] != "calc_basic":
                continue
            left, operator, right = reporter["params"]
            ctx.expect(operator == "PLUS", "HGAI text assembly operator changed")
            block["params"][1] = blocks.join(left, right)
            ctx.touch(script, "join_text", block["id"], name)
            join_counts[name] += 1

    ctx.expect(compare_counts == {key: count for key, (_, count) in SEARCHES.items()},
               "HGAI text comparison layout changed")
    ctx.expect(join_counts == JOINS, "HGAI text assembly layout changed")
    ctx.expect(display_joins == 9, "HGAI display assembly layout changed")
