"""창 UI: 열기·닫기 애니메이션을 창으로 이어지게 (사용자 요청 2026-12-27).

- 열기: home `opclAnim`이 아이콘에서 커질 때 무대 가운데(크기 500)가 아니라 **창 자리와 창 크기**(떠 있는 창:
  원점·500×배율, 전체 화면: 0,0,500)로 커진다. 끝나면 숨고 `창 열기 N`. `aniLastX/Y/Siz`는 창 안 좌표
  (0, 0, 500)으로 두어, 앱 안 열기 애니메이션(opclAnim3 등)이 창 자리에서 이어서 사라지게 한다.
  셸·전화·문자(home 아이콘 애니메이션)는 있던 스레드의 목표만 바꾸고, 설정·전원 아이콘은 새 `창 열기 애니 6/7`로.
- 닫기: 창 관리자가 창을 닫을 때 `창 닫기 애니 N`을 보낸다. `opclAnim`이 창 자리·창 크기에서 나타나 아이콘
  쪽으로 줄어들며 사라진다. 아이콘이 home에 없는 음악·HGAI는 창 가운데로 줄어든다.
- 부드럽게(사용자 요청): 단계 수를 늘리고 감속을 완만하게, 투명도를 위치·크기와 함께 바꾼다. 열 때는 끝에 창
  자리·크기에 정확히 맞춘 뒤 창을 열고, 창이 다 그려질 때(`창 열림 = 1`, `창 관리 중 = 0`)까지 남아 있다가 서서히
  사라진다(창이 그려지는 사이 빈 화면이 보이지 않게).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import APPS, FLOAT, THEME, VAR_TEMPLATE, Window, _num  # noqa: E402

ID = "v047-window-animation"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 열기·닫기 애니메이션"

OPEN_THREADS = {"openShell": 1, "openCall": 3, "openMesg": 4}
ICONS = {1: "shellIcon", 3: "callIcon", 4: "mesgIcon", 6: "moreIcon", 7: "powerIcon"}
_A = THEME["animation"]  # theme.json
OPEN_STEPS, CLOSE_STEPS, OUT_STEPS = _A["open_steps"], _A["close_steps"], _A["out_steps"]  # 60fps에서 약 0.3·0.27·0.08초
EASE = _A["ease"]            # 남은 거리의 1/EASE씩 (감속). 18번이면 99% 넘게 다가간 뒤 정확히 맞춘다
OPEN_FADE = _A["open_fade"]  # 열 때 투명도 OPEN_FADE에서 0으로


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

    def target(a):
        fx, fy, k = FLOAT[a]
        return [b.set("창 애니 x", fx), b.set("창 애니 y", fy), b.set("창 애니 크기", _num(500 * k)),
                b.guard(w.full(a), b.set("창 애니 x", 0), b.set("창 애니 y", 0), b.set("창 애니 크기", 500))]  # 최대화도(617)

    def coord(obj, prop):
        return b.block("coordinate_object", None, obj, None, prop)

    def ease(tx, ty, ts, div):
        sx = lambda p: coord("self", p)  # noqa: E731
        return [b.block("move_x", b.calc(b.calc(tx, "MINUS", sx("x")), "DIVIDE", div), None),
                b.block("move_y", b.calc(b.calc(ty, "MINUS", sx("y")), "DIVIDE", div), None),
                b.block("change_scale_size", b.calc(b.calc(ts, "MINUS", sx("size")), "DIVIDE", div), None)]

    ani_last = lambda: [b.set("aniLastX", 0), b.set("aniLastY", 0), b.set("aniLastSiz", 500)]  # noqa: E731
    fade = lambda v: b.block("change_effect_amount", "transparency", b.number(v), None)  # noqa: E731
    fade_by = lambda v: b.block("add_effect_amount", "transparency", b.number(v), None)  # noqa: E731

    def open_body(a, iid):
        """아이콘에서 창 자리·크기로 (감속, 투명 40 → 0), 정확히 맞춘 뒤 창을 열고, 창이 다 그려지면 서서히 사라짐."""
        tx, ty, ts = (lambda: b.get("창 애니 x")), (lambda: b.get("창 애니 y")), (lambda: b.get("창 애니 크기"))
        ready = b.both(b.compare(w.item("창 열림", a), "EQUAL", 1), b.state("창 관리 중", 0))
        return ([w.front()] + target(a) +
                [fade(OPEN_FADE), b.block("locate_xy", coord(iid, "x"), coord(iid, "y"), None),
                 b.block("set_scale_size", coord(iid, "size"), None), b.block("show", None),
                 b.block("repeat_basic", b.number(OPEN_STEPS), None,
                         bodies=(ease(tx(), ty(), ts(), EASE) + [fade_by(_num(-OPEN_FADE / OPEN_STEPS))],)),
                 fade(0), b.block("locate_xy", tx(), ty(), None), b.block("set_scale_size", ts(), None)]
                + ani_last() +
                [b.set("창 애니 건너뛰기", 1),  # 620: 최소화에서 되돌릴 때 관리자의 복원 애니를 또 하지 않게
                 w.cast("창 열기", a), b.block("wait_until_true", ready, None),
                 b.block("repeat_basic", b.number(OUT_STEPS), None, bodies=([fade_by(_num(100 / OUT_STEPS))],)),
                 b.block("hide", None), fade(0)])

    # 1) 있던 열기 스레드 (셸·전화·문자): 몸통을 새 애니메이션으로 (첫 블록 `3 = 1`은 둔다: 장면 시작 애니메이션 멈춤 표시)
    done = set()
    v3 = ctx.variable("3")["id"]
    for th in anim.threads:
        if not th or th[0]["type"] != "when_message_cast" or msgs.get(th[0]["params"][1]) not in OPEN_THREADS:
            continue
        name = msgs[th[0]["params"][1]]
        a = OPEN_THREADS[name]
        ctx.expect(th[1]["type"] == "set_variable" and th[1]["params"][0] == v3, f"{name}: 첫 블록이 3 = 1이 아님")
        kinds = [x["type"] for x in th[2:]]
        ctx.expect(kinds.count("repeat_basic") == 1 and kinds[-1] == "message_cast", f"{name}: 모양이 다름")
        th[2:] = open_body(a, ctx.object("home", ICONS[a]).owner["id"])
        ctx.touch(anim, "replace", th[0]["id"], f"열기 애니메이션 → 창 {a}")
        done.add(a)
    ctx.expect(done == {1, 3, 4}, f"열기 애니메이션 스레드: {done}")

    # 2) 설정·전원: 새 열기 애니메이션
    for a in (6, 7):
        icon = ctx.object("home", ICONS[a])
        iid = icon.owner["id"]
        ctx.add_thread(anim, [b.block("when_message_cast", None, ctx.message_id(f"창 열기 애니 {a}"))] + open_body(a, iid))
        n = 0
        for t in icon.threads:
            for blk, lst, i in list(iter_blocks(t)):
                if blk["type"] == "message_cast" and blk["params"][0] == ctx.message_id(f"창 열기 {a}") and lst is not None:
                    k = next(j for j, x in enumerate(lst) if x is blk)
                    lst[k] = b.block("message_cast", ctx.message_id(f"창 열기 애니 {a}"), None)
                    n += 1
        ctx.expect(n == 1, f"{ICONS[a]}: 창 열기 {a} {n}개")
        ctx.touch(icon, "replace", iid, f"창 열기 {a} -> 창 열기 애니 {a}")

    # 3) 닫기 애니메이션: 창 자리·크기에서 아이콘 쪽으로 (감속, 투명 0 → 90)
    for a in APPS:
        if a in ICONS:
            iid = ctx.object("home", ICONS[a]).owner["id"]
            tx, ty, ts = coord(iid, "x"), coord(iid, "y"), coord(iid, "size")
        else:
            tx, ty, ts = w.origin("x", a), w.origin("y", a), b.number(1)
        th = [b.block("when_message_cast", None, ctx.message_id(f"창 닫기 애니 {a}")), w.front(), fade(0),
              b.block("locate_xy", w.origin("x", a), w.origin("y", a), None),
              b.block("set_scale_size", b.calc(b.number(500), "MULTI", w.item("창 배율", a)), None),
              b.block("show", None),
              b.block("repeat_basic", b.number(CLOSE_STEPS), None,
                      bodies=(ease(tx, ty, ts, EASE) + [fade_by(_num(90 / CLOSE_STEPS))],)),
              b.block("hide", None), fade(0)]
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
