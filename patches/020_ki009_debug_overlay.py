"""KI-009 / #13: 셸 디버그 오버레이가 기본으로 켜져 있고, 한 분기에 부적절한 문구가 있다.

수정:
- `디버그 모드` 저장값 1 → 0. ovlay T6이 이 값이 "1"일 때만 오버레이를 자동으로 연다.
  Shift 5번 토글(ovlay T1)은 개발용으로 그대로 둔다.
- ovlay T5에서 `입력 버퍼` 길이 150 초과 분기(부적절한 문구 2개)를 지운다. FPS·버퍼 길이·평균·초시계 표시는 유지.
"""

ID = "ki009-debug-overlay"
ISSUE = 13
TITLE = "디버그 오버레이 기본 끄기, 부적절한 문구 분기 제거"

AUTO_OPEN_IF = "4pl9smd5"   # ovlay T6: _if(디버그 모드 == "1")
TEXT_BRANCH = "o7k2wuze"    # ovlay T5: _if(150 < length(입력 버퍼))


def apply(ctx):
    dbg = ctx.variable("디버그 모드")
    auto, _, _, s = ctx.find(AUTO_OPEN_IF, "_if")
    ctx.expect(s.label == "shell › ovlay", "자동 열기 블록 위치가 다름")
    ctx.expect(auto["params"][0]["params"][0]["params"][0] == dbg["id"], "자동 열기 조건 변수가 다름")
    ctx.set_variable_value("디버그 모드", 1, 0)

    branch, _, _, s = ctx.find(TEXT_BRANCH, "_if")
    ctx.expect(s.label == "shell › ovlay", "문구 분기 위치가 다름")
    buf = ctx.variable("입력 버퍼")["id"]
    ctx.expect(branch["params"][0]["params"][2]["params"][1] == buf, "문구 분기 조건이 입력 버퍼가 아님")
    inner = branch["statements"][0]
    ctx.expect(len(inner) == 1 and inner[0]["type"] == "if_else", "문구 분기 구성이 예상과 다름")
    ctx.expect(all(b["type"] == "text_append" for body in inner[0]["statements"] for b in body),
               "문구 분기 안에 text_append 말고 다른 블록이 있음")
    ctx.remove(TEXT_BRANCH, "_if")
