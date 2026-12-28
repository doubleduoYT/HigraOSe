"""창 UI 3차: 작은 앱 — 계산기(8)·시계(9)·메모(10) (ROADMAP_NEXT F6, 사용자 요청 2026-12-28).

docs/ADD_APP.md 순서 그대로: 앱마다 엔트리 장면(`calc`·`clock`·`notes`)을 만들고 그 안에 글상자 단추와 스크립트를
480×270 전체 화면 기준으로 넣은 뒤, `make_window`로 다른 앱과 똑같이 창으로 옮긴다(장면 시작 → 앱 열기, 계속 반복 →
창이 열린 동안, 좌표 → 창 좌표, 모바일·최대화 전체 화면). 옮긴 뒤 빈 장면은 지운다. DoubDu가 나중에 엔트리에서 앱을
다시 디자인하면 이 패치 대신 그 장면을 쓰면 된다.

- 계산기: 4칸 × 5줄 단추(C ← . ÷ / 7 8 9 × / 4 5 6 − / 1 2 3 + / 0 =). 사칙연산을 차례로(먼저 누른 연산부터).
  결과는 소수 9자리에서 반올림(0.1+0.2), 0으로 나누면 "오류". 위 작은 줄에 앞의 값과 연산.
- 시계: 지금 시각(오전/오후 h:mm:ss)·날짜, 스톱워치(시작/정지·초기화), 타이머(+1분·+10초·시작/취소).
  프로젝트 타이머로 재므로(이 작품은 타이머를 시작만 하고 초기화하지 않음, 확인) 창을 닫아도 계속 간다. 타이머가 끝나면
  `타이머 끝` 신호 → 616 알림("타이머", "시간이 다 됐어요"), 누르면 시계 창. 끝 검사는 숨은 시계 아이콘 오브젝트에서 늘 돈다.
- 메모: 셸 가상 파일 `/home/guest/notes.txt`(셸 FS 경로·종류·내용 세 리스트)를 보여 주고 고친다. 줄 나눔은 셸과 같은
  "рд". `줄 추가`(엔트리 묻고 기다리기), `마지막 줄 지우기`, `모두 지우기`. 셸에서 `cat notes.txt`로 같은 내용이 보인다.
  파일이 지워졌으면(셸 rm) 쓸 때 다시 만든다.
아이콘은 assets/window-round/build.py가 그린 icon_calc·icon_clock·icon_memo (home에 숨은 오브젝트, 런처가 복제).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FONT, ROUND_MANIFEST, THEME, VAR_TEMPLATE, make_window  # noqa: E402

ID = "v047-window-small-apps"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 계산기·시계·메모"

C = THEME["apps"]
TEMPLATE = ("home", "창 제목 1")          # 글상자 템플릿 (602가 만든 창 틀)
SPRITE_TEMPLATE = ("home", "0001_0.png9")
WINDOWED = set(range(1, 11))
NL = "рд"                                 # 셸 파일의 줄 나눔 (040 패치와 같음)
NOTES = "/home/guest/notes.txt"
ICONS = {8: ("계산기 아이콘", "icon_calc"), 9: ("시계 아이콘", "icon_clock"), 10: ("메모 아이콘", "icon_memo")}
VARS = ("계산 화면", "계산 앞값", "계산 연산", "계산 새로", "계산 결과",
        "스톱워치 상태", "스톱워치 누적", "스톱워치 시작", "타이머 상태", "타이머 설정", "타이머 끝시각", "타이머 남은",
        "메모 번호", "메모 찾기", "메모 위치", "메모 보기 번호", "메모 보기 찾기")
OPS = {1: "+", 2: "−", 3: "×", 4: "÷"}


def apply(ctx):
    for name in VARS:
        ctx.add_variable(VAR_TEMPLATE, name, 0)
    ctx.add_message("타이머 끝")
    from _window import Window
    b = Window(ctx).b
    num, text, calc, join = b.number, b.text, b.calc, b.join
    tap = lambda: b.block("when_object_click", None)  # noqa: E731  (글상자는 누를 때 이벤트, 616 참고)
    start = lambda: b.block("when_scene_start", None)  # noqa: E731
    forever = lambda *body: b.block("repeat_inf", None, None, bodies=(list(body),))  # noqa: E731
    wait = lambda s: b.block("wait_second", num(s), None)  # noqa: E731
    write = lambda value: b.block("text_write", value, None)  # noqa: E731
    date = lambda part: b.block("get_date", None, part, None)  # noqa: E731
    floor = lambda v: b.block("calc_operation", None, v, None, "floor")  # noqa: E731
    rnd = lambda v: b.block("calc_operation", None, v, None, "round")  # noqa: E731
    mod = lambda a, m: b.block("quotient_and_mod", None, a, None, num(m), None, "MOD")  # noqa: E731
    sub = lambda s, i, j: b.block("substring", None, s, None, b.atom(i), None, b.atom(j), None)  # noqa: E731
    index_of = lambda s, t: b.block("index_of_string", None, s, None, b.atom(t), None)  # noqa: E731
    char = lambda s, i: b.block("char_at", None, s, None, b.atom(i), None)  # noqa: E731
    replace = lambda s, a, c: b.block("replace_string", None, s, None, text(a), None, text(c), None)  # noqa: E731
    msg = lambda name: b.block("message_cast", ctx.message_id(name), None)  # noqa: E731

    def pad2(v):
        """두 자리: "0"을 붙인 뒤 끝 두 글자. v는 블록을 새로 만드는 함수(같은 블록을 두 곳에 쓰면 ID가 겹침)."""
        s = lambda: join(text("0"), v())  # noqa: E731
        return sub(s(), calc(b.length(s()), "MINUS", num(1)), b.length(s()))

    # 엔트리 글상자: textAlign 0 = 가운데, 1 = 왼쪽, 2 = 오른쪽. 글꼴은 "bold 20px 글꼴" 또는 "20px 글꼴" (원본 글상자와 같은
    # 꼴; "normal 20px …"로 쓰면 크기가 무시돼 아주 작게 나왔다, Tess 확인)
    def textbox(scene, name, x, y, w, h, value, size, bg="transparent", align=0, colour=None, wrap=True, bold=True):
        sc = ctx.clone_object(*TEMPLATE, scene, name)
        obj = sc.owner
        ctx.expect(obj["objectType"] == "textBox", "글상자 템플릿이 아님")
        obj["entity"].update(x=x, y=y, width=w, height=h, text=value, visible=True, bgColor=bg,
                             colour=colour or C["text"], lineBreak=wrap, fontSize=size, textAlign=align,
                             font=f"{'bold ' if bold else ''}{size}px {FONT}", scaleX=1, scaleY=1)
        obj["text"] = value
        obj["sprite"]["sounds"] = []
        return sc

    pictures = json.loads(ROUND_MANIFEST.read_text(encoding="utf-8"))["pictures"]
    for app, (name, pic) in ICONS.items():  # 런처가 복제할 숨은 아이콘 (한 변 32)
        spec = pictures[pic]
        sc = ctx.new_object_from(*SPRITE_TEMPLATE, "home", name, x=0, y=0, scaleX=0.5, scaleY=0.5, visible=False,
                                 picture={f: spec[f] for f in ("filename", "width", "height")})
        sc.owner["sprite"]["sounds"] = []

    # =========================== 계산기 (8) ===========================
    ctx.add_scene("calc", template="home")
    shown = lambda: b.get("계산 화면")  # noqa: E731
    reset = lambda: [b.set("계산 화면", text("0")), b.set("계산 앞값", 0), b.set("계산 연산", 0), b.set("계산 새로", 1)]  # noqa: E731

    def compute():
        res = lambda: b.get("계산 앞값")  # noqa: E731
        x = lambda: calc(shown(), "MULTI", num(1))  # noqa: E731
        ops = {1: "PLUS", 2: "MINUS", 3: "MULTI", 4: "DIVIDE"}
        body = [b.guard(b.state("계산 연산", k), b.set("계산 결과", calc(res(), op, x()))) for k, op in ops.items()]
        # 소수 9자리에서 반올림 (0.1 + 0.2 = 0.3)
        tidy = b.set("계산 화면", calc(rnd(calc(b.get("계산 결과"), "MULTI", num(1000000000))), "DIVIDE",
                                    num(1000000000)))
        return [b.choose(b.both(b.state("계산 연산", 4), b.compare(x(), "EQUAL", num(0))),
                         [b.set("계산 화면", text("오류")), b.set("계산 앞값", 0)],
                         body + [tidy])]

    # 단추: (글, 열, 줄, 너비 칸, 종류)
    rows = [["C", "←", ".", "÷"], ["7", "8", "9", "×"], ["4", "5", "6", "−"], ["1", "2", "3", "+"]]
    keys = [(t, c, r, 1) for r, row in enumerate(rows) for c, t in enumerate(row)] + [("0", 0, 4, 2), ("=", 2, 4, 2)]
    col_x, row_y, cw, rh = (-165, -55, 55, 165), (52, 12, -28, -68, -108), 104, 36
    for label, c, r, span in keys:
        x = col_x[c] if span == 1 else (col_x[c] + col_x[c + 1]) / 2
        w = cw if span == 1 else cw * 2 + 6
        kind = ("button_eq" if label == "=" else "button_clear" if label in "C←" else
                "button_op" if label in "÷×−+" else "button")
        sc = textbox("calc", f"단추 {label}", x, row_y[r], w, rh, label, 22, bg=C[kind])
        if label.isdigit():
            fresh = b.either(b.state("계산 새로", 1),
                             b.both(b.state("계산 화면", text("0")), b.compare(b.length(shown()), "EQUAL", num(1))))
            body = [b.choose(fresh, [b.set("계산 화면", text(label)), b.set("계산 새로", 0)],
                             [b.guard(b.compare(b.length(shown()), "LESS", num(12)),
                                      b.set("계산 화면", join(shown(), text(label))))])]
        elif label == ".":
            body = [b.choose(b.state("계산 새로", 1), [b.set("계산 화면", text("0.")), b.set("계산 새로", 0)],
                             [b.guard(b.compare(index_of(shown(), "."), "EQUAL", num(0)),
                                      b.set("계산 화면", join(shown(), text("."))))])]
        elif label == "C":
            body = reset()
        elif label == "←":
            body = [b.guard(b.state("계산 새로", 0),
                            b.choose(b.compare(b.length(shown()), "GREATER", num(1)),
                                     [b.set("계산 화면", sub(shown(), 1, calc(b.length(shown()), "MINUS", num(1))))],
                                     [b.set("계산 화면", text("0")), b.set("계산 새로", 1)]))]
        elif label == "=":
            body = [b.guard(b.compare(b.get("계산 연산"), "GREATER", num(0)),
                            *compute(), b.set("계산 연산", 0), b.set("계산 새로", 1))]
        else:
            k = next(k for k, v in OPS.items() if v == label)
            body = [b.guard(b.both(b.compare(b.get("계산 연산"), "GREATER", num(0)), b.state("계산 새로", 0)),
                            *compute()),
                    b.guard(b.compare(index_of(shown(), "오류"), "EQUAL", num(0)),
                            b.set("계산 앞값", calc(shown(), "MULTI", num(1))), b.set("계산 연산", k)),
                    b.set("계산 새로", 1)]
        ctx.add_thread(sc, [tap()] + body)
    expr = textbox("calc", "식", 20, 113, 400, 18, " ", 14, align=2, colour=C["dim"])
    display = textbox("calc", "화면", 0, 92, 440, 36, "0", 30, bg=C["display"], align=2)
    op_text = lambda: b.block("combine_something", None, b.get("계산 앞값"), None, text(" "), None)  # noqa: E731
    ctx.add_thread(display, [start()] + reset() + [forever(write(join(shown(), text(" "))), wait(0.05))])
    op_char = [b.guard(b.state("계산 연산", k), write(join(op_text(), text(v)))) for k, v in OPS.items()]
    ctx.add_thread(expr, [start(), forever(b.choose(b.state("계산 연산", 0), [write(text(" "))], op_char), wait(0.05))])
    make_window(ctx, 8, "calc", rename=lambda n: f"계산기 {n}", windowed=WINDOWED, before="셸 opclAnim3")
    ctx.delete_scene("calc")

    # =========================== 시계 (9) ===========================
    ctx.add_scene("clock", template="home")
    now = lambda: b.clock()  # noqa: E731

    def hms(seconds, tenths=False):
        """초 → m:ss(.t). seconds는 블록을 새로 만드는 함수."""
        m = floor(calc(seconds(), "DIVIDE", num(60)))
        s = pad2(lambda: floor(mod(seconds(), 60)))
        out = join(join(m, text(":")), s)
        if tenths:
            out = join(join(out, text(".")), floor(mod(calc(seconds(), "MULTI", num(10)), 10)))
        return out

    def clock_text():
        h = lambda: date("HOUR")  # noqa: E731
        h12 = lambda: calc(mod(calc(h(), "PLUS", num(11)), 12), "PLUS", num(1))  # noqa: E731
        tail = lambda hour=h12: join(join(join(join(hour(), text(":")), pad2(lambda: date("MINUTE"))), text(":")),  # noqa: E731
                            pad2(lambda: date("SECOND")))
        return b.choose(b.state("시계 24시간", 1), [write(tail(h))],  # 설정 › 24시간 시계 (619)
                        [b.choose(b.compare(h(), "LESS", num(12)), [write(join(text("오전 "), tail()))],
                                  [write(join(text("오후 "), tail()))])])

    sw = lambda: calc(b.get("스톱워치 누적"), "PLUS",  # noqa: E731
                      calc(b.get("스톱워치 상태"), "MULTI", calc(now(), "MINUS", b.get("스톱워치 시작"))))
    left = lambda: b.get("타이머 남은")  # noqa: E731
    big = textbox("clock", "시각", 0, 92, 440, 50, " ", 40)
    day = textbox("clock", "날짜", 0, 55, 300, 20, " ", 16, colour=C["dim"])
    ctx.add_thread(big, [start(), forever(clock_text(), wait(0.2))])
    ctx.add_thread(day, [start(), forever(write(join(join(join(join(join(date("YEAR"), text("년 ")), date("MONTH")),
                                                             text("월 ")), date("DAY")), text("일"))), wait(1))])
    # 스톱워치 (왼쪽 절반)
    textbox("clock", "스톱워치 이름", -120, 20, 200, 20, "스톱워치", 15, colour=C["dim"])
    sw_show = textbox("clock", "스톱워치", -120, -15, 200, 40, "0:00.0", 30, bg=C["display"])
    sw_go = textbox("clock", "스톱워치 시작", -165, -65, 100, 32, "시작", 18, bg=C["button_eq"])
    sw_reset = textbox("clock", "스톱워치 초기화", -75, -65, 70, 32, "초기화", 14, bg=C["button"])
    ctx.add_thread(sw_show, [start(), forever(write(hms(sw, True)), wait(0.05))])
    ctx.add_thread(sw_go, [start(), forever(b.choose(b.state("스톱워치 상태", 1), [write(text("정지"))],
                                                     [write(text("시작"))]), wait(0.1))])
    ctx.add_thread(sw_go, [tap(), b.choose(b.state("스톱워치 상태", 0),
                                           [b.set("스톱워치 시작", now()), b.set("스톱워치 상태", 1)],
                                           [b.set("스톱워치 누적", sw()), b.set("스톱워치 상태", 0)])])
    ctx.add_thread(sw_reset, [tap(), b.set("스톱워치 누적", 0), b.set("스톱워치 시작", now())])
    # 타이머 (오른쪽 절반): 설정(초)을 +로 늘리고 시작. 돌면 남은 시간, 끝나면 0:00
    textbox("clock", "타이머 이름", 120, 20, 200, 20, "타이머", 15, colour=C["dim"])
    tm_show = textbox("clock", "타이머", 120, -15, 200, 40, "1:00", 30, bg=C["display"])
    tm_go = textbox("clock", "타이머 시작", 75, -65, 100, 32, "시작", 18, bg=C["button_eq"])
    tm_min = textbox("clock", "타이머 1분", 150, -65, 46, 32, "+1분", 13, bg=C["button"])
    tm_sec = textbox("clock", "타이머 10초", 200, -65, 46, 32, "+10초", 12, bg=C["button"])
    tm_clear = textbox("clock", "타이머 0", 175, -102, 96, 26, "0으로", 12, bg=C["button_clear"])
    ctx.add_thread(tm_show, [start(), forever(
        b.choose(b.state("타이머 상태", 1), [write(hms(lambda: floor(left())))],
                 [write(hms(lambda: b.get("타이머 설정")))]), wait(0.1))])
    ctx.add_thread(tm_go, [start(), forever(b.choose(b.state("타이머 상태", 1), [write(text("취소"))],
                                                     [write(text("시작"))]), wait(0.1))])
    ctx.add_thread(tm_go, [tap(), b.choose(b.state("타이머 상태", 0),
                                           [b.guard(b.compare(b.get("타이머 설정"), "GREATER", num(0)),
                                                    b.set("타이머 끝시각", calc(now(), "PLUS", b.get("타이머 설정"))),
                                                    b.set("타이머 남은", b.get("타이머 설정")),
                                                    b.set("타이머 상태", 1))],
                                           [b.set("타이머 상태", 0)])])
    for sc, step in ((tm_min, 60), (tm_sec, 10)):
        ctx.add_thread(sc, [tap(), b.guard(b.both(b.state("타이머 상태", 0),
                                                  b.compare(b.get("타이머 설정"), "LESS", num(5999 - step))),
                                           b.change("타이머 설정", step))])
    ctx.add_thread(tm_clear, [tap(), b.guard(b.state("타이머 상태", 0), b.set("타이머 설정", 0))])
    make_window(ctx, 9, "clock", rename=lambda n: f"시계 {n}", windowed=WINDOWED, before="셸 opclAnim3")
    ctx.delete_scene("clock")
    # 창 밖에서도 도는 것: 처음 값, 타이머 남은 시간·끝. 숨은 시계 아이콘에 둔다(창이 닫혀도 돎. 창 관리자는 시작
    # 스레드가 하나여야 함)
    host = ctx.object("home", ICONS[9][0])
    ctx.add_thread(host, [start(), b.set("스톱워치 상태", 0), b.set("스톱워치 누적", 0), b.set("타이머 상태", 0),
                          b.set("타이머 설정", 60), b.set("타이머 남은", 0),
                          forever(b.guard(b.state("타이머 상태", 1),
                                          b.set("타이머 남은", calc(b.get("타이머 끝시각"), "MINUS", now())),
                                          b.guard(b.compare(left(), "LESS", num(0.05)),
                                                  b.set("타이머 남은", 0), b.set("타이머 상태", 0), msg("타이머 끝"))),
                                  wait(0.05))])

    # =========================== 메모 (10) ===========================
    ctx.add_scene("notes", template="home")
    paths, kinds, contents = "셸 FS 경로", "셸 FS 종류", "셸 FS 내용"
    # 파일 찾기: 메모 번호 = notes.txt의 리스트 번호 (없으면 0)
    # 파일 찾기: 번호 변수 = notes.txt의 리스트 번호 (없으면 0). 보이기 반복과 단추가 같은 변수를 쓰면 반복이 중간에
    # 0으로 되돌려 단추 쪽이 0번 항목을 읽었다(Tess 확인) → 보이기는 따로 (`메모 보기 번호`·`메모 보기 찾기`).
    def find(n="메모 번호", k="메모 찾기"):
        return [b.set(n, 0), b.set(k, 0),
                b.block("repeat_basic", b.size(paths), None, bodies=([
                    b.change(k, 1),
                    b.guard(b.compare(b.item(paths, b.get(k)), "EQUAL", text(NOTES)), b.set(n, b.get(k)))],))]
    ensure = lambda: find() + [  # noqa: E731
        b.guard(b.state("메모 번호", 0), b.append(paths, text(NOTES)), b.append(kinds, text("f")),
                             b.append(contents, text("")), b.set("메모 번호", b.size(paths)))]
    content = lambda: b.item(contents, b.get("메모 번호"))  # noqa: E731
    seen = lambda: b.item(contents, b.get("메모 보기 번호"))  # noqa: E731
    put = lambda v: b.update(contents, b.get("메모 번호"), v)  # noqa: E731
    page = textbox("notes", "내용", 0, 18, 440, 196, " ", 16, bg=C["display"], align=1, bold=False)
    add = textbox("notes", "줄 추가", -140, -108, 140, 32, "줄 추가", 16, bg=C["button_eq"])
    pop = textbox("notes", "마지막 줄", 15, -108, 150, 32, "마지막 줄 지우기", 14, bg=C["button"])
    wipe = textbox("notes", "모두 지우기", 160, -108, 120, 32, "모두 지우기", 14, bg=C["button_clear"])
    ctx.add_thread(page, [start(), forever(
        *find("메모 보기 번호", "메모 보기 찾기"),
        b.choose(b.state("메모 보기 번호", 0), [write(text("(메모 없음)"))],
                 [b.choose(b.compare(b.length(seen()), "EQUAL", num(0)), [write(text("(메모 없음)"))],
                           [write(replace(seen(), NL, "\n"))])]), wait(0.3))])
    answer = lambda: b.block("get_canvas_input_value", None)  # noqa: E731
    ctx.add_thread(add, [tap(), b.block("ask_and_wait", text("메모에 쓸 내용"), None),
                         b.guard(b.compare(b.length(answer()), "GREATER", num(0)),
                                 *ensure(),
                                 b.choose(b.compare(b.length(content()), "EQUAL", num(0)), [put(answer())],
                                          [put(join(join(content(), text(NL)), answer()))]))])
    # 마지막 줄: 끝에서부터 "рд"를 찾아 그 앞까지 남긴다 (없으면 빈 파일)
    ctx.add_thread(pop, [tap(), *find(), b.guard(
        b.compare(b.get("메모 번호"), "GREATER", num(0)),
        b.set("메모 위치", b.length(content())),
        b.block("repeat_while_true", b.both(
            b.compare(b.get("메모 위치"), "GREATER", num(1)),
            b.block("boolean_not", None, b.both(b.compare(char(content(), b.get("메모 위치")), "EQUAL", text(NL[1])),
                                                b.compare(char(content(), calc(b.get("메모 위치"), "MINUS", num(1))),
                                                          "EQUAL", text(NL[0]))), None)),
            "while", None, bodies=([b.change("메모 위치", -1)],)),
        b.choose(b.compare(b.get("메모 위치"), "GREATER", num(2)),
                 [put(sub(content(), 1, calc(b.get("메모 위치"), "MINUS", num(2))))], [put(text(""))]))])
    ctx.add_thread(wipe, [tap(), *find(), b.guard(b.compare(b.get("메모 번호"), "GREATER", num(0)), put(text("")))])
    make_window(ctx, 10, "notes", rename=lambda n: f"메모 {n}", windowed=WINDOWED, before="셸 opclAnim3")
    ctx.delete_scene("notes")
