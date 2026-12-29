"""창 UI: 왼쪽 아래 런처 버튼 + 사분원 앱 메뉴 (ROADMAP_NEXT F3·D4, 사용자 요청 2026-12-28).

모바일 게임 포팅판의 일시정지 메뉴처럼(화면 모서리에서 큰 원이 커지고 그 안에 둥근 단추), 왼쪽 아래 버튼을 누르면
그 모서리를 중심으로 사분원 판이 커지며 펼쳐지고, 판 위 두 겹의 호에 둥근 앱 단추가 놓인다.
게임의 그림·코드는 쓰지 않고 배치·동작 방식만 참고했다. 판과 단추 바탕은 assets/window-round/build.py가 theme 값으로
그리고, 아이콘은 이 프로젝트의 아이콘(독·설정 창)을 복제해 쓴다.

- `런처 버튼`: 이 프로젝트의 HG 로고(boot › HGLogo, 그 자체가 사분원)를 모서리에 붙여 작게(`logo`). 누르면(뗄 때)
  메뉴 열기/닫기. 열 때 로고가 잠깐 커졌다 돌아오고(`logo_pop`), 로고 복제(`런처 무지개`)가 로고 크기에서 메뉴 크기로
  커져 나오며 점점 투명해지고(다 열리면 남색 판만), 닫을 때는 다시 보이며 로고로 줄어든다. 로고는 메뉴가 열려도 맨 앞에 있다.
- 사분원 판(`런처 판`): 중심 = 무대 왼쪽 아래 모서리, 반지름 `radius`.
- 단추: `rings`의 호마다 앱을 0°–90° 사이에 고르게(위에서부터) 놓는다. 단추 바탕(`런처 <앱> 바탕`) + 아이콘(`런처 <앱>`).
- 열 때: 판 → 바탕 → 아이콘 → 버튼 순으로 맨 앞으로, 모든 부품이 모서리에서 감속하며 커지고 제자리로 퍼진다
  (크기가 목표의 p배일 때 자리도 모서리에서 p만큼). 닫을 때는 모서리로 줄어들며 사라진다.
  글상자에는 투명도 효과를 쓰지 않는다(EntryJS 4.0.22 런타임 오류) — 이 메뉴는 스프라이트만 쓴다.
- 판 바깥(버튼 제외)을 누르면 닫힘. 단추를 누르면 메뉴를 닫고 그 앱을 연다:
  셸·전화·문자·설정·전원은 독 아이콘과 같은 신호(열기 애니메이션 포함), 음악·HGAI는 `창 열기 N`.
- 움직이는 중에는 다른 입력을 무시(`런처 움직임`), 열린 상태는 `런처 열림`.
- 창 전환(617 묶음): 로고를 길게(`long_press`초) 누르면 열린 창의 단추만 보이는 메뉴(`런처 전환` 1). 단추 아래 점은
  열린 창(흐리면 최소화). 단추를 누르면 독 아이콘과 같은 신호라 열린 창은 앞으로, 최소화한 창은 되돌아온다.
크기·자리·색은 theme.json `launcher`.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import ROUND_MANIFEST, THEME, VAR_TEMPLATE, Window  # noqa: E402

ID = "v047-window-launcher"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 왼쪽 아래 런처"

L = THEME["launcher"]  # theme.json
LOGO = L["logo"]                       # 런처 버튼(HG 로고 사분원)의 반지름 = 그림 한 변
LOGO_SRC = ("boot", "HGLogo")          # 이 프로젝트의 HG 로고 (사분원 모양, 중심 = 그림 왼쪽 아래)
POP = L["logo_pop"]                    # 누를 때 로고가 잠깐 커지는 크기
CX, CY = L["corner"]                   # 사분원 중심 (무대 왼쪽 아래)
RADIUS, RINGS = L["radius"], L["rings"]
CIRCLE, ICON = L["circle"], L["icon"]  # 단추 바탕 지름, 아이콘 한 변
COLORS = L["colors"]
OPEN_STEPS, CLOSE_STEPS = L["open_steps"], L["close_steps"]
EASE, CLOSE_EASE = L["ease"], L["close_ease"]  # 매 단계 남은 차이의 1/EASE만큼 커짐, 1/CLOSE_EASE만큼 줄어듦
SPRITE_TEMPLATE = ("home", "0001_0.png9")  # 그림을 바꿔 쓸 숨은 스프라이트 (_window.round_frame과 같음)


FRONTS = ("런처 앞으로", "런처 앞으로 2", "런처 앞으로 3", "런처 앞으로 4", "런처 앞으로 5")  # 무지개 → 판 → 바탕 → 아이콘 → 버튼


def layout(k: int) -> list:
    """보이는 단추가 k개일 때 j번째(0부터) 자리. 안쪽 호부터 그 호의 칸 수만큼 채우고, 호마다 채운 개수로 90°를 고르게
    나눈다. k = 전체 앱 수면 ring_positions()와 같다 (전체 메뉴도 같은 표를 쓴다)."""
    out, left = [], k
    for r, apps in RINGS:
        c = min(left, len(apps))
        left -= c
        for i in range(c):
            ang = math.radians(90 - 90 / c * (i + 0.5))
            out.append((round(CX + r * math.cos(ang), 2), round(CY + r * math.sin(ang), 2)))
    return out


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
    (2, "음악", "아이콘 원본 음악", None),   # 619가 남긴 숨은 원본 (예전 런처 화면 아이콘)
    (3, "전화", "callIcon", ("call", "openCall")),
    (4, "문자", "mesgIcon", ("mesg", "openMesg")),
    (5, "HGAI", "아이콘 원본 HGAI", None),
    (6, "설정", "moreIcon", ("0", "창 열기 애니 6")),
    (7, "전원", "powerIcon", ("0", "창 열기 애니 7")),
    (8, "계산기", "계산기 아이콘", None),  # 8–10: 618이 만든 숨은 아이콘
    (9, "시계", "시계 아이콘", None),
    (10, "메모", "메모 아이콘", None),
    (11, "파일", "파일 아이콘", None),     # 623
    (12, "날씨", "날씨 아이콘", None),     # 624
]


def apply(ctx):
    w = Window(ctx)
    b = w.b
    for name in ("런처 열림", "런처 움직임", "런처 길게", "런처 전환", "런처 수", "런처 번호"):
        ctx.add_variable(VAR_TEMPLATE, name, 0)
    for name in ("런처 열기", "런처 닫기", "런처 배치", "런처 따라가기") + FRONTS:
        ctx.add_message(name)
    mid = ctx.message_id
    on = lambda name: b.block("when_message_cast", None, mid(name))  # noqa: E731
    cast_wait = lambda name: b.block("message_cast_wait", mid(name), None)  # noqa: E731
    num = b.number

    pictures = json.loads(ROUND_MANIFEST.read_text(encoding="utf-8"))["pictures"]

    def picture_sprite(name, pic, x, y):
        spec = pictures[pic]
        sc = ctx.new_object_from(*SPRITE_TEMPLATE, "home", name, x=x, y=y, scaleX=0.5, scaleY=0.5, visible=False,
                                 picture={f: spec[f] for f in ("filename", "width", "height")})
        sc.owner["sprite"]["sounds"] = []
        return sc

    # ---- 사분원 판과 단추 ----
    ctx.expect(all(r + CIRCLE / 2 < RADIUS for r, _ in RINGS), "단추가 사분원 밖으로 나감")
    ctx.expect(sorted(a for _, apps in RINGS for a in apps) == [a for a, *_ in APPS], "rings에 앱이 한 번씩 있어야 함")
    parts = []  # (script, x, y, 목표 크기, 시작 크기, 맨 앞 순서)
    half = (CX + RADIUS / 2, CY + RADIUS / 2)
    # 로고에서 커져 나오는 무지개 사분원(로고 복제) + 그 위 반투명 남색 판: 단추가 잘 보이면서 로고 색이 비친다
    k = RADIUS / ctx.object(*LOGO_SRC).owner["entity"]["width"]
    rainbow = ctx.clone_object(*LOGO_SRC, "home", "런처 무지개", x=half[0], y=half[1], scaleX=k, scaleY=k, visible=False)
    rainbow.owner["sprite"]["sounds"] = []
    parts.append((rainbow, *half, RADIUS, LOGO, 0, None))
    disc = picture_sprite("런처 판", "launcher_disc", *half)
    parts.append((disc, *half, RADIUS, LOGO, 1, None))

    def close_seq():
        return [b.set("런처 움직임", 1), b.set("런처 열림", 0), cast_wait("런처 닫기"), b.set("런처 움직임", 0)]

    pos = ring_positions()
    # 단추 자리 (사용자 요청 2026-12-28): 창 전환 메뉴에서는 보이는 단추만 안쪽 호부터 차례로 깔끔하게. 자리는 리스트
    # `런처 x/y`(앱 번호 차례)에 두고, `런처 배치`가 열 때마다 정한다. 단추는 그 자리로 미끄러져 간다.
    n_apps = len(APPS)
    order = [a for _, apps in RINGS for a in apps]
    ctx.expect(layout(n_apps) == [pos[a] for a in order], "전체 메뉴 배치표가 원래 자리와 다름")
    from _window import LIST_TEMPLATE
    ctx.add_list(LIST_TEMPLATE, "런처 x", [pos[a][0] for a in range(1, n_apps + 1)])
    ctx.add_list(LIST_TEMPLATE, "런처 y", [pos[a][1] for a in range(1, n_apps + 1)])
    table = [layout(k)[j] if j < k else (0, 0) for k in range(1, n_apps + 1) for j in range(n_apps)]
    ctx.add_list(LIST_TEMPLATE, "런처 배치 x", [x for x, _ in table])
    ctx.add_list(LIST_TEMPLATE, "런처 배치 y", [y for _, y in table])
    tx = lambda app: b.item("런처 x", num(app))  # noqa: E731
    ty = lambda app, dy=0: b.item("런처 y", num(app)) if not dy else b.calc(b.item("런처 y", num(app)), "PLUS", num(dy))  # noqa: E731
    for app, label, src, how in APPS:
        x, y = pos[app]
        back = picture_sprite(f"런처 {label} 바탕", "launcher_circle", x, y)
        parts.append((back, x, y, CIRCLE, 1, 2, app))
        e = ctx.object("home", src).owner["entity"]
        ctx.expect(e["width"] > 0 and abs(e["width"] - e["height"]) < 1, f"{src}: 정사각 아이콘이 아님")
        k = ICON / e["width"]
        icon = ctx.clone_object("home", src, "home", f"런처 {label}", x=x, y=y, scaleX=k, scaleY=k, visible=False)
        icon.owner["sprite"]["sounds"] = []
        parts.append((icon, x, y, ICON, 1, 3, app))
        # 열린 창 표시점 (616 독 표시점과 같은 그림): 단추 아래쪽 안. 열림 1이면 보이고, 2(최소화)면 흐리게
        dy = y - CIRCLE / 2 + 4
        dot = picture_sprite(f"런처 {label} 점", "dock_dot", x, dy)
        parts.append((dot, x, dy, THEME["dock_dot"]["size"], 1, 3, -app))
        dot_offset = round(dy - y, 2)
        def opening(app=app, how=how):
            return [b.set("lastApp", how[0]), b.block("message_cast", mid(how[1]), None)] if how \
                else [w.cast("창 열기", app)]
        for sc in (back, icon):  # 바탕을 눌러도 열린다 (스레드마다 새 블록)
            ctx.add_thread(sc, [b.block("when_object_click_canceled", None),
                                b.guard(b.both(b.state("런처 열림", 1), b.state("런처 움직임", 0)),
                                        *(close_seq() + opening()))])

    size = lambda: b.block("coordinate_object", None, "self", None, "size")  # noqa: E731
    calc = b.calc

    def where(x, y, app):
        """목표 자리 블록 (x, y): 앱 단추는 `런처 x/y`, 표시점은 그 아래, 판·무지개는 고정."""
        if app is None:
            return (lambda: num(x)), (lambda: num(y))
        if app > 0:
            return (lambda: tx(app)), (lambda: ty(app))
        return (lambda: tx(-app)), (lambda: ty(-app, dot_offset))

    def spread(gx, gy, full):
        """크기 비율(지금 크기 / 목표)만큼 모서리에서 제자리 쪽으로. gx·gy: 숫자 또는 블록을 만드는 함수."""
        if not callable(gx):
            gx, gy = (lambda v=gx: num(v)), (lambda v=gy: num(v))
        ratio = lambda: calc(size(), "DIVIDE", num(full))  # noqa: E731  (블록은 한 번씩만 쓴다: ID 중복 금지)
        return b.block("locate_xy", calc(num(CX), "PLUS", calc(calc(gx(), "MINUS", num(CX)), "MULTI", ratio())),
                       calc(num(CY), "PLUS", calc(calc(gy(), "MINUS", num(CY)), "MULTI", ratio())), None)

    def glide(gx, gy):
        """열려 있는 동안 자리가 바뀌면(창 전환 메뉴에서 창이 닫히는 등) 새 자리로 미끄러진다."""
        me = lambda p: b.block("coordinate_object", None, "self", None, p)  # noqa: E731
        return b.block("locate_xy", calc(me("x"), "PLUS", calc(calc(gx(), "MINUS", me("x")), "DIVIDE", num(4))),
                       calc(me("y"), "PLUS", calc(calc(gy(), "MINUS", me("y")), "DIVIDE", num(4))), None)

    for rank, name in enumerate(FRONTS[:-1]):  # 앞으로 신호가 차례로 이어진다 (첫 부품이 다음 신호를 보냄)
        first = next(p[0] for p in parts if p[5] == rank)
        ctx.add_thread(first, [on(name), w.front(), cast_wait(FRONTS[rank + 1])])
        for sc, *_, r, _ in parts:
            if r == rank and sc is not first:
                ctx.add_thread(sc, [on(name), w.front()])
    closed = lambda app: b.compare(b.item("창 열림", num(app)), "EQUAL", num(0))  # noqa: E731
    for sc, x, y, full, start, rank, app in parts:
        gx, gy = where(x, y, app)
        # 스프라이트만: 시작 크기(판·무지개는 로고 크기)에서 목표 크기로 감속하며 (매 단계 남은 차이의 1/EASE)
        grow = [b.block("set_scale_size", num(start), None), spread(gx, gy, full), b.block("show", None),
                b.block("repeat_basic", num(OPEN_STEPS), None, bodies=([
                    b.block("change_scale_size", calc(calc(num(full), "MINUS", size()), "DIVIDE", num(EASE)), None),
                    spread(gx, gy, full)],)),
                b.block("set_scale_size", num(full), None), b.block("locate_xy", gx(), gy(), None)]
        if app is not None:  # 열려 있는 동안 자리를 따라간다 (닫히면 끝)
            a_ = abs(app)
            follow = b.block("repeat_while_true", b.both(b.state("런처 열림", 1), b.state("런처 움직임", 0)), "while", None,
                             bodies=([b.guard(b.both(b.state("런처 전환", 1), closed(a_)), b.block("hide", None)),
                                      glide(gx, gy)],))
            ctx.add_thread(sc, [on("런처 따라가기"), follow])  # 열기(기다리는 신호)와 따로: 끝나지 않는 반복이라
        if app is None:
            body = grow
        elif app > 0:  # 앱 단추: 창 전환(길게 누르기)이면 열린 창의 단추만
            body = [b.choose(b.both(b.state("런처 전환", 1), closed(app)), [b.block("hide", None)], grow)]
        else:  # 표시점: 창이 닫혀 있으면 숨김, 최소화면 흐리게
            dim = b.compare(b.item("창 열림", num(-app)), "EQUAL", num(2))
            body = [b.choose(closed(-app), [b.block("hide", None)],
                             [b.block("change_effect_amount", "transparency", num(0), None),
                              b.guard(dim, b.block("change_effect_amount", "transparency",
                                                   num(THEME["dock_dot"]["minimized_transparency"]), None))] + grow)]
        ctx.add_thread(sc, [on("런처 열기")] + body)
        ctx.add_thread(sc, [on("런처 닫기"),
                            b.block("repeat_basic", num(CLOSE_STEPS), None, bodies=([
                                b.block("change_scale_size", calc(num(0), "MINUS", calc(size(), "DIVIDE", num(CLOSE_EASE))), None),
                                spread(gx, gy, full)],)),
                            b.block("hide", None), b.block("set_scale_size", num(full), None),
                            b.block("locate_xy", gx(), gy(), None)])

    # ---- 버튼: HG 로고 ----
    # 그리기 순서: 독 바로 앞. 순서를 안 주면 장면 맨 뒤(배경 뒤)에 들어가 첫 창이 열리기 전까지 안 보였다
    # (window_compare로 찾음, 2026-12-28).
    lx, ly = CX + LOGO / 2, CY + LOGO / 2
    k = LOGO / ctx.object(*LOGO_SRC).owner["entity"]["width"]
    btn = ctx.clone_object(*LOGO_SRC, "home", "런처 버튼", before="dock", x=lx, y=ly, scaleX=k, scaleY=k, visible=True)
    btn.owner["sprite"]["sounds"] = []
    # 누르면 로고가 모서리를 붙인 채 잠깐 커졌다(POP) 돌아온다. 그동안 무지개·판이 로고 크기에서 커져 나온다.
    pop = [b.block("repeat_basic", num(4), None, bodies=([
               b.block("change_scale_size", calc(calc(num(POP), "MINUS", size()), "DIVIDE", num(2)), None),
               spread(lx, ly, LOGO)],)),
           b.block("repeat_basic", num(6), None, bodies=([
               b.block("change_scale_size", calc(calc(num(LOGO), "MINUS", size()), "DIVIDE", num(2)), None),
               spread(lx, ly, LOGO)],)),
           b.block("set_scale_size", num(LOGO), None), b.block("locate_xy", num(lx), num(ly), None)]
    ctx.add_thread(btn, [on("런처 열기")] + pop)
    # 무지개는 커지는 동안 점점 투명해져(로고가 메뉴로 번지는 느낌), 다 열리면 남색 판만 남는다. 닫을 때는 반대로.
    fade = lambda steps, start, step: [  # noqa: E731
        b.block("change_effect_amount", "transparency", num(start), None),
        b.block("repeat_basic", num(steps), None,
                bodies=([b.block("add_effect_amount", "transparency", num(step), None)],))]
    ctx.add_thread(rainbow, [on("런처 열기")] + fade(OPEN_STEPS, 0, round(100 / OPEN_STEPS, 2)))
    ctx.add_thread(rainbow, [on("런처 닫기")] + fade(CLOSE_STEPS, 100, round(-100 / CLOSE_STEPS, 2)))
    # 배치: 보이는 단추(전체 메뉴면 모두, 창 전환이면 열린 창) 수 k를 세고, 안쪽 호부터 차례로 표의 k번째 줄 자리를 준다.
    # 보이지 않는 단추는 자리를 그대로 둔다(다음에 보일 때 거기서 미끄러져 온다).
    shown = lambda app: b.either(b.state("런처 전환", 0), b.compare(b.item("창 열림", num(app)), "NOT_EQUAL", num(0)))  # noqa: E731
    lay = [b.set("런처 수", 0)] + [b.guard(shown(a), b.change("런처 수", 1)) for a in order]
    lay += [b.set("런처 번호", 0)]
    idx = lambda: calc(calc(calc(b.get("런처 수"), "MINUS", num(1)), "MULTI", num(n_apps)), "PLUS", b.get("런처 번호"))  # noqa: E731
    for a in order:
        lay.append(b.guard(shown(a), b.change("런처 번호", 1),
                           b.update("런처 x", num(a), b.item("런처 배치 x", idx())),
                           b.update("런처 y", num(a), b.item("런처 배치 y", idx()))))
    ctx.add_thread(btn, [on("런처 배치")] + lay)
    # 창 전환 메뉴가 열려 있는 동안 창이 닫히면(예: 타이머·다른 입력) 다시 배치한다 → 단추가 미끄러져 빈자리를 채운다
    ctx.add_thread(btn, [on("런처 따라가기"), b.block("repeat_while_true", b.state("런처 열림", 1), "while", None, bodies=([
        b.guard(b.state("런처 전환", 1), cast_wait("런처 배치")), b.block("wait_second", num(0.3), None)],))])
    open_seq = lambda switch: [b.set("런처 움직임", 1), b.set("런처 전환", switch), b.set("런처 열림", 1),  # noqa: E731
                               cast_wait("런처 배치"), cast_wait("런처 앞으로"), cast_wait("런처 열기"), b.set("런처 움직임", 0),
                               b.block("message_cast", mid("런처 따라가기"), None)]
    toggle = [b.choose(b.state("런처 길게", 1), [b.set("런처 길게", 0)],  # 길게 누른 뒤 떼기는 무시
                       [b.guard(b.state("런처 움직임", 0),
                                b.choose(b.state("런처 열림", 0), open_seq(0),
                                         [b.set("런처 움직임", 1), b.set("런처 열림", 0), cast_wait("런처 닫기"),
                                          b.set("런처 움직임", 0)]))])]
    ctx.add_thread(btn, [b.block("when_scene_start", None), b.set("런처 열림", 0), b.set("런처 움직임", 0),
                         b.set("런처 길게", 0), b.set("런처 전환", 0)])
    ctx.add_thread(btn, [b.block("when_object_click_canceled", None)] + toggle)
    # 길게 누르기(LONG초) = 창 전환: 열린 창의 단추만 보이는 메뉴 (누르면 그 창을 앞으로·최소화에서 되돌림)
    ctx.add_thread(btn, [b.block("when_object_click", None), b.block("wait_second", num(L["long_press"]), None),
                         b.guard(b.both(b.block("is_object_clicked", None),
                                        b.both(b.state("런처 열림", 0), b.state("런처 움직임", 0))),
                                 b.set("런처 길게", 1), *open_seq(1))])
    ctx.add_thread(btn, [on("독 앞으로"), w.front()])
    ctx.add_thread(btn, [on(FRONTS[-1]), w.front()])  # 메뉴가 열려도 판·단추 앞에

    mouse = lambda axis: b.block("coordinate_mouse", None, axis, None)  # noqa: E731

    d = lambda axis, c: calc(mouse(axis), "MINUS", num(c))  # noqa: E731
    sq = lambda axis, c: calc(d(axis, c), "MULTI", d(axis, c))  # noqa: E731
    in_panel = b.compare(calc(sq("x", CX), "PLUS", sq("y", CY)),
                         "LESS", num(RADIUS * RADIUS))
    ctx.add_thread(btn, [b.block("mouse_clicked", None),
                         b.guard(b.both(b.state("런처 열림", 1), b.state("런처 움직임", 0)),
                                 b.choose(in_panel, [], close_seq()))])  # 로고는 사분원 안: 로고 누르기는 버튼이 닫는다
