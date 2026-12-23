"""KI-006 / #10: 도달할 수 없는 중복 명령 분기, 버전 문자열 불일치.

수정 (함수 `셸 명령 실행`):
- 뒤쪽 `help`/`whoami`/`id`/`hostname`/`uname` 분기는 앞쪽 같은 분기의 else 안에 있어서
  `셸 명령`이 같은 값이면 항상 앞쪽에서 끝난다. 뒤쪽 if_else를 else 쪽 구문으로 바꿔 없앤다.
  사용자에게 보이는 출력은 바뀌지 않는다 (앞쪽 분기가 남는다).
- 새 변수 `OS 버전`(로컬, 숨김) 하나에 버전을 두고, 출력 문구의 "0.3.5e"를 그 변수로 바꾼다.
  값은 현재 기준 프로젝트 버전 "0.4.3e". 릴리스 버전 문자열은 DoubDu가 정한다(이 값 하나만 바꾸면 됨).
"""

ID = "ki006-dedupe-and-version"
ISSUE = 10
TITLE = "중복 셸 명령 분기 제거, 버전 문자열을 변수 하나로"

VERSION = "0.4.3e"
OLD_VERSION = "0.3.5e"
# (앞쪽 if_else, 뒤쪽 중복 if_else, 명령)
DUPLICATES = [
    ("fj6obimw", "jkwsnmm1", "help"),
    ("qt40o79i", "o3e7s3dc", "whoami"),
    ("60yry9oa", "49luqm80", "id"),
    ("qrg97ol8", "xmmbu6u2", "hostname"),
    ("q270mgjg", "77ku6jyu", "uname"),
]
VERSION_TEXTS = ["5ur7ipqb", "wqkklon1", "cp7ru810", "11b63w3x", "byfxv08q", "hm9dwbw5"]
TPL_COMBINE = "zcwf1fkj"   # combine_something(get_variable(셸 사용자), text)


def _cmd(ctx, if_id):
    b = ctx.find(if_id, "if_else")[0]
    c = b["params"][0]
    ctx.expect(c["type"] == "boolean_basic_operator" and c["params"][1] == "EQUAL", f"{if_id} 조건 형태가 다름")
    ctx.expect(c["params"][0]["type"] == "get_variable" and c["params"][2]["type"] == "text", f"{if_id} 조건 형태가 다름")
    return c["params"][0]["params"][0], c["params"][2]["params"][0]


def apply(ctx):
    ctx.function("5o8w")
    cmd_var = ctx.variable("셸 명령")["id"]
    for first, dup, name in DUPLICATES:
        ctx.expect(_cmd(ctx, first) == (cmd_var, name), f"앞쪽 {name} 분기가 다름")
        ctx.expect(_cmd(ctx, dup) == (cmd_var, name), f"뒤쪽 {name} 분기가 다름")
        ctx.expect(ctx.contains(first, dup, branch=1), f"뒤쪽 {name}가 앞쪽의 else 안에 있지 않음")
    # 앞쪽과 뒤쪽 사이에서 셸 명령을 바꾸는 블록이 없는지: 뒤쪽 분기들의 조건 평가 경로는
    # 앞쪽 else 사슬이고, 조건식은 읽기만 한다. (set_variable은 각 분기의 then 안에만 있음)
    for _, dup, _ in DUPLICATES:
        ctx.unwrap_else(dup)

    tpl, _, _, _ = ctx.find(TPL_COMBINE, "combine_something")
    ctx.expect(tpl["params"][1]["type"] == "get_variable" and tpl["params"][3]["type"] == "text",
               "결합 템플릿 형태가 다름")
    ver = ctx.add_variable("디버그 모드", "OS 버전", VERSION)
    for tid in VERSION_TEXTS:
        t = ctx.find(tid, "text")[0]
        s = t["params"][0]
        ctx.expect(isinstance(s, str) and s.count(OLD_VERSION) == 1, f"text {tid}: 버전 문자열이 1번이 아님")
        head, tail = s.split(OLD_VERSION)
        inner = ctx.clone(tpl)                 # combine(text(head), get_variable(OS 버전))
        inner["params"][1], inner["params"][3] = inner["params"][3], inner["params"][1]
        inner["params"][1]["params"][0] = head
        inner["params"][3]["params"][0] = ver["id"]
        outer = ctx.clone(tpl)                 # combine(inner, text(tail))
        outer["params"][1] = inner
        outer["params"][3]["params"][0] = tail
        ctx.replace_expr(tid, outer)
