"""KI-004 / #8: 모바일·태블릿에서 입력한 셸 명령이 실행되지 않음.

원인: shell › screen T3, shell › bg1 T1이 `ask_and_wait` 답을 화면에만 찍고
`셸 입력줄`에 넣지 않은 채 `셸 명령 실행`을 부른다.

수정: 키보드 Enter 경로(shell › shell T1, 키 10)와 같은 순서로 맞춘다.
  1. `셸 입력줄` = 답
  2. 답을 화면에 출력 (기존 블록 유지)
  3. Enter 경로 복제: CR 무시=1 → 줄바꿈 출력 → 명령 실행 → 입력줄 비우기 → (장면 전환이 없으면) 프롬프트
그리고 키보드 경로와 같은 가드(`셸 활성화`=1 AND `타자기 모드`=0)를 조건에 더한다.
"""

ID = "ki004-mobile-shell-input"
ISSUE = 8
TITLE = "모바일·태블릿 셸 입력을 키보드 Enter 경로와 같게 실행"

# (조건 if, 기기 조건, ask_and_wait, 답 출력 호출, 기존 실행 호출)
HANDLERS = {
    "shell › screen": ("al8y", "4ms1", "c8nn", "iar8", "0ekz"),
    "shell › bg1": ("4n15", "zw19", "dxns", "wolk", "z36a"),
}
# 키보드 경로(shell › shell T1)의 블록
KEY_GUARD = "j3h2pcag"          # 셸 활성화==1 AND 타자기 모드==0
ENTER_BODY = ["dvc60m1x", "isn466lm", "he4doxae", "kao9qjhg", "98jgv40s"]
SET_LINE_EMPTY = "kao9qjhg"     # set_variable(셸 입력줄, "")
ANSWER = "vn10"                 # get_canvas_input_value (복제 원본)


def apply(ctx):
    line = ctx.variable("셸 입력줄")["id"]
    run = "func_5o8w"   # 셸 명령 실행
    out = "func_fcgm"   # 셸 출력

    guard, _, _, _ = ctx.find(KEY_GUARD, "boolean_and_or")
    ctx.expect(guard["params"][1] == "AND", "키보드 가드가 AND가 아님")
    enter = [ctx.find(i)[0] for i in ENTER_BODY]
    ctx.expect([b["type"] for b in enter] == ["set_variable", out, run, "set_variable", "_if"],
               "Enter 경로 블록 구성이 예상과 다름")
    set_empty = enter[3]
    ctx.expect(set_empty["params"][0] == line, "입력줄 비우기 블록이 아님")
    answer, _, _, _ = ctx.find(ANSWER, "get_canvas_input_value")

    for label, (if_id, dev_id, ask_id, echo_id, run_id) in HANDLERS.items():
        cond_if, lst, _, script = ctx.find(if_id, "_if")
        ctx.expect(script.label == label, f"{if_id} 위치가 {label}이 아님")
        dev, _, _, _ = ctx.find(dev_id, "boolean_and_or")
        ctx.expect(cond_if["params"][0] is dev, f"{if_id} 조건이 기기 조건이 아님")
        body = cond_if["statements"][0]
        ctx.expect([b["id"] for b in body] == [ask_id, echo_id, run_id], f"{label} 본문 구성이 예상과 다름")
        ctx.expect(body[1]["type"] == out and body[2]["type"] == run, f"{label} 호출 블록이 예상과 다름")
        ctx.expect(body[1]["params"][0]["type"] == "get_canvas_input_value", f"{label} 답 출력이 아님")

        # 가드: (모바일 OR 태블릿) AND (셸 활성화==1 AND 타자기 모드==0)
        new_cond = ctx.clone(guard)
        new_cond["params"][0] = dev
        new_cond["params"][2] = ctx.clone(guard)
        ctx.replace_expr(dev_id, new_cond)

        # 1. 입력줄 = 답
        set_line = ctx.clone(set_empty)
        set_line["params"][1] = ctx.clone(answer)
        ctx.insert(ask_id, [set_line], after=True)

        # 3. 기존 실행 호출을 Enter 경로 복제로 바꾼다
        ctx.remove(run_id, run)
        ctx.insert(echo_id, [ctx.clone(b) for b in enter], after=True)
