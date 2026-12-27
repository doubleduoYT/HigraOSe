"""창 UI 4단계: HGAI를 여러 쪽짜리 창 하나로 (docs/WINDOW_SPEC.md §8).

HGAI는 장면 6개(hgai1 경고 → hgai2 소개 → hgai3 메뉴 → hgai4 대화 / hgai5 캐릭터 / hgai6 개발자)다. 창을 6개
만들지 않고, 내용 25개를 모두 창 5로 옮기고 **쪽**을 바꾼다.

- 변수 `HGAI 쪽`(지금 쪽, 0 = 닫힘), `HGAI 쪽 대상`. 신호 `HGAI 쪽 이동`, `HGAI 쪽 바뀜`, `HGAI 쪽 1`…`HGAI 쪽 6`.
- 오브젝트마다 장면 시작 → `HGAI 쪽 N`(자기 쪽). `HGAI 쪽 바뀜`을 받으면 자기 쪽이면 원래 위치·크기·보이기로,
  아니면 숨는다.
- 숨은 `HGAI 쪽 관리`(home): `앱 열기 5` → 1쪽. `HGAI 쪽 이동` → `창 세대[5]` + 1(앞 쪽의 반복 끝냄), 쪽 바꾸기,
  `HGAI 쪽 바뀜`(기다림), `HGAI 쪽 N`. `앱 닫기 5` → `HGAI 쪽 = 0`, 대화 리스트 숨김.
- HGAI 안 `장면 시작(hgaiM)` → (`HGAI 쪽`이 자기 쪽일 때만) `HGAI 쪽 대상 = M` + `HGAI 쪽 이동`. 뒤로(장면 시작 more) → `창 닫기 5` + `창 열기 6`.
- 대화 쪽을 떠나면 `HGAI 대화` 리스트를 숨긴다.
- 설정 창의 HGAI 아이콘 애니메이션 끝 `장면 시작(hgai1)` → 숨기기 + `창 열기 5`.

알려진 한계: 대화 쪽의 `묻고 기다리기`는 엔트리에서 취소할 블록이 없다. 대답 전에 창을 닫거나 쪽을 옮기면 질문 창이
남고, 대답은 반복 조건(세대)에 걸려 처리되지 않고 버려진다. 런타임에서 확인할 것.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import (FLOAT, VAR_TEMPLATE, Frame, Window, entity_size, replace_block)  # noqa: E402

ID = "v047-window-hgai"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: HGAI 창 (쪽 이동)"

APP = 5
WINDOWED = {1, 2, 3, 4, 5, 6, 7}
PAGES = ["hgai1", "hgai2", "hgai3", "hgai4", "hgai5", "hgai6"]
COUNTS = [2, 1, 8, 4, 6, 4]
SERVICE = ("MusicService", "MusicSpectrumDriver")
SETTINGS_OPEN = "fzjys15t"  # 설정 opclAnim4: start_scene(hgai1)
CHAT_LIST = "HGAI 대화"


def apply(ctx):
    from ent_patch import iter_blocks

    w = Window(ctx)
    w.ensure_state()
    b = w.b
    scene_ids = {name: sid for sid, name in ctx.scenes.items()}
    for name in ("HGAI 쪽", "HGAI 쪽 대상"):
        ctx.add_variable(VAR_TEMPLATE, name, 0)
    for name in ["HGAI 쪽 이동", "HGAI 쪽 바뀜"] + [f"HGAI 쪽 {n}" for n in range(1, 7)]:
        ctx.add_message(name)

    def goto(src, page):
        # 지금 쪽일 때만 옮긴다: 기다리는 중(클릭·시간)에 창을 닫거나 쪽을 옮긴 뒤 남은 스레드가 쪽을 바꾸지 않게
        return lambda: [b.guard(b.compare(b.get("HGAI 쪽"), "EQUAL", src),
                                b.set("HGAI 쪽 대상", page),
                                b.block("message_cast", ctx.message_id("HGAI 쪽 이동"), None))]

    def scene_repl(src):
        repl = {scene_ids[s]: goto(src, n) for n, s in enumerate(PAGES, 1)}
        repl[scene_ids["more"]] = lambda: [w.cast("창 닫기", APP), w.cast("창 열기", 6)]
        return repl

    fx, fy, k = FLOAT[APP]
    moved = []  # (쪽, 원래 이름, 원래 위치, 크기, Script)
    for page, (scene, count) in enumerate(zip(PAGES, COUNTS), 1):
        sid = scene_ids[scene]
        objs = [o for o in ctx.project["objects"] if o["scene"] == sid]
        content = [o["name"] for o in reversed(objs) if o["name"] not in SERVICE]
        ctx.expect(len(content) == count, f"{scene} 내용 {len(content)}개 (예상 {count})")
        for name in content:
            e = ctx.object(scene, name).owner["entity"]
            orig, size = dict(x=e["x"], y=e["y"], visible=e.get("visible", True)), entity_size(e)

            def to_window(ent):
                ent.update(x=fx + k * ent["x"], y=fy + k * ent["y"], scaleX=ent["scaleX"] * k,
                           scaleY=ent["scaleY"] * k, visible=False)
            s = ctx.move_object(scene, name, "home", new_name=f"HGAI {name}", before="셸 opclAnim3",
                                transform=to_window)
            moved.append((page, name, orig, size, s))
    same_app = {m[4].owner["id"] for m in moved}

    layers = [1]
    page_var = lambda: b.get("HGAI 쪽")  # noqa: E731
    for i, (page, name, orig, size, s) in enumerate(moved):
        layer = round(2 + (i + 1) / 100, 2)
        layers.append(layer)
        w.transform(s, APP, same_app, scene_ids, WINDOWED, start_head=f"HGAI 쪽 {page}",
                    scene_repl=scene_repl(page))
        place = w.placement(APP, orig, size)[1:]
        show_page = [w.on("HGAI 쪽 바뀜"),
                     b.choose(b.compare(page_var(), "EQUAL", page), place, [b.block("hide", None)])]
        w.add_first(s, show_page)
        for th in w.part_threads(APP, layer):
            ctx.add_thread(s, th)
    layers += [4, 4.1, 4.2]

    # 쪽 관리자
    ctl = ctx.clone_object("home", "0001_0.png9", "home", "HGAI 쪽 관리")
    ctl.owner["entity"]["visible"] = False
    chat = ctx.variable(CHAT_LIST)["id"]
    switch = [w.on("HGAI 쪽 이동"),
              w.set_item("창 세대", APP, b.calc(w.item("창 세대", APP), "PLUS", 1)),
              b.set("HGAI 쪽", b.get("HGAI 쪽 대상")),
              b.guard(b.compare(page_var(), "NOT_EQUAL", 4), b.block("hide_list", chat, None)),
              b.block("message_cast_wait", ctx.message_id("HGAI 쪽 바뀜"), None)]
    for n in range(1, 7):
        switch.append(b.guard(b.compare(page_var(), "EQUAL", n),
                              b.block("message_cast", ctx.message_id(f"HGAI 쪽 {n}"), None)))
    ctx.add_thread(ctl, switch)
    ctx.add_thread(ctl, [w.on("앱 열기", APP), b.set("HGAI 쪽 대상", 1),
                         b.block("message_cast_wait", ctx.message_id("HGAI 쪽 이동"), None)])
    ctx.add_thread(ctl, [w.on("앱 닫기", APP), b.set("HGAI 쪽", 0), b.block("hide_list", chat, None)])

    Frame(w, APP).build()
    manager = ctx.object("home", "windowManager")
    for th in w.manager_threads([APP], layers):
        ctx.add_thread(manager, th)
    init = [th for th in manager.threads if th and th[0]["type"] == "when_scene_start"]
    ctx.expect(len(init) == 1, "창 관리자 시작 스레드가 하나가 아님")
    init[0].extend(w.open_pending(APP))
    ctx.touch(manager, "append", init[0][0]["id"], "시작 창 5 열기")

    replace_block(ctx, ctx.object("home", "설정 opclAnim4"), SETTINGS_OPEN, "start_scene",
                  [b.block("hide", None), w.cast("창 열기", APP)], "start_scene(hgai1) -> 창 열기 5",
                  check=lambda blk, l, i: blk["params"][0] == scene_ids["hgai1"])

    gone = {scene_ids[s] for s in PAGES + ["more", "powermenu", "music", "shell", "call", "mesg"]}
    for s in ctx.scripts:
        for th in s.threads:
            for blk, _, _ in iter_blocks(th):
                if blk["type"] == "start_scene":
                    ctx.expect(blk["params"][0] not in gone or s.label.startswith(("bootL", "welcomeL")),
                               f"창이 된 장면으로 가는 블록이 남음: {s.label} → {ctx.scenes[blk['params'][0]]}")
