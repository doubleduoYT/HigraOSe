"""창 UI: 왼쪽 아래 런처 버튼 + 사분원 앱 메뉴 (ROADMAP_NEXT F3·D4, 사용자 요청 2026-12-28).

모바일 게임 포팅판의 일시정지 메뉴처럼(화면 모서리에서 큰 원이 커지고 그 안에 둥근 단추), 왼쪽 아래 버튼을 누르면
그 모서리를 중심으로 사분원 판이 커지며 펼쳐지고, 판 위 두 겹의 호에 둥근 앱 단추가 놓인다.
게임의 그림·코드는 쓰지 않고 배치·동작 방식만 참고했다. 판과 단추 바탕은 assets/window-round/build.py가 theme 값으로
그리고, 아이콘은 이 프로젝트의 아이콘(독·설정 창)을 복제해 쓴다.

- `런처 버튼`(글상자 "≡"): 독과 같은 층. 누르면(뗄 때) 메뉴 열기/닫기. 메뉴가 열려도 판 앞에 있다.
- 사분원 판(`런처 판`): 중심 = 무대 왼쪽 아래 모서리, 반지름 `radius`.
- 단추: `rings`의 호마다 앱을 0°–90° 사이에 고르게(위에서부터) 놓는다. 단추 바탕(`런처 <앱> 바탕`) + 아이콘(`런처 <앱>`).
- 열 때: 판 → 바탕 → 아이콘 → 버튼 순으로 맨 앞으로, 모든 부품이 모서리에서 감속하며 커지고 제자리로 퍼진다
  (크기가 목표의 p배일 때 자리도 모서리에서 p만큼). 닫을 때는 모서리로 줄어들며 사라진다.
  글상자에는 투명도 효과를 쓰지 않는다(EntryJS 4.0.22 런타임 오류) — 이 메뉴는 스프라이트만 쓴다.
- 판 바깥(버튼 제외)을 누르면 닫힘. 단추를 누르면 메뉴를 닫고 그 앱을 연다:
  셸·전화·문자·설정·전원은 독 아이콘과 같은 신호(열기 애니메이션 포함), 음악·HGAI는 `창 열기 N`.
- 움직이는 중에는 다른 입력을 무시(`런처 움직임`), 열린 상태는 `런처 열림`.
크기·자리·색은 theme.json `launcher`.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FONT, ROUND_MANIFEST, THEME, VAR_TEMPLATE, Window  # noqa: E402

ID = "v047-window-launcher"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 왼쪽 아래 런처"

L = THEME["launcher"]  # theme.json
BUTTON = tuple(L["button"])            # x, y, 한 변
CX, CY = L["corner"]                   # 사분원 중심 (무대 왼쪽 아래)
RADIUS, RINGS = L["radius"], L["rings"]
CIRCLE, ICON = L["circle"], L["icon"]  # 단추 바탕 지름, 아이콘 한 변
COLORS = L["colors"]
OPEN_STEPS, CLOSE_STEPS = L["open_steps"], L["close_steps"]
TEMPLATE = ("home", "창 제목 1")      # 배경색 글상자 (602가 만든 창 틀)
SPRITE_TEMPLATE = ("home", "0001_0.png9")  # 그림을 바꿔 쓸 숨은 스프라이트 (_window.round_frame과 같음)


def ring_positions() -> dict:
    """앱 번호 → (x, y). 호마다 90°를 앱 수로 나눠 각 칸 가운데, 위(90°)에서부터."""
    pos = {}
    for r, apps in RINGS:
        step = 90 / len(apps)
        for i, app in enumerate(apps):
            ang = math.radians(90 - step * (i + 0.5))
            pos[app] = (round(CX + r * math.cos(ang), 2), round(CY + r * math.sin(ang), 2))
    return pos


# (앱 번호, 이름, 아이콘 모양을 복제할 오브젝트, 여는 방법)
APPS = [
    (1, "셸", "shellIcon", ("shell", "openShell")),
    (2, "음악", "설정 musicIcon", None),
    (3, "전화", "callIcon", ("call", "openCall")),
    (4, "문자", "mesgIcon", ("mesg", "openMesg")),
    (5, "HGAI", "설정 HGAIIcon", None),
    (6, "설정", "moreIcon", ("0", "창 열기 애니 6")),
    (7, "전원", "powerIcon", ("0", "창 열기 애니 7")),
]


def apply(ctx):
    w = Window(ctx)
    b = w.b
    for name in ("런처 열림", "런처 움직임"):
        ctx.add_variable(VAR_TEMPLATE, name, 0)
    for name in ("런처 열기", "런처 닫기", "런처 앞으로", "런처 앞으로 2", "런처 앞으로 3"):
        ctx.add_message(name)
    mid = ctx.message_id
    on = lambda name: b.block("when_message_cast", None, mid(name))  # noqa: E731
    cast_wait = lambda name: b.block("message_cast_wait", mid(name), None)  # noqa: E731
    num = b.number

    def textbox(name, x, y, width, height, text, bg, size, before=None):
        sc = ctx.clone_object(*TEMPLATE, "home", name, before=before)
        obj = sc.owner
        ctx.expect(obj["objectType"] == "textBox", "런처 템플릿이 글상자가 아님")
        obj["entity"].update(x=x, y=y, width=width, height=height, text=text, visible=False, bgColor=bg,
                             colour=COLORS["text"], lineBreak=True, fontSize=size,
                             font=f"bold {size}px {FONT}", scaleX=1, scaleY=1)
        obj["text"] = text
        obj["sprite"]["sounds"] = []
        return sc

    pictures = json.loads(ROUND_MANIFEST.read_text(encoding="utf-8"))["pictures"]

    def picture_sprite(name, pic, x, y):
        spec = pictures[pic]
        sc = ctx.new_object_from(*SPRITE_TEMPLATE, "home", name, x=x, y=y, scaleX=0.5, scaleY=0.5, visible=False,
                                 picture={f: spec[f] for f in ("filename", "width", "height")})
        sc.owner["sprite"]["sounds"] = []
        return sc

    # ---- 사분원 판과 단추 ----
    ctx.expect(all(r + CIRCLE / 2 < RADIUS for r, _ in RINGS), "단추가 사분원 밖으로 나감")
    ctx.expect(sorted(a for _, apps in RINGS for a in apps) == [a for a, *_ in APPS], "rings에 앱 1–7이 한 번씩 있어야 함")
    parts = []  # (script, x, y, 목표 크기, 맨 앞 순서)
    disc = picture_sprite("런처 판", "launcher_disc", CX + RADIUS / 2, CY + RADIUS / 2)
    parts.append((disc, CX + RADIUS / 2, CY + RADIUS / 2, RADIUS, 0))

    def close_seq():
        return [b.set("런처 움직임", 1), b.set("런처 열림", 0), cast_wait("런처 닫기"), b.set("런처 움직임", 0)]

    pos = ring_positions()
    for app, label, src, how in APPS:
        x, y = pos[app]
        back = picture_sprite(f"런처 {label} 바탕", "launcher_circle", x, y)
        parts.append((back, x, y, CIRCLE, 1))
        e = ctx.object("home", src).owner["entity"]
        ctx.expect(e["width"] > 0 and abs(e["width"] - e["height"]) < 1, f"{src}: 정사각 아이콘이 아님")
        k = ICON / e["width"]
        icon = ctx.clone_object("home", src, "home", f"런처 {label}", x=x, y=y, scaleX=k, scaleY=k, visible=False)
        icon.owner["sprite"]["sounds"] = []
        parts.append((icon, x, y, ICON, 2))
        def opening(app=app, how=how):
            return [b.set("lastApp", how[0]), b.block("message_cast", mid(how[1]), None)] if how \
                else [w.cast("창 열기", app)]
        for sc in (back, icon):  # 바탕을 눌러도 열린다 (스레드마다 새 블록)
            ctx.add_thread(sc, [b.block("when_object_click_canceled", None),
                                b.guard(b.both(b.state("런처 열림", 1), b.state("런처 움직임", 0)),
                                        *(close_seq() + opening()))])

    size = lambda: b.block("coordinate_object", None, "self", None, "size")  # noqa: E731
    calc = b.calc

    def spread(x, y, full):
        """크기 비율(지금 크기 / 목표)만큼 모서리에서 제자리 쪽으로."""
        ratio = lambda: calc(size(), "DIVIDE", num(full))  # noqa: E731  (블록은 한 번씩만 쓴다: ID 중복 금지)
        return b.block("locate_xy", calc(num(CX), "PLUS", calc(num(round(x - CX, 2)), "MULTI", ratio())),
                       calc(num(CY), "PLUS", calc(num(round(y - CY, 2)), "MULTI", ratio())), None)

    fronts = ["런처 앞으로", "런처 앞으로 2", "런처 앞으로 3"]
    for sc, x, y, full, rank in parts:
        ctx.add_thread(sc, [on(fronts[rank]), w.front()] + [cast_wait(fronts[rank + 1])] if rank < 2
                       else [on(fronts[rank]), w.front()])
        # 글상자가 아니라 스프라이트만: 크기 1에서 목표 크기로 감속하며 (매 단계 남은 차이의 1/3)
        ctx.add_thread(sc, [on("런처 열기"), b.block("set_scale_size", num(1), None), spread(x, y, full),
                            b.block("show", None),
                            b.block("repeat_basic", num(OPEN_STEPS), None, bodies=([
                                b.block("change_scale_size", calc(calc(num(full), "MINUS", size()), "DIVIDE", num(3)), None),
                                spread(x, y, full)],)),
                            b.block("set_scale_size", num(full), None), b.block("locate_xy", num(x), num(y), None)])
        ctx.add_thread(sc, [on("런처 닫기"),
                            b.block("repeat_basic", num(CLOSE_STEPS), None, bodies=([
                                b.block("change_scale_size", calc(num(0), "MINUS", calc(size(), "DIVIDE", num(2))), None),
                                spread(x, y, full)],)),
                            b.block("hide", None), b.block("set_scale_size", num(full), None),
                            b.block("locate_xy", num(x), num(y), None)])

    # ---- 버튼 ----
    bx, by, bs = BUTTON
    # 그리기 순서: 독 바로 앞. 순서를 안 주면 장면 맨 뒤(배경 뒤)에 들어가 첫 창이 열리기 전까지 안 보였다
    # (window_compare로 찾음, 2026-12-28).
    btn = textbox("런처 버튼", bx, by, bs, bs, L["button_text"], COLORS["button"], L["button_font_size"], before="dock")
    btn.owner["entity"]["visible"] = True
    toggle = [b.guard(b.state("런처 움직임", 0),
                      b.set("런처 움직임", 1),
                      b.choose(b.state("런처 열림", 0),
                               [b.set("런처 열림", 1), cast_wait("런처 앞으로"), cast_wait("런처 열기")],
                               [b.set("런처 열림", 0), cast_wait("런처 닫기")]),
                      b.set("런처 움직임", 0))]
    ctx.add_thread(btn, [b.block("when_scene_start", None), b.set("런처 열림", 0), b.set("런처 움직임", 0)])
    ctx.add_thread(btn, [b.block("when_object_click_canceled", None)] + toggle)
    ctx.add_thread(btn, [on("독 앞으로"), w.front()])
    ctx.add_thread(btn, [on("런처 앞으로 3"), w.front()])  # 메뉴가 열려도 판·단추 앞에

    mouse = lambda axis: b.block("coordinate_mouse", None, axis, None)  # noqa: E731

    def inside(left, right, bottom, top_):
        return b.both(b.both(b.compare(mouse("x"), "GREATER", left), b.compare(mouse("x"), "LESS", right)),
                      b.both(b.compare(mouse("y"), "GREATER", bottom), b.compare(mouse("y"), "LESS", top_)))

    d = lambda axis, c: calc(mouse(axis), "MINUS", num(c))  # noqa: E731
    sq = lambda axis, c: calc(d(axis, c), "MULTI", d(axis, c))  # noqa: E731
    in_panel = b.compare(calc(sq("x", CX), "PLUS", sq("y", CY)),
                         "LESS", num(RADIUS * RADIUS))
    in_button = inside(bx - bs / 2, bx + bs / 2, by - bs / 2, by + bs / 2)
    ctx.add_thread(btn, [b.block("mouse_clicked", None),
                         b.guard(b.both(b.state("런처 열림", 1), b.state("런처 움직임", 0)),
                                 b.choose(b.either(in_panel, in_button), [], close_seq()))])
