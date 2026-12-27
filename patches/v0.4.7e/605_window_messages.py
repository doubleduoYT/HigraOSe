"""창 UI 3단계: 문자를 창으로 (docs/WINDOW_SPEC.md §8).

- mesg 장면의 내용 오브젝트 27개를 home으로 옮긴다(ID 유지. 이름이 "문자 "로 시작하지 않으면 붙인다).
  `make_window`가 §6 변환, 위치 되돌리기, 창 틀, 창 관리자 스레드를 붙인다.
- 뒤로 버튼(장면 시작 home)은 변환 규칙대로 `창 닫기 4`가 된다.
- home 아이콘 애니메이션 끝 `장면 시작(mesg)` → 숨기기 + `창 열기 4`. 셸 `open messages` → `창 열기 4`(셸은 켜 둔 채).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import make_window, replace_block  # noqa: E402

ID = "v047-window-messages"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 문자 창"

APP = 4
WINDOWED = {1, 2, 3, 4}
ICON_OPEN = "4hdqnrff"   # home › opclAnim의 openMesg 끝
SHELL_OPEN = "iq5y63nf"  # 셸 함수 open messages
SHELL_FUNC = "5o8w"


def apply(ctx):
    from ent_patch import iter_blocks

    scene_id = next(sid for sid, n in ctx.scenes.items() if n == "mesg")
    w, moved = make_window(ctx, APP, "mesg", rename=lambda n: n if n.startswith("문자 ") else f"문자 {n}",
                           windowed=WINDOWED, before="셸 opclAnim3", expect_count=27)
    b = w.b
    flags = (ctx.variable("셸 장면 전환")["id"], ctx.variable("셸 활성화")["id"])

    def shell_check(blk, lst, i):
        return blk["params"][0] == scene_id and all(x["type"] == "set_variable" for x in lst[i - 2:i]) and \
            tuple(x["params"][0] for x in lst[i - 2:i]) == flags

    replace_block(ctx, ctx.object("home", "opclAnim"), ICON_OPEN, "start_scene",
                  [b.block("hide", None), w.cast("창 열기", APP)], "start_scene(mesg) -> 창 열기 4",
                  check=lambda blk, l, i: blk["params"][0] == scene_id)
    replace_block(ctx, ctx.function(SHELL_FUNC), SHELL_OPEN, "start_scene", [w.cast("창 열기", APP)],
                  "셸 장면 전환·활성화 + start_scene(mesg) -> 창 열기 4", drop_before=2, check=shell_check)

    for s in ctx.scripts:
        for th in s.threads:
            for blk, _, _ in iter_blocks(th):
                if blk["type"] == "start_scene":
                    ctx.expect(blk["params"][0] != scene_id or s.label.startswith(("bootL", "welcomeL")),
                               f"mesg 장면으로 가는 블록이 남음: {s.label}")
