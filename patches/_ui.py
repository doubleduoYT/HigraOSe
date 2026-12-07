"""Shared helpers for the communication UI redesign (#22 #23 UI stage).

Pictures come from assets/comm-ui/manifest.json; the pipeline adds their files to the
archive and checks their SHA-256. A button keeps its object id, name and click threads
when it turns from a text box into a picture, so the logic patches and the harnesses
address it exactly as before.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from _communications import Blocks, TEMPLATES

MANIFEST = "assets/comm-ui/manifest.json"
# Templates the redesign needs that the helper does not list yet (first block of the type).
for _kind in ("show", "hide", "locate_xy", "set_scale_size", "change_effect_amount",
              "text_change_font_color", "repeat_while_true"):
    TEMPLATES.setdefault(_kind, None)

TAB_SCENES = ("연락처", "키패드", "최근")


class UIBlocks(Blocks):
    """Blocks whose listed template may be gone by this late stage: fall back to the
    first block of the same type (the shape is what matters, not the original id)."""

    def block(self, kind, *params, bodies=()):
        from ent_patch import iter_blocks

        if kind not in self.templates and TEMPLATES.get(kind):
            found = [block for script in self.ctx.scripts for thread in script.threads
                     for block, _, _ in iter_blocks(thread) if block["id"] == TEMPLATES[kind]]
            if not found:
                found = [block for script in self.ctx.scripts for thread in script.threads
                         for block, _, _ in iter_blocks(thread) if block["type"] == kind]
                self.ctx.expect(bool(found), f"{kind} template missing")
                self.templates[kind] = found[0]
        return super().block(kind, *params, bodies=bodies)
_pictures = {}


def picture(ctx, name):
    from ent_patch import PATCH_DIR, load_pictures, picture_paths

    if not _pictures:
        _pictures.update(load_pictures(PATCH_DIR, MANIFEST))
    spec = _pictures[name]
    image, _ = picture_paths(spec["filename"])
    return {"id": ctx.new_id(), "name": name, "filename": spec["filename"], "fileurl": image,
            "imageType": "png", "dimension": {"width": spec["width"], "height": spec["height"],
                                               "scaleX": 1, "scaleY": 1}}


def _sprite_entity(pic, x, y, width, visible):
    w, h = pic["dimension"]["width"], pic["dimension"]["height"]
    scale = width / w
    return {"x": x, "y": y, "regX": w / 2, "regY": h / 2, "scaleX": scale, "scaleY": scale,
            "rotation": 0, "direction": 90, "width": w, "height": h, "font": "undefinedpx ",
            "visible": visible}


def to_sprite(ctx, scene, name, picture_name, x, y, width, visible=True):
    """Turn one of our own text-box buttons into a picture button in place."""
    script = ctx.object(scene, name)
    obj = script.owner
    ctx.expect(obj["objectType"] == "textBox" and not obj["sprite"]["pictures"],
               f"{scene} › {name} is not a plain text box")
    pic = picture(ctx, picture_name)
    obj["objectType"] = "sprite"
    obj.pop("text", None)
    obj["sprite"]["pictures"] = [pic]
    obj["selectedPictureId"] = pic["id"]
    obj["entity"] = _sprite_entity(pic, x, y, width, visible)
    ctx.touch(script, "to_sprite", obj["id"], picture_name)
    return script


def new_sprite(ctx, scene, name, picture_name, x, y, width, *, before, visible=False):
    script = ctx.clone_object(scene, "backButton1", scene, name, before=before)
    obj = script.owner
    pic = picture(ctx, picture_name)
    obj["sprite"] = {"pictures": [pic], "sounds": []}
    obj["selectedPictureId"] = pic["id"]
    obj["entity"] = _sprite_entity(pic, x, y, width, visible)
    return script


def style(ctx, scene, name, *, x=None, y=None, colour=None, bg=None, size=None, visible=None):
    """Restyle one of our own text boxes (position, colours, font size, first visibility)."""
    script = ctx.object(scene, name)
    entity = script.owner["entity"]
    ctx.expect("fontSize" in entity, f"{scene} › {name} is not a text box")
    for key, value in (("x", x), ("y", y), ("colour", colour), ("bgColor", bg), ("visible", visible)):
        if value is not None:
            entity[key] = value
    if size is not None:
        entity["fontSize"] = size
        entity["font"] = f"bold {size}px NanumSquareRound"
    ctx.touch(script, "style", script.owner["id"], name)
    return script


class Screen:
    """One screen variable per app. Each element shows itself on the refresh signal."""

    def __init__(self, ctx, scene, variable, signal):
        self.ctx, self.scene, self.variable = ctx, scene, variable
        self.b = UIBlocks(ctx)
        self.signal = ctx.add_message(signal)

    def on(self, screens, extra=None):
        b = self.b
        cond = None
        for value in screens:
            test = b.state(self.variable, value)
            cond = test if cond is None else b.either(cond, test)
        return b.both(cond, extra) if extra is not None else cond

    def bind(self, name, screens, *, extra=None, moves=(), poll=False):
        """Show `name` on `screens` (and when `extra` holds); `moves` = [(screens, x, y)].

        `poll` also re-checks every 0.1 s while the scene runs, for an `extra` condition
        (디버그 모드) that can change without a screen refresh."""
        b = self.b
        body = []
        for where, x, y in moves:
            body.append(b.guard(self.on(where), b.block("locate_xy", b.number(x), b.number(y), None)))
        body.append(b.choose(self.on(screens, extra), [b.block("show", None)], [b.block("hide", None)]))
        self.ctx.add_thread(self.ctx.object(self.scene, name),
                            [b.block("when_message_cast", None, self.signal), *body])
        if poll:
            # A block dict may appear only once in the project: the poll gets its own copy of `extra`.
            again = self.ctx.clone(extra) if extra is not None else None
            check = b.choose(self.on(screens, again), [b.block("show", None)], [b.block("hide", None)])
            b.start(self.scene, name, b.block("repeat_inf", None, None, bodies=(
                [check, b.block("wait_second", b.block("number", "0.1"), None)],)))

    def cast(self):
        return self.b.block("message_cast", self.signal, None)
