"""v0.4.7e boot › ldBar1: 로딩 막대가 잠깐 이상해짐 (사용자 보고 2026-12-28).

로딩 막대(ldBar1, 모양 1.png~101.png)는 `powerOn`을 받으면 150프레임 동안 모양을 `변수 1` 번으로 바꾼다.
`변수 1`은 숨은 엔트리봇(1)엔트리봇1의 x 좌표(0 → 100으로 감속)를 반올림한 값이다. 원인 셋:

1. 엔트리봇의 x와 `변수 1`을 아무도 되돌리지 않는다. 전원 메뉴로 다시 켜면 엔트리봇은 이미 x 100에 있어
   막대가 처음부터 거의 가득 찬 채로 나오거나, 첫 프레임에 지난번 값을 보였다가 바뀐다.
2. `변수 1` = 0이면 엔트리의 모양 바꾸기는 바꾸지 않는다(`getPicture(0)` → 지금 모양). 첫 프레임에 지난번
   마지막 모양(가득 찬 막대)이 보인다. 값 n(0~100)은 n+1번 모양이어야 0%부터 100%까지 맞는다.
3. 투명도를 -10씩 100번 바꿔(알파 0 → 10, 엔트리는 자르지 않음) 뒤의 +5 × 50번으로도 사라지지 않았다.
   의도(나타났다가 사라짐)대로 10번에 나타나고 마지막 25번에 사라지게 한다. 길이(150프레임)는 그대로.

수정: 엔트리봇 스크립트 처음에 x 0, `변수 1` = 0. 막대 스크립트는 `변수 1` = 0, 1번 모양으로 시작하고
모양은 `변수 1 + 1` 번. 뒤의 `2 = 1`과 장면 시작은 그대로.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import Window  # noqa: E402

ID = "v047-boot-loading-bar"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "boot 로딩 막대: 다시 켤 때 이상한 모양·안 사라짐"

FRAMES = (10, 115, 25)  # 나타남·그대로·사라짐 (합 150 = 원래 100 + 50)


def apply(ctx):
    b = Window(ctx).b
    num = b.number
    power_on = ctx.message_id("powerOn")

    def power_thread(script):
        ths = [th for th in script.threads if th and th[0]["type"] == "when_message_cast" and th[0]["params"][1] == power_on]
        ctx.expect(len(ths) == 1, f"{script.label}: powerOn 스크립트 {len(ths)}개")
        return ths[0]

    bot = ctx.object("boot", "(1)엔트리봇1")
    th = power_thread(bot)
    ctx.expect(th[1]["type"] == "repeat_basic", "엔트리봇: 첫 블록이 반복이 아님")
    # `1`이라는 이름의 변수가 둘이라 이름이 아니라 원래 블록의 변수 ID를 쓴다
    sets = [x for x in th[1]["statements"][0] if x["type"] == "set_variable"]
    ctx.expect(len(sets) == 1, f"엔트리봇 반복 안의 변수 정하기가 {len(sets)}개: {[x['type'] for x in th[1]['statements'][0]]}")
    first = sets[0]
    var_id = first["params"][0]

    def set_zero():
        blk = ctx.clone(first)
        blk["params"][1] = num(0)
        return blk
    th[1:1] = [b.block("locate_xy", num(0), num(0), None), set_zero()]
    ctx.touch(bot, "insert", th[0]["id"], "x 0, 변수 1 = 0")

    bar = ctx.object("boot", "ldBar1")
    th = power_thread(bar)
    kinds = [x["type"] for x in th[1:]]
    ctx.expect(kinds == ["change_effect_amount", "show", "repeat_basic", "repeat_basic", "set_variable", "start_scene"],
               f"로딩 막대 모양이 다름: {kinds}")
    ctx.expect(len(bar.owner["sprite"]["pictures"]) == 101, "로딩 막대 모양이 101개가 아님")
    old_shape = th[3]["statements"][0][1]
    ctx.expect(old_shape["type"] == "change_to_some_shape" and old_shape["params"][0]["type"] == "get_variable"
               and old_shape["params"][0]["params"][0] == var_id, "막대 모양 바꾸기가 엔트리봇의 변수 1을 읽지 않음")
    shape = lambda: b.block("change_to_some_shape", b.calc(ctx.clone(old_shape["params"][0]), "PLUS", num(1)), None)  # noqa: E731
    fade_by = lambda v: b.block("add_effect_amount", "transparency", num(v), None)  # noqa: E731
    fade_in, hold, fade_out = FRAMES
    th[1:-2] = [set_zero(), b.block("change_effect_amount", "transparency", num(100), None), shape(),
                b.block("show", None),
                b.block("repeat_basic", num(fade_in), None, bodies=([fade_by(-100 / fade_in), shape()],)),
                b.block("repeat_basic", num(hold), None, bodies=([shape()],)),
                b.block("repeat_basic", num(fade_out), None, bodies=([fade_by(100 / fade_out), shape()],))]
    ctx.touch(bar, "replace", th[0]["id"], "모양 = 변수 1 + 1, 10번 나타남 · 25번 사라짐")
