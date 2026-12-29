"""셸 화면 줄 수 한도 23 → 18 (런타임 확인 2026-12-27).

Tess(EntryJS 4.0.22)로 창 이전 후보(09-ui)의 셸 장면에서 `help`를 실행해 보니 무대에는 18줄만 보이고
나머지 5줄(새 프롬프트 포함)이 무대 아래로 밀려 안 보였다. 전체 화면에서는 무대 밖이라 가려졌지만 창에서는
창 아래로 삐져나와 보인다(창 안쪽을 잘라 그릴 수 없음). 셸 출력 함수(fcgm)가 줄 수를 23줄로 자르는 곳
두 군데(비교, 되돌리기)를 18로 바꾼다. 셸 글상자의 위치·글꼴은 그대로.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import THEME  # noqa: E402

ID = "v047-window-shell-lines"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "셸 화면 줄 수 한도를 보이는 줄 수(18)로"

FUNC = "fcgm"
OLD, NEW = "23", str(THEME["shell"]["max_lines"])  # theme.json


def apply(ctx):
    from ent_patch import iter_blocks
    s = ctx.function(FUNC)
    loop = [b for th in s.threads for b, _, _ in iter_blocks(th) if b["type"] == "repeat_while_true"]
    ctx.expect(len(loop) == 1, f"셸 출력 함수의 줄 수 반복이 {len(loop)}개")
    hits = []
    for b, _, _ in iter_blocks([loop[0]]):
        for prm in b.get("params") or []:
            if isinstance(prm, dict) and prm.get("type") == "number" and str(prm["params"][0]) == OLD:
                hits.append(prm)
    ctx.expect(len(hits) == 2, f"줄 수 한도 {OLD}가 {len(hits)}곳")
    for prm in hits:
        prm["params"][0] = NEW
        ctx.touch(s, "set_param", prm["id"], f"{OLD} -> {NEW}")
