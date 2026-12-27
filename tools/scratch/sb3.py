"""Small builder for Scratch 3 project.json targets and blocks.

Only what ent2sb3 needs. Values passed around while compiling expressions are
tuples:

    ('lit', text)          a literal
    ('var', name, id)      a variable reporter
    ('blk', id)            a reporter block
    ('bool', id)           a boolean block
"""

import hashlib
import json
import zipfile


def lit(v):
    if isinstance(v, bool):
        v = 'true' if v else 'false'
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return ('lit', '' if v is None else str(v))


def is_numeric_text(s):
    try:
        float(s)
        return s.strip() != ''
    except (TypeError, ValueError):
        return False


class Target:
    def __init__(self, name, is_stage=False, prefix='b'):
        self.name = name
        self.is_stage = is_stage
        self.blocks = {}
        self.variables = {}   # id -> [name, value]
        self.lists = {}       # id -> [name, [..]]
        self.broadcasts = {}
        self.costumes = []
        self.sounds = []
        self.comments = {}
        self.prefix = prefix
        self.n = 0
        self.x = 0
        self.y = 0
        self.size = 100
        self.direction = 90
        self.visible = False
        self.rotation_style = 'all around'
        self.current_costume = 0
        self.layer = 0
        self.volume = 100
        self.top_y = 0
        self.var_by_name = {}
        self.list_by_name = {}
        self.procs = {}       # proccode -> info

    # ---- ids / variables -------------------------------------------------
    def nid(self):
        self.n += 1
        return '%s%x' % (self.prefix, self.n)

    def add_var(self, name, value=0, vid=None):
        if name in self.var_by_name:
            return self.var_by_name[name]
        vid = vid or (self.prefix + 'v' + hashlib.md5((self.name + '/' + name).encode()).hexdigest()[:12])
        self.variables[vid] = [name, value]
        self.var_by_name[name] = (name, vid)
        return (name, vid)

    def add_list(self, name, items=None, lid=None):
        if name in self.list_by_name:
            return self.list_by_name[name]
        lid = lid or (self.prefix + 'l' + hashlib.md5((self.name + '/' + name).encode()).hexdigest()[:12])
        self.lists[lid] = [name, list(items or [])]
        self.list_by_name[name] = (name, lid)
        return (name, lid)

    # ---- blocks ----------------------------------------------------------
    def new(self, opcode, fields=None, shadow=False, mutation=None):
        bid = self.nid()
        b = {'opcode': opcode, 'next': None, 'parent': None, 'inputs': {},
             'fields': fields or {}, 'shadow': shadow, 'topLevel': False}
        if mutation is not None:
            b['mutation'] = mutation
        self.blocks[bid] = b
        return bid

    def _attach(self, child, parent):
        self.blocks[child]['parent'] = parent

    def inp(self, bid, name, v, kind='text'):
        """Set input `name` of block `bid` from value v. kind: num|text|bool|color."""
        prim = {'num': 4, 'text': 10, 'color': 9}.get(kind, 10)
        if v is None:
            if kind == 'bool':
                return
            v = ('lit', '')
        t = v[0]
        if kind == 'bool':
            if t == 'bool':
                self._attach(v[1], bid)
                self.blocks[bid]['inputs'][name] = [2, v[1]]
                return
            # reporter or literal in a boolean slot: compare with "true"
            e = self.new('operator_equals')
            self.inp(e, 'OPERAND1', v)
            self.inp(e, 'OPERAND2', ('lit', 'true'))
            self._attach(e, bid)
            self.blocks[bid]['inputs'][name] = [2, e]
            return
        if t == 'lit':
            val = v[1]
            if kind == 'num' and not is_numeric_text(val):
                prim = 10
            if kind == 'color':
                self.blocks[bid]['inputs'][name] = [1, [9, val]]
            else:
                self.blocks[bid]['inputs'][name] = [1, [prim, val]]
        elif t == 'var':
            self.blocks[bid]['inputs'][name] = [3, [12, v[1], v[2]], self._shadow(kind, prim)]
        elif t in ('blk', 'bool'):
            self._attach(v[1], bid)
            self.blocks[bid]['inputs'][name] = [3, v[1], self._shadow(kind, prim)]
        else:
            raise ValueError(v)

    @staticmethod
    def _shadow(kind, prim):
        if kind == 'color':
            return [9, '#000000']
        return [prim, '0' if prim == 4 else '']

    def menu(self, bid, name, opcode, field, value, dyn=None):
        """Attach a menu shadow; dyn is an optional value covering it."""
        s = self.new(opcode, {field: [value, None]}, shadow=True)
        self._attach(s, bid)
        if dyn is not None and dyn[0] != 'lit':
            if dyn[0] == 'var':
                self.blocks[bid]['inputs'][name] = [3, [12, dyn[1], dyn[2]], s]
            else:
                self._attach(dyn[1], bid)
                self.blocks[bid]['inputs'][name] = [3, dyn[1], s]
        else:
            if dyn is not None:
                self.blocks[s]['fields'][field] = [dyn[1], None]
            self.blocks[bid]['inputs'][name] = [1, s]
        return s

    def substack(self, bid, name, ids):
        first = self.chain(ids)
        if first:
            self._attach(first, bid)
            self.blocks[bid]['inputs'][name] = [2, first]

    def chain(self, ids):
        ids = [i for i in ids if i]
        for a, b in zip(ids, ids[1:]):
            self.blocks[a]['next'] = b
            self.blocks[b]['parent'] = a
        return ids[0] if ids else None

    def script(self, hat, ids):
        """Make hat a top level script followed by ids."""
        hb = self.blocks[hat]
        hb['topLevel'] = True
        hb['x'] = 0
        hb['y'] = self.top_y
        self.top_y += 120 + 24 * len(ids)
        first = self.chain(ids)
        if first:
            hb['next'] = first
            self.blocks[first]['parent'] = hat
        return hat

    # ---- procedures ------------------------------------------------------
    def define_proc(self, proccode, argnames, body_ids, warp=False, argkinds=None):
        argkinds = argkinds or ['s'] * len(argnames)
        argids = [self.prefix + 'a' + hashlib.md5((proccode + '|' + a).encode()).hexdigest()[:10]
                  for a in argnames]
        d = self.new('procedures_definition')
        proto = self.new('procedures_prototype', shadow=True, mutation={
            'tagName': 'mutation', 'children': [], 'proccode': proccode,
            'argumentids': json.dumps(argids), 'argumentnames': json.dumps(argnames),
            'argumentdefaults': json.dumps(['' if k == 's' else 'false' for k in argkinds]),
            'warp': 'true' if warp else 'false'})
        self._attach(proto, d)
        self.blocks[d]['inputs']['custom_block'] = [1, proto]
        for aid, an, k in zip(argids, argnames, argkinds):
            r = self.new('argument_reporter_string_number' if k == 's' else 'argument_reporter_boolean',
                         {'VALUE': [an, None]}, shadow=True)
            self._attach(r, proto)
            self.blocks[proto]['inputs'][aid] = [1, r]
        self.script(d, body_ids)
        self.procs[proccode] = {'argids': argids, 'argnames': argnames, 'warp': warp, 'kinds': argkinds}
        return d

    def declare_proc(self, proccode, argnames, warp=False, argkinds=None):
        """Reserve a procedure signature so calls can be built before the body."""
        argkinds = argkinds or ['s'] * len(argnames)
        argids = [self.prefix + 'a' + hashlib.md5((proccode + '|' + a).encode()).hexdigest()[:10]
                  for a in argnames]
        self.procs.setdefault(proccode, {'argids': argids, 'argnames': argnames,
                                         'warp': warp, 'kinds': argkinds})

    def call(self, proccode, args):
        info = self.procs[proccode]
        c = self.new('procedures_call', mutation={
            'tagName': 'mutation', 'children': [], 'proccode': proccode,
            'argumentids': json.dumps(info['argids']), 'warp': 'true' if info['warp'] else 'false'})
        for aid, v, k in zip(info['argids'], args, info['kinds']):
            self.inp(c, aid, v, 'bool' if k == 'b' else 'text')
        return c

    # ---- serialisation ---------------------------------------------------
    def to_json(self):
        d = {
            'isStage': self.is_stage, 'name': self.name, 'variables': self.variables,
            'lists': self.lists, 'broadcasts': self.broadcasts if self.is_stage else {},
            'blocks': self.blocks, 'comments': self.comments,
            'currentCostume': self.current_costume, 'costumes': self.costumes,
            'sounds': self.sounds, 'volume': self.volume, 'layerOrder': self.layer,
        }
        if self.is_stage:
            d.update({'tempo': 60, 'videoTransparency': 50, 'videoState': 'off',
                      'textToSpeechLanguage': None})
        else:
            d.update({'visible': self.visible, 'x': self.x, 'y': self.y, 'size': self.size,
                      'direction': self.direction, 'draggable': False,
                      'rotationStyle': self.rotation_style})
        return d


class Project:
    def __init__(self):
        self.stage = Target('Stage', True, 's')
        self.sprites = []
        self.assets = {}      # md5ext -> bytes
        self.monitors = []
        self.extensions = ['pen']

    def asset(self, data, ext):
        md5 = hashlib.md5(data).hexdigest()
        name = '%s.%s' % (md5, ext)
        self.assets[name] = data
        return md5, name

    def broadcast(self, name):
        bid = 'm' + hashlib.md5(name.encode()).hexdigest()[:12]
        self.stage.broadcasts[bid] = name
        return (name, bid)

    def write(self, path, meta_agent='HigraOS ent2sb3'):
        for i, s in enumerate(self.sprites):
            s.layer = i + 1
        proj = {
            'targets': [self.stage.to_json()] + [s.to_json() for s in self.sprites],
            'monitors': self.monitors,
            'extensions': self.extensions,
            'meta': {'semver': '3.0.0', 'vm': '0.2.0', 'agent': meta_agent},
        }
        data = json.dumps(proj, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('project.json', data)
            for name, b in sorted(self.assets.items()):
                z.writestr(name, b)
        return len(data)
