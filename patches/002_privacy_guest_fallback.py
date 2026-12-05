"""개인정보 단계 (#19, KI-017): 빈·공백 닉네임은 Guest로 인사.

welcome › "{사용자}님, 반가워요!" T1은 `get_nickname() == " "`(공백 1자)일 때만 Guest 인사를 낸다.
비로그인·빈 닉네임("")이나 공백 여러 개는 이름 없이 "님, 반가워요!"가 된다 (정적 🔶).

수정: 조건을 `replace_string(get_nickname(), " ", "") == ""`로 바꾼다.
- 닉네임은 이 글상자에 쓰기만 하고 저장·전송하지 않는다 (정적).
- `replace_string`은 같은 프로젝트의 함수 블록을 복제한다. 모든 공백을 바꾸는지는 🧪 (RUNTIME_MATRIX B3).
"""

ID = "privacy-guest-fallback"
ISSUE = 19
TITLE = "빈 닉네임·공백 닉네임은 Guest 인사"

GREETING_IF = "0dzi667k"
COND = "9p4bt5cw"
NICK = "q6zewqgy"
SPACE = "ajfxe822"
TPL_REPLACE = "o2okvnqm"   # func_jdsg 안의 replace_string(get_variable, text, text)


def apply(ctx):
    branch, _, _, s = ctx.find(GREETING_IF, "if_else")
    ctx.expect(s.label == "welcome › {사용자}님, 반가워요!", "인사 글상자 위치가 다름")
    cond = ctx.find(COND, "boolean_basic_operator")[0]
    ctx.expect(branch["params"][0] is cond and cond["params"][1] == "EQUAL", "인사 조건 형태가 다름")
    nick = ctx.find(NICK, "get_nickname")[0]
    ctx.expect(cond["params"][0] is nick, "조건 왼쪽이 get_nickname이 아님 (nickname: keep 정리본만 받음)")
    ctx.expect(ctx.find(SPACE, "text")[0]["params"][0] == " ", "조건 오른쪽이 공백 1자가 아님")
    then = branch["statements"][0]
    ctx.expect(len(then) == 1 and then[0]["type"] == "text_write", "Guest 분기 형태가 다름")

    tpl = ctx.find(TPL_REPLACE, "replace_string")[0]
    ctx.expect(tpl["params"][1]["type"] == "get_variable" and tpl["params"][3]["type"] == "text"
               and tpl["params"][5]["type"] == "text", "replace_string 템플릿 형태가 다름")
    rs = ctx.clone(tpl)
    rs["params"][1] = nick           # 기존 get_nickname 블록을 그대로 옮긴다
    rs["params"][3]["params"][0] = " "
    rs["params"][5]["params"][0] = ""
    ctx.replace_expr(NICK, rs)
    ctx.set_param(SPACE, 0, " ", "", "text")
