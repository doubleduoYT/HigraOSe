"""창 UI: 날씨 앱 (앱 12, 사용자 요청 2026-12-28).

홈 위젯(619)과 같은 엔트리 날씨 확장 블록으로 도시 10곳의 오늘·내일·모레 최저/최고 기온과 하늘을 보여 준다.
HG OS 2에서 가져온 것은 "날씨 블록으로 기온 보이기"라는 생각뿐(그림·코드 없음).

- 위: `◀` 도시 이름 `▶` (서울·부산·대구·인천·광주·대전·울산·세종·강원·제주).
- 가운데: 오늘 하늘(크게) + 최저/최고. 아래: 내일·모레 카드.
- 날씨 블록의 지역 값은 고정된 고르기 칸이라 변수로 줄 수 없다 → 도시마다 갈래를 만든다.
- 데이터를 못 받으면 블록은 오류 없이 기본값(최저 0·최고 0, 하늘 검사는 모두 참)을 준다 → 그날 최저·최고가 모두 0이면
  "정보 없음"으로 보인다(가짜 날씨를 보이지 않음, 619와 같은 규칙). Tess는 외부 요청을 막아 이 경우만 확인할 수 있다.
- 도시를 바꾸면 바로, 아니면 10분마다 다시 받는다.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FONT, ROUND_MANIFEST, THEME, VAR_TEMPLATE, make_window  # noqa: E402

ID = "v047-window-weather"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 날씨 앱"

APP = 12
C = THEME["apps"]
TEMPLATE = ("home", "창 제목 1")
SPRITE_TEMPLATE = ("home", "0001_0.png9")
WINDOWED = set(range(1, 13))
CITIES = [("Seoul", "서울"), ("Busan", "부산"), ("Daegu", "대구"), ("Incheon", "인천"), ("Gwangju", "광주"),
          ("Daejeon", "대전"), ("Ulsan", "울산"), ("Sejong", "세종"), ("Gangwon", "강원"), ("Jeju", "제주")]
DAYS = [("today", "오늘"), ("tomorrow", "내일"), ("After_2_days", "모레")]
SKY = [("sunny", "맑음"), ("partly_cloudy", "구름조금"), ("cloudy", "흐림"), ("rainy", "비"),
       ("sleet", "눈비"), ("snowy", "눈")]  # 619와 같은 차례: 처음 맞는 것
REFRESH = THEME["widgets"]["refresh"]


def apply(ctx):
    ctx.add_variable(VAR_TEMPLATE, "날씨 앱 도시", 1)
    for _, day in DAYS:
        for part in ("최저", "최고", "하늘"):
            ctx.add_variable(VAR_TEMPLATE, f"날씨 {day} {part}", 0)
    ctx.add_message("날씨 앱 고침")
    exp = ctx.project.setdefault("expansionBlocks", [])
    if "weather" not in exp:
        exp.append("weather")
    from _window import Window
    b = Window(ctx).b
    num, text, join = b.number, b.text, b.join
    tap = lambda: b.block("when_object_click", None)  # noqa: E731
    start = lambda: b.block("when_scene_start", None)  # noqa: E731
    forever = lambda *body: b.block("repeat_inf", None, None, bodies=(list(body),))  # noqa: E731
    wait = lambda s: b.block("wait_second", num(s), None)  # noqa: E731
    write = lambda value: b.block("text_write", value, None)  # noqa: E731
    char = lambda s, i: b.block("char_at", None, s, None, b.atom(i), None)  # noqa: E731
    refresh = lambda: b.block("message_cast", ctx.message_id("날씨 앱 고침"), None)  # noqa: E731

    def raw(kind, *params):  # 619와 같음: 있는 블록의 틀에 종류·값만 바꾼다
        blk = b.block("get_date", None, "YEAR", None)
        blk.update(type=kind, params=list(params))
        return blk

    def textbox(name, x, y, w, h, value, size, bg="transparent", colour=None, bold=True):
        sc = ctx.clone_object(*TEMPLATE, "weather", name)
        obj = sc.owner
        ctx.expect(obj["objectType"] == "textBox", "글상자 템플릿이 아님")
        obj["entity"].update(x=x, y=y, width=w, height=h, text=value, visible=True, bgColor=bg,
                             colour=colour or C["text"], lineBreak=True, fontSize=size, textAlign=0,
                             font=f"{'bold ' if bold else ''}{size}px {FONT}", scaleX=1, scaleY=1)
        obj["text"] = value
        obj["sprite"]["sounds"] = []
        return sc

    spec = json.loads(ROUND_MANIFEST.read_text(encoding="utf-8"))["pictures"]["icon_weather"]
    icon = ctx.new_object_from(*SPRITE_TEMPLATE, "home", "날씨 아이콘", x=0, y=0, scaleX=0.5, scaleY=0.5, visible=False,
                               picture={f: spec[f] for f in ("filename", "width", "height")})
    icon.owner["sprite"]["sounds"] = []

    ctx.add_scene("weather", template="home")
    prev = textbox("이전 도시", -175, 100, 56, 30, "◀", 16, bg=C["button_op"])
    city = textbox("도시", 0, 100, 220, 34, CITIES[0][1], 24)
    nxt = textbox("다음 도시", 175, 100, 56, 30, "▶", 16, bg=C["button_op"])
    today_sky = textbox("오늘 하늘", 0, 45, 300, 40, " ", 30)
    today_temp = textbox("오늘 기온", 0, 8, 300, 24, " ", 17, colour=C["dim"], bold=False)
    cards = [textbox(f"{day} 카드", x, -78, 190, 92, " ", 16, bg=C["display"])
             for (_, day), x in zip(DAYS[1:], (-105, 105))]
    note = textbox("안내", 0, -130, 440, 16, "엔트리 날씨 정보 · 10분마다 새로", 11, colour=C["dim"], bold=False)

    # ---- 받기: 도시마다 갈래 (지역 값은 고르기 칸이라) ----
    def load(code):
        out = []
        for day, label in DAYS:
            area = lambda: raw("get_korea_area_code", code, "all")  # noqa: E731
            out += [b.set(f"날씨 {label} 최저", raw("get_day_weather_data", day, area(), "the_lowest_temperature")),
                    b.set(f"날씨 {label} 최고", raw("get_day_weather_data", day, area(), "the_highest_temperature"))]
            chain = [b.set(f"날씨 {label} 하늘", text(""))]
            for key, name in reversed(SKY):
                chain = [b.choose(raw("check_city_weather", day, code, "all", key),
                                  [b.set(f"날씨 {label} 하늘", text(name))], chain)]
            out += chain
        return out
    branch = []
    for i, (code, _) in reversed(list(enumerate(CITIES, 1))):
        branch = [b.choose(b.state("날씨 앱 도시", i), load(code), branch)] if branch else load(code)
    ctx.add_thread(city, [b.block("when_message_cast", None, ctx.message_id("날씨 앱 고침")),
                          b.set(f"날씨 {DAYS[0][1]} 하늘", text("…"))] + branch)
    ctx.add_thread(city, [start(), refresh(), forever(wait(REFRESH), refresh())])
    names = "".join(f"{n:　<2}" for _, n in CITIES)  # 이름 두 글자씩 (모두 두 글자)
    ctx.expect(all(len(n) == 2 for _, n in CITIES), "도시 이름은 두 글자")
    ctx.add_thread(city, [start(), forever(
        write(join(char(text(names), b.calc(b.calc(b.get("날씨 앱 도시"), "MULTI", num(2)), "MINUS", num(1))),
                   char(text(names), b.calc(b.get("날씨 앱 도시"), "MULTI", num(2))))), wait(0.15))])
    n = len(CITIES)
    ctx.add_thread(prev, [tap(), b.choose(b.compare(b.get("날씨 앱 도시"), "GREATER", num(1)),
                                          [b.change("날씨 앱 도시", -1)], [b.set("날씨 앱 도시", n)]), refresh()])
    ctx.add_thread(nxt, [tap(), b.choose(b.compare(b.get("날씨 앱 도시"), "LESS", num(n)),
                                         [b.change("날씨 앱 도시", 1)], [b.set("날씨 앱 도시", 1)]), refresh()])

    # ---- 보이기 ----
    def missing(label):
        return b.both(b.state(f"날씨 {label} 최저", 0), b.state(f"날씨 {label} 최고", 0))

    def temps(label):
        return join(join(join(text("최저 "), b.get(f"날씨 {label} 최저")), text("° / 최고 ")),
                    join(b.get(f"날씨 {label} 최고"), text("°")))
    t = DAYS[0][1]
    ctx.add_thread(today_sky, [start(), forever(
        b.choose(b.state(f"날씨 {t} 하늘", "…"), [write(text("받는 중…"))],
                 [b.choose(missing(t), [write(text("날씨 정보 없음"))], [write(b.get(f"날씨 {t} 하늘"))])]), wait(0.3))])
    ctx.add_thread(today_temp, [start(), forever(
        b.choose(missing(t), [write(text("엔트리에서 실행하면 보여요"))], [write(temps(t))]), wait(0.3))])
    for card, (_, label) in zip(cards, DAYS[1:]):
        ctx.add_thread(card, [start(), forever(
            b.choose(missing(label), [write(text(f"{label}\n정보 없음"))],
                     [write(join(join(join(text(f"{label}\n"), b.get(f"날씨 {label} 하늘")), text("\n")),
                                 join(join(b.get(f"날씨 {label} 최저"), text("° / ")),
                                      join(b.get(f"날씨 {label} 최고"), text("°")))))]), wait(0.3))])
    del note

    make_window(ctx, APP, "weather", rename=lambda n_: f"날씨 {n_}", windowed=WINDOWED, before="셸 opclAnim3")
    ctx.delete_scene("weather")
