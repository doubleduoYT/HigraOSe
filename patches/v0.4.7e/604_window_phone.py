"""창 UI 3단계: 전화를 창으로 (docs/WINDOW_SPEC.md §8).

- call 장면의 내용 오브젝트 35개를 home으로 옮긴다(ID 유지. 이름이 "전화 "로 시작하지 않으면 붙인다).
  `make_window`가 §6 변환, 위치 되돌리기, 창 틀, 창 관리자 스레드를 붙인다.
- 뒤로 버튼(장면 시작 home)은 변환 규칙대로 `창 닫기 3`이 된다.
- 통화 중에 창을 닫으면 `전화 종료`를 보낸다(기록 남기기, 벨소리 정지, 멈춘 음악 다시 재생). 장면일 때는 장면을
  떠나면 스크립트만 끊겨 음악이 멈춘 채 남을 수 있었다.
- home 아이콘 애니메이션 끝 `장면 시작(call)` → 숨기기 + `창 열기 3`. 셸 `open phone` → `창 열기 3`(셸은 켜 둔 채).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import make_window, replace_block  # noqa: E402

ID = "v047-window-phone"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 전화 창"

APP = 3
WINDOWED = {1, 2, 3, 4}
ICON_OPEN = "jlck2rwg"   # home › opclAnim의 openCall 끝
SHELL_OPEN = "n6h53fyd"  # 셸 함수 open phone
SHELL_FUNC = "5o8w"


def apply(ctx):
    from ent_patch import iter_blocks

    scene_id = next(sid for sid, n in ctx.scenes.items() if n == "call")
    w, moved = make_window(ctx, APP, "call", rename=lambda n: n if n.startswith("전화 ") else f"전화 {n}",
                           windowed=WINDOWED, before="셸 opclAnim3", expect_count=35)
    b = w.b
    title = moved["전화 제목"]
    ctx.add_thread(title, [w.on("앱 닫기", APP),
                           b.guard(b.compare(b.get("전화 상태"), "NOT_EQUAL", "idle"),
                                   b.block("message_cast_wait", ctx.message_id("전화 종료"), None))])

    flags = (ctx.variable("셸 장면 전환")["id"], ctx.variable("셸 활성화")["id"])

    def shell_check(blk, lst, i):
        return blk["params"][0] == scene_id and all(x["type"] == "set_variable" for x in lst[i - 2:i]) and \
            tuple(x["params"][0] for x in lst[i - 2:i]) == flags

    replace_block(ctx, ctx.object("home", "opclAnim"), ICON_OPEN, "start_scene", [b.block("hide", None), w.cast("창 열기", APP)],
                  "start_scene(call) -> 창 열기 3", check=lambda blk, l, i: blk["params"][0] == scene_id)
    replace_block(ctx, ctx.function(SHELL_FUNC), SHELL_OPEN, "start_scene", [w.cast("창 열기", APP)],
                  "셸 장면 전환·활성화 + start_scene(call) -> 창 열기 3", drop_before=2,
                  check=shell_check)

    for s in ctx.scripts:
        for th in s.threads:
            for blk, _, _ in iter_blocks(th):
                if blk["type"] == "start_scene":
                    ctx.expect(blk["params"][0] != scene_id or s.label.startswith(("bootL", "welcomeL")),
                               f"call 장면으로 가는 블록이 남음: {s.label}")
