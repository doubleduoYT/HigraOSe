"""창 UI: 설정 › 애니메이션 끄기 (WINDOW_SPEC §29, 사용자 요청 2026-12-28 "나머지 해").

HG OS 2 추가 설정의 애니메이션 켜기/끄기를 다시 만든 것. 스위치·변수 `애니 켜짐`(처음 1)은 619가 설정 창에 만든다.
opclAnim(609·620의 창 모양 판)의 모든 스레드를 고친다:
- `n번 반복`의 n → n × `애니 켜짐` (끄면 0번: 움직이지 않고 바로 끝 자리로 감, 기다리는 관리자도 바로 지나감)
- `보이기` → `애니 켜짐 = 1`일 때만 (끄면 판이 안 보인다)
열기·닫기 신호(창 열기 등)는 그대로 가므로 동작은 같고 효과만 없다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import Window  # noqa: E402

ID = "v047-window-anim-toggle"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 설정 › 애니메이션 끄기"


def apply(ctx):
    from ent_patch import iter_blocks

    w = Window(ctx)
    b = w.b
    ctx.variable("애니 켜짐")  # 619가 만든다
    anim = ctx.object("home", "opclAnim")
    reps = shows = 0
    for th in anim.threads:
        for blk, lst, i in list(iter_blocks(th)):
            if blk["type"] == "repeat_basic":
                blk["params"][0] = b.calc(blk["params"][0], "MULTI", b.get("애니 켜짐"))
                reps += 1
            elif blk["type"] == "show" and lst is not None:
                k = next(j for j, x in enumerate(lst) if x is blk)
                lst[k] = b.guard(b.state("애니 켜짐", 1), blk)
                shows += 1
    ctx.expect(reps >= 20 and shows >= 10, f"opclAnim 반복 {reps}개, 보이기 {shows}개")
    ctx.touch(anim, "replace", anim.owner["id"], f"애니 켜짐: 반복 {reps}개 × 켜짐, 보이기 {shows}개 조건")
