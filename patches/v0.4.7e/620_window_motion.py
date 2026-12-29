"""창 UI: 최소화·되돌리기·최대화 애니메이션, 독 서서히 숨기기 (사용자 요청 2026-12-28, WINDOW_SPEC §28).

"창 최소화 애니메이션도 넣어줘. 이외에 끊기면서 바뀌는 거 다 자연스럽게"에 따라 툭 바뀌던 곳을 609의 opclAnim
(창 모양 판)으로 잇는다. 창 관리자(_window.py)가 보내는 신호를 여기서 받는다(받는 곳이 없으면 그냥 지나감).

- `창 최소화 애니 N`: 창 자리·크기에서 그 앱의 독 아이콘(독에 없으면 런처 버튼) 쪽으로 줄며 사라진다.
  관리자는 기다리지 않고 창을 무대 밖으로 옮긴다(판이 창을 덮고 줄어든다).
- `창 복원 애니 N`(관리자가 기다림): 최소화된 창을 되돌릴 때 아이콘에서 창 자리로 커진다. 다 커지면 관리자가 창을
  무대로 옮기고 `창 애니 사라짐` → 판이 서서히 사라진다. 독 아이콘으로 열면 609 열기 애니가 이미 돌았으니
  (`창 애니 건너뛰기` 1) 관리자가 건너뛴다.
- `창 최대화 애니 N`(관리자가 기다림): 지금 창 자리·크기에서 바뀔 자리·크기(최대화 ↔ 떠 있는 창)로 커지거나 줄어든다.
  그 뒤 관리자가 창을 닫았다 다시 여는 동안 판이 남아 덮고, `창 애니 사라짐`으로 사라진다. 이때 609 닫기 애니는
  건너뛴다(`창 최대화 중` 1).
- 독 숨기기·보이기(617): 독·독 아이콘·트레이를 툭 숨기던 것을 8단계 투명도로 서서히.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import APPS, FLOAT, THEME, Window, _num  # noqa: E402

ID = "v047-window-motion"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 최소화·되돌리기·최대화 애니메이션"

_A = THEME["animation"]
STEPS, EASE, OUT_STEPS, OPEN_FADE = _A["close_steps"], _A["ease"], _A["out_steps"], _A["open_fade"]
FADE_STEPS = 8
MAX_FADE = 45   # 최대화 판은 반투명: 전체 화면을 덮는 동안 뒤가 비쳐 회색으로 번쩍이지 않게
DOCK_ICON = {1: "shellIcon", 3: "callIcon", 4: "mesgIcon", 6: "moreIcon", 7: "powerIcon"}
DOCK_PARTS = ["dock", "callIcon", "mesgIcon", "shellIcon", "moreIcon", "powerIcon", "트레이", "트레이 시각", "트레이 날짜"]


def apply(ctx):
    w = Window(ctx)
    w.ensure_state()
    b = w.b
    num = b.number
    anim = ctx.object("home", "opclAnim")
    mid = ctx.message_id
    on = lambda name: b.block("when_message_cast", None, mid(name))  # noqa: E731
    fade = lambda v: b.block("change_effect_amount", "transparency", num(v), None)  # noqa: E731
    fade_by = lambda v: b.block("add_effect_amount", "transparency", num(v), None)  # noqa: E731

    def coord(obj, prop):
        return b.block("coordinate_object", None, obj, None, prop)

    def ease(tx, ty, ts):
        me = lambda p: coord("self", p)  # noqa: E731
        return [b.block("move_x", b.calc(b.calc(tx(), "MINUS", me("x")), "DIVIDE", EASE), None),
                b.block("move_y", b.calc(b.calc(ty(), "MINUS", me("y")), "DIVIDE", EASE), None),
                b.block("change_scale_size", b.calc(b.calc(ts(), "MINUS", me("size")), "DIVIDE", EASE), None)]

    def at_window(a):  # 지금 창 자리·크기
        return [b.block("locate_xy", w.origin("x", a), w.origin("y", a), None),
                b.block("set_scale_size", b.calc(num(500), "MULTI", w.item("창 배율", a)), None)]

    def icon(a):
        iid = ctx.object("home", DOCK_ICON.get(a, "런처 버튼")).owner["id"]
        return (lambda: coord(iid, "x")), (lambda: coord(iid, "y")), (lambda: coord(iid, "size"))

    def place(a, full):  # 창이 놓일 자리 (full: 최대화·모바일이면)
        fx, fy, k = FLOAT[a]
        return b.choose(full, [b.set("창 애니 x", 0), b.set("창 애니 y", 0), b.set("창 애니 크기", 500)],
                        [b.set("창 애니 x", fx), b.set("창 애니 y", fy), b.set("창 애니 크기", _num(500 * k))])

    tgt = (lambda: b.get("창 애니 x")), (lambda: b.get("창 애니 y")), (lambda: b.get("창 애니 크기"))

    def land():  # 목표에 정확히 맞춤
        return [b.block("locate_xy", tgt[0](), tgt[1](), None), b.block("set_scale_size", tgt[2](), None)]

    for a in APPS:
        ix, iy, isz = icon(a)
        # 최소화: 창 → 아이콘 (투명 0 → 90)
        ctx.add_thread(anim, [on(f"창 최소화 애니 {a}"), w.front(), fade(0)] + at_window(a) + [
            b.block("show", None),
            b.block("repeat_basic", num(STEPS), None, bodies=(ease(ix, iy, isz) + [fade_by(_num(90 / STEPS))],)),
            b.block("hide", None), fade(0)])
        # 되돌리기: 아이콘 → 창 자리 (투명 40 → 0), 남아 있다가 `창 애니 사라짐`
        ctx.add_thread(anim, [on(f"창 복원 애니 {a}"), w.front(), place(a, w.full(a)), fade(OPEN_FADE),
                              b.block("locate_xy", ix(), iy(), None), b.block("set_scale_size", isz(), None),
                              b.block("show", None),
                              b.block("repeat_basic", num(STEPS), None,
                                      bodies=(ease(*tgt) + [fade_by(_num(-OPEN_FADE / STEPS))],)),
                              fade(0)] + land())
        # 최대화 ↔ 복귀: 지금 자리 → 바뀔 자리 (판은 남아 덮는다)
        going_full = b.compare(w.item("창 최대", a), "EQUAL", num(0))
        ctx.add_thread(anim, [on(f"창 최대화 애니 {a}"), w.front(), place(a, going_full), fade(MAX_FADE)] + at_window(a) + [
            b.block("show", None),
            b.block("repeat_basic", num(STEPS), None, bodies=(ease(*tgt),))] + land())
    ctx.add_thread(anim, [on("창 애니 사라짐"),
                          b.block("repeat_basic", num(OUT_STEPS), None, bodies=([fade_by(_num(100 / OUT_STEPS))],)),
                          b.block("hide", None), fade(0)])

    # 609 닫기 애니: 최대화로 닫았다 다시 열 때는 건너뛴다
    msgs = {m["id"]: m["name"] for m in ctx.project["messages"]}
    hit = 0
    for th in anim.threads:
        if th and th[0]["type"] == "when_message_cast" and msgs.get(th[0]["params"][1], "").startswith("창 닫기 애니 "):
            th[1:] = [b.guard(b.state("창 최대화 중", 0), *th[1:])]
            hit += 1
    ctx.expect(hit == len(APPS), f"창 닫기 애니 스레드 {hit}개")
    ctx.touch(anim, "append", anim.owner["id"], "최소화·되돌리기·최대화 애니, 최대화 중 닫기 애니 건너뜀")

    # 독 숨기기·보이기(617): 툭 → 서서히
    step = _num(100 / FADE_STEPS)
    for name in DOCK_PARTS:
        sc = ctx.object("home", name)
        if sc.owner.get("objectType") == "textBox":
            continue  # 글상자에는 투명도 효과가 없다(엔트리 오류) → 그대로 툭 (트레이 판이 서서히 바뀌니 덜 거슬림)
        n = 0
        for th in sc.threads:
            if not th or th[0]["type"] != "when_message_cast" or len(th) != 2:
                continue
            kind = msgs.get(th[0]["params"][1])
            if kind == "독 숨기기" and th[1]["type"] == "hide":
                th[1:] = [b.block("repeat_basic", num(FADE_STEPS), None,
                                  bodies=([b.guard(b.state("독 숨김", 1), fade_by(step))],)),
                          b.guard(b.state("독 숨김", 1), b.block("hide", None), fade(0))]
                n += 1
            elif kind == "독 보이기" and th[1]["type"] == "show":
                th[1:] = [fade(100), b.block("show", None),
                          b.block("repeat_basic", num(FADE_STEPS), None, bodies=([fade_by(_num(-100 / FADE_STEPS))],)),
                          fade(0)]
                n += 1
        ctx.expect(n == 2, f"{name}: 독 숨기기·보이기 스레드 {n}개")
        ctx.touch(sc, "replace", sc.owner["id"], "독 숨기기·보이기 서서히")
