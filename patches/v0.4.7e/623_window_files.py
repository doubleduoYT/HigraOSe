"""창 UI: 파일 관리자 (앱 11, 사용자 요청 2026-12-28 "나머지 해", ROADMAP 3차 묶음).

셸의 가상 파일 시스템(리스트 `셸 FS 경로`·`셸 FS 종류`(d/f)·`셸 FS 내용`, 줄 나눔 "рд")을 창으로 본다.
618과 같은 방법(docs/ADD_APP.md): 장면 `files`를 만들어 글상자 단추·스크립트를 넣고 make_window로 창 11에 옮긴다.

- 위: `위로`(상위 폴더, 파일을 보고 있으면 목록으로) + 지금 경로.
- 목록: 지금 폴더 바로 아래 항목을 6줄씩(폴더는 이름 뒤 "/"). 줄을 누르면 폴더는 들어가고 파일은 내용을 본다.
- 아래: `◀`·쪽 표시·`▶`.
- 목록 만들기(`파일 새로`): 모든 경로를 한 번 훑어 "지금 경로/"로 시작하고 그 뒤에 "/"가 없는 것만 `파일 목록`·`파일 목록 번호`에.
- 읽기 전용(셸의 write·rm 등은 셸에서). 처음 경로 /home/guest.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FONT, LIST_TEMPLATE, ROUND_MANIFEST, THEME, VAR_TEMPLATE, make_window  # noqa: E402

ID = "v047-window-files"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 파일 관리자"

APP = 11
C = THEME["apps"]
TEMPLATE = ("home", "창 제목 1")
SPRITE_TEMPLATE = ("home", "0001_0.png9")
WINDOWED = set(range(1, 12))
NL = "рд"
HOME = "/home/guest"
ROWS = 6
VARS = {"파일 경로": HOME, "파일 쪽": 0, "파일 i": 0, "파일 보는 중": 0, "파일 보기 번호": 0, "파일 앞": "",
        "파일 나머지": "", "파일 위치": 0, "파일 줄 번호": 0}
PATHS, KINDS, CONTENTS = "셸 FS 경로", "셸 FS 종류", "셸 FS 내용"


def apply(ctx):
    for name, value in VARS.items():
        ctx.add_variable(VAR_TEMPLATE, name, value)
    for name in ("파일 목록", "파일 목록 번호"):
        ctx.add_list(LIST_TEMPLATE, name, [])
    ctx.add_message("파일 새로")
    from _window import Window
    b = Window(ctx).b
    num, text, calc, join = b.number, b.text, b.calc, b.join
    tap = lambda: b.block("when_object_click", None)  # noqa: E731
    start = lambda: b.block("when_scene_start", None)  # noqa: E731
    forever = lambda *body: b.block("repeat_inf", None, None, bodies=(list(body),))  # noqa: E731
    wait = lambda s: b.block("wait_second", num(s), None)  # noqa: E731
    write = lambda value: b.block("text_write", value, None)  # noqa: E731
    sub = lambda s, i, j: b.block("substring", None, s, None, b.atom(i), None, b.atom(j), None)  # noqa: E731
    index_of = lambda s, t: b.block("index_of_string", None, s, None, b.atom(t), None)  # noqa: E731
    char = lambda s, i: b.block("char_at", None, s, None, b.atom(i), None)  # noqa: E731
    replace = lambda s, a, c: b.block("replace_string", None, s, None, text(a), None, text(c), None)  # noqa: E731
    refresh = lambda: b.block("message_cast_wait", ctx.message_id("파일 새로"), None)  # noqa: E731
    floor = lambda v: b.block("calc_operation", None, v, None, "floor")  # noqa: E731

    def textbox(name, x, y, w, h, value, size, bg="transparent", align=0, colour=None, bold=True):
        sc = ctx.clone_object(*TEMPLATE, "files", name)
        obj = sc.owner
        ctx.expect(obj["objectType"] == "textBox", "글상자 템플릿이 아님")
        obj["entity"].update(x=x, y=y, width=w, height=h, text=value, visible=True, bgColor=bg,
                             colour=colour or C["text"], lineBreak=True, fontSize=size, textAlign=align,
                             font=f"{'bold ' if bold else ''}{size}px {FONT}", scaleX=1, scaleY=1)
        obj["text"] = value
        obj["sprite"]["sounds"] = []
        return sc

    # 런처가 복제할 숨은 아이콘
    spec = json.loads(ROUND_MANIFEST.read_text(encoding="utf-8"))["pictures"]["icon_files"]
    icon = ctx.new_object_from(*SPRITE_TEMPLATE, "home", "파일 아이콘", x=0, y=0, scaleX=0.5, scaleY=0.5, visible=False,
                               picture={f: spec[f] for f in ("filename", "width", "height")})
    icon.owner["sprite"]["sounds"] = []

    ctx.add_scene("files", template="home")
    up = textbox("위로", -190, 108, 80, 28, "↑ 위로", 15, bg=C["button_op"])
    bar = textbox("경로", 45, 108, 370, 28, HOME, 15, bg=C["display"], align=1, bold=False)
    rows = [textbox(f"줄 {i}", 0, 72 - 31 * (i - 1), 440, 27, " ", 15, bg=C["button"], align=1, bold=False)
            for i in range(1, ROWS + 1)]
    prev = textbox("이전 쪽", -150, -112, 70, 26, "◀", 15, bg=C["button_op"])
    page = textbox("쪽", 0, -112, 120, 26, "1 / 1", 14, colour=C["dim"])
    nxt = textbox("다음 쪽", 150, -112, 70, 26, "▶", 15, bg=C["button_op"])
    view = textbox("보기", 0, -16, 440, 212, " ", 15, bg=C["display"], align=1, bold=False)
    view.owner["entity"]["visible"] = False

    # ---- 목록 만들기: 지금 경로 바로 아래 항목 ----
    prefix = lambda: b.get("파일 앞")  # noqa: E731
    path_i = lambda: b.item(PATHS, b.get("파일 i"))  # noqa: E731
    starts = lambda: b.compare(sub(path_i(), 1, b.length(prefix())), "EQUAL", prefix())  # noqa: E731
    deeper = lambda: b.compare(b.length(path_i()), "GREATER", b.length(prefix()))  # noqa: E731
    rest = lambda: b.get("파일 나머지")  # noqa: E731
    ctx.add_thread(bar, [b.block("when_message_cast", None, ctx.message_id("파일 새로")),
        b.clear_list("파일 목록"), b.clear_list("파일 목록 번호"),
        b.choose(b.compare(b.get("파일 경로"), "EQUAL", text("/")), [b.set("파일 앞", text("/"))],
                 [b.set("파일 앞", join(b.get("파일 경로"), text("/")))]),
        b.set("파일 i", 0),
        b.block("repeat_basic", b.size(PATHS), None, bodies=([
            b.change("파일 i", 1),
            b.guard(deeper(),
                    b.guard(starts(),
                            b.set("파일 나머지", sub(path_i(), calc(b.length(prefix()), "PLUS", num(1)), b.length(path_i()))),
                            b.guard(b.compare(index_of(rest(), "/"), "EQUAL", num(0)),
                                    b.choose(b.compare(b.item(KINDS, b.get("파일 i")), "EQUAL", text("d")),
                                             [b.append("파일 목록", join(rest(), text("/")))],
                                             [b.append("파일 목록", rest())]),
                                    b.append("파일 목록 번호", b.get("파일 i")))))],)),
        b.guard(b.compare(calc(b.get("파일 쪽"), "MULTI", num(ROWS)), "NOT_EQUAL", num(0)),
                b.guard(b.compare(calc(b.get("파일 쪽"), "MULTI", num(ROWS)), "GREATER_OR_EQUAL", b.size("파일 목록")),
                        b.set("파일 쪽", 0)))])
    ctx.add_thread(bar, [start(), b.set("파일 쪽", 0), b.set("파일 보는 중", 0), refresh()])
    shown_path = lambda: b.choose(b.state("파일 보는 중", 1),  # noqa: E731
                                  [write(b.item(PATHS, b.get("파일 보기 번호")))], [write(b.get("파일 경로"))])
    ctx.add_thread(bar, [start(), forever(shown_path(), wait(0.15))])

    # ---- 줄: 보이기·누르기 ----
    def k(i):
        return calc(calc(b.get("파일 쪽"), "MULTI", num(ROWS)), "PLUS", num(i))
    for i, row in enumerate(rows, 1):
        has = lambda i=i: b.compare(k(i), "LESS_OR_EQUAL", b.size("파일 목록"))  # noqa: E731
        ctx.add_thread(row, [start(), forever(
            b.choose(b.state("파일 보는 중", 1), [b.block("hide", None)],
                     [b.choose(has(), [write(b.item("파일 목록", k(i))), b.block("show", None)],
                               [b.block("hide", None)])]), wait(0.15))])
        ctx.add_thread(row, [tap(), b.guard(b.state("파일 보는 중", 0), b.guard(has(),
            b.set("파일 줄 번호", b.item("파일 목록 번호", k(i))),
            b.choose(b.compare(b.item(KINDS, b.get("파일 줄 번호")), "EQUAL", text("d")),
                     [b.set("파일 경로", b.item(PATHS, b.get("파일 줄 번호"))), b.set("파일 쪽", 0), refresh()],
                     [b.set("파일 보기 번호", b.get("파일 줄 번호")), b.set("파일 보는 중", 1)])))])

    # ---- 파일 보기 ----
    body = lambda: b.item(CONTENTS, b.get("파일 보기 번호"))  # noqa: E731
    ctx.add_thread(view, [start(), forever(
        b.choose(b.state("파일 보는 중", 1),
                 [b.choose(b.compare(b.length(body()), "EQUAL", num(0)), [write(text("(빈 파일)"))],
                           [write(replace(body(), NL, "\n"))]), b.block("show", None)],
                 [b.block("hide", None)]), wait(0.2))])

    # ---- 위로: 보기 → 목록, 목록 → 상위 폴더 (끝의 "/" 앞까지) ----
    path = lambda: b.get("파일 경로")  # noqa: E731
    ctx.add_thread(up, [tap(), b.choose(b.state("파일 보는 중", 1), [b.set("파일 보는 중", 0)], [
        b.guard(b.compare(path(), "NOT_EQUAL", text("/")),
                b.set("파일 위치", b.length(path())),
                b.block("repeat_while_true", b.both(b.compare(b.get("파일 위치"), "GREATER", num(1)),
                                                    b.compare(char(path(), b.get("파일 위치")), "NOT_EQUAL", text("/"))),
                        "while", None, bodies=([b.change("파일 위치", -1)],)),
                b.choose(b.compare(b.get("파일 위치"), "GREATER", num(1)),
                         [b.set("파일 경로", sub(path(), 1, calc(b.get("파일 위치"), "MINUS", num(1))))],
                         [b.set("파일 경로", text("/"))]),
                b.set("파일 쪽", 0), refresh())])])

    # ---- 쪽 ----
    pages = lambda: floor(calc(calc(b.size("파일 목록"), "PLUS", num(ROWS - 1)), "DIVIDE", num(ROWS)))  # noqa: E731
    ctx.add_thread(page, [start(), forever(
        b.choose(b.state("파일 보는 중", 1), [b.block("hide", None)],
                 [b.block("show", None),
                  b.choose(b.compare(b.size("파일 목록"), "EQUAL", num(0)), [write(text("(비어 있음)"))],
                           [write(join(join(calc(b.get("파일 쪽"), "PLUS", num(1)), text(" / ")), pages()))])]),
        wait(0.2))])
    for btn in (prev, nxt):
        ctx.add_thread(btn, [start(), forever(
            b.choose(b.state("파일 보는 중", 1), [b.block("hide", None)], [b.block("show", None)]), wait(0.2))])
    ctx.add_thread(prev, [tap(), b.guard(b.compare(b.get("파일 쪽"), "GREATER", num(0)), b.change("파일 쪽", -1))])
    ctx.add_thread(nxt, [tap(), b.guard(
        b.compare(calc(calc(b.get("파일 쪽"), "PLUS", num(1)), "MULTI", num(ROWS)), "LESS", b.size("파일 목록")),
        b.change("파일 쪽", 1))])

    make_window(ctx, APP, "files", rename=lambda n: f"파일 {n}", windowed=WINDOWED, before="셸 opclAnim3")
    ctx.delete_scene("files")
