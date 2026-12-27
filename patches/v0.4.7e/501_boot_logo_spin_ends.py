"""v0.4.7e boot › logo1: 로고 회전 반복이 끝나지 않음.

`boot` 신호를 받은 첫 스크립트는 로고를 180도로 돌린 뒤
`회전 방향 ≤ 0 이 될 때까지 (0 - 회전 방향) / 25 만큼 회전`을 반복한다.
엔트리는 회전값을 `rotation.mod(360)`으로 저장하므로 값이 0에 가까워지기만 하고
6.8e-13 근처에서 더 줄지 않는다(Node로 같은 식을 20만 번 돌려 확인). 그래서 이 스크립트는
부팅 장면이 끝날 때까지 매 프레임 돈다.

수정: 기준을 0 → 0.5로 바꾸고, 반복이 끝나면 회전 방향을 정확히 0으로 맞춘다.
180도에서 0.5도 미만이 되기까지 약 145프레임(60fps에서 2.4초)이라 보이는 동작은 같다.
반복 뒤에 붙어 있지 않은(떨어진) 블록 묶음은 그대로 둔다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

ID = "v047-boot-logo-spin-ends"
ISSUE = 0
NATIVE_NAMES = True  # v0.4.7e의 실제 오브젝트 이름 사용
TITLE = "boot 로고 회전 반복이 0.5도 미만에서 끝나고 0도로 맞춤"

LOOP = "taal"
COND = "xhpa"
ZERO = "8ep5"
ROT_180 = "14qw"


def apply(ctx):
    s = ctx.object("boot", "logo1")
    loop, lst, i = ctx.find_in(s, LOOP, "repeat_while_true")
    ctx.expect(loop["params"][1] == "until", "반복 종류가 '까지'가 아님")
    cond, _, _ = ctx.find_in(s, COND, "boolean_basic_operator")
    ctx.expect(loop["params"][0] is cond and cond["params"][1] == "LESS_OR_EQUAL", "반복 조건 형태가 다름")
    ctx.expect(cond["params"][0]["type"] == "coordinate_object" and cond["params"][0]["params"][3] == "rotation",
               "조건 왼쪽이 자신의 회전 방향이 아님")
    zero, _, _ = ctx.find_in(s, ZERO, "text")
    ctx.expect(cond["params"][2] is zero and zero["params"][0] == "0", "조건 오른쪽이 0이 아님")
    body = loop["statements"][0]
    ctx.expect(len(body) == 1 and body[0]["type"] == "rotate_relative", "반복 안 블록이 다름")
    ctx.expect(lst is not None and i == len(lst) - 1, "회전 반복이 스크립트 마지막 블록이 아님")

    zero["params"][0] = "0.5"
    ctx.touch(s, "set_param", ZERO, "p0 0 -> 0.5")

    rot, _, _ = ctx.find_in(s, ROT_180, "rotate_absolute")
    ctx.expect(rot["params"][0]["type"] == "angle" and rot["params"][0]["params"][0] == "180", "180도 회전 블록이 다름")
    snap = ctx.clone(rot)
    snap["params"][0]["params"][0] = "0"
    lst.insert(i + 1, snap)
    ctx.touch(s, "insert", snap["id"], "rotate_absolute 0")
