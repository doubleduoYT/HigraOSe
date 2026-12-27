"""v0.4.7e 셸 명령이 예전 부팅·환영 장면으로 감.

v0.4.7e는 예전 boot·welcome 장면 이름을 bootL·welcomeL로 바꾸고 새 boot·welcome을 만들었다.
장면 ID는 이름과 함께 옮겨 가서, 셸 함수(func_5o8w)의 장면 이동이 여전히 예전 장면을 가리킨다.

- `lock`, `logout`        → welcomeL (예전 환영 장면)
- `reboot`, `restart`, `shutdown -r` (2곳) → bootL (예전 부팅 장면)

전원 메뉴의 다시 시작(`powermenu › reboot`)은 새 boot로 간다. 셸에서만 예전 화면이 나오고,
welcomeL의 시작 버튼은 닉네임을 클라우드 리스트 accList에 추가한다(#19).

수정: 위 6개 `장면 시작하기`를 새 boot·welcome으로 바꾼다. bootL·welcomeL은 지우지 않는다.
`lock`은 이후 ki008(040) 패치가 잠금 장면으로 바꾼다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

ID = "v047-shell-scene-targets"
ISSUE = 0
NATIVE_NAMES = True  # v0.4.7e의 실제 오브젝트 이름 사용
TITLE = "셸 lock·logout·reboot·restart가 새 welcome·boot로 가게"

TO_WELCOME = ("bf3l4n82", "4uk6ku3t")
TO_BOOT = ("ubo1nymf", "dujtezdv", "582uqv13", "3wr22v84")


def apply(ctx):
    s = ctx.function("5o8w")
    old_boot, old_welcome = ctx.scene_id("bootL"), ctx.scene_id("welcomeL")
    new_boot, new_welcome = ctx.scene_id("boot"), ctx.scene_id("welcome")
    targets = [(i, old_welcome, new_welcome) for i in TO_WELCOME] + [(i, old_boot, new_boot) for i in TO_BOOT]
    for bid, old, new in targets:
        b, _, _ = ctx.find_in(s, bid, "start_scene")
        ctx.expect(b["params"][0] == old, f"블록 {bid}: 이동 장면이 예상과 다름")
    legacy = {old_boot, old_welcome}
    rest = [b["id"] for th in s.threads for b, _, _ in __import__("ent_patch").iter_blocks(th)
            if b["type"] == "start_scene" and b["params"][0] in legacy]
    ctx.expect(sorted(rest) == sorted(t[0] for t in targets), f"셸의 예전 장면 이동이 {len(rest)}개")
    for bid, old, new in targets:
        b, _, _ = ctx.find_in(s, bid, "start_scene")
        b["params"][0] = new
        ctx.touch(s, "set_param", bid, "p0 scene")
