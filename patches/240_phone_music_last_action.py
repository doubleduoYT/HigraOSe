"""Let the user's last manual music action during a call win over auto-resume.

220 resumes music at call end whenever it paused it (전화 음악 재개 = 1). If the
user plays, pauses or skips music while a call is active, that ownership is
dropped, so the state the user left is kept (EDGE P3). The call's own pause/
resume casts are bracketed by a local marker so they are not mistaken for
manual actions. 220/230 blocks are not removed; only markers are inserted.
"""
from _communications import Blocks

ID = "phone-music-last-action"
ISSUE = 22
TITLE = "Manual music control during a call overrides auto-resume"

SCENE, HOST = "call", "전화 제목"
STATE, OWNED, MARK = "전화 상태", "전화 음악 재개", "전화 음악 자체 조작"
OWN_CASTS = ("음악 재생", "음악 일시정지")
MANUAL = ("음악 재생", "음악 일시정지", "음악 다음", "음악 이전")
EXPECTED_OWN_CASTS = 14


def apply(ctx):
    from ent_patch import iter_blocks

    ctx.add_variable("디버그 모드", MARK, 0)
    b = Blocks(ctx)
    scene = ctx.scene_id(SCENE)
    own = {ctx.message_id(name) for name in OWN_CASTS}
    casts = []
    for script in ctx.scripts:
        if script.key != "script" or script.owner["scene"] != scene:
            continue
        for thread in script.threads:
            for block, lst, _ in iter_blocks(thread):
                if block["type"] == "message_cast_wait" and block["params"][0] in own:
                    ctx.expect(lst is not None, "music cast outside a statement list")
                    casts.append(block["id"])
    ctx.expect(len(casts) == EXPECTED_OWN_CASTS,
               f"call scene music casts changed: {len(casts)} != {EXPECTED_OWN_CASTS}")
    for cast in casts:
        ctx.insert(cast, [b.set(MARK, 1)], after=False)
        ctx.insert(cast, [b.set(MARK, 0)], after=True)

    def active():
        return b.both(b.compare(b.get(STATE), "NOT_EQUAL", "idle"),
                      b.compare(b.get(STATE), "NOT_EQUAL", "finishing"))
    for name in MANUAL:
        b.receive(SCENE, HOST, name, b.guard(b.both(b.state(MARK, 0), active()), b.set(OWNED, 0)))
    b.start(SCENE, HOST, b.set(MARK, 0))
    b.boot(b.set(MARK, 0))
