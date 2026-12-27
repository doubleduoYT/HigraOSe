"""창 UI 2단계: 음악을 창으로 (docs/WINDOW_SPEC.md §8).

- music 장면의 내용 오브젝트 10개를 home으로 옮긴다(ID 유지, 이름 앞에 "음악 "). 재생은 home에 이미 있는
  MusicService(505)가 맡는다. music 장면의 MusicService는 처음 들어올 때 재생을 시작하는 `_if`가 하나 더 있는데,
  그 동작은 창의 `앱 열기 2`에서 `음악 시작됨 == 0`이면 `음악 재생`을 보내는 것으로 옮긴다(`음악 재생` 받기 스레드가
  같은 초기화를 한다).
- SpectrumBar 복제본은 창이 닫히거나 다시 열리면 반복이 끝나고 스스로 지워진다. `앱 닫기 2`에서도 지운다.
- 뒤로 버튼(예전 장면 시작 more) → `창 닫기 2`. 셸 `music open` → `창 열기 2`(셸은 켜 둔 채).
- more 장면의 음악 아이콘(장면 시작 music) → `시작 창 = 2` + 장면 시작(home). home이 시작되면 창 관리자가 연다.
music 장면은 5단계까지 남는다(MusicService·MusicSpectrumDriver만). 이제 그 장면으로 가는 블록은 없다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FLOAT, Frame, Window, entity_size  # noqa: E402

ID = "v047-window-music"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 음악 창"

APP = 2
WINDOWED = {1, 2}
# music 장면 그리기 순서(뒤 → 앞)
CONTENT = ["musicBackground", "SpectrumBar", "prevButton", "nextButton", "startStop", "backButton9",
           "songName", "artistName", "time", "opclAnim6"]
BACK = "cr2r33k8"        # music › backButton9 start_scene(more)
MORE_OPEN = "pccjlazs"   # more › opclAnim4 start_scene(music)
SHELL_OPEN = "wj20mfad"  # 셸 함수 music open
SHELL_FUNC = "5o8w"


def apply(ctx):
    from ent_patch import iter_blocks

    w = Window(ctx)
    w.ensure_state()
    b = w.b
    scene_ids = {name: sid for sid, name in ctx.scenes.items()}
    music_id = scene_ids["music"]
    names = [o["name"] for o in ctx.project["objects"] if o["scene"] == music_id]
    ctx.expect(sorted(names) == sorted(CONTENT + ["MusicService", "MusicSpectrumDriver"]),
               f"music 장면 오브젝트가 예상과 다름: {names}")
    order = [n for n in reversed(names) if n in CONTENT]
    ctx.expect(order == CONTENT, f"music 장면 그리기 순서가 다름: {order}")
    ctx.expect(len([o for o in ctx.project["objects"]
                    if o["scene"] == scene_ids["home"] and o["name"] == "MusicService"]) == 1, "home MusicService 없음")

    # 뒤로 버튼: 장면 시작(more) → 창 닫기 (변환 전에, transform이 건드리지 않게)
    back = ctx.object("music", "backButton9")
    blk, lst, i = ctx.find_in(back, BACK, "start_scene")
    ctx.expect(blk["params"][0] == scene_ids["more"] and lst is not None, "음악 뒤로 버튼이 장면 시작(more)이 아님")
    lst[i:i + 1] = [w.cast("창 닫기", APP)]
    ctx.touch(back, "replace", BACK, "start_scene(more) -> 창 닫기 2")

    fx, fy, k = FLOAT[APP]
    moved = {}
    for name in CONTENT:
        e = ctx.object("music", name).owner["entity"]
        orig, size = dict(x=e["x"], y=e["y"], visible=e.get("visible", True)), entity_size(e)

        def to_window(ent):
            ent.update(x=fx + k * ent["x"], y=fy + k * ent["y"], scaleX=ent["scaleX"] * k,
                       scaleY=ent["scaleY"] * k, visible=False)
        moved[name] = (orig, size, ctx.move_object("music", name, "home", new_name=f"음악 {name}",
                                                   before="셸 opclAnim3", transform=to_window))
    # before: 셸 창보다 뒤(아래)에서 시작. 층은 창 관리자가 정리한다.
    same_app = {s.owner["id"] for (_, _, s) in moved.values()}

    layers = [1]
    for i, name in enumerate(CONTENT):
        orig, size, s = moved[name]
        layer = 2 if i == 0 else round(3 + i / 100, 2)
        layers.append(layer)
        w.transform(s, APP, same_app, scene_ids, windowed=WINDOWED)
        w.add_first(s, w.placement(APP, orig, size))
        for th in w.part_threads(APP, layer):
            ctx.add_thread(s, th)
    layers += [4, 4.1, 4.2]
    ctx.add_thread(moved["SpectrumBar"][2], w.clone_cleanup(APP))
    # 처음 열 때 재생 시작 (music 장면 MusicService의 첫 _if 대신)
    ctx.add_thread(moved["musicBackground"][2],
                   [w.on("앱 열기", APP), b.guard(b.state("음악 시작됨", 0), b.block("message_cast", ctx.message_id("음악 재생"), None))])

    Frame(w, APP).build()
    manager = ctx.object("home", "windowManager")
    for th in w.manager_threads([APP], layers):
        ctx.add_thread(manager, th)
    init = [th for th in manager.threads if th and th[0]["type"] == "when_scene_start"]
    ctx.expect(len(init) == 1, "창 관리자 시작 스레드가 하나가 아님")
    init[0].extend(w.open_pending(APP))
    ctx.touch(manager, "append", init[0][0]["id"], "시작 창 2 열기")

    # more 장면 음악 아이콘
    more_anim = ctx.object("more", "opclAnim4")
    blk, lst, i = ctx.find_in(more_anim, MORE_OPEN, "start_scene")
    ctx.expect(blk["params"][0] == music_id and lst is not None, "more 음악 열기가 장면 시작(music)이 아님")
    lst[i:i + 1] = w.request_open(APP)
    ctx.touch(more_anim, "replace", MORE_OPEN, "start_scene(music) -> 시작 창 2 + home")

    # 셸 music open: 셸을 끄지 않고 창 열기
    fs = ctx.function(SHELL_FUNC)
    blk, lst, i = ctx.find_in(fs, SHELL_OPEN, "start_scene")
    ctx.expect(blk["params"][0] == music_id and lst is not None and i >= 1, "셸 music open이 예상과 다름")
    prev = lst[i - 1]
    ctx.expect(prev["type"] == "set_variable" and prev["params"][0] == ctx.variable("셸 활성화")["id"],
               "셸 music open 앞이 셸 활성화 끄기가 아님")
    lst[i - 1:i + 1] = [w.cast("창 열기", APP)]
    ctx.touch(fs, "replace", SHELL_OPEN, "셸 활성화 0 + start_scene(music) -> 창 열기 2")

    for s in ctx.scripts:
        for th in s.threads:
            for blk, _, _ in iter_blocks(th):
                if blk["type"] == "start_scene":
                    ctx.expect(blk["params"][0] != music_id or s.label.startswith(("bootL", "welcomeL")),
                               f"music 장면으로 가는 블록이 남음: {s.label}")
