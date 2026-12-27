"""v0.4.7e welcome › {사용자}님, 반가워요!1: 빈 닉네임은 Guest로 인사 (#19, KI-017).

v0.4.3e 패치 `privacy-guest-fallback`(002)과 같은 문제가 새 welcome 장면에 그대로 있다.
`get_nickname() == " "`(공백 1자)일 때만 Guest 인사를 내므로, 빈 닉네임("")이면
이름 없이 "님, 반가워요!"가 된다.

수정: 조건을 `replace_string(get_nickname(), " ", "") == ""`로 바꾼다 (002와 같은 방법,
func_jdsg의 replace_string을 복제). 새 welcome의 블록 ID는 welcomeL과 겹치므로
오브젝트 안에서만 찾는다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

ID = "v047-welcome-guest-greeting"
ISSUE = 19
NATIVE_NAMES = True  # v0.4.7e의 실제 오브젝트 이름 사용
TITLE = "새 welcome: 빈·공백 닉네임은 Guest 인사"

GREETING_IF = "0dzi667k"
COND = "9p4bt5cw"
NICK = "q6zewqgy"
SPACE = "ajfxe822"
TPL_REPLACE = "o2okvnqm"


def apply(ctx):
    s = ctx.object("welcome", "{사용자}님, 반가워요!1")
    branch, _, _ = ctx.find_in(s, GREETING_IF, "if_else")
    cond, _, _ = ctx.find_in(s, COND, "boolean_basic_operator")
    ctx.expect(branch["params"][0] is cond and cond["params"][1] == "EQUAL", "인사 조건 형태가 다름")
    nick, _, _ = ctx.find_in(s, NICK, "get_nickname")
    ctx.expect(cond["params"][0] is nick, "조건 왼쪽이 get_nickname이 아님")
    space, _, _ = ctx.find_in(s, SPACE, "text")
    ctx.expect(space["params"][0] == " ", "조건 오른쪽이 공백 1자가 아님")
    then = branch["statements"][0]
    ctx.expect(len(then) == 1 and then[0]["type"] == "text_write", "Guest 분기 형태가 다름")

    tpl = ctx.find_in(ctx.function("jdsg"), TPL_REPLACE, "replace_string")[0]
    ctx.expect(tpl["params"][1]["type"] == "get_variable" and tpl["params"][3]["type"] == "text"
               and tpl["params"][5]["type"] == "text", "replace_string 템플릿 형태가 다름")
    rs = ctx.clone(tpl)
    rs["params"][1] = nick
    rs["params"][3]["params"][0] = " "
    rs["params"][5]["params"][0] = ""
    cond["params"][0] = rs
    ctx.touch(s, "replace_expr", NICK, "replace_string")
    space["params"][0] = ""
    ctx.touch(s, "set_param", SPACE, "p0 ' ' -> ''")
