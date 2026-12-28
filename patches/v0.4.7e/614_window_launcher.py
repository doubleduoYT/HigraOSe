"""창 UI: 왼쪽 아래 런처 버튼 + 앱 패널 (ROADMAP_NEXT F3, 사용자 요청 2026-12-28).

모바일 게임 포팅판의 화면 구석 일시정지 버튼처럼, 왼쪽 아래 작은 버튼 하나를 누르면 그 위로 앱 패널이 펼쳐진다.
게임의 그림·코드는 쓰지 않고 배치·동작 방식만 참고했다. 그림은 이 프로젝트의 아이콘을 복제해 쓴다.

- `런처 버튼`(글상자 "≡"): 독과 같은 층(독 앞으로 신호에 맨 앞으로). 누르면(뗄 때) 패널 열기/닫기.
- 패널: 배경, 제목 "앱", 앱 7개 아이콘(독·설정 창 아이콘 모양 복제)과 이름, 4열 격자.
  열 때 맨 앞으로 → 12 아래에서 감속하며 올라옴(아이콘은 투명 → 불투명), 닫을 때 내려가며 사라짐.
  글상자에는 투명도 효과를 쓰지 않는다(EntryJS 4.0.22 런타임 오류, 아래 주석).
- 패널 바깥(버튼 제외)을 누르면 닫힘. 아이콘을 누르면 패널을 닫고 그 앱을 연다:
  셸·전화·문자·설정·전원은 독 아이콘과 같은 신호(열기 애니메이션 포함), 음악·HGAI는 `창 열기 N`.
- 움직이는 중에는 다른 입력을 무시(`런처 움직임`), 열린 상태는 `런처 열림`.
크기·자리는 아래 상수로만 정한다(리모델링 때 theme 값으로 옮길 곳).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FONT, THEME, VAR_TEMPLATE, Window  # noqa: E402

ID = "v047-window-launcher"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 왼쪽 아래 런처"

L = THEME["launcher"]  # theme.json
BUTTON = tuple(L["button"])            # x, y, 한 변
PANEL_LEFT, PANEL_BOTTOM = L["panel_left"], L["panel_bottom"]
COLS, CELL_W, CELL_H, HEADER_H, PAD = L["cols"], L["cell_w"], L["cell_h"], L["header_h"], L["pad"]
ICON = L["icon"]                       # 아이콘 한 변
COLORS = L["colors"]
OPEN_STEPS, CLOSE_STEPS, RISE = L["open_steps"], L["close_steps"], L["rise"]
TEMPLATE = ("home", "창 제목 1")      # 배경색 글상자 (602가 만든 창 틀)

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
    for name in ("런처 열기", "런처 닫기", "런처 앞으로", "런처 앞으로 2"):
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

    # ---- 패널 ----
    width = COLS * CELL_W + 2 * PAD
    rows = -(-len(APPS) // COLS)
    height = HEADER_H + rows * CELL_H + 2 * PAD
    top = PANEL_BOTTOM + height
    parts = []  # (script, x, y, 맨 앞 순서)
    bg = textbox("런처 패널", PANEL_LEFT + width / 2, PANEL_BOTTOM + height / 2, width, height, " ",
                 COLORS["panel"], 10)  # 글 없음: 글꼴 크기는 상관없음
    parts.append((bg, PANEL_LEFT + width / 2, PANEL_BOTTOM + height / 2, 0))
    head_y = top - PAD - HEADER_H / 2
    head = textbox("런처 제목", PANEL_LEFT + width / 2, head_y, width - 2 * PAD, HEADER_H, "앱", COLORS["header"], L["header_font_size"])
    parts.append((head, PANEL_LEFT + width / 2, head_y, 1))

    def close_seq():
        return [b.set("런처 움직임", 1), b.set("런처 열림", 0), cast_wait("런처 닫기"), b.set("런처 움직임", 0)]

    for i, (app, label, src, how) in enumerate(APPS):
        r, c = divmod(i, COLS)
        cx = PANEL_LEFT + PAD + CELL_W * c + CELL_W / 2
        cy = top - PAD - HEADER_H - CELL_H * r - CELL_H / 2
        e = ctx.object("home", src).owner["entity"]
        ctx.expect(e["width"] > 0 and abs(e["width"] - e["height"]) < 1, f"{src}: 정사각 아이콘이 아님")
        k = ICON / e["width"]
        icon = ctx.clone_object("home", src, "home", f"런처 {label}", x=cx, y=cy + 7, scaleX=k, scaleY=k,
                                visible=False)
        icon.owner["sprite"]["sounds"] = []
        parts.append((icon, cx, cy + 7, 1))
        name = textbox(f"런처 {label} 이름", cx, cy - 17, CELL_W - 2, 12, label, "transparent", L["label_font_size"])
        parts.append((name, cx, cy - 17, 1))
        opening = [b.set("lastApp", how[0]), b.block("message_cast", mid(how[1]), None)] if how \
            else [w.cast("창 열기", app)]
        ctx.add_thread(icon, [b.block("when_object_click_canceled", None),
                              b.guard(b.both(b.state("런처 열림", 1), b.state("런처 움직임", 0)),
                                      *(close_seq() + opening))])

    # 글상자에는 투명도 효과를 쓰지 않는다: EntryJS 4.0.22에서 글상자의 change_effect_amount(transparency)는
    # 런타임 오류(alpha of undefined)로 작품을 멈춘다(Tess 실행 확인 2026-12-28). 글상자는 움직임만, 아이콘은 투명도도.
    for sc, x, y, rank in parts:
        sprite = sc.owner["objectType"] == "sprite"
        fx = (lambda *blocks: list(blocks)) if sprite else (lambda *blocks: [])  # noqa: E731
        ctx.add_thread(sc, [on("런처 앞으로" if rank == 0 else "런처 앞으로 2"), w.front()]
                       + ([cast_wait("런처 앞으로 2")] if rank == 0 else []))
        ctx.add_thread(sc, [on("런처 열기"), b.block("locate_xy", num(x), num(y - RISE), None)]
                       + fx(b.block("change_effect_amount", "transparency", num(100), None))
                       + [b.block("show", None),
                          b.block("repeat_basic", num(OPEN_STEPS), None, bodies=([
                              b.block("move_y", b.calc(b.calc(num(y), "MINUS",
                                                              b.block("coordinate_object", None, "self", None, "y")),
                                                       "DIVIDE", num(3)), None)]
                              + fx(b.block("add_effect_amount", "transparency", num(round(-100 / OPEN_STEPS, 2)), None)),)),
                          b.block("locate_xy", num(x), num(y), None)]
                       + fx(b.block("change_effect_amount", "transparency", num(0), None)))
        ctx.add_thread(sc, [on("런처 닫기"),
                            b.block("repeat_basic", num(CLOSE_STEPS), None, bodies=(
                                fx(b.block("add_effect_amount", "transparency", num(round(100 / CLOSE_STEPS, 2)), None))
                                + [b.block("move_y", num(-2), None)],)),
                            b.block("hide", None)]
                       + fx(b.block("change_effect_amount", "transparency", num(0), None)))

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

    mouse = lambda axis: b.block("coordinate_mouse", None, axis, None)  # noqa: E731

    def inside(left, right, bottom, top_):
        return b.both(b.both(b.compare(mouse("x"), "GREATER", left), b.compare(mouse("x"), "LESS", right)),
                      b.both(b.compare(mouse("y"), "GREATER", bottom), b.compare(mouse("y"), "LESS", top_)))

    in_panel = inside(PANEL_LEFT, PANEL_LEFT + width, PANEL_BOTTOM, top)
    in_button = inside(bx - bs / 2, bx + bs / 2, by - bs / 2, by + bs / 2)
    ctx.add_thread(btn, [b.block("mouse_clicked", None),
                         b.guard(b.both(b.state("런처 열림", 1), b.state("런처 움직임", 0)),
                                 b.choose(b.either(in_panel, in_button), [], close_seq()))])
