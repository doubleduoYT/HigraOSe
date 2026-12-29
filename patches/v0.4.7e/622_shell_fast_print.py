"""셸: 빨리 칠 때 글자가 늦게 나오거나 사라짐 (사용자 보고 2026-12-28, Tess 재현).

보고: "터미널에서 긴 문자열이 나올 때 첫 몇 글자만 나오고 뭘 입력해야 다시 된다".
Tess(EntryJS 4.0.22)에서 40글자를 키 사이 30ms로 치면 1초 동안 아무것도 안 보이다가 초당 약 20글자씩 늦게 나오고,
10ms(키 반복·아주 빠른 타자)로 치면 40글자 중 8글자만 남았다.

원인:
1. 셸 출력 함수 `fcgm`은 글자마다 한 번씩 도는 반복이라(엔트리는 반복 한 바퀴마다 다음 프레임) 한 글자에도
   여러 프레임이 걸린다. 키 대기열(430)은 키마다 이 함수를 기다리므로 초당 약 20키만 처리된다.
2. 키 대기열은 64개까지만 받고 나머지는 버린다(`셸 키 누락 수`). 1 때문에 빨리 치면 금방 찬다.

수정:
1. `fcgm`: 받은 문자열에 특수 표시(д 줄바꿈, р CR, л 지우기, я, т 탭, г)가 하나도 없으면 반복 없이 화면 문자열 뒤에
   한 번에 붙인다(결과는 글자마다 붙인 것과 같다: 특수 표시가 없으면 반복은 매 글자를 그대로 붙이기만 한다).
   줄 수 맞추기·화면 새로 그리기·잠금은 그대로.
2. 키 대기열 한도 64 → 256.
3. 키 대기열 소비자: 이어진 보통 글자는 한 묶음(최대 64글자)으로, 이어진 지우기는 한 번에 (batch_keys).
4. 긴 줄 접기: 한 줄이 COLS(96)글자가 되면 줄을 바꾼다 (창 오른쪽 밖으로 나가 앞 글자만 보이던 것).
5. 줄 나눔(рд)이 있는 출력도 빠르게: 지우기·탭이 없으면 줄마다 한 번에 (help 같은 긴 출력이 글자마다 한 프레임이었다).
6. 셸 창을 닫았다 열면 엔터가 안 먹던 것(소비자가 둘이 됨) 고침.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import Window  # noqa: E402

ID = "v047-shell-fast-print"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "셸: 특수 표시 없는 출력은 한 번에, 키 대기열 256"

FUNC = "fcgm"
COLS = 96  # 셸 한 줄 최대 글자 (떠 있는 셸 창 안쪽에 맞춤, Tess에서 140글자 줄이 창 밖으로 나감)
SPECIAL = "дрлятг"
OLD_BOUND, NEW_BOUND = "64", "256"


def apply(ctx):
    from ent_patch import iter_blocks
    b = Window(ctx).b
    s = ctx.function(FUNC)
    body = None
    for th in s.threads:
        for blk, lst, i in iter_blocks(th):
            if blk["type"] == "repeat_basic" and lst is not None and blk["params"][0]["type"] == "length_of_string":
                ctx.expect(body is None, "셸 출력 함수에 글자 반복이 둘 이상")
                body, where, rep = lst, i, blk
    ctx.expect(body is not None, "셸 출력 함수의 글자 반복이 없음")
    param = rep["params"][0]["params"][1]
    ctx.expect(param["type"].startswith("stringParam_"), f"반복 횟수가 문자열 인자 길이가 아님: {param['type']}")
    # 이 반복이 특수 표시만 따로 다루는지 확인 (특수 표시가 아니면 그대로 붙임)
    marks = sorted(blk["params"][2]["params"][0] for blk, _, _ in iter_blocks(rep["statements"][0])
                   if blk["type"] == "boolean_basic_operator" and isinstance(blk["params"][2], dict)
                   and blk["params"][2]["type"] == "text" and len(str(blk["params"][2]["params"][0])) == 1)
    marks = [m for m in marks if m != "\n"]  # 화면 마지막 글자가 줄바꿈인지 보는 비교는 빼고
    ctx.expect("".join(marks) == "".join(sorted(SPECIAL)), f"특수 표시가 다름: {marks}")

    def absent(ch):
        return b.compare(b.block("index_of_string", None, ctx.clone(param), None, b.text(ch), None), "EQUAL", b.number(0))
    # 4. 긴 줄 접기: 한 줄이 COLS 글자가 되면 줄을 바꾼다. 안 접으면 창(와 무대) 오른쪽 밖으로 나가 앞 글자만 보였다.
    #    지금 줄의 글자 수를 `셸 줄 글자`로 센다 (줄바꿈 0, 붙이면 +1, 탭 +4, 지우기 −1).
    from _window import VAR_TEMPLATE
    ctx.add_variable(VAR_TEMPLATE, "셸 줄 글자", 0)
    LINE = "셸 줄 글자"

    def branch(ch):
        hits = [blk for blk, _, _ in iter_blocks(rep["statements"][0]) if blk["type"] == "if_else"
                and isinstance(blk["params"][0], dict) and blk["params"][0]["type"] == "boolean_basic_operator"
                and isinstance(blk["params"][0]["params"][2], dict) and blk["params"][0]["params"][2]["params"][0] == ch]
        ctx.expect(len(hits) == 1, f"특수 표시 {ch!r} 갈래 {len(hits)}개")
        return hits[0]["statements"]
    wrap = lambda: b.guard(b.compare(b.get(LINE), "GREATER", COLS - 1),  # noqa: E731
                           b.set("셸 화면 문자열", b.join(b.get("셸 화면 문자열"), b.text("\n"))),
                           b.change("셸 화면 줄 수", 1), b.set(LINE, 0))
    branch("д")[0].append(b.set(LINE, 0))
    branch("т")[0].extend([b.change(LINE, 4), wrap()])
    tail = branch("г")[1]
    ctx.expect(len(tail) == 1 and tail[0]["type"] == "set_variable", "보통 글자 붙이기 갈래 모양이 다름")
    tail.extend([b.change(LINE, 1), wrap()])
    erase_one = [blk for blk, _, _ in iter_blocks(branch("л")[0]) if blk["type"] == "if_else"]
    ctx.expect(len(erase_one) == 1, "지우기 갈래 모양이 다름")
    for st in erase_one[0]["statements"]:
        st.append(b.guard(b.compare(b.get(LINE), "GREATER", 0), b.change(LINE, -1)))
    # 특수 표시가 없으면 줄 단위 조각으로 붙인다: 지금 줄에 남은 칸만큼씩, 다 차면 줄바꿈 (조각마다 한 프레임)
    for name in ("셸 출력 남은", "셸 출력 칸"):
        ctx.add_variable(VAR_TEMPLATE, name, 0)
    R, N = "셸 출력 남은", "셸 출력 칸"
    sub = lambda s_, i, j: b.block("substring", None, s_, None, i, None, j, None)  # noqa: E731
    newline = lambda: [b.set("셸 화면 문자열", b.join(b.get("셸 화면 문자열"), b.text("\n"))),  # noqa: E731
                       b.change("셸 화면 줄 수", 1), b.set(LINE, 0)]
    # 5. 줄 나눔 표시도 빠르게 (사용자 요청 "명령 해석 빠르게": 출력은 거의 모두 "рд"로 끝나 글자마다 도는 반복을 탔다).
    #    지우기(л)·탭(т)이 없으면: 하는 일이 없는 р·я·г는 지우고(바꾸기 블록은 모두 바꿈), д마다 끊어 줄 조각으로 붙이고 줄바꿈.
    #    엔트리 substring은 범위를 벗어나면 오류라(Tess 4.0.22 소스) 끝·처음은 갈래로 피한다.
    for name in ("셸 출력 전체", "셸 출력 줄끝"):
        ctx.add_variable(VAR_TEMPLATE, name, 0)
    W, P = "셸 출력 전체", "셸 출력 줄끝"
    rep_ = lambda s_, a_: b.block("replace_string", None, s_, None, b.text(a_), None, b.text(""), None)  # noqa: E731
    chunks = b.block("repeat_while_true", b.compare(b.length(b.get(R)), "GREATER", 0), "while", None, bodies=([
        b.guard(b.compare(b.get(LINE), "GREATER", COLS - 1), *newline()),
        b.set(N, b.calc(b.number(COLS), "MINUS", b.get(LINE))),
        b.choose(b.compare(b.length(b.get(R)), "GREATER", b.get(N)),
                 [b.set("셸 화면 문자열", b.join(b.get("셸 화면 문자열"), sub(b.get(R), b.number(1), b.get(N)))),
                  b.set(R, sub(b.get(R), b.calc(b.get(N), "PLUS", b.number(1)), b.length(b.get(R)))),
                  *newline()],
                 [b.set("셸 화면 문자열", b.join(b.get("셸 화면 문자열"), b.get(R))),
                  b.set(LINE, b.calc(b.get(LINE), "PLUS", b.length(b.get(R)))), b.set(R, b.text(""))])],))
    pos = lambda: b.get(P)  # noqa: E731
    fast = [b.set(W, rep_(rep_(rep_(ctx.clone(param), "р"), "я"), "г")),
            b.block("repeat_while_true", b.compare(b.length(b.get(W)), "GREATER", 0), "while", None, bodies=([
                b.set(P, b.block("index_of_string", None, b.get(W), None, b.text("д"), None)),
                b.choose(b.compare(pos(), "EQUAL", 0), [b.set(R, b.get(W)), b.set(W, b.text(""))],
                         [b.choose(b.compare(pos(), "EQUAL", 1), [b.set(R, b.text(""))],
                                   [b.set(R, sub(b.get(W), b.number(1), b.calc(pos(), "MINUS", b.number(1))))]),
                          b.choose(b.compare(pos(), "EQUAL", b.length(b.get(W))), [b.set(W, b.text(""))],
                                   [b.set(W, sub(b.get(W), b.calc(pos(), "PLUS", b.number(1)), b.length(b.get(W))))])]),
                chunks,
                b.guard(b.compare(pos(), "GREATER", 0), *newline())],))]
    simple = b.both(absent("л"), absent("т"))
    body[where] = b.choose(simple, fast, [rep])
    ctx.touch(s, "replace", rep["id"], "특수 표시 없는 문자열은 한 번에 붙임")

    hits = []
    for sc in ctx.scripts:
        for th in sc.threads:
            for blk, _, _ in iter_blocks(th):
                p = blk.get("params") or []
                if (blk["type"] == "boolean_basic_operator" and len(p) == 3 and p[1] == "LESS"
                        and isinstance(p[0], dict) and p[0]["type"] == "length_of_list"
                        and isinstance(p[2], dict) and str(p[2]["params"][0]) == OLD_BOUND):
                    hits.append((sc, p[2]))
    ctx.expect(len(hits) >= 1, "키 대기열 한도 64를 못 찾음")
    for sc, num in hits:
        num["params"][0] = NEW_BOUND
        ctx.touch(sc, "set_param", num["id"], f"{OLD_BOUND} -> {NEW_BOUND}")

    batch_keys(ctx, b)


def batch_keys(ctx, b):
    """3. 키 대기열 소비자: 맨 앞 키가 보통 글자(32–126)이고 셸이 입력을 받을 때면, 이어진 보통 글자를 한 묶음으로
    모아 처리기와 같은 일(입력줄에 붙이고 출력)을 한 번만 한다. 키마다 처리기 신호를 기다리던 몇 프레임이 묶음당 한 번이 된다.
    다른 키(엔터·지우기·탭 등)와 입력을 안 받을 때는 원래대로 처리기에 하나씩 보낸다."""
    from ent_patch import iter_blocks
    QUEUE = "셸 키 대기열"
    keyb, shell = ctx.object("home", "셸 keyb"), ctx.object("home", "셸 shell")  # 602가 창으로 옮김
    signal = ctx.message_id("keyboard")
    key_var = ctx.variable("키보드 입력")["id"]
    # 처리기의 보통 글자 갈래: 셸 문자 = 표에서 한 글자, 입력줄 += 셸 문자, fcgm(셸 문자)
    char_set = line_set = call = None
    for th in shell.threads:
        for blk, lst, i in iter_blocks(th):
            if blk["type"] == "set_variable" and blk["params"][0] == ctx.variable("셸 문자")["id"] \
                    and isinstance(blk["params"][1], dict) and blk["params"][1]["type"] == "char_at" and lst is not None \
                    and i + 2 < len(lst) and lst[i + 2]["type"] == "func_fcgm":
                char_set, line_set, call = blk, lst[i + 1], lst[i + 2]
    ctx.expect(char_set is not None, "셸 처리기의 보통 글자 갈래를 못 찾음")
    ctx.expect(line_set["type"] == "set_variable" and line_set["params"][0] == ctx.variable("셸 입력줄")["id"],
               "보통 글자 갈래 모양이 다름")

    def char_of_first():  # 표에서 한 글자: 처리기 식에서 키보드 입력 → 대기열 맨 앞
        expr = ctx.clone(char_set["params"][1])
        n = 0
        for blk, lst, i in iter_blocks([expr]):
            for k, prm in enumerate(blk.get("params") or []):
                if isinstance(prm, dict) and prm["type"] == "get_variable" and prm["params"][0] == key_var:
                    blk["params"][k] = b.item(QUEUE, 1); n += 1  # noqa: E702
        ctx.expect(n == 1, f"글자 표 식에 키보드 입력이 {n}번")
        return expr

    printable = lambda: b.both(b.compare(b.item(QUEUE, 1), "GREATER_OR_EQUAL", 32),  # noqa: E731
                               b.compare(b.item(QUEUE, 1), "LESS_OR_EQUAL", 126))
    accepting = lambda: b.both(b.both(b.state("셸 활성화", 1), b.state("타자기 모드", 0)),  # noqa: E731
                               b.state("셸 명령 잠금", 0))
    from _window import VAR_TEMPLATE
    for name, value in (("셸 키 묶음", ""), ("셸 키 묶는 중", 0)):
        ctx.add_variable(VAR_TEMPLATE, name, value)
    collect = [b.set("셸 키 묶음", ""), b.set("셸 키 묶는 중", 1),
               b.block("repeat_while_true", b.state("셸 키 묶는 중", 1), "while", None, bodies=([
                   b.choose(b.compare(b.size(QUEUE), "GREATER", 0),  # 빈 리스트의 1번을 읽지 않게 갈래로
                            [b.choose(printable(),
                                      [b.set("셸 키 묶음", b.join(b.get("셸 키 묶음"), char_of_first())), b.delete(QUEUE, 1),
                                       b.guard(b.compare(b.length(b.get("셸 키 묶음")), "GREATER", 63),
                                               b.set("셸 키 묶는 중", 0))],
                                      [b.set("셸 키 묶는 중", 0)])],
                            [b.set("셸 키 묶는 중", 0)])],)),
               b.set("셸 문자", b.get("셸 키 묶음")), ctx.clone(line_set), ctx.clone(call)]
    # 소비자: 처리기 신호를 기다리는 무한 반복 (창으로 옮길 때 신호·반복 조건이 바뀌었을 수 있어 모양으로 찾는다)
    loops = [(th, blk) for th in keyb.threads for blk, _, _ in iter_blocks(th)
             if blk["type"] in ("repeat_inf", "repeat_while_true") and blk.get("statements")
             and any(x["type"] == "message_cast_wait" and x["params"][0] == signal for x in blk["statements"][0])]
    ctx.expect(len(loops) == 1, f"키 대기열 소비자가 {len(loops)}개")
    consumers = [loops[0][0]]
    loop = loops[0][1]
    body = loop["statements"][0]
    kinds = [x["type"] for x in body]
    ctx.expect(kinds == ["wait_until_true", "set_variable", "remove_value_from_list", "message_cast_wait"]
               and body[3]["params"][0] == signal, f"소비자 모양이 다름: {kinds}")
    # 지우기(8)도 이어진 것을 모아 한 번에: 처리기는 입력줄이 있으면 끝 글자 하나를 빼고 fcgm("ля")로 화면 끝 글자
    # (줄바꿈이 아니면) 하나를 지운다. 입력줄은 화면의 마지막 줄 끝이므로 k = min(n, 입력줄 길이)만큼 둘 다 줄이면 같다.
    for name, value in (("셸 지우기 수", 0),):
        ctx.add_variable(VAR_TEMPLATE, name, value)
    is_bs = lambda: b.compare(b.item(QUEUE, 1), "EQUAL", 8)  # noqa: E731
    cut = lambda var, k: b.choose(  # noqa: E731
        b.compare(b.calc(b.length(b.get(var)), "MINUS", k()), "LESS", 1), [b.set(var, "")],
        [b.set(var, b.block("substring", None, b.get(var), None, b.number(1), None,
                            b.calc(b.length(b.get(var)), "MINUS", k()), None))])
    k = lambda: b.get("셸 지우기 수")  # noqa: E731
    erase = [b.set("셸 지우기 수", 0), b.set("셸 키 묶는 중", 1),
             b.block("repeat_while_true", b.state("셸 키 묶는 중", 1), "while", None, bodies=([
                 b.choose(b.compare(b.size(QUEUE), "GREATER", 0),
                          [b.choose(is_bs(), [b.change("셸 지우기 수", 1), b.delete(QUEUE, 1)],
                                    # 지우기 키는 8 다음 127을 넣는다(430). 처리기에서 127은 하는 일이 없다
                                    [b.choose(b.compare(b.item(QUEUE, 1), "EQUAL", 127), [b.delete(QUEUE, 1)],
                                              [b.set("셸 키 묶는 중", 0)])])],
                          [b.set("셸 키 묶는 중", 0)])],)),
             b.guard(b.compare(k(), "GREATER", b.length(b.get("셸 입력줄"))),
                     b.set("셸 지우기 수", b.length(b.get("셸 입력줄")))),
             b.guard(b.compare(k(), "GREATER", 0),
                     b.block("wait_until_true", b.state("셸 출력 잠금", 0), None), b.set("셸 출력 잠금", 1),
                     cut("셸 입력줄", k),
                     # 화면은 지금 줄 안에서만 지운다 (원래 처리기도 줄바꿈은 안 지움)
                     b.guard(b.compare(k(), "GREATER", b.get("셸 줄 글자")), b.set("셸 지우기 수", b.get("셸 줄 글자"))),
                     cut("셸 화면 문자열", k), b.set("셸 줄 글자", b.calc(b.get("셸 줄 글자"), "MINUS", k())),
                     b.block("message_cast", ctx.message_id("shellRefr"), None), b.set("셸 출력 잠금", 0))]
    one = body[1:]
    body[1:] = [b.choose(b.both(printable(), accepting()), collect,
                         [b.choose(b.both(is_bs(), accepting()), erase, one)])]
    # 6. 창을 닫았다 열면 소비자가 둘이 되던 것 (2026-12-29, window-demo HIGRA_QUICK=reopen으로 재현, 622 전에도 있었다):
    #    예전 소비자는 "대기열에 키가 올 때까지 기다리기"에 멈춰 있어 반복 조건(창 열림·창 세대)을 다시 보지 않는다.
    #    다시 열면 새 소비자와 함께 둘이 엔터의 10·13을 하나씩 가져가 `키보드 입력`을 서로 덮어써 명령이 실행되지 않았다.
    #    기다리기는 "키가 오거나 창이 바뀜"까지로 하고, 바뀌었으면 처리하지 않는다(그다음 반복 조건에서 끝남).
    ctx.expect(loop["type"] == "repeat_while_true", "소비자가 창 반복이 아님")
    cond = loop["params"][0]
    flip_op = {"GREATER": "LESS_OR_EQUAL", "EQUAL": "NOT_EQUAL", "LESS": "GREATER_OR_EQUAL", "NOT_EQUAL": "EQUAL",
               "GREATER_OR_EQUAL": "LESS", "LESS_OR_EQUAL": "GREATER", "AND": "OR", "OR": "AND"}

    def negate(e):
        e = ctx.clone(e)
        for blk, _, _ in iter_blocks([e]):
            if blk["type"] in ("boolean_and_or", "boolean_basic_operator"):
                ctx.expect(blk["params"][1] in flip_op, f"뒤집을 수 없는 연산 {blk['params'][1]}")
                blk["params"][1] = flip_op[blk["params"][1]]
        return e
    ctx.expect(body[0]["type"] == "wait_until_true", "소비자 기다리기 모양이 다름")
    body[0]["params"][0] = b.either(b.compare(b.size(QUEUE), "GREATER", 0), negate(cond))
    body[1:] = [b.guard(ctx.clone(cond), *body[1:])]
    ctx.touch(keyb, "replace", consumers[0][0]["id"], "보통 글자는 묶어서 한 번에")
