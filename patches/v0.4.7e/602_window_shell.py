"""창 UI 1단계: 셸을 창으로 (docs/WINDOW_SPEC.md §6–§8).

- shell 장면의 내용 오브젝트 6개를 home으로 옮긴다(ID 유지, 이름 앞에 "셸 "). MusicService·
  MusicSpectrumDriver는 옮기지 않는다(home 것을 쓴다).
- 각 스크립트를 §6 규칙으로 바꾼다: 장면 시작 → `앱 열기 1`, 끝없는 반복 → 창이 열린 동안·같은 세대만,
  좌표·크기 → 창 좌표, 키 입력 → `활성 창 == 1`일 때만, 클릭 → 창 앞으로, home으로 가기 → `창 닫기 1`.
- 창 틀(본문·제목 표시줄·최소화·닫기)과 창 관리자의 앱 1 스레드를 붙인다.
- home 아이콘의 열기 애니메이션 끝 `장면 시작(shell)` → 숨기기 + `창 열기 1`. 셸 함수의 `home`·`exit`
  (장면 시작 home) → `창 닫기 1`.
shell 장면 자체는 5단계까지 남는다(빈 장면 + MusicService). 이제 그 장면으로 가는 블록은 없다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FLOAT, Frame, Window, entity_size, _num  # noqa: E402,F401

ID = "v047-window-shell"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 셸 창"

APP = 1
# shell 장면의 그리기 순서(뒤 → 앞). objects 배열은 앞쪽이 위.
CONTENT = ["bg1", "screen", "keyb", "shell", "ovlay", "opclAnim3"]
ICON_OPEN = "i0mydizt"   # home › opclAnim의 openShell 끝 start_scene(shell)
SHELL_FUNC = "5o8w"


def apply(ctx):
    w = Window(ctx)
    b = w.b
    scene_ids = {name: sid for sid, name in ctx.scenes.items()}
    shell_id = scene_ids["shell"]
    names = [o["name"] for o in ctx.project["objects"] if o["scene"] == shell_id]
    ctx.expect(sorted(names) == sorted(CONTENT + ["MusicService", "MusicSpectrumDriver"]),
               f"shell 장면 오브젝트가 예상과 다름: {names}")
    order = [n for n in reversed(names) if n in CONTENT]
    ctx.expect(order == CONTENT, f"shell 장면 그리기 순서가 다름: {order}")

    fx, fy, k = FLOAT[APP]
    moved = {}
    for name in CONTENT:
        obj = ctx.object("shell", name).owner
        e = obj["entity"]
        moved[name] = (dict(x=e["x"], y=e["y"], visible=e.get("visible", True)), entity_size(e))

        def to_window(ent):
            ent.update(x=fx + k * ent["x"], y=fy + k * ent["y"], scaleX=ent["scaleX"] * k,
                       scaleY=ent["scaleY"] * k, visible=False)
        moved[name] = (moved[name], ctx.move_object("shell", name, "home", new_name=f"셸 {name}", transform=to_window))
    same_app = {s.owner["id"] for (_, s) in moved.values()}

    layers = [1]
    for i, name in enumerate(CONTENT):
        (orig, size), s = moved[name]
        layer = 2 if i == 0 else round(3 + i / 100, 2)
        layers.append(layer)
        w.transform(s, APP, same_app, scene_ids)
        w.add_first(s, w.placement(APP, orig, size))
        for th in w.part_threads(APP, layer):
            ctx.add_thread(s, th)
    layers += [4, 4.1, 4.2]

    Frame(w, APP).build()
    manager = ctx.object("home", "windowManager")
    for th in w.manager_threads([APP], layers):
        ctx.add_thread(manager, th)

    # home 아이콘 애니메이션 → 창 열기
    blk, lst, i = ctx.find_in(ctx.object("home", "opclAnim"), ICON_OPEN, "start_scene")
    ctx.expect(blk["params"][0] == shell_id and lst is not None, "셸 열기 애니메이션 끝이 장면 시작(shell)이 아님")
    lst[i:i + 1] = [b.block("hide", None), w.cast("창 열기", APP)]
    ctx.touch(ctx.object("home", "opclAnim"), "replace", ICON_OPEN, "start_scene -> 창 열기 1")

    # 셸 명령의 home 이동 → 창 닫기
    from ent_patch import iter_blocks
    fs = ctx.function(SHELL_FUNC)
    n = 0
    for th in fs.threads:
        for blk, lst, _ in list(iter_blocks(th)):
            if blk["type"] == "start_scene" and blk["params"][0] == scene_ids["home"] and lst is not None:
                k2 = next(j for j, x in enumerate(lst) if x is blk)
                lst[k2:k2 + 1] = [w.cast("창 닫기", APP)]
                n += 1
    ctx.expect(n >= 1, "셸 함수에 home 이동이 없음")
    ctx.touch(fs, "replace", SHELL_FUNC, f"start_scene(home) -> 창 닫기 1 ×{n}")

    # 남은 shell 장면 이동이 없어야 함
    for s in ctx.scripts:
        for th in s.threads:
            for blk, _, _ in iter_blocks(th):
                if blk["type"] == "start_scene":
                    ctx.expect(blk["params"][0] != shell_id or s.label.startswith(("bootL", "welcomeL")),
                               f"shell 장면으로 가는 블록이 남음: {s.label}")
