"""창 UI 5단계: 창이 된 앱 장면 정리 (docs/WINDOW_SPEC.md §9, docs/WINDOWED_UI_PLAN.md 5단계).

601–609 뒤 shell·music·call·mesg·more·powermenu·hgai1–6 장면에는 MusicService·MusicSpectrumDriver(505 복사본과
원래 것)만 남고, 그 장면으로 가는 블록은 없다. 두 오브젝트를 지우고 장면 12개를 지운다.

- 음악은 home(데스크톱)의 MusicService가 맡는다. boot·welcome·lock의 MusicService는 그대로 둔다.
- bootL·welcomeL은 남긴다: 새 boot가 welcomeL로 가는 블록이 있고(DoubDu가 그대로 두기로 한 부분), 이 두 장면을
  지울지는 DoubDu가 정한다.
- 지우기 전에 프로젝트 전체(오브젝트·함수)에서 지울 장면 ID나 지울 오브젝트 ID를 가리키는 매개변수가 없는지 본다.
"""
ID = "v047-window-cleanup"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 창이 된 앱 장면 정리"

SCENES = ["shell", "music", "call", "mesg", "more", "powermenu", "hgai1", "hgai2", "hgai3", "hgai4", "hgai5", "hgai6"]
LEFT = ("MusicService", "MusicSpectrumDriver")


def apply(ctx):
    from ent_patch import iter_blocks

    scene_ids = {name: sid for sid, name in ctx.scenes.items()}
    gone_scenes = {scene_ids[s] for s in SCENES}
    gone_objects = set()
    for s in SCENES:
        names = sorted(o["name"] for o in ctx.project["objects"] if o["scene"] == scene_ids[s])
        ctx.expect(names == sorted(LEFT), f"{s}에 남은 오브젝트가 예상과 다름: {names}")
        gone_objects |= {o["id"] for o in ctx.project["objects"] if o["scene"] == scene_ids[s]}

    def walk(params):
        for x in params or []:
            if isinstance(x, dict):
                yield from walk(x.get("params"))
            else:
                yield x

    for script in ctx.scripts:
        if script.owner.get("id") in gone_objects:
            continue
        for th in script.threads:
            for blk, _, _ in iter_blocks(th):
                hit = {x for x in walk(blk.get("params")) if isinstance(x, str)} & (gone_scenes | gone_objects)
                ctx.expect(not hit, f"{script.label}: 지울 장면·오브젝트를 가리킴 ({blk['type']})")

    for s in SCENES:
        for name in LEFT:
            ctx.remove_object(s, name)
        ctx.delete_scene(s)
