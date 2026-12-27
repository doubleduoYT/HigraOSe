"""창 UI: 열기·닫기 애니메이션을 창으로 이어지게 (사용자 요청 2026-12-27).

- 열기: home `opclAnim`이 아이콘에서 커질 때 무대 가운데(크기 500)가 아니라 **창 자리와 창 크기**(떠 있는 창:
  원점·500×배율, 전체 화면: 0,0,500)로 커진다. 끝나면 숨고 `창 열기 N`. `aniLastX/Y/Siz`는 창 안 좌표
  (0, 0, 500)으로 두어, 앱 안 열기 애니메이션(opclAnim3 등)이 창 자리에서 이어서 사라지게 한다.
  셸·전화·문자(home 아이콘 애니메이션)는 있던 스레드의 목표만 바꾸고, 설정·전원 아이콘은 새 `창 열기 애니 6/7`로.
- 닫기: 창 관리자가 창을 닫을 때 `창 닫기 애니 N`을 보낸다. `opclAnim`이 창 자리·창 크기에서 나타나 아이콘
  쪽으로 줄어들며 사라진다. 아이콘이 home에 없는 음악·HGAI는 창 가운데로 줄어든다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import APPS, FLOAT, VAR_TEMPLATE, Window, _num  # noqa: E402

ID = "v047-window-animation"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 열기·닫기 애니메이션"

OPEN_THREADS = {"openShell": 1, "openCall": 3, "openMesg": 4}
ICONS = {1: "shellIcon", 3: "callIcon", 4: "mesgIcon", 6: "moreIcon", 7: "powerIcon"}
STEPS = 10


def apply(ctx):
    from ent_patch import iter_blocks

    w = Window(ctx)
    w.ensure_state()
    b = w.b
    for name in ("창 애니 x", "창 애니 y", "창 애니 크기"):
        ctx.add_variable(VAR_TEMPLATE, name, 0)
    for a in APPS:
        ctx.add_message(f"창 닫기 애니 {a}")
    for a in (6, 7):
        ctx.add_message(f"창 열기 애니 {a}")
    anim = ctx.object("home", "opclAnim")
    msgs = {m["id"]: m["name"] for m in ctx.project["messages"]}
    vx, vy, vs = (ctx.variable(n)["id"] for n in ("창 애니 x", "창 애니 y", "창 애니 크기"))

    def target(a):
        fx, fy, k = FLOAT[a]
        return [b.set("창 애니 x", fx), b.set("창 애니 y", fy), b.set("창 애니 크기", _num(500 * k)),
                b.guard(b.state("창 모드", 1), b.set("창 애니 x", 0), b.set("창 애니 y", 0), b.set("창 애니 크기", 500))]

    def coord(obj, prop):
        return b.block("coordinate_object", None, obj, None, prop)

    def ease(tx, ty, ts, div):
        sx = lambda p: coord("self", p)  # noqa: E731
        return [b.block("move_x", b.calc(b.calc(tx, "MINUS", sx("x")), "DIVIDE", div), None),
                b.block("move_y", b.calc(b.calc(ty, "MINUS", sx("y")), "DIVIDE", div), None),
                b.block("change_scale_size", b.calc(b.calc(ts, "MINUS", sx("size")), "DIVIDE", div), None)]

    ani_last = lambda: [b.set("aniLastX", 0), b.set("aniLastY", 0), b.set("aniLastSiz", 500)]  # noqa: E731

    # 1) 있던 열기 스레드 (셸·전화·문자): 목표를 창으로
    done = set()
    for th in anim.threads:
        if not th or th[0]["type"] != "when_message_cast" or msgs.get(th[0]["params"][1]) not in OPEN_THREADS:
            continue
        a = OPEN_THREADS[msgs[th[0]["params"][1]]]
        n = 0
        for blk, _, _ in iter_blocks(th):
            if blk["type"] in ("move_x", "move_y", "change_scale_size"):
                inner = blk["params"][0]["params"][0]   # calc_basic(calc_basic(L, MINUS, self), DIVIDE, 5)
                lit = inner["params"][0]
                ctx.expect(lit.get("type") == "number" and inner["params"][1] == "MINUS", f"{msgs[th[0]['params'][1]]}: 모양이 다름")
                var = {"move_x": vx, "move_y": vy, "change_scale_size": vs}[blk["type"]]
                inner["params"][0] = b.block("get_variable", var, None)
                n += 1
        ctx.expect(n == 3, f"열기 애니메이션 이동 블록 {n}개")
        ani_ids = {ctx.variable(v)["id"] for v in ("aniLastX", "aniLastY", "aniLastSiz")}
        sets = [i for i, x in enumerate(th) if x["type"] == "set_variable" and x["params"][0] in ani_ids]
        ctx.expect(len(sets) == 3 and sets == list(range(sets[0], sets[0] + 3)), "aniLast 설정이 예상과 다름")
        th[sets[0]:sets[0] + 3] = ani_last()
        th[1:1] = [w.front()] + target(a)
        ctx.touch(anim, "replace", th[0]["id"], f"열기 애니메이션 목표 → 창 {a}")
        done.add(a)
    ctx.expect(done == {1, 3, 4}, f"열기 애니메이션 스레드: {done}")

    # 2) 설정·전원: 새 열기 애니메이션
    for a in (6, 7):
        icon = ctx.object("home", ICONS[a])
        iid = icon.owner["id"]
        th = ([b.block("when_message_cast", None, ctx.message_id(f"창 열기 애니 {a}")), w.front()] + target(a) +
              [b.block("change_effect_amount", "transparency", b.number(0), None),
               b.block("locate_xy", coord(iid, "x"), coord(iid, "y"), None),
               b.block("set_scale_size", coord(iid, "size"), None), b.block("show", None),
               b.block("repeat_basic", b.number(STEPS), None,
                       bodies=(ease(b.get("창 애니 x"), b.get("창 애니 y"), b.get("창 애니 크기"), 5),))]
              + ani_last() + [b.block("hide", None), w.cast("창 열기", a)])
        ctx.add_thread(anim, th)
        n = 0
        for t in icon.threads:
            for blk, lst, i in list(iter_blocks(t)):
                if blk["type"] == "message_cast" and blk["params"][0] == ctx.message_id(f"창 열기 {a}") and lst is not None:
                    k = next(j for j, x in enumerate(lst) if x is blk)
                    lst[k] = b.block("message_cast", ctx.message_id(f"창 열기 애니 {a}"), None)
                    n += 1
        ctx.expect(n == 1, f"{ICONS[a]}: 창 열기 {a} {n}개")
        ctx.touch(icon, "replace", iid, f"창 열기 {a} -> 창 열기 애니 {a}")

    # 3) 닫기 애니메이션
    for a in APPS:
        if a in ICONS:
            iid = ctx.object("home", ICONS[a]).owner["id"]
            tx, ty, ts = coord(iid, "x"), coord(iid, "y"), coord(iid, "size")
        else:
            tx, ty, ts = w.origin("x", a), w.origin("y", a), b.number(1)
        th = [b.block("when_message_cast", None, ctx.message_id(f"창 닫기 애니 {a}")), w.front(),
              b.block("change_effect_amount", "transparency", b.number(0), None),
              b.block("locate_xy", w.origin("x", a), w.origin("y", a), None),
              b.block("set_scale_size", b.calc(b.number(500), "MULTI", w.item("창 배율", a)), None),
              b.block("show", None),
              b.block("repeat_basic", b.number(STEPS), None,
                      bodies=(ease(tx, ty, ts, 3) + [b.block("add_effect_amount", "transparency", b.number(8), None)],)),
              b.block("hide", None), b.block("change_effect_amount", "transparency", b.number(0), None)]
        ctx.add_thread(anim, th)

    # 창 관리자: 닫을 때(창을 무대로 되돌린 뒤, 내용 숨기기 전) 닫기 애니메이션
    manager = ctx.object("home", "windowManager")
    hit = set()
    for th in manager.threads:
        if not th or th[0]["type"] != "when_message_cast":
            continue
        name = msgs.get(th[0]["params"][1], "")
        if not name.startswith("창 닫기 ") or name.startswith("창 닫기 애니"):
            continue
        a = int(name.rsplit(" ", 1)[1])
        guard = next(x for x in th if x["type"] == "_if")
        body = guard["statements"][0]
        ctx.expect(body and body[0]["type"] == "_if", "창 닫기 스레드 모양이 다름")
        body.insert(1, b.block("message_cast", ctx.message_id(f"창 닫기 애니 {a}"), None))
        hit.add(a)
    ctx.expect(hit == set(APPS), f"창 닫기 스레드: {sorted(hit)}")
    ctx.touch(manager, "append", manager.owner["id"], "창 닫기 애니 신호")
