"""Expose the window stage as desktop while preserving Entry scene identity."""

ID = "v047-window-desktop-name"
ISSUE = 59
NATIVE_NAMES = True
TITLE = "Name the stage 1 desktop scene"


def apply(ctx):
    scene_id = ctx.scene_id("home")
    ctx.object("home", "windowManager")
    ctx.expect("desktop" not in ctx.scenes.values(), "desktop 장면 이미 있음")
    scene = next(scene for scene in ctx.project["scenes"] if scene["id"] == scene_id)
    scene["name"] = "desktop"
    ctx.scenes[scene_id] = "desktop"
    for script in ctx.scripts:
        if script.key == "script" and script.owner["scene"] == scene_id:
            script.label = f"desktop › {script.owner['name']}"
    ctx.log.append({"patch": ID, "where": "desktop", "action": "rename_scene", "block": scene_id})
