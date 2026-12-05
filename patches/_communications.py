"""Build native Entry blocks by cloning known templates from the baseline."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).parent))

TEMPLATES = {
    "when_object_click": "99tp", "when_scene_start": "c04zriif",
    "when_message_cast": "7xm87wi4", "message_cast": "bsv23zms",
    "message_cast_wait": "1ok4wdx3",
    "text": "9a8g3yw7", "number": "8ssvn622", "set_variable": "s3kmg7i4",
    "get_variable": "52ok6xxb", "change_variable": "4qmufjiz",
    "boolean_basic_operator": "gprxquuv", "boolean_and_or": "qpc1l436",
    "_if": "9qk49kaa", "if_else": "tpsdku1s", "repeat_basic": "l6wja114", "repeat_inf": "0nebhfkj",
    "wait_second": "6l9am9cc", "text_write": "ne2luq1b", "combine_something": "sbts6vgh",
    "length_of_string": "x67uf9y9", "substring": "27d4ubl9",
    "length_of_list": "71sbgkna", "value_of_index_from_list": "c98tr1bf",
    "add_value_to_list": "hff91thq", "remove_value_from_list": "cbj55gsj",
    "change_value_list_index": "oeg1w8v7", "get_project_timer_value": "2y4vzmi2",
    "calc_basic": "rdwkld0p", "ask_and_wait": "c8nn", "get_canvas_input_value": None,
    "replace_string": "o2okvnqm", "calc_operation": "1wmrihnc",
    "when_run_button_click": "g6ibe2wf", "get_sounds": "kv21j7kc",
    "sound_something_with_block": "wgoari2l", "sound_silent_all": "srifoko4",
}


class Blocks:
    def __init__(self, ctx):
        self.ctx = ctx
        self.templates = {}

    def block(self, kind, *params, bodies=()):
        from ent_patch import iter_blocks

        if kind not in self.templates:
            template_id = TEMPLATES[kind]
            if template_id is None:
                template = next((block for script in self.ctx.scripts for thread in script.threads
                                 for block, _, _ in iter_blocks(thread) if block["type"] == kind), None)
                self.ctx.expect(template is not None, f"{kind} template missing")
            else:
                template = self.ctx.find(template_id, kind)[0]
            self.templates[kind] = template
        template = self.templates[kind]
        self.ctx.expect(len(template["params"]) == len(params), f"{kind} parameter layout changed")
        # Copy only the outer template. Children are independently built or explicitly supplied.
        block = dict(template)
        block.update(id=self.ctx.new_id(), params=list(params), statements=list(bodies))
        return block

    def block_alias(self, id_, argument):
        template_id = {"envi": "ow3nhz5t", "ytu9": "uobnn500"}[id_]
        template = self.ctx.find(template_id, f"func_{id_}")[0]
        return dict(template, id=self.ctx.new_id(), params=[argument], statements=[])

    def text(self, value):
        return self.block("text", value)

    def number(self, value):
        return self.block("number", str(value))

    def atom(self, value):
        if isinstance(value, dict):
            return value
        return self.number(value) if isinstance(value, int) else self.text(value)

    def var(self, name):
        return self.ctx.variable(name)["id"]

    def get(self, name):
        return self.block("get_variable", self.var(name), None)

    def set(self, name, value):
        return self.block("set_variable", self.var(name), self.atom(value), None)

    def change(self, name, step):
        return self.block("change_variable", self.var(name), self.number(step), None)

    def compare(self, a, op, b):
        return self.block("boolean_basic_operator", self.atom(a), op, self.atom(b))

    def state(self, name, value):
        return self.compare(self.get(name), "EQUAL", value)

    def both(self, a, b):
        return self.block("boolean_and_or", a, "AND", b)

    def either(self, a, b):
        return self.block("boolean_and_or", a, "OR", b)

    def guard(self, cond, *body):
        return self.block("_if", cond, None, bodies=(list(body),))

    def choose(self, cond, yes, no):
        return self.block("if_else", cond, None, None, bodies=(yes, no))

    def join(self, a, b):
        return self.block("combine_something", None, self.atom(a), None, self.atom(b), None)

    def length(self, value):
        return self.block("length_of_string", None, self.atom(value), None)

    def calc(self, a, operator, b):
        return self.block("calc_basic", self.atom(a), operator, self.atom(b))

    def clock(self):
        return self.block("get_project_timer_value", None, None)

    def seconds(self, value):
        return self.join(self.block("calc_operation", None, value, None, "floor"), "초")

    def clear_list(self, name):
        return self.block("repeat_basic", self.size(name), None, bodies=([self.delete(name, 1)],))

    def boot(self, *blocks):
        # The original run handler switches scenes immediately. Run reset in
        # that same thread before the jump so the engine cannot discard it.
        _, _, _, script = self.ctx.find("fyfk4p5g", "start_scene")
        self.ctx.expect(script.label == "boot › bg", "original boot transition changed")
        self.ctx.insert("fyfk4p5g", list(blocks), after=False)

    def size(self, name):
        return self.block("length_of_list", None, self.var(name), None)

    def item(self, name, index):
        return self.block("value_of_index_from_list", None, self.var(name), None, self.atom(index), None)

    def append(self, name, value):
        return self.block("add_value_to_list", self.atom(value), self.var(name), None)

    def delete(self, name, index):
        return self.block("remove_value_from_list", self.atom(index), self.var(name), None)

    def update(self, name, index, value):
        return self.block("change_value_list_index", self.var(name), self.atom(index), self.atom(value), None)

    def click(self, scene, obj, *body):
        self.ctx.add_thread(self.ctx.object(scene, obj), [self.block("when_object_click", None), *body])

    def start(self, scene, obj, *body):
        self.ctx.add_thread(self.ctx.object(scene, obj), [self.block("when_scene_start", None), *body])

    def receive(self, scene, obj, signal, *body):
        self.ctx.add_thread(self.ctx.object(scene, obj),
                            [self.block("when_message_cast", None, self.ctx.message_id(signal)), *body])

    def display(self, scene, obj, *body):
        self.start(scene, obj, self.block("repeat_inf", None, None, bodies=(
            [*body, self.block("wait_second", self.block("number", "0.2"), None)],)))

    def write(self, value):
        return self.block("text_write", self.atom(value), None)


def label(ctx, scene, name, value, x, y, *, button=False, multiline=False, overlay=None, width=None):
    return ctx.clone_object("lock", "time", scene, name, before=overlay,
                            x=x, y=y, text=value, scaleX=1, scaleY=1,
                            lineBreak=multiline, width=width or (265 if multiline else 153),
                            colour="#ffffff" if button else "#203454",
                            bgColor="#203454" if button else "#f1f5fa" if multiline else "transparent")


def catalog():
    return json.loads(Path(__file__).with_name("_contacts.json").read_text(encoding="utf-8"))


def install_reset(ctx, bumps, scene, back_name, blocks):
    back = ctx.object(scene, back_name)
    jumps = [block for thread in back.threads for block in thread if block["type"] == "start_scene"]
    ctx.expect(len(jumps) == 1, "existing Back navigation changed")
    ctx.insert(jumps[0]["id"], [*bumps, *blocks], after=False)
