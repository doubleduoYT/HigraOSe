"""v0.4.7e boot › (1)엔트리봇1: 반복 횟수 칸에 신호 ID가 들어 있음.

`powerOn`을 받은 스크립트의 두 번째 `반복하기`의 횟수가 숫자가 아니라 `9orn`
(`powerOn2` 신호의 ID)이다. 엔트리 `repeat_basic`은 `Math.floor(NaN)`을 횟수로 두고
`iterCount !== 0 && !(iterCount < 0)`이면 계속 돌므로, 이 블록에 닿으면 끝나지 않는다.
지금은 로딩 막대(ldBar1)가 150프레임 뒤 장면을 바꿔 이 블록까지 가지 않지만,
첫 반복(300프레임)이 짧아지거나 장면 전환이 늦어지면 바로 멈춘다.

이 반복의 몸체(`모양을 변수 1 번으로 바꾸기`)는 숨겨진 오브젝트라 화면에 보이지 않는다.
수정: 잘못된 반복 블록을 지운다. 뒤의 투명도 반복과 `2 = 1`은 그대로 둔다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

ID = "v047-boot-entrybot-bad-repeat"
ISSUE = 0
NATIVE_NAMES = True  # v0.4.7e의 실제 오브젝트 이름 사용
TITLE = "boot 엔트리봇: 횟수가 신호 ID(9orn)인 반복 블록 삭제"

BAD = "t9fi"
COUNT = "tw2z"


def apply(ctx):
    s = ctx.object("boot", "(1)엔트리봇1")
    b, lst, i = ctx.find_in(s, BAD, "repeat_basic")
    cnt, _, _ = ctx.find_in(s, COUNT, "number")
    ctx.expect(b["params"][0] is cnt, "반복 횟수 블록이 다름")
    msg = ctx.message_id("powerOn2")
    ctx.expect(cnt["params"][0] == msg, "반복 횟수가 powerOn2 신호 ID가 아님")
    body = b["statements"][0]
    ctx.expect(len(body) == 1 and body[0]["type"] == "change_to_some_shape", "반복 몸체가 다름")
    ctx.expect(lst is not None, "구문 리스트 안에 있지 않음")
    del lst[i]
    ctx.touch(s, "remove", BAD, "repeat_basic")
