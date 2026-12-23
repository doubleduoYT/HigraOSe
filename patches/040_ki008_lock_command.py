"""KI-008 / #12: 셸 `lock`이 잠금 화면이 아니라 welcome으로 간다.

수정 (함수 `셸 명령 실행`):
- `lock` 분기: 출력 "logout" → "lock", `OS 마지막 전원 명령` "logout" → "lock",
  `start_scene(#welcome)` → `start_scene(#lock)`. 전원 메뉴의 잠금과 같은 장면. 잠금 해제 → #home.
- `logout`은 그대로 welcome.
- help 문구의 `lock | logout  return to the welcome screen` 한 줄을 두 줄로 나눈다.
"""

ID = "ki008-lock-command"
ISSUE = 12
TITLE = "셸 lock → 잠금 화면, logout → welcome"

LOCK_IF = "yeukr7yb"
LOCK_CMD_TEXT = "le7x17qr"
LOCK_ECHO_TEXT = "fjka9y39"
LOCK_POWER_TEXT = "jf3ai3v9"
LOCK_SCENE = "bf3l4n82"
HELP_TEXT = "qktactf4"
NL = "рд"  # 셸 출력의 줄바꿈 표시 (키릴 문자 2개)

OLD_HELP = "  lock | logout            return to the welcome screen" + NL
NEW_HELP = ("  lock                     lock the screen" + NL +
            "  logout                   return to the welcome screen" + NL)


def apply(ctx):
    ctx.function("5o8w")
    cond = ctx.find(LOCK_CMD_TEXT, "text")[0]
    ctx.expect(cond["params"][0] == "lock", "lock 분기 조건이 아님")
    for bid in (LOCK_ECHO_TEXT, LOCK_POWER_TEXT, LOCK_SCENE):
        ctx.expect(ctx.contains(LOCK_IF, bid, branch=0), f"{bid}가 lock 분기 안에 없음")
    ctx.set_param(LOCK_ECHO_TEXT, 0, "logout" + NL, "lock" + NL, "text")
    ctx.set_param(LOCK_POWER_TEXT, 0, "logout", "lock", "text")
    ctx.set_param(LOCK_SCENE, 0, ctx.scene_id("welcome"), ctx.scene_id("lock"), "start_scene")
    ctx.replace_in_text(HELP_TEXT, OLD_HELP, NEW_HELP)
