"""창 UI: 홈 위젯 — 시계·날씨 + 설정의 위젯 켜기/끄기 (사용자 요청 2026-12-28, HG OS 2의 위젯을 다시 씀).

HG OS 2 Beta v2.0.6 홈에 있던 기능을 이 작품의 창 UI 방식으로 다시 만들었다(그림은 쓰지 않음: HG OS 2 그림은 대부분
출처가 불분명한 인터넷 그림이라 카드는 build.py가 그린다. 블록 동작만 참고):
- HG OS 2 `글상자10`(연/월/일 오전·오후 시:분:초) → **시계 위젯**: 오전/오후 h:mm, M월 D일 요일.
- HG OS 2 `최소~최대기온(°C)`(엔트리 날씨 확장 블록, 서울 오늘 최저·최고) → **날씨 위젯**: 서울 · 하늘(맑음·구름조금·
  흐림·비·눈비·눈), 최저/최고 기온. 프로젝트 `expansionBlocks`에 "weather"를 넣는다(HG OS 2와 같음).
  엔트리 날씨 블록은 데이터를 못 받으면 오류 없이 기본값(최저 0, 최고 0, 구름조금)을 준다(EntryJS 4.0.22 확인) →
  최저·최고가 모두 0이면 "날씨 정보 없음". Tess 시연은 외부 요청을 막으므로 이 경우만 확인된다.
- HG OS 2 `추가 설정 › 위젯2`·`스위치` + 변수 `위젯1` → **설정 창의 `홈 위젯` 켜기/끄기** (변수 `위젯 켜짐`, 처음 1).
위젯은 home의 바탕(bg1) 바로 앞에 넣어 모든 창·독 뒤에 있다.
**설정 창(6) 다시 만들기**: 예전 설정 창은 사실 예전 런처 화면(more: 아래에서 올라오는 판 + 음악·HGAI 아이콘)이었다.
사용자 요청으로 지우고(런처는 614 사분원 메뉴), more 장면에 새 설정 내용(지금은 `화면 › 홈 위젯` 켜기/끄기)을 넣는다.
606이 이 장면을 창 6으로 옮기므로 이 패치는 606보다 먼저. 음악·HGAI 아이콘은 런처 그림 원본으로 home에 숨겨 둔다.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FONT, ROUND_MANIFEST, THEME, VAR_TEMPLATE, Window  # noqa: E402

ID = "v047-window-widgets"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 홈 위젯(시계·날씨), 새 설정 창(예전 런처 화면 지움)"
SETTINGS_VARS = {"시계 24시간": 0, "애니 켜짐": 1}
OLD_LAUNCHER = ("opclAnim4", "longDock", "bg3", "backButton4")       # more: 예전 런처 화면 (지움)
ICON_SOURCES = {"musicIcon": "아이콘 원본 음악", "HGAIIcon": "아이콘 원본 HGAI"}  # 런처(614)가 아이콘 그림으로 복제

WD = THEME["widgets"]
TEXT = THEME["apps"]["text"]
DIM = THEME["apps"]["dim"]
TEMPLATE = ("home", "창 제목 1")
SPRITE_TEMPLATE = ("home", "0001_0.png9")
BACKGROUND = "bg1"                       # home 바탕: 위젯은 이 바로 앞
SKY = [("sunny", "맑음"), ("partly_cloudy", "구름조금"), ("cloudy", "흐림"), ("rainy", "비"),
       ("sleet", "눈비"), ("snowy", "눈")]
WEEK = "일월화수목금토"                   # get_date DAY_OF_WEEK = 0(일요일)–6


def apply(ctx):
    w = Window(ctx)
    b = w.b
    for name in ("날씨 최저", "날씨 최고", "날씨 하늘"):
        ctx.add_variable(VAR_TEMPLATE, name, 0)
    ctx.add_variable(VAR_TEMPLATE, "위젯 켜짐", 1)
    for name, value in SETTINGS_VARS.items():  # 설정 창의 다른 항목 (616·618·619 시계, 621 애니메이션이 읽는다)
        ctx.add_variable(VAR_TEMPLATE, name, value)
    exp = ctx.project.setdefault("expansionBlocks", [])
    if "weather" not in exp:
        exp.append("weather")
    num, text, calc, join = b.number, b.text, b.calc, b.join
    start = lambda: b.block("when_scene_start", None)  # noqa: E731
    forever = lambda *body: b.block("repeat_inf", None, None, bodies=(list(body),))  # noqa: E731
    wait = lambda s: b.block("wait_second", num(s), None)  # noqa: E731
    write = lambda value: b.block("text_write", value, None)  # noqa: E731
    date = lambda part: b.block("get_date", None, part, None)  # noqa: E731
    mod = lambda a, m: b.block("quotient_and_mod", None, a, None, num(m), None, "MOD")  # noqa: E731
    char = lambda s, i: b.block("char_at", None, s, None, b.atom(i), None)  # noqa: E731
    sub = lambda s, i, j: b.block("substring", None, s, None, b.atom(i), None, b.atom(j), None)  # noqa: E731

    def raw(kind, *params):
        """이 작품에 아직 없는 블록(날씨 확장): 있는 블록의 틀에 종류·값만 바꾼다. 값 모양은 HG OS 2 원본과 같음."""
        blk = b.block("get_date", None, "YEAR", None)
        blk.update(type=kind, params=list(params))
        return blk

    def pad2(v):
        s = lambda: join(text("0"), v())  # noqa: E731
        return sub(s(), calc(b.length(s()), "MINUS", num(1)), b.length(s()))

    def textbox(scene, name, x, y, width, height, value, size, bg="transparent", colour=TEXT, before=None, bold=True,
                visible=True):
        sc = ctx.clone_object(*TEMPLATE, scene, name, before=before)
        obj = sc.owner
        ctx.expect(obj["objectType"] == "textBox", "글상자 템플릿이 아님")
        obj["entity"].update(x=x, y=y, width=width, height=height, text=value, visible=visible, bgColor=bg,
                             colour=colour, lineBreak=True, fontSize=size, textAlign=0,
                             font=f"{'bold ' if bold else ''}{size}px {FONT}", scaleX=1, scaleY=1)
        obj["text"] = value
        obj["sprite"]["sounds"] = []
        return sc

    pictures = json.loads(ROUND_MANIFEST.read_text(encoding="utf-8"))["pictures"]

    def card(name, pic, x, y):
        spec = pictures[pic]
        sc = ctx.new_object_from(*SPRITE_TEMPLATE, "home", name, before=BACKGROUND, x=x, y=y, scaleX=0.5,
                                 scaleY=0.5, visible=True,
                                 picture={f: spec[f] for f in ("filename", "width", "height")})
        sc.owner["sprite"]["sounds"] = []
        return sc

    # 그리기 순서: before=bg1은 bg1 바로 앞에 넣으므로 먼저 만든 것이 앞 → 글자 먼저, 카드 나중
    cx, cy, cw, ch = WD["clock"]
    clock = textbox("home", "위젯 시각", cx, cy + 9, cw - 12, 30, " ", WD["time_font"], before=BACKGROUND)
    day = textbox("home", "위젯 날짜", cx, cy - 17, cw - 12, 14, " ", WD["date_font"], colour=DIM, before=BACKGROUND)
    wx, wy, ww, wh = WD["weather"]
    sky = textbox("home", "위젯 날씨", wx, wy + 8, ww - 12, 16, " ", WD["weather_font"], before=BACKGROUND)
    temp = textbox("home", "위젯 기온", wx, wy - 9, ww - 12, 14, " ", WD["weather_font"] - 1, colour=DIM,
                   before=BACKGROUND, bold=False)
    clock_card = card("위젯 시계 카드", "widget_clock", cx, cy)
    weather_card = card("위젯 날씨 카드", "widget_weather", wx, wy)

    # 시계: 오전/오후 h:mm (잠금 화면·트레이와 같은 규칙), M월 D일 요일
    h = lambda: date("HOUR")  # noqa: E731
    h12 = lambda: calc(mod(calc(h(), "PLUS", num(11)), 12), "PLUS", num(1))  # noqa: E731
    tail = lambda hour=h12: join(join(hour(), text(":")), pad2(lambda: date("MINUTE")))  # noqa: E731
    ctx.add_thread(clock, [start(), forever(
        b.choose(b.state("시계 24시간", 1), [write(tail(h))],  # 설정 › 24시간 시계
                 [b.choose(b.compare(h(), "LESS", num(12)), [write(join(text("오전 "), tail()))],
                           [write(join(text("오후 "), tail()))])]), wait(0.5))])
    weekday = lambda: char(text(WEEK), calc(date("DAY_OF_WEEK"), "PLUS", num(1)))  # noqa: E731
    ctx.add_thread(day, [start(), forever(
        write(join(join(join(join(join(date("MONTH"), text("월 ")), date("DAY")), text("일 ")), weekday()),
                   text("요일"))), wait(1))])

    # 날씨: 서울 오늘. 하늘은 차례로 물어 처음 맞는 것 (확장 블록은 같은 데이터를 다시 받는다)
    area = lambda: raw("get_korea_area_code", WD["city"], "all")  # noqa: E731
    day_data = lambda key: raw("get_day_weather_data", "today", area(), key)  # noqa: E731
    is_sky = lambda key: raw("check_city_weather", "today", WD["city"], "all", key)  # noqa: E731
    chain = [b.set("날씨 하늘", text(""))]
    for key, label in reversed(SKY):
        chain = [b.choose(is_sky(key), [b.set("날씨 하늘", text(label))], chain)]
    missing = lambda: b.both(b.state("날씨 최저", 0), b.state("날씨 최고", 0))  # noqa: E731
    ctx.add_thread(sky, [start(), write(text(f"{WD['city_label']} 날씨")), forever(
        b.set("날씨 최저", day_data("the_lowest_temperature")),
        b.set("날씨 최고", day_data("the_highest_temperature")),
        *chain,
        b.choose(missing(), [write(text("날씨 정보 없음"))],
                 [write(join(text(f"{WD['city_label']} · "), b.get("날씨 하늘")))]),
        wait(WD["refresh"]))])
    ctx.add_thread(temp, [start(), forever(
        b.choose(missing(), [write(text("엔트리에서 실행하면 보여요"))],
                 [write(join(join(join(text("최저 "), b.get("날씨 최저")), text("° / 최고 ")),
                             join(b.get("날씨 최고"), text("°"))))]), wait(1))])
    # 켜기/끄기
    # 켜고 끌 때 서서히 사라지고 나타난다(사용자 요청 "끊기면서 바뀌는 거 자연스럽게", 8단계 ≈ 0.13초)
    eff = lambda v: b.block("change_effect_amount", "transparency", num(v), None)  # noqa: E731
    add = lambda v: b.block("add_effect_amount", "transparency", num(v), None)  # noqa: E731
    steps = lambda v: b.block("repeat_basic", num(8), None, bodies=([add(v)],))  # noqa: E731
    # 글상자에는 투명도 효과가 없다(Tess: change_effect_amount 오류) → 글은 끌 때 먼저 숨고 켤 때 판이 다 나타난 뒤 보인다
    for sc in (clock_card, weather_card):
        ctx.add_thread(sc, [start(), eff(0), b.block("show", None), forever(
            b.block("wait_until_true", b.state("위젯 켜짐", 0), None), steps(12.5), b.block("hide", None),
            b.block("wait_until_true", b.state("위젯 켜짐", 1), None), eff(100), b.block("show", None), steps(-12.5), eff(0))])
    for sc in (clock, day, sky, temp):
        ctx.add_thread(sc, [start(), b.block("show", None), forever(
            b.block("wait_until_true", b.state("위젯 켜짐", 0), None), b.block("hide", None),
            b.block("wait_until_true", b.state("위젯 켜짐", 1), None), b.block("wait_second", num(0.15), None),
            b.guard(b.state("위젯 켜짐", 1), b.block("show", None)))])

    # ---- 예전 런처 화면(more: 올라오는 판 + 음악·HGAI 아이콘)을 지운다 (사용자 요청 2026-12-28) ----
    # 런처는 614의 사분원 메뉴가 맡는다. 음악·HGAI 아이콘 그림은 그 메뉴가 쓰므로 home에 숨은 원본으로만 남긴다(스크립트 없음).
    # opclAnim4가 아이콘 좌표를 읽으므로 먼저 지운다.
    for name in OLD_LAUNCHER:
        ctx.remove_object("more", name)
    for name, new in ICON_SOURCES.items():
        def hide(e):
            e.update(visible=False)
        sc = ctx.move_object("more", name, "home", new_name=new, before="dock", transform=hide)
        sc.threads[:] = []
        sc.dirty = True
        ctx.touch(sc, "script", sc.owner["id"], "예전 런처 아이콘 → 숨은 아이콘 원본 (스크립트 지움)")

    # ---- 새 설정 (more 장면, 606이 창 6으로 옮긴다) ----
    lx, ly = WD["switch_label"]
    sx, sy, sw, sh = WD["switch"]
    head = textbox("more", "화면", -160, 95, 120, 20, "화면", 14, colour=DIM)
    label = textbox("more", "위젯 이름", lx, ly, 130, 24, "홈 위젯", 18)
    switch = textbox("more", "위젯 스위치", sx, sy, sw, sh, "● 켜짐", 16, bg=WD["switch_on"])
    note = textbox("more", "위젯 설명", 0, ly - 30, 400, 18, "홈 화면 오른쪽 위의 시계·날씨 위젯을 보이거나 숨겨요", 12,
                   colour=DIM, bold=False)
    # 바탕색 바꾸기 블록(이 작품에 아직 없음): text_change_bg_color(text_color("#색")) (EntryJS 4.0.22 정의와 같음)
    bg = lambda colour: raw("text_change_bg_color", raw("text_color", colour[:7]), None)  # noqa: E731
    def wire(switch, var):
        ctx.add_thread(switch, [b.block("when_object_click", None),
                                b.set(var, calc(num(1), "MINUS", b.get(var)))])
        ctx.add_thread(switch, [start(), forever(
            b.choose(b.state(var, 1), [write(text("● 켜짐")), bg(WD["switch_on"])],
                     [write(text("○ 꺼짐")), bg(WD["switch_off"])]), wait(0.1))])
    wire(switch, "위젯 켜짐")
    # 다른 항목: 한 줄에 이름·스위치, 아래 설명 (줄 간격 ROW)
    ROW = 58
    for i, (key, title, var, desc) in enumerate([
            ("시계 형식", "24시간 시계", "시계 24시간", "트레이·위젯·시계 앱의 시각을 13:05처럼 보여요"),
            ("애니", "애니메이션", "애니 켜짐", "창을 열고 닫고 줄일 때 움직이는 효과를 켜거나 꺼요")], 1):
        y = ly - ROW * i
        textbox("more", f"{key} 이름", lx, y, 130, 24, title, 18)
        sw_ = textbox("more", f"{key} 스위치", sx, sy - ROW * i, sw, sh, "● 켜짐", 16, bg=WD["switch_on"])
        textbox("more", f"{key} 설명", 0, y - 30, 400, 18, desc, 12, colour=DIM, bold=False)
        wire(sw_, var)
