"""Message paging moves 문자 표시 행 once and stops at the nearest message.

Root cause (Codex UT3 pointer run, #23; traced in EntryJS 4.0.22): Entry runs one iteration of
`repeat_basic` per engine tick (the executor breaks when the loop body ends). messages-logic
(320) finds the previous message by scanning rows 1 → end and the next message by scanning
end → 1, setting 문자 표시 행 at every match. So 표시 행 walks through the conversation on screen
for one tick per stored row (about 1 s at 60 rows, 1.6 s at 100), with 문자 갱신 중 held: bubble
taps are ignored and the bubbles show older messages passing by. Opening a conversation (and
reopening it after 취소) walks the same way while it marks the rows read.

Fix (same results, rows and read marks unchanged):
- 이전 / 다음: start next to 표시 행 and walk outwards with a `while` loop that ends at the first
  row of the selected conversation (usually one tick); 표시 행 is set once.
- open / reopen: the full scan stays (it marks every row of the conversation read), but the
  last match is kept in 문자 탐색 기준 and 표시 행 is set once after the scan.
Rows are only indexed inside the loop body, where 1 ≤ 문자 탐색 행 ≤ rows holds (Entry
evaluates both sides of AND, so an index guard inside the condition would not help).
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from _ui import UIBlocks

ID = "messages-scan-once"
ISSUE = 23
TITLE = "Message paging stops at the nearest message"

SCENE = "mesg"
PEER, ROW, SCAN, BOUND = "문자 선택 상대", "문자 표시 행", "문자 탐색 행", "문자 탐색 기준"
IDS, OWNERS = "문자 ID", "문자 상대"
SELECT = "문자 선택 모드"
DRAWN = [f"문자 {side} 말풍선 {k} 행" for k in range(1, 5) for side in ("받은", "보낸")]


def _scans(ctx):
    """Every 320 scan: [set BOUND = ROW, set SCAN = start, repeat_basic(size) [...]] in mesg."""
    from ent_patch import iter_blocks

    row, scan, bound = (ctx.variable(n)["id"] for n in (ROW, SCAN, BOUND))
    found = []
    for script in ctx.scripts:
        if script.owner.get("scene") != ctx.scene_id(SCENE):
            continue
        for thread in script.threads:
            for block, parent, index in iter_blocks(thread):
                if block["type"] != "repeat_basic" or parent is None or index < 2:
                    continue
                first, second = parent[index - 2], parent[index - 1]
                if not (first["type"] == "set_variable" and first["params"][0] == bound
                        and second["type"] == "set_variable" and second["params"][0] == scan):
                    continue
                body = block["statements"][0]
                ctx.expect(len(body) == 2 and body[0]["type"] == "_if" and body[1]["type"] == "change_variable",
                           "messages-logic scan body changed")
                inner = body[0]["statements"][0]
                ctx.expect(len(inner) == 1 and inner[0]["type"] == "_if", "messages-logic scan match changed")
                matches = inner[0]["statements"][0]
                ctx.expect(matches[0]["type"] == "set_variable" and matches[0]["params"][0] == row,
                           "messages-logic scan no longer sets the row")
                step = body[1]["params"][1]
                found.append((script, parent, index, matches, step, len(matches) > 1))
    return found


def apply(ctx):
    b = UIBlocks(ctx)
    # Replace from the back so earlier indices in a shared statement list stay valid.
    scans = sorted(_scans(ctx), key=lambda item: item[2], reverse=True)
    # 이전 (step +1, no read mark), 다음 (step -1), and the open/reopen/delete refreshes (read marks).
    kinds = {"prev": 0, "next": 0, "open": 0}
    for script, parent, index, matches, step, marks in scans:
        value = str(step["params"][0]) if isinstance(step, dict) else str(step)
        if marks:
            kinds["open"] += 1
            matches[0] = b.set(BOUND, b.get(SCAN))
            parent.insert(index + 1, b.set(ROW, b.get(BOUND)))
            ctx.touch(script, "scan_once", parent[index]["id"], "open")
            continue
        backwards = value == "1"                            # 320 이전 scans 1 → end
        kinds["prev" if backwards else "next"] += 1
        owned = b.compare(b.item(OWNERS, b.get(SCAN)), "EQUAL", b.get(PEER))
        hit = [b.set(ROW, b.get(SCAN)), b.set(SCAN, 0)]
        if backwards:
            start = b.set(SCAN, b.calc(b.get(ROW), "MINUS", 1))
            body = [b.choose(owned, hit, [b.change(SCAN, -1)])]
        else:
            start = b.set(SCAN, b.calc(b.get(ROW), "PLUS", 1))
            body = [b.choose(b.compare(b.get(SCAN), "GREATER", b.size(IDS)), [b.set(SCAN, 0)],
                             [b.choose(owned, hit, [b.change(SCAN, 1)])])]
        loop = b.block("repeat_while_true", b.compare(b.get(SCAN), "GREATER", 0), "while", None, bodies=(body,))
        parent[index - 2:index + 1] = [start, loop]
        ctx.touch(script, "scan_once", loop["id"], "prev" if backwards else "next")
    ctx.expect(kinds == {"prev": 1, "next": 1, "open": 4}, f"messages-logic scans changed: {kinds}")
    _arrivals(ctx, b)


def _arrivals(ctx, b):
    """Storing a message (arrival or own send) must not move a tap or a selection to another row.

    320 accept: append → at more than 100 rows delete row 1 and 표시 행 − 1 → for the open
    conversation 표시 행 = last row. Found in review (Codex, #23): the trim shifts every row, so
    the rows the bubbles drew (350, 문자 받은/보낸 말풍선 k 행) move down with it; and the jump to the last
    row also ran in selection mode, so 삭제 after an arrival removed the newest message instead of
    the selected one. Now the drawn rows follow the trim (row 1 → 0: a tap on it is ignored), and
    표시 행 jumps only when nothing is selected (a selected row that was trimmed away ends the
    selection).
    """
    from ent_patch import iter_blocks

    row = ctx.variable(ROW)["id"]
    trims = jumps = 0
    for script in ctx.scripts:
        if script.owner.get("scene") != ctx.scene_id(SCENE):
            continue
        for thread in script.threads:
            for block, parent, index in list(iter_blocks(thread)):
                if block["type"] == "_if" and parent is not None:
                    body = block["statements"][0]
                    removes = [x for x in body if x["type"] == "remove_value_from_list"]
                    if len(removes) == 6 and body[-1]["type"] == "_if" and any(
                            x["type"] == "change_variable" and x["params"][0] == row
                            for x in body[-1]["statements"][0]):
                        body += [b.guard(b.compare(b.get(name), "GREATER", 0), b.change(name, -1))
                                 for name in DRAWN]
                        body.append(b.guard(b.both(b.state(SELECT, 1), b.compare(b.get(ROW), "LESS", 1)),
                                            b.set(SELECT, 0)))
                        trims += 1
                        ctx.touch(script, "scan_once", block["id"], "arrival trim")
                elif (block["type"] == "set_variable" and block["params"][0] == row and parent is not None
                      and isinstance(block["params"][1], dict)
                      and block["params"][1]["type"] == "length_of_list"
                      and index > 0 and parent[index - 1]["type"] == "change_value_list_index"):
                    parent[index] = b.guard(b.compare(b.get(SELECT), "NOT_EQUAL", 1), block)
                    jumps += 1
                    ctx.touch(script, "scan_once", block["id"], "arrival jump")
    ctx.expect(trims == 2 and jumps == 2, f"messages-logic accept changed: trims={trims} jumps={jumps}")
