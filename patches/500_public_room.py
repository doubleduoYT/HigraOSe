"""광장: one public chat room in the messages app, on an Entry real-time list (opt-in).

Decision (DoubDu delegated the choices to Claude, Issue #5): HG OS 2 had a shared chat
(real-time list 메시지3). Entry lists are public once a project is shared, so this brings the
room back deliberately and narrowly, instead of collecting anything silently (#19 stays: no
account nickname, no account list, no HG OS 2 data).

- Opt-in per run: the room opens only after a warning screen and 동의. Nothing is written
  before that, and agreement and nickname are not kept across runs.
- Stored per post: one row "HH:MM 닉네임: 본문" in the real-time list 광장 글. No account
  name (get_nickname is not used), no date, no id. The nickname is typed by the person,
  2–10 characters, and is not checked against anyone (anyone can type any nickname).
- Limits: text 1–40 characters; posts with 7 or more digits, "@", "http" or "www" are
  refused (phone numbers, e-mail, links); one post per 3 seconds per run; the list keeps
  the newest 50 rows (each writer trims the oldest).
- Moderation: the project owner clears 광장 글 in the editor; viewers report through Entry.
- The private 1:1 messages stay local and unchanged.

Screens (문자 화면): "광장 안내" (warning and consent) and "광장" (room), chosen by 광장 열림 and
광장 동의 ahead of the existing controller. Five lines show the rows ending at 광장 끝 행
(the newest, or the page set by ▲▼).
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from _communications import label
from _communications import TEMPLATES
from _ui import UIBlocks, style

TEMPLATES.setdefault("get_date", None)

ID = "public-room"
ISSUE = 5
TITLE = "Opt-in public chat room on a real-time list"

SCENE, HOST, OVERLAY = "mesg", "문자 제목", "opclAnim2"
PEER, MUTATION, BUSY, SCREEN = "문자 선택 상대", "문자 갱신 중", "문자 입력 열림", "문자 화면"
REFRESH = "문자 화면 갱신"
ROOM = "광장 글"
OPEN, AGREE, NICK = "광장 열림", "광장 동의", "광장 닉네임"
PAGE, END, DRAFT, STATUS, ASKING, MINUTE = "광장 페이지", "광장 끝 행", "광장 입력", "광장 상태", "광장 입력 열림", "광장 분"
LINES, CUT, CAP, MAXLEN, COOLDOWN = 5, 30, 50, 40, 3
LINE_Y = (78, 50, 22, -6, -34)
NAVY, GREY, RED, MUTED = "#203454", "#eef2f7", "#e5484d", "#7b8aa3"
WARNING = ("광장은 공개 대화방이에요. 여기 쓴 닉네임과 글은 이 작품을 여는 누구나 볼 수 있고, "
           "직접 지울 수 없어요. 이름·학교·전화번호·주소 같은 개인정보는 쓰지 마세요. "
           "닉네임은 확인되지 않으니 다른 사람을 사칭하지 마세요.")


def _controller(ctx):
    """The 350 screen controller: HOST start thread, repeat_inf [if_else(PEER = ""), wait]."""
    peer = ctx.variable(PEER)["id"]
    found = []
    for thread in ctx.object(SCENE, HOST).threads:
        if thread[0]["type"] != "when_scene_start":
            continue
        for block in thread:
            if block["type"] != "repeat_inf":
                continue
            body = block["statements"][0]
            if body and body[0]["type"] == "if_else":
                cond = body[0]["params"][0]
                left = cond["params"][0] if isinstance(cond, dict) else None
                if isinstance(left, dict) and left.get("type") == "get_variable" and left["params"][0] == peer:
                    found.append(body)
    ctx.expect(len(found) == 1, "messages-ui screen controller changed")
    return found[0]


def apply(ctx):
    b = UIBlocks(ctx)
    for name, value in ((OPEN, 0), (AGREE, 0), (NICK, ""), (PAGE, 0), (END, 0), (DRAFT, ""),
                        (STATUS, ""), (ASKING, ""), (MINUTE, 0)):
        ctx.add_variable("디버그 모드", name, value)
    ctx.add_realtime_list("통신 연락처 ID", ROOM)

    def screen_is(*names):
        cond = None
        for name in names:
            test = b.state(SCREEN, name)
            cond = test if cond is None else b.either(cond, test)
        return cond

    def text(name, value, x, y, *, colour=NAVY, bg="transparent", size=None, button=False, multiline=False,
             width=None):
        label(ctx, SCENE, name, value, x, y, button=button, multiline=multiline, overlay=OVERLAY, width=width)
        style(ctx, SCENE, name, colour=colour, bg=bg, size=size, visible=False)
        b.receive(SCENE, name, REFRESH, b.choose(screens[name], [b.block("show", None)], [b.block("hide", None)]))

    def cut(value_fn, limit):
        return b.choose(b.compare(b.length(value_fn()), "GREATER", limit),
                        [b.write(b.join(b.block("substring", None, value_fn(), None, b.number(1), None,
                                                b.number(limit - 1), None), "…"))],
                        [b.write(value_fn())])

    # Objects and the screens they show on.
    screens = {}
    rows = {"광장 행": ("목록",), "광장 미리보기": ("목록",)}
    for name, where in rows.items():
        screens[name] = screen_is(*where)
    for name in ("광장 안내문", "광장 동의 버튼", "광장 취소 버튼"):
        screens[name] = screen_is("광장 안내")
    for name in ("광장 제목", "광장 닫기 버튼", "광장 위 버튼", "광장 아래 버튼", "광장 입력창",
                 *[f"광장 줄 {k}" for k in range(1, LINES + 1)]):
        screens[name] = screen_is("광장")
    screens["광장 상태 표시"] = screen_is("광장", "광장 안내")

    text("광장 행", "광장 · 공개 대화방", -60, -28, colour=NAVY, bg=GREY, button=True)
    text("광장 미리보기", "", -40, -48, colour=MUTED, size=13)
    text("광장 안내문", WARNING, 0, 40, multiline=True, width=330, size=14)
    text("광장 동의 버튼", "동의하고 들어가기", 70, -62, colour="#ffffff", bg=NAVY, button=True)
    text("광장 취소 버튼", "취소", -90, -62, colour=NAVY, bg=GREY, button=True)
    text("광장 제목", "광장 · 모두에게 공개", 0, 113)
    text("광장 닫기 버튼", "‹ 목록", -195, 113, colour=NAVY, bg=GREY, button=True)
    text("광장 위 버튼", "▲", 212, 62, colour=MUTED, bg=GREY, button=True)
    text("광장 아래 버튼", "▼", 212, -28, colour=MUTED, bg=GREY, button=True)
    text("광장 입력창", "  광장에 글쓰기…                              ", -10, -100, colour=MUTED, bg=GREY,
         size=16, button=True)
    text("광장 상태 표시", "", 0, -76, colour=RED, size=12)
    for k in range(1, LINES + 1):
        text(f"광장 줄 {k}", "", -10, LINE_Y[k - 1], size=14, width=380)

    # Screen choice: the room screens come before the existing controller.
    body = _controller(ctx)
    original = body[0]
    def go(name):
        return b.guard(b.compare(b.get(SCREEN), "NOT_EQUAL", name), b.set(SCREEN, name),
                       b.block("message_cast", ctx.message_id(REFRESH), None))
    body[0] = b.choose(b.state(OPEN, 1), [b.choose(b.state(AGREE, 1), [go("광장")], [go("광장 안내")])], [original])

    # Entry, consent, leave. The row opens the room only from the list (no conversation open).
    b.click(SCENE, "광장 행", b.guard(b.both(b.both(b.state(PEER, ""), b.state(MUTATION, "")), b.state(BUSY, "")),
                                     b.set(STATUS, ""), b.set(PAGE, 0), b.set(OPEN, 1)))
    leave = [b.guard(b.state(ASKING, ""), b.set(OPEN, 0), b.set(STATUS, ""))]
    b.click(SCENE, "광장 취소 버튼", *leave)
    b.click(SCENE, "광장 닫기 버튼", *[ctx.clone(x) for x in leave])

    def without(value, *parts):
        for part in parts:
            value = b.block("replace_string", None, value, None, b.text(part), None, b.text(""), None)
        return value

    def submitted():
        return b.block("get_canvas_input_value", None)

    nick_ok = b.both(b.both(b.compare(b.get(DRAFT), "NOT_EQUAL", "0"), b.compare(b.get(DRAFT), "NOT_EQUAL", "/취소")),
                     b.both(b.compare(b.length(without(b.get(DRAFT), " ", "\n")), "GREATER", 1),
                            b.compare(b.length(b.get(DRAFT)), "LESS_OR_EQUAL", 10)))
    b.click(SCENE, "광장 동의 버튼", b.guard(b.state(ASKING, ""),
        b.set(ASKING, "1"),
        b.choose(b.state(NICK, ""), [
            b.block("ask_and_wait", b.text("광장 닉네임 (2~10자 · 실명·학교·연락처 금지 · /취소)"), None),
            b.set(DRAFT, submitted()),
            b.choose(nick_ok, [b.set(NICK, b.get(DRAFT)), b.set(AGREE, 1), b.set(STATUS, "")],
                     [b.set(STATUS, "닉네임은 2~10자로 정해 주세요")])],
            [b.set(AGREE, 1)]),
        b.set(DRAFT, ""), b.set(ASKING, "")))

    # Posting. Digits are counted by removing them; links and addresses by removing the marker.
    def all_of(*conds):
        out = conds[0]
        for cond in conds[1:]:
            out = b.both(out, cond)
        return out
    def lacks(part):
        return b.compare(b.length(without(b.get(DRAFT), part)), "EQUAL", b.length(b.get(DRAFT)))
    def blank():
        return b.compare(b.length(without(b.get(DRAFT), " ", "\n")), "EQUAL", 0)
    digits = b.calc(b.length(b.get(DRAFT)), "MINUS", b.length(without(b.get(DRAFT), *"0123456789")))
    hour = b.block("get_date", None, "HOUR", None)
    minute = b.block("get_date", None, "MINUTE", None)
    row = b.join(b.join(hour, b.join(":", b.get(MINUTE))), b.join(b.join(" ", b.get(NICK)), b.join(": ", b.get(DRAFT))))
    post = [
        b.set(MINUTE, minute),
        b.guard(b.compare(b.get(MINUTE), "LESS", 10), b.set(MINUTE, b.join("0", b.get(MINUTE)))),
        b.append(ROOM, row),
        b.block("repeat_while_true", b.compare(b.size(ROOM), "GREATER", CAP), "while", None,
                bodies=([b.delete(ROOM, 1)],)),
        b.set(PAGE, 0), b.set(STATUS, ""),
        b.block("wait_second", b.number(COOLDOWN), None)]
    cancelled = b.either(blank(), b.either(b.state(DRAFT, "0"), b.state(DRAFT, "/취소")))
    refuse = b.choose(cancelled, [b.set(STATUS, "")],
                      [b.choose(b.compare(b.length(b.get(DRAFT)), "GREATER", MAXLEN),
                                [b.set(STATUS, f"{MAXLEN}자 이내로 써 주세요")],
                                [b.set(STATUS, "연락처·주소·링크는 올릴 수 없어요")])])
    valid = all_of(b.compare(b.get(DRAFT), "NOT_EQUAL", "0"), b.compare(b.get(DRAFT), "NOT_EQUAL", "/취소"),
                   b.compare(b.length(b.get(DRAFT)), "LESS_OR_EQUAL", MAXLEN),
                   b.compare(b.length(without(b.get(DRAFT), " ", "\n")), "GREATER", 0),
                   b.compare(digits, "LESS", 7), lacks("@"), lacks("http"), lacks("www"))
    b.click(SCENE, "광장 입력창", b.guard(b.both(b.state(ASKING, ""), b.both(b.state(AGREE, 1), b.state(OPEN, 1))),
        b.set(ASKING, "1"),
        b.block("ask_and_wait", b.text(f"광장 글 ({MAXLEN}자 이내 · 모두에게 공개 · /취소)"), None),
        b.set(DRAFT, submitted()),
        b.choose(valid, post, [refuse]),
        b.set(DRAFT, ""), b.set(ASKING, "")))

    # Paging: 광장 페이지 = last row shown (0 follows the newest).
    b.display(SCENE, "광장 제목", b.choose(
        b.either(b.state(PAGE, 0), b.compare(b.get(PAGE), "GREATER", b.size(ROOM))),
        [b.set(END, b.size(ROOM))], [b.set(END, b.get(PAGE))]))
    b.click(SCENE, "광장 위 버튼", b.guard(b.compare(b.get(END), "GREATER", LINES),
                                       b.set(PAGE, b.calc(b.get(END), "MINUS", LINES)),
                                       b.guard(b.compare(b.get(PAGE), "LESS", LINES), b.set(PAGE, LINES))))
    b.click(SCENE, "광장 아래 버튼", b.guard(b.compare(b.get(PAGE), "GREATER", 0),
        b.change(PAGE, LINES),
        b.guard(b.compare(b.get(PAGE), "GREATER", b.calc(b.size(ROOM), "MINUS", 1)), b.set(PAGE, 0))))

    for k in range(1, LINES + 1):
        index = f"광장 줄 {k} 행"
        ctx.add_variable("디버그 모드", index, 0)
        b.display(SCENE, f"광장 줄 {k}", b.guard(b.state(SCREEN, "광장"),
            b.set(index, b.calc(b.get(END), "MINUS", LINES - k)),
            b.choose(b.both(b.compare(b.get(index), "GREATER", 0), b.compare(b.get(index), "LESS_OR_EQUAL", b.size(ROOM))),
                     [cut(lambda: b.item(ROOM, b.get(index)), CUT)],
                     [b.write(" ")])))
    b.display(SCENE, "광장 미리보기", b.guard(b.state(SCREEN, "목록"), b.choose(
        b.compare(b.size(ROOM), "GREATER", 0), [cut(lambda: b.item(ROOM, b.size(ROOM)), 24)],
        [b.write("아직 글이 없어요 · 누구나 볼 수 있어요")])))
    b.display(SCENE, "광장 상태 표시", b.write(b.get(STATUS)))

    # Each visit starts on the list with nothing pending; agreement and nickname last one run.
    resets = [(OPEN, 0), (PAGE, 0), (DRAFT, ""), (STATUS, ""), (ASKING, "")]
    b.start(SCENE, HOST, *[b.set(name, value) for name, value in resets])
    b.boot(*[b.set(name, value) for name, value in resets], b.set(AGREE, 0), b.set(NICK, ""))
