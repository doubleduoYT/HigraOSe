#!/usr/bin/env python3
"""Convert an Entry project (.ent) into a Scratch 3 project (.sb3).

    python3 tools/scratch/ent2sb3.py SOURCE.ent OUT.sb3 --i18n tools/scratch/i18n/x.en.json

The source is read only. Run it on a sanitized copy (privacy/policy.json):
the converter carries variable and list values into the Scratch project.

Target runtime: TurboWarp (turbowarp.org) reads the embedded settings
(60 FPS, 480x270 stage, no fencing, no clone limit). Vanilla Scratch also
loads the file, with the limitations listed in tools/scratch/README.md.

How Entry concepts map:
  scenes        one global variable _scene plus broadcasts; every hat checks
                the scene; leaving a scene stops that sprite's scripts
  text boxes    static or literal-only text -> rendered costumes; run-time
                text -> drawn by the _Pen sprite with glyph stamps
  functions     custom blocks copied into each sprite that calls them
  missing ops   (string replace, index of, case, substring, '+' that joins
                strings) -> helper custom blocks run without screen refresh
"""

import argparse
import colorsys
import io
import json
import math
import os
import re
import sys
import tarfile

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb3  # noqa: E402
import textrender as tr  # noqa: E402
import imgtext  # noqa: E402

HIDDEN_GHOST = 99.9
from sb3 import lit  # noqa: E402

HANGUL = re.compile('[\uac00-\ud7a3\u3131-\u318e]')
MAX_MEMBER = 64 * 1024 * 1024


# --------------------------------------------------------------------------
# loading
# --------------------------------------------------------------------------

def load_ent(path):
    files = {}
    links = []
    with tarfile.open(path, 'r:gz') as t:
        for m in t.getmembers():
            name = m.name.lstrip('./')
            if name.startswith('/') or '..' in name.split('/'):
                raise ValueError('unsafe member %r' % m.name)
            if m.isfile():
                if m.size > MAX_MEMBER:
                    raise ValueError('member too large %r' % m.name)
                files[name] = t.extractfile(m).read()
            elif m.islnk():
                links.append((name, m.linkname.lstrip('./')))
    for name, target in links:
        if target in files:
            files[name] = files[target]
    pj = [n for n in files if n.endswith('project.json')]
    if len(pj) != 1:
        raise ValueError('expected one project.json')
    return json.loads(files[pj[0]].decode('utf-8')), files


# --------------------------------------------------------------------------
# translation
# --------------------------------------------------------------------------

class Translator:
    def __init__(self, path):
        self.exact = {}
        self.substr = []
        self.lists = set()
        self.images = []
        self.keep = set()
        if path:
            d = json.load(open(path, encoding='utf-8'))
            self.exact = d.get('exact', {})
            self.substr = d.get('substr', [])
            self.lists = set(d.get('translate_lists', []))
            self.images = d.get('images', [])
            self.keep = set(d.get('keep', []))
        self.missing = set()

    def text(self, s):
        if not isinstance(s, str):
            return s
        if s in self.exact:
            return self.exact[s]
        if HANGUL.search(s) and s not in self.keep:
            self.missing.add(s)
        return s

    def name(self, s):
        if not isinstance(s, str):
            return s
        if s in self.exact:
            return self.exact[s]
        out = s
        for a, b in self.substr:
            out = out.replace(a, b)
        out = re.sub(r'\s+', ' ', out).strip() or s
        if HANGUL.search(out):
            self.missing.add(s)
        return out


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def blocks_of(script):
    if isinstance(script, str):
        script = json.loads(script) if script.strip() else []
    return script or []


def walk(node, fn):
    if isinstance(node, dict) and 'type' in node:
        fn(node)
        for p in node.get('params') or []:
            walk(p, fn)
        for s in node.get('statements') or []:
            walk(s, fn)
    elif isinstance(node, list):
        for x in node:
            walk(x, fn)


def uniq(name, used):
    base = name if name else '_'
    n = base
    i = 2
    while n in used:
        n = '%s %d' % (base, i)
        i += 1
    used.add(n)
    return n


KEYCODES = {8: 'backspace', 13: 'enter', 16: 'shift', 17: 'control', 27: 'escape',
            32: 'space', 37: 'left arrow', 38: 'up arrow', 39: 'right arrow',
            40: 'down arrow', 46: 'delete', 186: ';', 187: '=', 188: ',', 189: '-',
            190: '.', 191: '/', 192: '`', 219: '[', 220: '\\', 221: ']', 222: "'"}


def keyname(code):
    try:
        c = int(code)
    except (TypeError, ValueError):
        return None
    if 65 <= c <= 90:
        return chr(c).lower()
    if 48 <= c <= 57:
        return chr(c)
    return KEYCODES.get(c)


def color_params(hexstr):
    """Glyph set and effects that tint a white or red glyph to hexstr."""
    r, g, b = tr.parse_color(hexstr, (255, 255, 255))
    mx, mn = max(r, g, b), min(r, g, b)
    if mx - mn < 40:
        return 'w', 0, round((mx / 255.0 - 1) * 100, 2)
    h, _, _ = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    if mx < 255:
        br = (mx / 255.0 - 1) * 100
    else:
        br = mn / 255.0 * 100
    return 'r', round(h * 200, 2), round(br, 2)


NUMERIC_TYPES = {'number', 'calc_rand', 'coordinate_mouse', 'length_of_string',
                 'length_of_list', 'get_project_timer_value', 'get_date', 'quotient_and_mod',
                 'index_of_string', 'count_match_string', 'angle', 'calc_operation'}
STRING_TYPES = {'combine_something', 'get_nickname', 'char_at', 'substring', 'replace_string',
                'change_string_case', 'get_pictures', 'get_sounds'}


# --------------------------------------------------------------------------
# converter
# --------------------------------------------------------------------------

class Converter:
    def __init__(self, ent, files, tl, log):
        self.ent = ent
        self.files = files
        self.tl = tl
        self.imgtext = imgtext.ImageText(tl.images)
        self._cur_obj = None
        self.log = log
        self.P = sb3.Project()
        self.stage = self.P.stage
        self.warn = {}
        self.scenes = ent['scenes']
        self.scene_idx = {s['id']: i + 1 for i, s in enumerate(self.scenes)}
        self.objects = ent['objects']
        self.obj_by_id = {o['id']: o for o in self.objects}
        self.funcs = {f['id']: f for f in ent.get('functions') or []}
        self.used_sprite_names = {'Stage', '_Pen'}
        self.sprite_name = {}
        self.uses_tts = False
        self.uses_video = False
        self.music_sounds = {}     # translated sound name -> sound record (entry)
        self.loop_n = 0
        self.PARALLEL = 4

    def w(self, kind, detail=''):
        self.warn.setdefault(kind, set()).add(detail)

    # ---- analysis ----------------------------------------------------------
    def analyse(self):
        for o in self.objects:
            self.sprite_name[o['id']] = uniq(self.tl.name(o['name']).replace('\n', ' ')[:60],
                                             self.used_sprite_names)
        # text box classes
        self.textmode = {}
        for o in self.objects:
            if o['objectType'] != 'textBox':
                continue
            ops = []
            walk(blocks_of(o['script']), lambda b: ops.append(b) if b['type'].startswith('text_') else None)
            if not ops:
                self.textmode[o['id']] = 'static'
                continue
            enum = True
            for b in ops:
                t = b['type']
                p0 = (b.get('params') or [None])[0]
                if t == 'text_write':
                    if not (isinstance(p0, dict) and p0.get('type') in ('text', 'number')):
                        enum = False
                elif t == 'text_color':
                    pass
                elif t == 'text_change_font_color':
                    if not (isinstance(p0, dict) and p0.get('type') in ('text', 'text_color')):
                        enum = False
                else:
                    enum = False
            self.textmode[o['id']] = 'enum' if enum else 'dyn'
        # painted sprites: below the top-most dynamic text of their scene
        self.painted = set()
        self.paint_order = {}
        for s in self.scenes:
            objs = [o for o in self.objects if o.get('scene') == s['id']]
            dyn = [i for i, o in enumerate(objs) if self.textmode.get(o['id']) == 'dyn']
            if not dyn:
                continue
            top = min(dyn)
            order = []
            for o in reversed(objs[top:]):
                if self.textmode.get(o['id']) == 'dyn':
                    order.append(('t', o['id']))
                else:
                    self.painted.add(o['id'])
                    order.append(('s', o['id']))
            self.paint_order[s['id']] = order
        # function closure per object
        self.func_calls = {}
        for fid, f in self.funcs.items():
            calls = set()
            walk(blocks_of(f['content']), lambda b: calls.add(b['type'][5:]) if b['type'].startswith('func_') else None)
            self.func_calls[fid] = calls & set(self.funcs)

    def funcs_needed(self, obj):
        need = set()
        walk(blocks_of(obj['script']), lambda b: need.add(b['type'][5:]) if b['type'].startswith('func_') else None)
        need &= set(self.funcs)
        stack = list(need)
        while stack:
            f = stack.pop()
            for g in self.func_calls.get(f, ()):
                if g not in need:
                    need.add(g)
                    stack.append(g)
        return need

    # ---- variables ---------------------------------------------------------
    def setup_variables(self):
        self.vars = {}    # entry id -> dict(kind, name, sid, local_owner)
        used_global = set()
        locals_used = {}
        for v in self.ent['variables']:
            vt = v['variableType']
            if vt not in ('variable', 'list'):
                continue
            nm = self.tl.name(v['name'])
            owner = v.get('object')
            if vt == 'list':
                items = []
                for it in v.get('array') or []:
                    d = it.get('data') if isinstance(it, dict) else it
                    items.append(self.tl.text(d) if v['name'] in self.tl.lists else d)
                val = items
            else:
                val = v.get('value')
                val = self.tl.text(val) if isinstance(val, str) else val
                if val is None:
                    val = 0
            if owner and owner in self.obj_by_id:
                nm = uniq(nm, locals_used.setdefault(owner, set()))
            else:
                nm = uniq(nm, used_global)
            self.vars[v['id']] = {'kind': vt, 'name': nm, 'value': val, 'owner': owner
                                  if owner in self.obj_by_id else None, 'entry': v}
        self.global_names = used_global
        for vid, d in self.vars.items():
            if d['owner']:
                # a local may not share a name with a global
                if d['name'] in used_global:
                    d['name'] = uniq(d['name'] + ' (local)', locals_used[d['owner']])
            else:
                if d['kind'] == 'list':
                    d['ref'] = self.stage.add_list(d['name'], d['value'], 'L' + vid)
                else:
                    d['ref'] = self.stage.add_var(d['name'], d['value'], 'V' + vid)

    def var_ref(self, T, vid):
        d = self.vars.get(vid)
        if d is None:
            self.w('unknown variable', vid)
            return T.add_var('_missing_' + str(vid), 0)
        if d['owner']:
            if d['kind'] == 'list':
                return T.add_list(d['name'], d['value'], 'L' + vid + T.prefix)
            return T.add_var(d['name'], d['value'], 'V' + vid + T.prefix)
        return d['ref']

    # ---- assets ------------------------------------------------------------
    def find_file(self, url, filename, kind):
        cands = []
        if url and url.startswith('temp/'):
            cands.append(url)
            base = url.rsplit('.', 1)[0]
            for ext in ('png', 'svg', 'jpg', 'jpeg', 'webp', 'gif', 'bmp', 'mp3', 'wav', 'ogg'):
                cands.append(base + '.' + ext)
        if filename:
            for n in self.files:
                if os.path.basename(n).rsplit('.', 1)[0] == filename and ('/%s/' % kind) in n:
                    cands.append(n)
        for c in cands:
            if c in self.files:
                return c
        return None

    def picture_asset(self, pic, ratio, f=1.0):
        """Returns (md5ext, md5, fmt, w, h, cx, cy, res).

        w, h: full picture size in costume units after the sprite's resample
        factor f (Entry's size maths uses the full size); cx, cy: rotation
        centre for a picture centred image, in the stored image's pixels,
        before the caller adds the Entry registration offset (see ox/oy)."""
        dim = pic.get('dimension') or {}
        dw, dh = dim.get('width'), dim.get('height')
        path = self.find_file(pic.get('fileurl'), pic.get('filename'), 'image')
        if path and path.endswith('.svg'):
            if abs(ratio - 1) > 1e-3:
                self.w('svg with uneven scale kept without stretching', pic.get('name'))
            data = self.files[path]
            md5, name = self.P.asset(data, 'svg')
            w, h = float(dw or 100), float(dh or 100)
            return name, md5, 'svg', w, h, w / 2, h / 2, 1, (0, 0)
        img = None
        if path:
            try:
                img = Image.open(io.BytesIO(self.files[path]))
                img.load()
                img = img.convert('RGBA')
            except Exception:
                img = None
        if img is not None:
            spec = self.imgtext.lookup(pic.get('fileurl'), self._cur_obj, self.files[path])
            if spec is not None:
                img = imgtext.apply(img, spec)
        if img is None:
            if not (pic.get('fileurl') or '').endswith('_1x1.png'):
                self.w('missing picture (blank used)', pic.get('name'))
            img = Image.new('RGBA', (2, 2), (0, 0, 0, 0))
            dw, dh = 2, 2
        dw = float(dw or img.width)
        dh = float(dh or img.height)
        tw = max(1, int(round(dw * f)))
        th = max(1, int(round(dh * f * ratio)))
        if (img.width, img.height) != (tw, th):
            img = img.resize((tw, th), Image.LANCZOS)
        # crop fully transparent borders; keeps the picture centre in place
        bbox = img.getchannel('A').getbbox()
        off = (0, 0)
        if bbox and (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) < 0.9 * tw * th:
            x0, y0 = max(0, bbox[0] - 1), max(0, bbox[1] - 1)
            x1, y1 = min(tw, bbox[2] + 1), min(th, bbox[3] + 1)
            img = img.crop((x0, y0, x1, y1))
            off = (x0, y0)
        elif not bbox:
            img = Image.new('RGBA', (2, 2), (0, 0, 0, 0))
            off = (tw / 2.0 - 1, th / 2.0 - 1)
        data = tr.png_bytes(img)
        md5, name = self.P.asset(data, 'png')
        return name, md5, 'png', float(tw), float(th), tw / 2.0, th / 2.0, 1, off

    def sound_asset(self, snd):
        path = self.find_file(snd.get('fileurl'), snd.get('filename'), 'sound')
        if not path:
            self.w('missing sound', snd.get('name'))
            return None
        ext = path.rsplit('.', 1)[1].lower()
        if ext not in ('mp3', 'wav'):
            self.w('unsupported sound format', snd.get('name'))
            return None
        md5, name = self.P.asset(self.files[path], ext)
        dur = float(snd.get('duration') or 1)
        return {'assetId': md5, 'name': '', 'dataFormat': ext, 'format': '',
                'rate': 48000, 'sampleCount': int(dur * 48000), 'md5ext': name}

    # ---- build -------------------------------------------------------------
    def build(self):
        self.analyse()
        self.setup_variables()
        S = self.stage
        S.add_var('_scene', 1, 'Gscene')
        for n in ('_trun', '_tb', '_tfz'):
            S.add_var(n, 0, 'G' + n)
        S.add_var('_mw', '', 'Gmw')
        S.add_var('_mcur', '', 'Gmcur')
        S.add_var('_tts', '', 'Gtts')
        S.add_list('_abc', list('abcdefghijklmnopqrstuvwxyz'), 'Gabc')
        self.bc = {}
        for m in self.ent.get('messages') or []:
            self.bc[m['id']] = self.P.broadcast(self.tl.name(m['name']))
        # stage backdrop
        white = Image.new('RGBA', (480, 360), (255, 255, 255, 255))
        md5, name = self.P.asset(tr.png_bytes(white), 'png')
        S.costumes.append({'assetId': md5, 'name': 'backdrop', 'md5ext': name, 'dataFormat': 'png',
                           'bitmapResolution': 1, 'rotationCenterX': 240, 'rotationCenterY': 180})
        self.sprites = {}
        # Entry lists the front-most object first; Scratch layers go bottom-up.
        order = sorted(self.objects, key=lambda o: (self.scene_idx.get(o.get('scene'), 0),
                                                    -self.objects.index(o)))
        for o in order:
            T = self.build_sprite(o)
            self.sprites[o['id']] = T
            self.P.sprites.append(T)
        self.build_music()
        self.build_pen()
        self.build_letterbox()
        self.build_stage_scripts()
        self.build_monitors()
        if self.uses_tts:
            self.P.extensions.append('text2speech')
        if self.uses_video:
            self.P.extensions.append('videoSensing')
        self.add_tw_config()

    # ---- sprites -----------------------------------------------------------
    def build_sprite(self, o):
        name = self.sprite_name[o['id']]
        T = sb3.Target(name, False, 'p%d_' % (len(self.P.sprites) + 1))
        T.entry = o
        self._cur_obj = o.get('name')
        T.scene = self.scene_idx.get(o.get('scene'), 1)
        T.mode = self.textmode.get(o['id'])        # None, static, enum, dyn
        T.painted = o['id'] in self.painted
        e = o.get('entity') or {}
        sx = float(e.get('scaleX') or 1)
        sy = float(e.get('scaleY') or 1)
        ratio = (sy / sx) if sx else 1
        T.x = round(float(e.get('x') or 0), 4)
        T.y = round(float(e.get('y') or 0), 4)
        T.size = round(abs(sx) * 100, 4)
        rot = float(e.get('rotation') or 0)
        T.direction = ((rot + 90 + 180) % 360) - 180
        T.rotation_style = {'free': 'all around', 'vertical': 'left-right',
                            'none': "don't rotate"}.get(o.get('rotateMethod'), 'all around')
        T.entry_visible = bool(e.get('visible', True))
        T.cdl = []
        T.pic_name = {}
        used = set()
        if o['objectType'] == 'textBox':
            self.text_costumes(T, o, ratio, used)
        else:
            pics = o['sprite']['pictures'] or [{}]
            sel = [p_ for p_ in pics if p_.get('id') == o.get('selectedPictureId')] or pics[:1]
            w0 = float((sel[0].get('dimension') or {}).get('width') or 0)
            h0 = float((sel[0].get('dimension') or {}).get('height') or 0)
            ox = float(e.get('regX', w0 / 2)) - w0 / 2 if w0 else 0
            oy = float(e.get('regY', h0 / 2)) - h0 / 2 if h0 else 0
            # resample factor: about 1.5x the shown size, at most 1440 px
            has_svg = any((p_.get('imageType') == 'svg') or str(p_.get('fileurl', '')).endswith('.svg')
                          for p_ in pics)
            maxdim = max([float((p_.get('dimension') or {}).get('width') or 1) for p_ in pics] +
                         [float((p_.get('dimension') or {}).get('height') or 1) * ratio for p_ in pics])
            f = 1.0 if has_svg else min(1.0, max(1.5 * abs(sx), 0.2), 1440.0 / maxdim)
            f = round(f, 4)
            T.size = round(abs(sx) * 100 / f, 4)
            for i, pic in enumerate(pics):
                md5ext, md5, fmt, w, h, cx, cy, res, off = self.picture_asset(pic, ratio, f)
                cname = uniq(self.tl.name(pic.get('name') or 'costume'), used)
                T.pic_name[pic.get('id')] = cname
                k = 1 if fmt == 'svg' else f
                T.costumes.append({'assetId': md5, 'name': cname, 'md5ext': md5ext,
                                   'dataFormat': fmt, 'bitmapResolution': res,
                                   'rotationCenterX': round(cx + ox * k - off[0], 3),
                                   'rotationCenterY': round(cy + oy * k * (ratio if fmt == 'png' else 1) - off[1], 3)})
                T.cdl.append(round((w + h) / 2.0 / res, 4))
                if pic.get('id') == o.get('selectedPictureId'):
                    T.current_costume = i
        T.sound_name = {}
        sused = set()
        for snd in o['sprite'].get('sounds') or []:
            rec = self.sound_asset(snd)
            if rec:
                rec['name'] = uniq(self.tl.name(snd.get('name') or 'sound'), sused)
                T.sound_name[snd['id']] = rec['name']
                T.sounds.append(rec)
        # system variables
        T.add_var('_vis', 1 if T.entry_visible else 0)
        T.add_var('_isclone', 0)
        T.add_var('_cd', T.cdl[T.current_costume] if T.cdl else 1)
        # exact size %: Scratch's size reporter rounds to a whole percent,
        # which stalls Entry's "change size by (target - size) / n" easing
        T.add_var('_szp', T.size)
        T.add_var('_dir', float(e.get('direction') if e.get('direction') is not None else 90))
        T.add_var('_r', '')
        T.add_var('_ret', '')
        for n in ('_ghost', '_bright', '_color'):
            T.add_var(n, 0)
        T.add_list('_cdl', T.cdl)
        # locals of this object
        for vid, d in self.vars.items():
            if d['owner'] == o['id']:
                self.var_ref(T, vid)
        T.visible = bool(T.entry_visible and T.scene == 1)
        comp = SpriteCompiler(self, T, o)
        comp.compile_object()
        return T

    def text_costumes(self, T, o, ratio, used):
        e = dict(o.get('entity') or {})
        text0 = e.get('text') if e.get('text') is not None else o.get('text', '')
        text0 = self.tl.text(text0 if text0 is not None else '')
        T.text_initial = text0
        col0 = (e.get('colour') or '#000000')
        if T.mode in ('static', 'enum'):
            texts = [text0]
            colors = [col0.lower()]
            if T.mode == 'enum':
                def grab(b):
                    p0 = (b.get('params') or [None])[0]
                    if b['type'] == 'text_write':
                        texts.append(self.tl.text(str(p0['params'][0])))
                    elif b['type'] == 'text_color':
                        colors.append(str(p0).lower())
                    elif b['type'] == 'text_change_font_color':
                        colors.append(str(p0['params'][0]).lower())
                walk(blocks_of(o['script']), grab)
            T.enum_texts = list(dict.fromkeys(texts))
            T.enum_colors = list(dict.fromkeys(colors))
            for ti, t in enumerate(T.enum_texts):
                for c in T.enum_colors:
                    ee = dict(e)
                    ee['colour'] = c
                    data, W, H, cx, cy = tr.render_textbox(t, ee, 2)
                    if abs(ratio - 1) > 1e-3:
                        img = Image.open(io.BytesIO(data))
                        img = img.resize((img.width, max(1, int(round(img.height * ratio)))), Image.LANCZOS)
                        data = tr.png_bytes(img)
                        H, cy = img.height, img.height / 2.0
                    md5, name = self.P.asset(data, 'png')
                    cname = '%d|%s' % (ti, c) if T.mode == 'enum' else uniq('text', used)
                    used.add(cname)
                    T.costumes.append({'assetId': md5, 'name': cname, 'md5ext': name,
                                       'dataFormat': 'png', 'bitmapResolution': 2,
                                       'rotationCenterX': cx, 'rotationCenterY': cy})
                    T.cdl.append(round((W + H) / 4.0, 4))
            if T.mode == 'enum':
                T.current_costume = T.enum_colors.index(col0.lower()) if col0.lower() in T.enum_colors else 0
                T.add_var('_ti', 0)
                T.add_var('_col', col0.lower())
            return
        # dynamic: an invisible hit box; the _Pen sprite draws the text
        fam, bold = tr.family_of(e.get('font'))
        fs = float(e.get('fontSize') or 20)
        lb = bool(e.get('lineBreak'))
        bw = float(e.get('width') or 50)
        bh = float(e.get('height') or fs * 1.25)
        W, H = max(2, int(round(bw * 2))), max(2, int(round(bh * 2 * ratio)))
        img = Image.new('RGBA', (W, H), (128, 128, 128, 255))
        md5, name = self.P.asset(tr.png_bytes(img), 'png')
        T.costumes.append({'assetId': md5, 'name': 'hitbox', 'md5ext': name, 'dataFormat': 'png',
                           'bitmapResolution': 2, 'rotationCenterX': W / 2.0, 'rotationCenterY': H / 2.0})
        T.cdl.append(round((bw + bh) / 2.0, 4))
        code = fam + ('B' if bold else '')
        st, ce, cb = color_params(col0)
        T.glyph_code = code
        self.glyph_codes = getattr(self, 'glyph_codes', set())
        T.add_var('_txt', text0)
        T.add_var('_col', col0.lower())
        T.add_var('_cset', st)
        T.add_var('_ceff', ce)
        T.add_var('_cbr', cb)
        T.add_var('_fam', code)
        T.add_var('_fsz', fs)
        T.add_var('_align', int(e.get('textAlign') or 0))
        T.add_var('_lb', 1 if lb else 0)
        T.add_var('_bw', bw)
        T.add_var('_bh', bh)
        T.add_var('_bg', (e.get('bgColor') or 'transparent'))
        self.glyph_codes.add((code, 'w'))
        self.glyph_codes.add((code, st))
        T.dyn_colors = {col0.lower()}

        def grab(b):
            p0 = (b.get('params') or [None])[0]
            if b['type'] == 'text_color':
                T.dyn_colors.add(str(p0).lower())
            elif b['type'] == 'text_change_font_color' and isinstance(p0, dict) and p0.get('type') in ('text', 'text_color'):
                T.dyn_colors.add(str(p0['params'][0]).lower())
        walk(blocks_of(o['script']), grab)
        for c in T.dyn_colors:
            self.glyph_codes.add((code, color_params(c)[0]))

    # ---- music channel -----------------------------------------------------
    def build_music(self):
        """Songs played with 'play sound from..to' share one channel.

        Scratch cannot seek or stop one sprite's sounds, so each song gets its
        own hidden sprite; the stage switches songs at most once per frame and
        mutes the old one. A stop followed by a play of the same song in the
        same frame (Entry scene changes do this) keeps the song playing."""
        self.music_sprites = []
        for i, (nm, rec) in enumerate(sorted(self.music_sounds.items())):
            T = sb3.Target(uniq('_Music%d' % (i + 1), self.used_sprite_names), False, 'mu%d_' % i)
            md5, name = self.P.asset(tr.png_bytes(Image.new('RGBA', (2, 2), (0, 0, 0, 0))), 'png')
            T.costumes.append({'assetId': md5, 'name': 'blank', 'md5ext': name, 'dataFormat': 'png',
                               'bitmapResolution': 1, 'rotationCenterX': 1, 'rotationCenterY': 1})
            r = dict(rec)
            r['name'] = nm
            T.sounds.append(r)
            mcur = self.stage.var_by_name['_mcur']
            h = T.new('event_whenbroadcastreceived', {'BROADCAST_OPTION': ['_mus', self.P.broadcast('_mus')[1]]})
            i_ = T.new('control_if_else')
            eq = T.new('operator_equals')
            T.inp(eq, 'OPERAND1', ('var',) + mcur)
            T.inp(eq, 'OPERAND2', lit(nm))
            T.inp(i_, 'CONDITION', ('bool', eq), 'bool')
            v1 = T.new('sound_setvolumeto')
            T.inp(v1, 'VOLUME', lit(100), 'num')
            pl = T.new('sound_play')
            T.menu(pl, 'SOUND_MENU', 'sound_sounds_menu', 'SOUND_MENU', nm)
            T.substack(i_, 'SUBSTACK', [v1, pl])
            v0 = T.new('sound_setvolumeto')
            T.inp(v0, 'VOLUME', lit(0), 'num')
            T.substack(i_, 'SUBSTACK2', [v0])
            T.script(h, [i_])
            self.P.sprites.append(T)
            self.music_sprites.append(T)

    # ---- pen compositor ----------------------------------------------------
    def build_pen(self):
        T = sb3.Target('_Pen', False, 'pen_')
        self.pen = T
        md5, name = self.P.asset(tr.png_bytes(Image.new('RGBA', (2, 2), (0, 0, 0, 0))), 'png')
        T.costumes.append({'assetId': md5, 'name': '_blank', 'md5ext': name, 'dataFormat': 'png',
                           'bitmapResolution': 1, 'rotationCenterX': 1, 'rotationCenterY': 1})
        gw = [0]
        # copies of painted sprites' costumes
        self.pen_key = {}
        k = 0
        for oid in sorted(self.painted, key=lambda x: self.objects.index(self.obj_by_id[x])):
            S = self.sprites[oid]
            k += 1
            self.pen_key[oid] = str(k)
            for c in S.costumes:
                cc = dict(c)
                cc['name'] = '%d|%s' % (k, c['name'])
                T.costumes.append(cc)
                gw.append(0)
        # glyphs
        chars = set(chr(c) for c in range(32, 127))
        chars |= self.extra_chars()
        codes = sorted(getattr(self, 'glyph_codes', set()))
        for code, cset in codes:
            fam, bold = code[0], code.endswith('B')
            color = (255, 255, 255) if cset == 'w' else (255, 0, 0)
            for ch in sorted(chars):
                if ch != '?' and not tr.any_glyph(fam, bold, ch):
                    continue
                data, adv = tr.glyph(fam, bold, ch, color)
                md5, name = self.P.asset(data, 'png')
                T.costumes.append({'assetId': md5, 'name': code + cset + ch, 'md5ext': name,
                                   'dataFormat': 'png', 'bitmapResolution': tr.GLYPH_RES,
                                   'rotationCenterX': 0, 'rotationCenterY': 0})
                gw.append(round(adv, 5))
        T.add_list('_gw', gw)
        PenScripts(self, T).build()
        self.P.sprites.append(T)

    def extra_chars(self):
        chars = set()

        def scan(s):
            if isinstance(s, str):
                for ch in s:
                    if ord(ch) > 126 and ch not in '\n\r\t':
                        chars.add(ch)
        for o in self.objects:
            def grab(b):
                for p in b.get('params') or []:
                    if isinstance(p, str):
                        scan(self.tl.text(p))
            walk(blocks_of(o['script']), grab)
            scan(self.tl.text(o.get('entity', {}).get('text')))
        for f in self.funcs.values():
            def grab2(b):
                for p in b.get('params') or []:
                    if isinstance(p, str):
                        scan(self.tl.text(p))
            walk(blocks_of(f['content']), grab2)
        for d in self.vars.values():
            if d['kind'] == 'variable':
                scan(d['value'])
        for ch in '▌⏻♪°~…':
            chars.add(ch)
        # keep the atlas small: drop Hangul unless the translated UI still uses it
        return set(c for c in chars if len(c) == 1)

    def build_letterbox(self):
        """Black bars outside Entry's 480x270 view, for vanilla Scratch's 480x360 stage."""
        T = sb3.Target('_Letterbox', False, 'lb_')
        img = Image.new('RGBA', (480, 360), (0, 0, 0, 0))
        img.paste((0, 0, 0, 255), (0, 0, 480, 45))
        img.paste((0, 0, 0, 255), (0, 315, 480, 360))
        md5, name = self.P.asset(tr.png_bytes(img), 'png')
        T.costumes.append({'assetId': md5, 'name': 'bars', 'md5ext': name, 'dataFormat': 'png',
                           'bitmapResolution': 1, 'rotationCenterX': 240, 'rotationCenterY': 180})
        T.visible = True
        h = T.new('event_whenflagclicked')
        g = T.new('looks_gotofrontback', {'FRONT_BACK': ['front', None]})
        sh = T.new('looks_show')
        go = T.new('motion_gotoxy')
        T.inp(go, 'X', lit(0), 'num')
        T.inp(go, 'Y', lit(0), 'num')
        T.script(h, [go, sh, g])
        self.P.sprites.append(T)

    # ---- stage scripts -----------------------------------------------------
    def build_stage_scripts(self):
        S = self.stage
        V = S.var_by_name
        bc = self.P.broadcast
        # boot procedure
        S.declare_proc('_boot', [])
        body = []
        for vid, d in self.vars.items():
            if d['owner']:
                continue
            if d['kind'] == 'variable':
                b = S.new('data_setvariableto', {'VARIABLE': list(d['ref'])})
                S.inp(b, 'VALUE', lit(d['value']))
                body.append(b)
            elif d['kind'] == 'list' and len(d['value']) <= 300 and self.list_modified(vid):
                b = S.new('data_deletealloflist', {'LIST': list(d['ref'])})
                body.append(b)
                for it in d['value']:
                    a = S.new('data_addtolist', {'LIST': list(d['ref'])})
                    S.inp(a, 'ITEM', lit(it))
                    body.append(a)
        for n, val in (('_scene', 1), ('_trun', 0), ('_tfz', 0), ('_mw', ''), ('_mcur', '')):
            b = S.new('data_setvariableto', {'VARIABLE': list(V[n])})
            S.inp(b, 'VALUE', lit(val))
            body.append(b)
        b = S.new('data_setvariableto', {'VARIABLE': list(V['_tb'])})
        S.inp(b, 'VALUE', ('blk', S.new('sensing_timer')))
        body.append(b)
        st = S.new('sound_stopallsounds')
        body.append(st)
        for nm, wait in (('_init', True), ('_flag', False)):
            m = bc(nm)
            b = S.new('event_broadcastandwait' if wait else 'event_broadcast')
            S.inp(b, 'BROADCAST_INPUT', None)
            S.blocks[b]['inputs']['BROADCAST_INPUT'] = [1, [11, m[0], m[1]]]
            body.append(b)
        m = bc('_start_1')
        b = S.new('event_broadcast')
        S.blocks[b]['inputs']['BROADCAST_INPUT'] = [1, [11, m[0], m[1]]]
        body.append(b)
        S.define_proc('_boot', [], body)
        # flag: boot then run the music channel every frame
        h = S.new('event_whenflagclicked')
        call = S.call('_boot', [])
        fe = S.new('control_forever')
        ii = S.new('control_if')
        eq = S.new('operator_equals')
        S.inp(eq, 'OPERAND1', ('var',) + V['_mw'])
        S.inp(eq, 'OPERAND2', ('var',) + V['_mcur'])
        nt = S.new('operator_not')
        S.inp(nt, 'OPERAND', ('bool', eq), 'bool')
        S.inp(ii, 'CONDITION', ('bool', nt), 'bool')
        s1 = S.new('data_setvariableto', {'VARIABLE': list(V['_mcur'])})
        S.inp(s1, 'VALUE', ('var',) + V['_mw'])
        m = bc('_mus')
        b1 = S.new('event_broadcast')
        S.blocks[b1]['inputs']['BROADCAST_INPUT'] = [1, [11, m[0], m[1]]]
        S.substack(ii, 'SUBSTACK', [s1, b1])
        S.substack(fe, 'SUBSTACK', [ii])
        S.script(h, [call, fe])
        # mouse poller
        h = S.new('event_whenflagclicked')
        fe = S.new('control_forever')
        w1 = S.new('control_wait_until')
        S.inp(w1, 'CONDITION', ('bool', S.new('sensing_mousedown')), 'bool')
        m1 = bc('_mousedown')
        b1 = S.new('event_broadcast')
        S.blocks[b1]['inputs']['BROADCAST_INPUT'] = [1, [11, m1[0], m1[1]]]
        w2 = S.new('control_wait_until')
        nt = S.new('operator_not')
        S.inp(nt, 'OPERAND', ('bool', S.new('sensing_mousedown')), 'bool')
        S.inp(w2, 'CONDITION', ('bool', nt), 'bool')
        m2 = bc('_mouseup')
        b2 = S.new('event_broadcast')
        S.blocks[b2]['inputs']['BROADCAST_INPUT'] = [1, [11, m2[0], m2[1]]]
        S.substack(fe, 'SUBSTACK', [w1, b1, w2, b2])
        S.script(h, [fe])
        # scene change
        h = S.new('event_whenbroadcastreceived', {'BROADCAST_OPTION': ['_goto', bc('_goto')[1]]})
        m = bc('_scene')
        b1 = S.new('event_broadcastandwait')
        S.blocks[b1]['inputs']['BROADCAST_INPUT'] = [1, [11, m[0], m[1]]]
        j = S.new('operator_join')
        S.inp(j, 'STRING1', lit('_start_'))
        S.inp(j, 'STRING2', ('var',) + V['_scene'])
        b2 = S.new('event_broadcast')
        S.inp(b2, 'BROADCAST_INPUT', ('blk', j))
        # broadcast input with a reporter needs a menu shadow
        sh = S.new('event_broadcast_menu', {'BROADCAST_OPTION': ['_start_1', bc('_start_1')[1]]}, shadow=True)
        S.blocks[sh]['parent'] = b2
        S.blocks[b2]['inputs']['BROADCAST_INPUT'] = [3, j, sh]
        S.script(h, [b1, b2])
        for i in range(2, len(self.scenes) + 1):
            bc('_start_%d' % i)
        # restart
        h = S.new('event_whenbroadcastreceived', {'BROADCAST_OPTION': ['_restart', bc('_restart')[1]]})
        m = bc('_stopall')
        b1 = S.new('event_broadcastandwait')
        S.blocks[b1]['inputs']['BROADCAST_INPUT'] = [1, [11, m[0], m[1]]]
        S.script(h, [b1, S.call('_boot', [])])
        if self.uses_tts:
            h = S.new('event_whenbroadcastreceived', {'BROADCAST_OPTION': ['_tts', bc('_tts')[1]]})
            sp = S.new('text2speech_speakAndWait')
            S.inp(sp, 'WORDS', ('var',) + V['_tts'])
            S.script(h, [sp])

    def list_modified(self, vid):
        if not hasattr(self, '_mod_lists'):
            self._mod_lists = set()

            def grab(b):
                t = b['type']
                ps = b.get('params') or []
                if t in ('add_value_to_list', 'remove_value_from_list', 'insert_value_to_list'):
                    if len(ps) > 1 and isinstance(ps[1], str):
                        self._mod_lists.add(ps[1])
                elif t == 'change_value_list_index':
                    if ps and isinstance(ps[0], str):
                        self._mod_lists.add(ps[0])
            for o in self.objects:
                walk(blocks_of(o['script']), grab)
            for f in self.funcs.values():
                walk(blocks_of(f['content']), grab)
        return vid in self._mod_lists

    def build_monitors(self):
        for vid, d in self.vars.items():
            e = d['entry']
            if d['owner']:
                T = self.sprites[d['owner']]
                ref = self.var_ref(T, vid)
                sprite = T.name
            else:
                ref = d['ref']
                sprite = None
            x = float(e.get('x') or 0) + 240
            y = float(e.get('y') or 0) + 135
            mon = {'id': ref[1], 'mode': 'default', 'spriteName': sprite,
                   'value': d['value'], 'width': 0, 'height': 0,
                   'x': round(max(0, x)), 'y': round(max(0, y)),
                   'visible': bool(e.get('visible')), 'sliderMin': 0, 'sliderMax': 100,
                   'isDiscrete': True}
            if d['kind'] == 'list':
                mon.update({'opcode': 'data_listcontents', 'params': {'LIST': ref[0]}, 'mode': 'list',
                            'width': round(float(e.get('width') or 100)),
                            'height': round(float(e.get('height') or 120)), 'value': []})
            else:
                mon.update({'opcode': 'data_variable', 'params': {'VARIABLE': ref[0]}})
            self.P.monitors.append(mon)

    def add_tw_config(self):
        cfg = {'framerate': 60, 'runtimeOptions': {'maxClones': 1e9, 'miscLimits': False,
                                                   'fencing': False},
               'interpolation': False, 'width': 480, 'height': 270}
        text = ('Configuration for https://turbowarp.org/\nYou can move, resize, and minimize '
                'this comment, but don\'t edit it by hand. This comment can be deleted to '
                'remove the stored settings.\n' + json.dumps(cfg) + ' // _twconfig_')
        self.stage.comments['twconfig'] = {'blockId': None, 'x': 0, 'y': 0, 'width': 350,
                                           'height': 170, 'minimized': False, 'text': text}


# --------------------------------------------------------------------------
# per-sprite compiler
# --------------------------------------------------------------------------

class SpriteCompiler:
    def __init__(self, conv, T, obj):
        self.C = conv
        self.T = T
        self.obj = obj
        self.fparams = {}
        self.tn = 0
        self.helpers = set()
        self.func_code = {}
        self.loopcount = 0

    # ---- tiny DSL ----------------------------------------------------------
    def b(self, opcode, fields=None, **inputs):
        T = self.T
        bid = T.new(opcode, fields)
        for k, v in inputs.items():
            kind = 'text'
            if k.endswith('__n'):
                k, kind = k[:-3], 'num'
            elif k.endswith('__b'):
                k, kind = k[:-3], 'bool'
            T.inp(bid, k, v, kind)
        return bid

    def op(self, opcode, a, b_):
        kind = 'num' if opcode in ('operator_add', 'operator_subtract', 'operator_multiply',
                                   'operator_divide', 'operator_mod', 'operator_lt',
                                   'operator_gt') else 'text'
        bid = self.T.new(opcode)
        names = ('NUM1', 'NUM2') if opcode in ('operator_add', 'operator_subtract', 'operator_multiply',
                                               'operator_divide', 'operator_mod') else \
            ('STRING1', 'STRING2') if opcode == 'operator_join' else ('OPERAND1', 'OPERAND2')
        self.T.inp(bid, names[0], a, kind if 'NUM' in names[0] else 'text')
        self.T.inp(bid, names[1], b_, kind if 'NUM' in names[1] else 'text')
        return ('bool', bid) if opcode in ('operator_lt', 'operator_gt', 'operator_equals') else ('blk', bid)

    def add(self, a, b_): return self.op('operator_add', a, b_)
    def sub(self, a, b_): return self.op('operator_subtract', a, b_)
    def mul(self, a, b_): return self.op('operator_multiply', a, b_)
    def div(self, a, b_): return self.op('operator_divide', a, b_)
    def eq(self, a, b_): return self.op('operator_equals', a, b_)
    def join(self, a, b_): return self.op('operator_join', a, b_)

    def not_(self, a):
        bid = self.T.new('operator_not')
        self.T.inp(bid, 'OPERAND', a, 'bool')
        return ('bool', bid)

    def and_(self, a, b_, opcode='operator_and'):
        bid = self.T.new(opcode)
        self.T.inp(bid, 'OPERAND1', a, 'bool')
        self.T.inp(bid, 'OPERAND2', b_, 'bool')
        return ('bool', bid)

    def mathop(self, fn, a):
        bid = self.T.new('operator_mathop', {'OPERATOR': [fn, None]})
        self.T.inp(bid, 'NUM', a, 'num')
        return ('blk', bid)

    def var(self, name, init=0):
        return ('var',) + self.T.add_var(name, init)

    def gvar(self, name):
        return ('var',) + self.C.stage.var_by_name[name]

    def setv(self, ref, v):
        bid = self.T.new('data_setvariableto', {'VARIABLE': [ref[1], ref[2]]})
        self.T.inp(bid, 'VALUE', v)
        return bid

    def chv(self, ref, v):
        bid = self.T.new('data_changevariableby', {'VARIABLE': [ref[1], ref[2]]})
        self.T.inp(bid, 'VALUE', v, 'num')
        return bid

    def if_(self, cond, then, els=None):
        bid = self.T.new('control_if_else' if els is not None else 'control_if')
        self.T.inp(bid, 'CONDITION', cond, 'bool')
        self.T.substack(bid, 'SUBSTACK', then)
        if els is not None:
            self.T.substack(bid, 'SUBSTACK2', els)
        return bid

    def bcast(self, name, wait=False):
        m = self.C.P.broadcast(name)
        bid = self.T.new('event_broadcastandwait' if wait else 'event_broadcast')
        self.T.blocks[bid]['inputs']['BROADCAST_INPUT'] = [1, [11, m[0], m[1]]]
        return bid

    def hat_bc(self, name):
        m = self.C.P.broadcast(name)
        return self.T.new('event_whenbroadcastreceived', {'BROADCAST_OPTION': [m[0], m[1]]})

    def exact_size(self):
        """The sprite's size % without the reporter's rounding: the value
        last set by the port while the rounded reporter still agrees."""
        def same():
            r = self.T.new('operator_round')
            self.T.inp(r, 'NUM', self.var('_szp'), 'num')
            return self.eq(('blk', r), ('blk', self.T.new('looks_size')))
        return self.add(self.mul(same(), self.var('_szp')),
                        self.mul(self.sub(lit(1), same()), ('blk', self.T.new('looks_size'))))

    def round1(self, x):
        """Entry reports sizes as Number(size.toFixed(1))."""
        r = self.T.new('operator_round')
        self.T.inp(r, 'NUM', self.mul(x, lit(10)), 'num')
        return self.div(('blk', r), lit(10))

    def hidden_ghost(self, ghost):
        """Ghost of a sprite that only the pen layer shows: clickable while
        its Entry transparency is below 100, like Entry."""
        b = self.T.new('looks_seteffectto', {'EFFECT': ['GHOST', None]})
        full = self.mul(self.op('operator_lt', ghost, lit(100)), lit(100 - HIDDEN_GHOST))
        self.T.inp(b, 'VALUE', self.sub(lit(100), full), 'num')
        return b

    def stop(self, what):
        return self.T.new('control_stop', {'STOP_OPTION': [what, None]},
                          mutation={'tagName': 'mutation', 'children': [],
                                    'hasnext': 'true' if what == 'other scripts in sprite' else 'false'})

    def temp(self):
        self.tn += 1
        return self.var('_t%d' % self.tn, '')

    def scene_guard(self, ids):
        return [self.if_(self.eq(self.gvar('_scene'), lit(self.T.scene)), ids)]

    # ---- object --------------------------------------------------------------
    def compile_object(self):
        o = self.obj
        T = self.T
        need = self.C.funcs_needed(o)
        for fid in sorted(need):
            self.declare_function(fid)
        for fid in sorted(need):
            self.define_function(fid)
        for thread in blocks_of(o['script']):
            if not thread:
                continue
            self.compile_thread(thread)
        self.system_scripts()

    def compile_thread(self, thread):
        hat = thread[0]
        t = hat.get('type')
        body = thread[1:]
        T = self.T
        if t == 'when_run_button_click':
            h = self.hat_bc('_flag')
            T.script(h, self.scene_guard(self.SL(body)))
        elif t == 'when_scene_start':
            h = self.hat_bc('_start_%d' % T.scene)
            T.script(h, self.SL(body))
        elif t == 'when_message_cast':
            mid = (hat.get('params') or [None, None])[1]
            m = self.C.bc.get(mid)
            if not m:
                self.C.w('unknown message', mid)
                return
            self.parallel_handler(m[0], self.scene_guard(self.SL(body)))
        elif t == 'when_some_key_pressed':
            code = (hat.get('params') or [None, None])[1]
            k = keyname(code)
            if not k:
                self.C.w('key not available in Scratch', str(code))
                return
            # the hat only dispatches, so a held or repeated key is never dropped
            h = T.new('event_whenkeypressed', {'KEY_OPTION': [k, None]})
            name = '_key %s %s' % (k, T.name)
            T.script(h, self.scene_guard(self.rotating_broadcast(name, False)))
            self.parallel_handler(name, self.SL(body))
        elif t == 'when_object_click':
            h = T.new('event_whenthisspriteclicked')
            T.script(h, self.scene_guard(self.SL(body)))
        elif t == 'when_object_click_canceled':
            h = T.new('event_whenthisspriteclicked')
            w = T.new('control_wait_until')
            T.inp(w, 'CONDITION', self.not_(('bool', T.new('sensing_mousedown'))), 'bool')
            T.script(h, [w] + self.scene_guard(self.SL(body)))
        elif t == 'mouse_clicked':
            h = self.hat_bc('_mousedown')
            T.script(h, self.scene_guard(self.SL(body)))
        elif t == 'mouse_click_cancled':
            h = self.hat_bc('_mouseup')
            T.script(h, self.scene_guard(self.SL(body)))
        elif t == 'when_clone_start':
            h = T.new('control_start_as_clone')
            T.script(h, self.clone_prelude() + self.SL(body))
        elif t in ('function_create', 'function_create_value'):
            pass
        else:
            # loose blocks without a hat never run in Entry
            return

    # Entry starts a new thread for every message, even while the handler is
    # still running; Scratch restarts it instead. Each handler body becomes a
    # custom block with PARALLEL hats ("msg#1".."msg#N") and senders rotate
    # through them, so up to N runs of a handler overlap as they do in Entry.
    def rotating_broadcast(self, name, wait):
        T = self.T
        N = self.C.PARALLEL
        cnt = ('var',) + self.C.stage.add_var('_q ' + name, 0)
        nxt = self.add(self.op('operator_mod', cnt, lit(N)), lit(1))
        for k in range(1, N + 1):
            self.C.P.broadcast('%s#%d' % (name, k))
        bid = T.new('event_broadcastandwait' if wait else 'event_broadcast')
        j = self.join(lit(name + '#'), cnt)
        m1 = self.C.P.broadcast(name + '#1')
        sh = T.new('event_broadcast_menu', {'BROADCAST_OPTION': [m1[0], m1[1]]}, shadow=True)
        T.blocks[sh]['parent'] = bid
        T.blocks[j[1]]['parent'] = bid
        T.blocks[bid]['inputs']['BROADCAST_INPUT'] = [3, j[1], sh]
        return [self.setv(cnt, nxt), bid]

    def parallel_handler(self, name, body_ids):
        T = self.T
        self.loopcount += 1
        pc = '_on %d %s' % (self.loopcount, name)
        T.declare_proc(pc, [], False)
        T.define_proc(pc, [], body_ids, False)
        for k in range(1, self.C.PARALLEL + 1):
            m = self.C.P.broadcast('%s#%d' % (name, k))
            h = T.new('event_whenbroadcastreceived', {'BROADCAST_OPTION': [m[0], m[1]]})
            T.script(h, [T.call(pc, [])])

    def clone_prelude(self):
        T = self.T
        ids = [self.setv(self.var('_isclone'), lit(1))]
        if T.painted or T.mode == 'dyn':
            for eff, v in (('GHOST', '_ghost'), ('BRIGHTNESS', '_bright'), ('COLOR', '_color')):
                b = T.new('looks_seteffectto', {'EFFECT': [eff, None]})
                T.inp(b, 'VALUE', self.var(v), 'num')
                ids.append(b)
        return ids

    def system_scripts(self):
        T = self.T
        e = self.obj.get('entity') or {}
        hidden_style = T.painted or T.mode == 'dyn'
        # _init
        h = self.hat_bc('_init')
        ids = [self.if_(self.eq(self.var('_isclone'), lit(1)), [T.new('control_delete_this_clone')])]
        ids.append(self.setv(self.var('_isclone'), lit(0)))
        g = T.new('motion_gotoxy')
        T.inp(g, 'X', lit(T.x), 'num')
        T.inp(g, 'Y', lit(T.y), 'num')
        ids.append(g)
        rs = T.new('motion_setrotationstyle', {'STYLE': [T.rotation_style, None]})
        ids.append(rs)
        pd = T.new('motion_pointindirection')
        T.inp(pd, 'DIRECTION', lit(T.direction), 'num')
        ids.append(pd)
        if T.costumes:
            sc = T.new('looks_switchcostumeto')
            T.menu(sc, 'COSTUME', 'looks_costume', 'COSTUME', T.costumes[T.current_costume]['name'])
            ids.append(sc)
        ss = T.new('looks_setsizeto')
        T.inp(ss, 'SIZE', lit(T.size), 'num')
        ids.append(ss)
        ids.append(T.new('looks_cleargraphiceffects'))
        for vid_, (name, val) in list(T.variables.items()):
            if name == '_isclone' or re.match(r'^_(t\d+|c\d+|h[a-z])$', name):
                continue
            ids.append(self.setv(('var', name, vid_), lit(val)))
        if hidden_style:
            # 99.9, not 100: Scratch never picks a fully ghosted sprite for
            # clicks, but the pen copy is what shows
            b = T.new('looks_seteffectto', {'EFFECT': ['GHOST', None]})
            T.inp(b, 'VALUE', lit(HIDDEN_GHOST), 'num')
            ids.append(b)
        ids.append(self.vis_update())
        T.script(h, ids)
        # _stopall
        h = self.hat_bc('_stopall')
        T.script(h, [self.if_(self.eq(self.var('_isclone'), lit(1)), [T.new('control_delete_this_clone')]),
                     self.stop('other scripts in sprite')])
        # _scene
        h = self.hat_bc('_scene')
        leave = [self.if_(self.eq(self.var('_isclone'), lit(1)), [T.new('control_delete_this_clone')]),
                 self.stop('other scripts in sprite'), T.new('looks_hide')]
        T.script(h, [self.if_(self.eq(self.gvar('_scene'), lit(T.scene)), [self.vis_update()], leave)])
        # remove all clones
        h = self.hat_bc('_rmc_' + T.name)
        T.script(h, [self.if_(self.eq(self.var('_isclone'), lit(1)), [T.new('control_delete_this_clone')])])

    def vis_update(self):
        T = self.T
        cond = self.and_(self.eq(self.var('_vis'), lit(1)), self.eq(self.gvar('_scene'), lit(T.scene)))
        return self.if_(cond, [T.new('looks_show')], [T.new('looks_hide')])

    # ---- functions ----------------------------------------------------------
    def func_sig(self, fid):
        f = self.C.funcs[fid]
        defs = blocks_of(f['content'])
        head = None
        for th in defs:
            if th and th[0].get('type') in ('function_create', 'function_create_value'):
                head = th[0]
                break
        parts, params, kinds = [], [], []
        node = head['params'][0] if head else None
        while isinstance(node, dict):
            t = node.get('type')
            ps = node.get('params') or []
            if t == 'function_field_label':
                parts.append(self.C.tl.text(str(ps[0])).strip() or 'f')
            elif t == 'function_field_string':
                pid = ps[0]['type'] if isinstance(ps[0], dict) else None
                params.append(pid)
                kinds.append('s')
                parts.append('%s')
            elif t == 'function_field_boolean':
                pid = ps[0]['type'] if isinstance(ps[0], dict) else None
                params.append(pid)
                kinds.append('b')
                parts.append('%b')
            node = ps[1] if len(ps) > 1 else None
        proccode = ' '.join(parts) if parts else 'function ' + fid
        argnames = ['%s%d' % ('text' if k == 's' else 'flag', i + 1) for i, k in enumerate(kinds)]
        return head, proccode, params, argnames, kinds

    def declare_function(self, fid):
        head, proccode, params, argnames, kinds = self.func_sig(fid)
        self.T.declare_proc(proccode, argnames, False, kinds)
        self.func_code[fid] = (proccode, params, argnames, kinds, head)

    def define_function(self, fid):
        proccode, params, argnames, kinds, head = self.func_code[fid]
        if head is None:
            return
        saved = (self.fparams, self.tn)
        self.fparams = dict(zip(params, zip(argnames, kinds)))
        self.tn = 100 * (len(self.func_code) + 1)
        body = self.SL((head.get('statements') or [[]])[0])
        if head['type'] == 'function_create_value':
            pre = []
            rv = self.E((head.get('params') or [None] * 4)[3], pre)
            body += pre + [self.setv(self.var('_ret'), rv)]
        self.T.define_proc(proccode, argnames, body, False, kinds)
        self.fparams, self.tn = saved

    # ---- statements -----------------------------------------------------------
    def SL(self, nodes):
        out = []
        for n in nodes or []:
            if isinstance(n, dict) and 'type' in n:
                out.extend(self.S(n))
        return out

    def S(self, n):
        self.tn = self.tn - self.tn % 100
        pre = []
        main = self.S_main(n, pre)
        if main is None:
            main = []
        elif isinstance(main, str):
            main = [main]
        return pre + main

    def P(self, n, i):
        ps = n.get('params') or []
        return ps[i] if i < len(ps) else None

    def S_main(self, n, pre):
        T = self.T
        t = n['type']
        p = lambda i: self.P(n, i)  # noqa: E731
        E = lambda i, kind='text': self.E(p(i), pre)  # noqa: E731
        stm = n.get('statements') or []
        sub = lambda i: self.SL(stm[i] if i < len(stm) else [])  # noqa: E731

        if t in ('when_run_button_click', 'when_scene_start', 'function_field_label'):
            return None
        if t == 'set_variable':
            ref = self.var_ref(p(0))
            return self.setv(('var',) + ref, E(1))
        if t == 'change_variable':
            ref = self.var_ref(p(0))
            return self.chv(('var',) + ref, E(1))
        if t == 'show_variable' or t == 'hide_variable':
            ref = self.var_ref(p(0))
            return T.new('data_showvariable' if t == 'show_variable' else 'data_hidevariable',
                         {'VARIABLE': [ref[0], ref[1]]})
        if t == 'add_value_to_list':
            ref = self.var_ref(p(1))
            bid = T.new('data_addtolist', {'LIST': [ref[0], ref[1]]})
            T.inp(bid, 'ITEM', E(0))
            return bid
        if t == 'remove_value_from_list':
            ref = self.var_ref(p(1))
            bid = T.new('data_deleteoflist', {'LIST': [ref[0], ref[1]]})
            T.inp(bid, 'INDEX', E(0), 'num')
            return bid
        if t == 'insert_value_to_list':
            ref = self.var_ref(p(1))
            bid = T.new('data_insertatlist', {'LIST': [ref[0], ref[1]]})
            T.inp(bid, 'ITEM', E(0))
            T.inp(bid, 'INDEX', E(2), 'num')
            return bid
        if t == 'change_value_list_index':
            ref = self.var_ref(p(0))
            bid = T.new('data_replaceitemoflist', {'LIST': [ref[0], ref[1]]})
            T.inp(bid, 'INDEX', E(1), 'num')
            T.inp(bid, 'ITEM', E(2))
            return bid
        if t in ('show_list', 'hide_list'):
            ref = self.var_ref(p(0))
            return T.new('data_showlist' if t == 'show_list' else 'data_hidelist',
                         {'LIST': [ref[0], ref[1]]})
        if t == 'message_cast' or t == 'message_cast_wait':
            m = self.C.bc.get(p(0))
            if not m:
                self.C.w('unknown message', p(0))
                return None
            return self.rotating_broadcast(m[0], t == 'message_cast_wait')
        if t in ('start_scene', 'start_neighbor_scene') and getattr(T, 'scene', None):
            # a thread whose scene was already left must not move on again;
            # Entry stops it with the scene (two handlers of one message could
            # otherwise skip a scene in the same frame)
            guard = self.if_(self.not_(self.eq(self.gvar('_scene'), lit(T.scene))), [self.stop('this script')])
        else:
            guard = None
        if t == 'start_scene':
            idx = self.C.scene_idx.get(p(0))
            if not idx:
                return None
            return [guard] * bool(guard) + [self.setv(self.gvar('_scene'), lit(idx)), self.bcast('_goto'), self.stop('this script')]
        if t == 'start_neighbor_scene':
            d = 1 if p(0) == 'next' else -1
            target = self.add(self.gvar('_scene'), lit(d))
            cond = self.and_(self.op('operator_gt', target, lit(0)),
                             self.op('operator_lt', self.add(self.gvar('_scene'), lit(d)),
                                     lit(len(self.C.scenes) + 1)))
            return [guard] * bool(guard) + [self.if_(cond, [
                self.setv(self.gvar('_scene'), self.add(self.gvar('_scene'), lit(d))),
                self.bcast('_goto'), self.stop('this script')])]
        if t == '_if':
            return self.if_(self.cond(p(0), pre), sub(0))
        if t == 'if_else':
            return self.if_(self.cond(p(0), pre), sub(0), sub(1))
        if t in ('repeat_basic', 'repeat_inf', 'repeat_while_true'):
            return self.loop(n, pre)
        if t == 'wait_second':
            bid = T.new('control_wait')
            T.inp(bid, 'DURATION', E(0), 'num')
            return bid
        if t == 'wait_until_true':
            cpre = []
            c = self.cond(p(0), cpre)
            if not cpre:
                bid = T.new('control_wait_until')
                T.inp(bid, 'CONDITION', c, 'bool')
                return bid
            cv = self.loopvar()
            body = cpre + [self.setv(cv, c)]
            r = T.new('control_repeat_until')
            T.inp(r, 'CONDITION', self.eq(cv, lit('true')), 'bool')
            T.substack(r, 'SUBSTACK', self.relower(p(0), cv))
            return body + [r]
        if t == 'stop_repeat':
            return self.stop('this script')
        if t == 'continue_repeat':
            return self.stop('this script')
        if t in ('stop_object', 'stop_run'):
            what = p(0) if t == 'stop_object' else 'all'
            if what == 'all':
                return self.stop('all')
            if what == 'thisOnly':
                return [self.stop('other scripts in sprite'), self.stop('this script')]
            if what == 'thisThread':
                return self.stop('this script')
            if what == 'otherThread':
                return self.stop('other scripts in sprite')
            return self.stop('this script')
        if t == 'restart_project':
            return [self.bcast('_restart'), self.stop('this script')]
        if t == 'create_clone':
            bid = T.new('control_create_clone_of')
            tgt = p(0)
            T.menu(bid, 'CLONE_OPTION', 'control_create_clone_of_menu', 'CLONE_OPTION',
                   '_myself_' if tgt == 'self' else self.C.sprite_name.get(tgt, '_myself_'))
            return bid
        if t == 'delete_clone':
            return self.if_(self.eq(self.var('_isclone'), lit(1)), [T.new('control_delete_this_clone')])
        if t == 'remove_all_clones':
            return self.bcast('_rmc_' + T.name)
        # motion
        if t == 'locate_xy':
            bid = T.new('motion_gotoxy')
            T.inp(bid, 'X', E(0), 'num')
            T.inp(bid, 'Y', E(1), 'num')
            return self.touched(bid)
        if t == 'locate_xy_time':
            bid = T.new('motion_glidesecstoxy')
            T.inp(bid, 'SECS', E(0), 'num')
            T.inp(bid, 'X', E(1), 'num')
            T.inp(bid, 'Y', E(2), 'num')
            return self.touched(bid)
        if t in ('locate_x', 'locate_y'):
            bid = T.new('motion_setx' if t == 'locate_x' else 'motion_sety')
            T.inp(bid, 'X' if t == 'locate_x' else 'Y', E(0), 'num')
            return self.touched(bid)
        if t in ('move_x', 'move_y'):
            bid = T.new('motion_changexby' if t == 'move_x' else 'motion_changeyby')
            T.inp(bid, 'DX' if t == 'move_x' else 'DY', E(0), 'num')
            return self.touched(bid)
        if t == 'locate':
            bid = T.new('motion_goto')
            tgt = p(0)
            T.menu(bid, 'TO', 'motion_goto_menu', 'TO',
                   '_mouse_' if tgt == 'mouse' else self.C.sprite_name.get(tgt, '_mouse_'))
            return bid
        if t in ('move_direction', 'move_to_angle'):
            if t == 'move_direction':
                dist, ang = E(0), self.var('_dir')
            else:
                ang, dist = E(0), E(1)
            a = self.temp()
            dd = self.temp()
            pre += [self.setv(a, ang), self.setv(dd, dist)]
            bx = T.new('motion_changexby')
            T.inp(bx, 'DX', self.mul(dd, self.mathop('sin', a)), 'num')
            by = T.new('motion_changeyby')
            T.inp(by, 'DY', self.mul(dd, self.mathop('cos', a)), 'num')
            return [bx, by]
        if t == 'rotate_relative':
            bid = T.new('motion_turnright')
            T.inp(bid, 'DEGREES', E(0), 'num')
            return bid
        if t == 'rotate_absolute':
            bid = T.new('motion_pointindirection')
            T.inp(bid, 'DIRECTION', self.add(E(0), lit(90)), 'num')
            return bid
        if t == 'direction_relative':
            return self.chv(self.var('_dir'), E(0))
        if t == 'direction_absolute':
            return self.setv(self.var('_dir'), E(0))
        # looks
        if t in ('show', 'hide'):
            ids = [self.setv(self.var('_vis'), lit(1 if t == 'show' else 0)),
                   T.new('looks_show' if t == 'show' else 'looks_hide')]
            return ids
        if t in ('change_to_some_shape', 'change_to_next_shape'):
            if T.mode in ('static', 'enum', 'dyn'):
                return None
            if t == 'change_to_some_shape':
                bid = T.new('looks_switchcostumeto')
                v = E(0)
                T.menu(bid, 'COSTUME', 'looks_costume', 'COSTUME',
                       T.costumes[0]['name'] if T.costumes else '', dyn=v)
            else:
                if p(0) == 'prev':
                    bid = T.new('looks_switchcostumeto')
                    cn = T.new('looks_costumenumbername', {'NUMBER_NAME': ['number', None]})
                    v = self.sub(('blk', cn), lit(1))
                    m = self.add(self.op('operator_mod', self.add(v, lit(len(T.costumes) - 1)),
                                         lit(len(T.costumes))), lit(1))
                    T.menu(bid, 'COSTUME', 'looks_costume', 'COSTUME', T.costumes[0]['name'], dyn=m)
                else:
                    bid = T.new('looks_nextcostume')
            cd = T.new('looks_costumenumbername', {'NUMBER_NAME': ['number', None]})
            it = T.new('data_itemoflist', {'LIST': list(T.list_by_name['_cdl'])})
            T.inp(it, 'INDEX', ('blk', cd), 'num')
            return [bid, self.setv(self.var('_cd'), ('blk', it))]
        if t in ('set_scale_size', 'change_scale_size'):
            cdv = self.var('_cd')
            if t == 'set_scale_size':
                es = E(0)
            else:
                cur = self.div(self.mul(self.exact_size(), cdv), lit(100))
                es = self.add(cur, E(0))
            # Entry never goes below size 1: max(1, es) = (es + 1 + |es - 1|) / 2
            a = self.temp()
            pre.append(self.setv(a, es))
            es = self.div(self.add(self.add(a, lit(1)), self.mathop('abs', self.sub(a, lit(1)))), lit(2))
            v = self.div(self.mul(es, lit(100)), cdv)
            b2 = self.temp()
            pre.append(self.setv(b2, v))
            bid = T.new('looks_setsizeto')
            T.inp(bid, 'SIZE', b2, 'num')
            return [bid, self.setv(self.var('_szp'), b2)]
        if t in ('add_effect_amount', 'change_effect_amount'):
            eff = {'transparency': 'GHOST', 'brightness': 'BRIGHTNESS', 'color': 'COLOR'}.get(p(0))
            if not eff:
                self.C.w('effect not mapped', p(0))
                return None
            v = E(1)
            if eff == 'COLOR':
                v = self.mul(v, lit(2))
            if T.painted or T.mode == 'dyn':
                vr = self.var({'GHOST': '_ghost', 'BRIGHTNESS': '_bright', 'COLOR': '_color'}[eff])
                upd = self.chv(vr, v) if t == 'add_effect_amount' else self.setv(vr, v)
                real = T.new('looks_seteffectto', {'EFFECT': [eff, None]})
                T.inp(real, 'VALUE', vr, 'num')
                if eff != 'GHOST':
                    return [upd, self.if_(self.eq(self.var('_isclone'), lit(1)), [real])]
                return [upd, self.if_(self.eq(self.var('_isclone'), lit(1)), [real], [self.hidden_ghost(vr)])]
            bid = T.new('looks_changeeffectby' if t == 'add_effect_amount' else 'looks_seteffectto',
                        {'EFFECT': [eff, None]})
            T.inp(bid, 'CHANGE' if t == 'add_effect_amount' else 'VALUE', v, 'num')
            return bid
        if t == 'erase_all_effects':
            if T.painted or T.mode == 'dyn':
                ids = [self.setv(self.var(n_), lit(0)) for n_ in ('_ghost', '_bright', '_color')]
                ids.append(self.if_(self.eq(self.var('_isclone'), lit(1)), [], [self.hidden_ghost(self.var('_ghost'))]))
                ids.append(self.if_(self.eq(self.var('_isclone'), lit(1)), [T.new('looks_cleargraphiceffects')]))
                return ids
            return T.new('looks_cleargraphiceffects')
        if t == 'change_object_index':
            d = p(0)
            if d in ('FRONT', 'BACK'):
                return T.new('looks_gotofrontback', {'FRONT_BACK': [d.lower(), None]})
            bid = T.new('looks_goforwardbackwardlayers',
                        {'FORWARD_BACKWARD': ['forward' if d == 'FORWARD' else 'backward', None]})
            T.inp(bid, 'NUM', lit(1), 'num')
            return bid
        if t in ('dialog_time', 'dialog'):
            kind = p(2) if t == 'dialog_time' else p(1)
            if t == 'dialog_time':
                bid = T.new('looks_thinkforsecs' if kind == 'think' else 'looks_sayforsecs')
                T.inp(bid, 'MESSAGE', E(0))
                T.inp(bid, 'SECS', E(1), 'num')
            else:
                bid = T.new('looks_think' if kind == 'think' else 'looks_say')
                T.inp(bid, 'MESSAGE', E(0))
            return bid
        if t == 'remove_dialog':
            bid = T.new('looks_say')
            T.inp(bid, 'MESSAGE', lit(''))
            return bid
        # text boxes
        if t.startswith('text_'):
            return self.text_stmt(n, pre)
        # sound
        if t in ('sound_something_with_block', 'sound_something_wait_with_block',
                 'sound_something_second_with_block', 'sound_something_second_wait_with_block',
                 'play_bgm'):
            bid = T.new('sound_playuntildone' if 'wait' in t else 'sound_play')
            v = self.sound_val(p(0), pre)
            if v is None:
                return None
            T.menu(bid, 'SOUND_MENU', 'sound_sounds_menu', 'SOUND_MENU',
                   T.sounds[0]['name'] if T.sounds else '', dyn=v)
            return bid
        if t == 'sound_from_to':
            sv = p(0)
            if isinstance(sv, dict) and sv.get('type') == 'get_sounds':
                sid = (sv.get('params') or [None])[0]
                rec = self.sound_record(sid)
                if rec is None:
                    return None
                name, snd = rec
                self.C.music_sounds.setdefault(name, snd)
                return self.setv(self.gvar('_mw'), lit(name))
            self.C.w('sound_from_to with a computed sound', '')
            return None
        if t == 'sound_silent_all':
            if p(0) == 'thisOnly' and self.uses_music():
                return self.setv(self.gvar('_mw'), lit(''))
            return [T.new('sound_stopallsounds'), self.setv(self.gvar('_mw'), lit('')),
                    self.setv(self.gvar('_mcur'), lit(''))]
        if t == 'stop_bgm':
            return T.new('sound_stopallsounds')
        if t == 'read_text':
            self.C.uses_tts = True
            return [self.setv(self.gvar('_tts'), E(0)), self.bcast('_tts')]
        # sensing / misc
        if t == 'ask_and_wait':
            bid = T.new('sensing_askandwait')
            T.inp(bid, 'QUESTION', E(0))
            return bid
        if t == 'choose_project_timer_action':
            return self.timer_action(p(1))
        if t in ('set_visible_answer', 'set_visible_project_timer', 'set_visible_speech_to_text',
                 'speech_to_text_convert'):
            return None
        if t == 'media_pipe_video_screen':
            self.C.uses_video = True
            bid = T.new('videoSensing_videoToggle')
            T.menu(bid, 'VIDEO_STATE', 'videoSensing_menu_VIDEO_STATE', 'VIDEO_STATE',
                   'on' if p(0) == 'on' else 'off')
            return bid
        if t.startswith('func_'):
            return self.call_func(n, pre)
        self.C.w('statement not converted', t)
        return None

    def touched(self, bid):
        return bid

    def uses_music(self):
        found = []
        walk(blocks_of(self.obj['script']), lambda b: found.append(1) if b['type'] == 'sound_from_to' else None)
        return bool(found)

    def timer_action(self, a):
        tm = ('blk', self.T.new('sensing_timer'))
        trun, tb, tfz = self.gvar('_trun'), self.gvar('_tb'), self.gvar('_tfz')
        if a == 'START':
            return self.if_(self.eq(trun, lit(0)), [self.setv(tb, self.sub(tm, tfz)), self.setv(trun, lit(1))])
        if a == 'STOP':
            tm2 = ('blk', self.T.new('sensing_timer'))
            return self.if_(self.eq(trun, lit(1)), [self.setv(tfz, self.sub(tm2, tb)), self.setv(trun, lit(0))])
        if a == 'RESET':
            return [self.setv(tb, tm), self.setv(tfz, lit(0))]
        return None

    def timer_value(self):
        trun, tb, tfz = self.gvar('_trun'), self.gvar('_tb'), self.gvar('_tfz')
        tm = ('blk', self.T.new('sensing_timer'))
        run = self.mul(trun, self.sub(tm, tb))
        stp = self.mul(self.sub(lit(1), self.gvar('_trun')), tfz)
        # Entry's timer is whole milliseconds / 1000; round off float noise
        ms = self.T.new('operator_round')
        self.T.inp(ms, 'NUM', self.mul(self.add(run, stp), lit(1000)), 'num')
        return self.div(('blk', ms), lit(1000))

    def loopvar(self):
        self.C.loop_n += 1
        return self.var('_c%d' % self.C.loop_n, '')

    def relower(self, cond_node, cv):
        pre = []
        c = self.cond(cond_node, pre)
        return pre + [self.setv(cv, c)]

    def contains(self, nodes, types, stop_at_loops=True):
        found = []

        def rec(ns):
            for n in ns or []:
                if not isinstance(n, dict):
                    continue
                if n.get('type') in types:
                    found.append(n)
                if stop_at_loops and n.get('type') in ('repeat_basic', 'repeat_inf', 'repeat_while_true'):
                    continue
                for s in n.get('statements') or []:
                    rec(s)
        rec(nodes)
        return bool(found)

    def loop(self, n, pre):
        T = self.T
        t = n['type']
        stm = (n.get('statements') or [[]])
        body_nodes = stm[0] if stm else []
        has_break = self.contains(body_nodes, ('stop_repeat',))
        has_cont = self.contains(body_nodes, ('continue_repeat',))
        args = list(self.fparams.values())
        argnames = [a for a, k in args]
        kinds = [k for a, k in args]

        def arg_vals():
            return [('blk', T.new('argument_reporter_string_number' if k == 's' else 'argument_reporter_boolean',
                                  {'VALUE': [a, None]})) for a, k in args]
        # body (with continue support)
        if has_cont:
            self.loopcount += 1
            pc = '_body%d' % self.loopcount + ''.join(' %s' if k == 's' else ' %b' for k in kinds)
            T.declare_proc(pc, argnames, False, kinds)
            body_ids = self.SL(body_nodes)
            T.define_proc(pc, argnames, body_ids, False, kinds)
            body = [T.call(pc, arg_vals())]
        else:
            body = self.SL(body_nodes)
        lpre = []
        if t == 'repeat_basic':
            r = T.new('control_repeat')
            T.inp(r, 'TIMES', self.E(self.P(n, 0), lpre), 'num')
            T.substack(r, 'SUBSTACK', body)
            loop_ids = lpre + [r]
        elif t == 'repeat_inf':
            r = T.new('control_forever')
            T.substack(r, 'SUBSTACK', body)
            loop_ids = [r]
        else:
            mode = self.P(n, 1)
            cpre = []
            c = self.cond(self.P(n, 0), cpre)
            if mode == 'while':
                c = self.not_(c)
            r = T.new('control_repeat_until')
            if not cpre:
                T.inp(r, 'CONDITION', c, 'bool')
                T.substack(r, 'SUBSTACK', body)
                loop_ids = [r]
            else:
                cv = self.loopvar()
                again = []
                c2 = self.cond(self.P(n, 0), again)
                if mode == 'while':
                    c2 = self.not_(c2)
                T.inp(r, 'CONDITION', self.eq(cv, lit('true')), 'bool')
                T.substack(r, 'SUBSTACK', body + again + [self.setv(cv, c2)])
                loop_ids = cpre + [self.setv(cv, c), r]
        if has_break:
            self.loopcount += 1
            pc = '_loop%d' % self.loopcount + ''.join(' %s' if k == 's' else ' %b' for k in kinds)
            T.declare_proc(pc, argnames, False, kinds)
            T.define_proc(pc, argnames, loop_ids, False, kinds)
            return T.call(pc, arg_vals())
        return loop_ids

    # ---- text box statements ---------------------------------------------------
    def text_stmt(self, n, pre):
        T = self.T
        t = n['type']
        mode = T.mode
        if mode is None or mode == 'static':
            return None
        p0 = self.P(n, 0)
        if mode == 'enum':
            if t == 'text_write':
                txt = self.C.tl.text(str(p0['params'][0]))
                ti = T.enum_texts.index(txt)
                ids = [self.setv(self.var('_ti'), lit(ti))]
            elif t == 'text_color':
                ids = [self.setv(self.var('_col'), lit(str(p0).lower()))]
            elif t == 'text_change_font_color':
                ids = [self.setv(self.var('_col'), lit(str(p0['params'][0]).lower()))]
            else:
                return None
            sc = T.new('looks_switchcostumeto')
            nm = self.join(self.join(self.var('_ti'), lit('|')), self.var('_col'))
            T.menu(sc, 'COSTUME', 'looks_costume', 'COSTUME', T.costumes[0]['name'], dyn=nm)
            cd = T.new('looks_costumenumbername', {'NUMBER_NAME': ['number', None]})
            it = T.new('data_itemoflist', {'LIST': list(T.list_by_name['_cdl'])})
            T.inp(it, 'INDEX', ('blk', cd), 'num')
            return ids + [sc, self.setv(self.var('_cd'), ('blk', it))]
        # dynamic
        txt = self.var('_txt')
        if t == 'text_write':
            return self.setv(txt, self.E(p0, pre))
        if t == 'text_append':
            return self.setv(txt, self.join(self.var('_txt'), self.E(p0, pre)))
        if t == 'text_prepend':
            return self.setv(txt, self.join(self.E(p0, pre), self.var('_txt')))
        if t in ('text_color', 'text_change_font_color'):
            v = lit(str(p0).lower()) if t == 'text_color' else self.E(p0, pre)
            return [self.setv(self.var('_col'), v)] + self.setcol_ids()
        if t == 'text_change_bg_color':
            return self.setv(self.var('_bg'), self.E(p0, pre))
        self.C.w('text block not converted', t)
        return None

    def setcol_ids(self):
        """if-chain mapping known colors to glyph set and effects."""
        T = self.T
        ids = []
        for c in sorted(T.dyn_colors):
            st, ce, cb = color_params(c)
            ids.append(self.if_(self.eq(self.var('_col'), lit(c)),
                                [self.setv(self.var('_cset'), lit(st)),
                                 self.setv(self.var('_ceff'), lit(ce)),
                                 self.setv(self.var('_cbr'), lit(cb))]))
        return ids

    # ---- conditions & expressions ---------------------------------------------
    def cond(self, node, pre):
        v = self.E(node, pre)
        if v[0] == 'bool':
            return v
        if v[0] == 'lit':
            return self.not_(None) if v[1].lower() not in ('false', '0', '') else \
                self.and_(None, None)
        return self.eq(v, lit('true'))

    def var_ref(self, vid):
        return self.C.var_ref(self.T, vid)

    def sound_record(self, sid):
        o = self.obj
        for snd in o['sprite'].get('sounds') or []:
            if snd['id'] == sid:
                nm = self.T.sound_name.get(sid)
                if nm:
                    rec = [s for s in self.T.sounds if s['name'] == nm][0]
                    return nm, rec
        # a sound of another object: copy it in
        for oo in self.C.objects:
            for snd in oo['sprite'].get('sounds') or []:
                if snd['id'] == sid:
                    rec = self.C.sound_asset(snd)
                    if not rec:
                        return None
                    rec['name'] = uniq(self.C.tl.name(snd.get('name') or 'sound'),
                                       set(s['name'] for s in self.T.sounds))
                    self.T.sounds.append(rec)
                    self.T.sound_name[sid] = rec['name']
                    return rec['name'], rec
        self.C.w('unknown sound', sid)
        return None

    def sound_val(self, node, pre):
        if isinstance(node, dict) and node.get('type') == 'get_sounds':
            r = self.sound_record((node.get('params') or [None])[0])
            return lit(r[0]) if r else None
        return self.E(node, pre)

    def numeric_kind(self, node):
        """'n' surely numeric, 's' surely text, None unknown."""
        if not isinstance(node, dict):
            if isinstance(node, (int, float)):
                return 'n'
            return None
        t = node.get('type')
        if t == 'text':
            v = (node.get('params') or [''])[0]
            return 'n' if sb3.is_numeric_text(str(v)) else 's'
        if t in NUMERIC_TYPES:
            return 'n'
        if t == 'calc_basic':
            ps = node.get('params') or []
            if len(ps) > 1 and ps[1] != 'PLUS':
                return 'n'
            return None
        if t == 'coordinate_object':
            prop = (node.get('params') or [None] * 4)[3]
            return 's' if prop == 'picture_name' else 'n'
        if t in STRING_TYPES:
            return 's'
        return None

    def E(self, node, pre):
        T = self.T
        if node is None:
            return lit('')
        if not isinstance(node, dict):
            return lit(node)
        t = node.get('type')
        ps = node.get('params') or []
        p = lambda i: ps[i] if i < len(ps) else None  # noqa: E731
        E = lambda i: self.E(p(i), pre)  # noqa: E731
        if t in ('text', 'number', 'angle'):
            v = p(0)
            return lit(self.C.tl.text(v) if isinstance(v, str) else v)
        if t == 'text_color':
            return lit(str(p(0)).lower())
        if t == 'True':
            return self.not_(None)
        if t == 'False':
            return self.and_(None, None)
        if t == 'get_variable':
            return ('var',) + self.var_ref(p(0))
        if t.startswith('stringParam_') or t.startswith('booleanParam_'):
            info = self.fparams.get(t)
            if not info:
                self.C.w('parameter outside its function', t)
                return lit('')
            a, k = info
            bid = T.new('argument_reporter_string_number' if k == 's' else 'argument_reporter_boolean',
                        {'VALUE': [a, None]})
            return ('blk', bid) if k == 's' else ('bool', bid)
        if t == 'calc_basic':
            a, b_ = E(0), E(2)
            o = p(1)
            if o == 'MINUS':
                return self.sub(a, b_)
            if o == 'MULTI':
                return self.mul(a, b_)
            if o == 'DIVIDE':
                return self.div(a, b_)
            ka, kb = self.numeric_kind(p(0)), self.numeric_kind(p(2))
            if ka == 'n' and kb == 'n':
                return self.add(a, b_)
            if ka == 's' or kb == 's':
                return self.join(a, b_)
            ta, tb_, tr_ = self.temp(), self.temp(), self.temp()
            isnum = lambda x: self.eq(x, self.add(x, lit(0)))  # noqa: E731
            pre += [self.setv(ta, a), self.setv(tb_, b_),
                    self.if_(self.and_(isnum(ta), isnum(tb_)),
                             [self.setv(tr_, self.add(ta, tb_))], [self.setv(tr_, self.join(ta, tb_))])]
            return tr_
        if t == 'calc_operation':
            a = E(1)
            o = p(3)
            if o in ('floor', 'abs', 'sqrt', 'ln', 'log'):
                return self.mathop({'floor': 'floor', 'abs': 'abs', 'sqrt': 'sqrt', 'ln': 'ln', 'log': 'log'}[o], a)
            if o in ('ceil',):
                return self.mathop('ceiling', a)
            if o == 'round':
                bid = T.new('operator_round')
                T.inp(bid, 'NUM', a, 'num')
                return ('blk', bid)
            if o == 'root':
                return self.mathop('sqrt', a)
            if o == 'square':
                tv = self.temp()
                pre.append(self.setv(tv, a))
                return self.mul(tv, tv)
            if o in ('sin', 'cos', 'tan', 'asin', 'acos', 'atan'):
                return self.mathop(o, a)
            if o == 'unnatural':
                return self.sub(a, self.mathop('floor', a))
            self.C.w('math op not mapped', o)
            return a
        if t == 'calc_rand':
            bid = T.new('operator_random')
            T.inp(bid, 'FROM', E(1), 'num')
            T.inp(bid, 'TO', E(3), 'num')
            return ('blk', bid)
        if t == 'quotient_and_mod':
            a, b_ = E(1), E(3)
            if p(5) == 'MOD':
                return self.op('operator_mod', a, b_)
            return self.mathop('floor', self.div(a, b_))
        if t == 'boolean_basic_operator':
            a, b_ = E(0), E(2)
            o = p(1)
            if o == 'EQUAL':
                return self.eq(a, b_)
            if o == 'NOT_EQUAL':
                return self.not_(self.eq(a, b_))
            if o == 'GREATER':
                return self.op('operator_gt', a, b_)
            if o == 'LESS':
                return self.op('operator_lt', a, b_)
            if o == 'GREATER_OR_EQUAL':
                return self.not_(self.op('operator_lt', a, b_))
            if o == 'LESS_OR_EQUAL':
                return self.not_(self.op('operator_gt', a, b_))
            self.C.w('comparison not mapped', o)
            return self.eq(a, b_)
        if t == 'boolean_and_or':
            a = self.cond(p(0), pre)
            b_ = self.cond(p(2), pre)
            return self.and_(a, b_, 'operator_and' if p(1) == 'AND' else 'operator_or')
        if t == 'boolean_not':
            return self.not_(self.cond(p(1), pre))
        if t == 'combine_something':
            return self.join(E(1), E(3))
        if t == 'char_at':
            bid = T.new('operator_letter_of')
            T.inp(bid, 'LETTER', E(3), 'num')
            T.inp(bid, 'STRING', E(1))
            return ('blk', bid)
        if t == 'length_of_string':
            bid = T.new('operator_length')
            T.inp(bid, 'STRING', E(1))
            return ('blk', bid)
        if t == 'substring':
            return self.helper('_substr %s %s %s', [E(1), E(3), E(5)], pre)
        if t == 'replace_string':
            return self.helper('_replace %s %s %s', [E(1), E(3), E(5)], pre)
        if t == 'index_of_string':
            return self.helper('_indexof %s %s', [E(1), E(3)], pre)
        if t == 'count_match_string':
            return self.helper('_count %s %s', [E(0), E(2)], pre)
        if t == 'change_string_case':
            return self.helper('_upper %s' if p(3) == 'toUpperCase' else '_lower %s', [E(1)], pre)
        if t == 'is_type':
            v = E(0)
            tv = self.temp()
            pre.append(self.setv(tv, v))
            isnum = self.eq(tv, self.add(tv, lit(0)))
            k = p(2)
            if k == 'number':
                return isnum
            if k in ('en', 'ko'):
                self.C.w('is_type language check approximated', k)
                return self.not_(isnum)
            return isnum
        if t == 'get_project_timer_value':
            return self.timer_value()
        if t == 'get_date':
            m = {'YEAR': 'YEAR', 'MONTH': 'MONTH', 'DAY': 'DATE', 'HOUR': 'HOUR', 'MINUTE': 'MINUTE',
                 'SECOND': 'SECOND', 'DAY_OF_WEEK': 'DAYOFWEEK'}.get(p(1), 'YEAR')
            bid = T.new('sensing_current', {'CURRENTMENU': [m, None]})
            return ('blk', bid)
        if t == 'coordinate_mouse':
            return ('blk', T.new('sensing_mousex' if p(1) == 'x' else 'sensing_mousey'))
        if t == 'coordinate_object':
            return self.coord(p(1), p(3), pre)
        if t == 'get_nickname':
            return ('blk', T.new('sensing_username'))
        if t == 'get_canvas_input_value':
            return ('blk', T.new('sensing_answer'))
        if t == 'value_of_index_from_list':
            ref = self.var_ref(p(1))
            bid = T.new('data_itemoflist', {'LIST': [ref[0], ref[1]]})
            T.inp(bid, 'INDEX', E(3), 'num')
            return ('blk', bid)
        if t == 'length_of_list':
            ref = self.var_ref(p(1))
            return ('blk', T.new('data_lengthoflist', {'LIST': [ref[0], ref[1]]}))
        if t == 'is_included_in_list':
            ref = self.var_ref(p(1))
            bid = T.new('data_listcontainsitem', {'LIST': [ref[0], ref[1]]})
            T.inp(bid, 'ITEM', E(3))
            return ('bool', bid)
        if t == 'get_pictures':
            pid = p(0)
            nm = self.T.pic_name.get(pid)
            if nm is None:
                for oo in self.C.objects:
                    for pic in oo['sprite']['pictures']:
                        if pic.get('id') == pid:
                            nm = self.C.tl.name(pic.get('name'))
                self.C.w('picture of another object', str(pid))
            return lit(nm or '')
        if t == 'get_sounds':
            r = self.sound_record(p(0))
            return lit(r[0] if r else '')
        if t == 'is_clicked':
            return ('bool', T.new('sensing_mousedown'))
        if t == 'is_object_clicked':
            tm = T.new('sensing_touchingobject')
            T.menu(tm, 'TOUCHINGOBJECTMENU', 'sensing_touchingobjectmenu', 'TOUCHINGOBJECTMENU', '_mouse_')
            return self.and_(('bool', T.new('sensing_mousedown')), ('bool', tm))
        if t == 'is_press_some_key':
            k = keyname(p(0))
            if not k:
                self.C.w('key not available in Scratch', str(p(0)))
                return self.and_(None, None)
            bid = T.new('sensing_keypressed')
            T.menu(bid, 'KEY_OPTION', 'sensing_keyoptions', 'KEY_OPTION', k)
            return ('bool', bid)
        if t == 'reach_something':
            tgt = p(1)
            bid = T.new('sensing_touchingobject')
            if tgt == 'mouse':
                v = '_mouse_'
            elif isinstance(tgt, str) and tgt.startswith('edge'):
                v = '_edge_'
            else:
                v = self.C.sprite_name.get(tgt, '_mouse_')
            T.menu(bid, 'TOUCHINGOBJECTMENU', 'sensing_touchingobjectmenu', 'TOUCHINGOBJECTMENU', v)
            return ('bool', bid)
        if t == 'is_current_device_type':
            return self.not_(None) if p(0) == 'desktop' else self.and_(None, None)
        if t in ('speech_to_text_get_value',):
            return lit('')
        if t in ('get_city_weather_data', 'get_current_city_weather_data', 'get_day_weather_data',
                 'get_korea_area_code'):
            self.C.w('weather data has no Scratch source (shows "-")', t)
            return lit('-')
        if t in ('check_city_weather', 'check_city_finedust', 'check_weather'):
            return self.and_(None, None)
        if t.startswith('func_'):
            self.call_func(node, pre, as_value=True)
            tv = self.temp()
            pre.append(self.setv(tv, self.var('_ret')))
            return tv
        self.C.w('reporter not converted', t)
        return lit('')

    def coord(self, target, prop, pre):
        T = self.T
        if target in ('self', None) or target == self.obj['id']:
            if prop == 'x':
                return ('blk', T.new('motion_xposition'))
            if prop == 'y':
                return ('blk', T.new('motion_yposition'))
            if prop == 'rotation':
                return self.op('operator_mod', self.sub(('blk', T.new('motion_direction')), lit(90)), lit(360))
            if prop == 'direction':
                return self.var('_dir')
            if prop == 'size':
                return self.round1(self.div(self.mul(self.exact_size(), self.var('_cd')), lit(100)))
            if prop == 'picture_index':
                return ('blk', T.new('looks_costumenumbername', {'NUMBER_NAME': ['number', None]}))
            if prop == 'picture_name':
                return ('blk', T.new('looks_costumenumbername', {'NUMBER_NAME': ['name', None]}))
            self.C.w('object property not mapped', prop)
            return lit(0)
        name = self.C.sprite_name.get(target)
        if not name:
            return lit(0)

        def of(property_):
            bid = T.new('sensing_of', {'PROPERTY': [property_, None]})
            T.menu(bid, 'OBJECT', 'sensing_of_object_menu', 'OBJECT', name)
            return ('blk', bid)
        if prop == 'x':
            return of('x position')
        if prop == 'y':
            return of('y position')
        if prop == 'rotation':
            return self.op('operator_mod', self.sub(of('direction'), lit(90)), lit(360))
        if prop == 'direction':
            return of('_dir')
        if prop == 'size':
            return self.round1(self.div(self.mul(of('size'), of('_cd')), lit(100)))
        if prop == 'picture_index':
            return of('costume #')
        if prop == 'picture_name':
            return of('costume name')
        return lit(0)

    def call_func(self, node, pre, as_value=False):
        fid = node['type'][5:]
        if fid not in self.func_code:
            self.C.w('unknown function', fid)
            return None
        proccode, params, argnames, kinds, head = self.func_code[fid]
        ps = node.get('params') or []
        vals = []
        for i, k in enumerate(kinds):
            v = self.E(ps[i] if i < len(ps) else None, pre)
            vals.append(v)
        c = self.T.call(proccode, vals)
        if as_value:
            pre.append(c)
            return None
        return c

    # ---- helper procedures -------------------------------------------------------
    def helper(self, proccode, args, pre):
        self.ensure_helper(proccode)
        pre.append(self.T.call(proccode, args))
        tv = self.temp()
        pre.append(self.setv(tv, self.var('_r')))
        return tv

    def ensure_helper(self, proccode):
        if proccode in self.helpers:
            return
        self.helpers.add(proccode)
        T = self.T
        names = {'_substr %s %s %s': ['s', 'a', 'b'], '_replace %s %s %s': ['s', 'find', 'with'],
                 '_indexof %s %s': ['s', 'find'], '_count %s %s': ['s', 'find'],
                 '_lower %s': ['s'], '_upper %s': ['s']}[proccode]
        T.declare_proc(proccode, names, True)

        def arg(n):
            return ('blk', T.new('argument_reporter_string_number', {'VALUE': [n, None]}))
        r = self.var('_r', '')
        i = self.var('_hi', 0)
        j = self.var('_hj', 0)
        k = self.var('_hk', 0)
        ok = self.var('_hok', 0)

        def length(v):
            bid = T.new('operator_length')
            T.inp(bid, 'STRING', v)
            return ('blk', bid)

        def letter(idx, s):
            bid = T.new('operator_letter_of')
            T.inp(bid, 'LETTER', idx, 'num')
            T.inp(bid, 'STRING', s)
            return ('blk', bid)

        def repeat(times, ids):
            bid = T.new('control_repeat')
            T.inp(bid, 'TIMES', times, 'num')
            T.substack(bid, 'SUBSTACK', ids)
            return bid

        def until(cond, ids):
            bid = T.new('control_repeat_until')
            T.inp(bid, 'CONDITION', cond, 'bool')
            T.substack(bid, 'SUBSTACK', ids)
            return bid

        def match_at():
            # sets _hok to 1 when find occurs at position _hi of s
            return [self.setv(ok, lit(1)), self.setv(k, lit(1)),
                    until(self.or_(self.op('operator_gt', k, length(arg('find'))), self.eq(ok, lit(0))),
                          [self.if_(self.not_(self.eq(letter(self.sub(self.add(i, k), lit(1)), arg('s')),
                                                      letter(k, arg('find')))),
                                    [self.setv(ok, lit(0))]),
                           self.chv(k, lit(1))])]
        body = []
        if proccode == '_substr %s %s %s':
            a = self.var('_ha', 0)
            b2 = self.var('_hb', 0)
            body = [self.setv(a, self.mathop('floor', arg('a'))), self.setv(b2, self.mathop('floor', arg('b'))),
                    self.if_(self.op('operator_gt', a, b2),
                             [self.setv(k, a), self.setv(a, b2), self.setv(b2, k)]),
                    self.if_(self.op('operator_lt', a, lit(1)), [self.setv(a, lit(1))]),
                    self.setv(r, lit('')), self.setv(i, a),
                    until(self.or_(self.op('operator_gt', i, b2), self.op('operator_gt', i, length(arg('s')))),
                          [self.setv(r, self.join(r, letter(i, arg('s')))), self.chv(i, lit(1))])]
        elif proccode == '_replace %s %s %s':
            body = [self.setv(r, lit('')),
                    self.if_(self.eq(length(arg('find')), lit(0)), [self.setv(r, arg('s')), self.stop('this script')]),
                    self.setv(i, lit(1)),
                    until(self.op('operator_gt', i, length(arg('s'))),
                          match_at() +
                          [self.if_(self.eq(ok, lit(1)),
                                    [self.setv(r, self.join(r, arg('with'))),
                                     self.chv(i, length(arg('find')))],
                                    [self.setv(r, self.join(r, letter(i, arg('s')))), self.chv(i, lit(1))])])]
        elif proccode == '_indexof %s %s':
            body = [self.setv(r, lit(0)), self.setv(i, lit(1)),
                    until(self.op('operator_gt', self.add(i, self.sub(length(arg('find')), lit(1))),
                                  length(arg('s'))),
                          match_at() + [self.if_(self.eq(ok, lit(1)), [self.setv(r, i), self.stop('this script')]),
                                        self.chv(i, lit(1))])]
        elif proccode == '_count %s %s':
            body = [self.setv(r, lit(0)), self.setv(i, lit(1)),
                    self.if_(self.eq(length(arg('find')), lit(0)), [self.stop('this script')]),
                    until(self.op('operator_gt', self.add(i, self.sub(length(arg('find')), lit(1))),
                                  length(arg('s'))),
                          match_at() + [self.if_(self.eq(ok, lit(1)),
                                                 [self.chv(r, lit(1)), self.chv(i, length(arg('find')))],
                                                 [self.chv(i, lit(1))])])]
        elif proccode in ('_lower %s', '_upper %s'):
            abc = self.C.stage.list_by_name['_abc']
            ch = self.var('_hc', '')
            idx = T.new('data_itemnumoflist', {'LIST': list(abc)})
            T.inp(idx, 'ITEM', ch)
            item = T.new('data_itemoflist', {'LIST': list(abc)})
            T.inp(item, 'INDEX', k, 'num')
            out = ('blk', item)
            if proccode == '_upper %s':
                upper = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
                out = letter(k, lit(upper))
            body = [self.setv(r, lit('')), self.setv(i, lit(1)),
                    repeat(length(arg('s')),
                           [self.setv(ch, letter(i, arg('s'))),
                            self.setv(k, ('blk', idx)),
                            self.if_(self.eq(k, lit(0)), [self.setv(r, self.join(r, ch))],
                                     [self.setv(r, self.join(r, out))]),
                            self.chv(i, lit(1))])]
        T.define_proc(proccode, names, body, True)

    def or_(self, a, b_):
        return self.and_(a, b_, 'operator_or')


# --------------------------------------------------------------------------
# pen compositor scripts
# --------------------------------------------------------------------------

class PenScripts(SpriteCompiler):
    def __init__(self, conv, T):
        super().__init__(conv, T, {'script': '[]', 'id': '_pen', 'sprite': {'sounds': []}})

    def of(self, prop, who):
        bid = self.T.new('sensing_of', {'PROPERTY': [prop, None]})
        self.T.menu(bid, 'OBJECT', 'sensing_of_object_menu', 'OBJECT', '_stage_', dyn=who)
        return ('blk', bid)

    def build(self):
        T = self.T
        C = self.C
        arg = lambda n: ('blk', T.new('argument_reporter_string_number', {'VALUE': [n, None]}))  # noqa: E731
        # draw sprite
        T.declare_proc('_ds %s %s %s', ['who', 'key', 'style'], True)
        style_if = []
        for st in ('all around', 'left-right', "don't rotate"):
            style_if.append(self.if_(self.eq(arg('style'), lit(st)),
                                     [T.new('motion_setrotationstyle', {'STYLE': [st, None]})]))
        g = T.new('motion_gotoxy')
        T.inp(g, 'X', self.of('x position', arg('who')), 'num')
        T.inp(g, 'Y', self.of('y position', arg('who')), 'num')
        pdir = T.new('motion_pointindirection')
        T.inp(pdir, 'DIRECTION', self.of('direction', arg('who')), 'num')
        sc = T.new('looks_switchcostumeto')
        T.menu(sc, 'COSTUME', 'looks_costume', 'COSTUME', '_blank',
               dyn=self.join(self.join(arg('key'), lit('|')), self.of('costume name', arg('who'))))
        sz = T.new('looks_setsizeto')
        T.inp(sz, 'SIZE', self.of('size', arg('who')), 'num')
        effs = []
        for eff, v in (('GHOST', '_ghost'), ('BRIGHTNESS', '_bright'), ('COLOR', '_color')):
            b = T.new('looks_seteffectto', {'EFFECT': [eff, None]})
            T.inp(b, 'VALUE', self.of(v, arg('who')), 'num')
            effs.append(b)
        body = [self.if_(self.eq(self.of('_vis', arg('who')), lit(1)),
                         style_if + [g, pdir, sc, sz] + effs + [T.new('pen_stamp')])]
        T.define_proc('_ds %s %s %s', ['who', 'key', 'style'], body, True)
        self.build_text_proc()
        # per scene paint procedures, redrawn only when their inputs change
        sig = self.var('_sig', '')
        last = self.var('_last', '')
        scene_ifs = []
        paint_ifs = []
        for s in C.scenes:
            order = C.paint_order.get(s['id'])
            if not order:
                continue
            idx = C.scene_idx[s['id']]
            pc = '_paint%d' % idx
            sc_ = '_sig%d' % idx
            T.declare_proc(pc, [], True)
            T.declare_proc(sc_, [], True)
            ids = []
            sids = []
            for kind, oid in order:
                S = C.sprites[oid]
                who = lit(S.name)
                props = ['x position', 'y position', '_vis', 'size']
                if kind == 's':
                    ids.append(T.call('_ds %s %s %s', [who, lit(C.pen_key[oid]), lit(S.rotation_style)]))
                    props += ['direction', 'costume name', '_ghost', '_bright', '_color']
                else:
                    ids.append(T.call('_dt %s', [who]))
                    props += ['_txt', '_ceff', '_cbr', '_cset', '_ghost', '_bg']
                for pr in props:
                    sids.append(self.setv(sig, self.join(self.join(sig, lit('|')), self.of(pr, who))))
            T.define_proc(pc, [], ids, True)
            T.define_proc(sc_, [], sids, True)
            scene_ifs.append(self.if_(self.eq(self.gvar('_scene'), lit(idx)), [T.call(sc_, [])]))
            paint_ifs.append(self.if_(self.eq(self.gvar('_scene'), lit(idx)), [T.call(pc, [])]))
        h = T.new('event_whenflagclicked')
        fe = T.new('control_forever')
        loop = [self.setv(sig, lit('#'))] + scene_ifs + [
            self.setv(sig, self.join(sig, self.gvar('_scene'))),
            self.if_(self.not_(self.eq(sig, last)),
                     [T.new('pen_clear')] + paint_ifs + [self.setv(last, sig)])]
        T.substack(fe, 'SUBSTACK', loop)
        T.script(h, [T.new('looks_hide'), self.setv(last, lit('')), T.new('pen_clear'), fe])

    def build_text_proc(self):
        T = self.T
        arg = lambda n: ('blk', T.new('argument_reporter_string_number', {'VALUE': [n, None]}))  # noqa: E731
        who = lambda: arg('who')  # noqa: E731
        V = lambda n: self.var(n, 0)  # noqa: E731
        L = T.add_list('_L', [])
        LW = T.add_list('_LW', [])
        GW = T.list_by_name['_gw']

        def length(v):
            bid = T.new('operator_length')
            T.inp(bid, 'STRING', v)
            return ('blk', bid)

        def letter(idx, s):
            bid = T.new('operator_letter_of')
            T.inp(bid, 'LETTER', idx, 'num')
            T.inp(bid, 'STRING', s)
            return ('blk', bid)

        def addl(lst, v):
            bid = T.new('data_addtolist', {'LIST': list(lst)})
            T.inp(bid, 'ITEM', v)
            return bid

        def item(lst, idx):
            bid = T.new('data_itemoflist', {'LIST': list(lst)})
            T.inp(bid, 'INDEX', idx, 'num')
            return ('blk', bid)

        def repeat(times, ids):
            bid = T.new('control_repeat')
            T.inp(bid, 'TIMES', times, 'num')
            T.substack(bid, 'SUBSTACK', ids)
            return bid

        def costume(nm):
            sc = T.new('looks_switchcostumeto')
            T.menu(sc, 'COSTUME', 'looks_costume', 'COSTUME', '_blank', dyn=nm)
            return sc

        def glyph_width():
            cn = T.new('looks_costumenumbername', {'NUMBER_NAME': ['number', None]})
            return self.mul(item(GW, ('blk', cn)), V('fs'))

        def select_glyph(ch):
            return [costume(self.join(V('pre'), lit('?'))), costume(self.join(V('pre'), ch))]

        def goto(x, y):
            g = T.new('motion_gotoxy')
            T.inp(g, 'X', x, 'num')
            T.inp(g, 'Y', y, 'num')
            return g

        T.declare_proc('_dt %s', ['who'], True)

        def reset_line():
            return [self.setv(V(n_), lit('' if n_ in ('head', 'word') else 0))
                    for n_ in ('head', 'hw', 'sw', 'word', 'ww')]
        nl = '\n'
        body = [
            self.setv(V('sc'), self.div(self.of('size', who()), lit(100))),
            self.setv(V('fs'), self.mul(self.of('_fsz', who()), V('sc'))),
            self.setv(V('txt'), self.of('_txt', who())),
            self.setv(V('pre'), self.join(self.of('_fam', who()), self.of('_cset', who()))),
            self.setv(V('lb'), self.of('_lb', who())),
            self.setv(V('bw'), self.mul(self.of('_bw', who()), V('sc'))),
            T.new('data_deletealloflist', {'LIST': list(L)}),
            T.new('data_deletealloflist', {'LIST': list(LW)}),
            # line = head + word; head ends at the last space.  Wrap at that
            # space when the line overflows (Entry wraps per character, which
            # splits English words), or per character for a single long word.
            self.setv(V('head'), lit('')), self.setv(V('hw'), lit(0)), self.setv(V('sw'), lit(0)),
            self.setv(V('word'), lit('')), self.setv(V('ww'), lit(0)), self.setv(V('i'), lit(1)),
            repeat(length(V('txt')), [
                self.setv(V('ch'), letter(V('i'), V('txt'))),
                self.if_(self.eq(V('ch'), lit(nl)),
                         [addl(L, self.join(V('head'), V('word'))), addl(LW, self.add(V('hw'), V('ww')))] + reset_line(),
                         select_glyph(V('ch')) + [
                             self.setv(V('w'), glyph_width()),
                             self.if_(self.and_(self.and_(self.eq(V('lb'), lit(1)),
                                                          self.op('operator_gt', self.add(self.add(V('hw'), V('ww')), V('w')), V('bw'))),
                                                self.op('operator_gt', self.add(length(V('head')), length(V('word'))), lit(0))),
                                      [self.if_(self.eq(V('ch'), lit(' ')),
                                                [addl(L, self.join(V('head'), V('word'))), addl(LW, self.add(V('hw'), V('ww')))]
                                                + reset_line() + [self.setv(V('w'), lit(0))],
                                                [self.if_(self.op('operator_gt', length(V('head')), lit(0)),
                                                          [addl(L, V('head')), addl(LW, self.sub(V('hw'), V('sw'))),
                                                           self.setv(V('head'), lit('')), self.setv(V('hw'), lit(0))],
                                                          [addl(L, V('word')), addl(LW, V('ww')),
                                                           self.setv(V('word'), lit('')), self.setv(V('ww'), lit(0))])])]),
                             self.if_(self.op('operator_gt', V('w'), lit(0)), [
                                 self.if_(self.eq(V('ch'), lit(' ')),
                                          [self.setv(V('head'), self.join(self.join(V('head'), V('word')), lit(' '))),
                                           self.setv(V('hw'), self.add(self.add(V('hw'), V('ww')), V('w'))),
                                           self.setv(V('sw'), V('w')),
                                           self.setv(V('word'), lit('')), self.setv(V('ww'), lit(0))],
                                          [self.setv(V('word'), self.join(V('word'), V('ch'))),
                                           self.chv(V('ww'), V('w'))])])]),
                self.chv(V('i'), lit(1))]),
            addl(L, self.join(V('head'), V('word'))), addl(LW, self.add(V('hw'), V('ww'))),
            self.setv(V('lh'), self.mul(V('fs'), lit(tr.LINE))),
            self.setv(V('n'), ('blk', T.new('data_lengthoflist', {'LIST': list(L)}))),
            self.setv(V('maxw'), lit(0)), self.setv(V('i'), lit(1)),
            repeat(V('n'), [self.if_(self.op('operator_gt', item(LW, V('i')), V('maxw')),
                                     [self.setv(V('maxw'), item(LW, V('i')))]),
                            self.chv(V('i'), lit(1))]),
            self.setv(V('cx'), self.of('x position', who())),
            self.setv(V('cy'), self.of('y position', who())),
            self.if_(self.eq(V('lb'), lit(1)),
                     [self.setv(V('top'), self.add(V('cy'), self.div(self.mul(self.of('_bh', who()), V('sc')), lit(2)))),
                      self.setv(V('left'), self.sub(V('cx'), self.div(V('bw'), lit(2)))),
                      self.setv(V('boxw'), V('bw')),
                      self.setv(V('boxh'), self.mul(self.of('_bh', who()), V('sc')))],
                     [self.setv(V('top'), self.add(V('cy'), self.div(self.mul(V('n'), V('lh')), lit(2)))),
                      self.setv(V('left'), self.sub(V('cx'), self.div(V('maxw'), lit(2)))),
                      self.setv(V('boxw'), V('maxw')),
                      self.setv(V('boxh'), self.mul(V('n'), V('lh')))]),
        ]
        # background box
        pc = T.new('pen_setPenColorToColor')
        T.inp(pc, 'COLOR', self.of('_bg', who()), 'color')
        ps = T.new('pen_setPenSizeTo')
        T.inp(ps, 'SIZE', lit(2), 'num')
        body.append(self.if_(self.not_(self.eq(self.of('_bg', who()), lit('transparent'))), [
            pc, ps, T.new('pen_penUp'), self.setv(V('k'), lit(1)),
            repeat(self.mathop('ceiling', self.div(V('boxh'), lit(2))), [
                goto(self.add(V('left'), lit(1)), self.sub(self.sub(V('top'), V('k')), lit(0))),
                T.new('pen_penDown'),
                goto(self.sub(self.add(V('left'), V('boxw')), lit(1)), self.sub(V('top'), V('k'))),
                T.new('pen_penUp'), self.chv(V('k'), lit(2))])]))
        # glyph effects
        for eff, v in (('GHOST', '_ghost'), ('COLOR', '_ceff'), ('BRIGHTNESS', '_cbr')):
            b = T.new('looks_seteffectto', {'EFFECT': [eff, None]})
            T.inp(b, 'VALUE', self.of(v, who()), 'num')
            body.append(b)
        body += [T.new('motion_setrotationstyle', {'STYLE': ['all around', None]})]
        pd = T.new('motion_pointindirection')
        T.inp(pd, 'DIRECTION', lit(90), 'num')
        body.append(pd)
        sz = T.new('looks_setsizeto')
        T.inp(sz, 'SIZE', self.mul(self.div(V('fs'), lit(tr.GLYPH_PX / tr.GLYPH_RES)), lit(100)), 'num')
        body.append(sz)
        align = self.of('_align', who())
        body += [
            self.setv(V('al'), align),
            self.setv(V('j'), lit(1)),
            repeat(V('n'), [
                self.setv(V('line'), item(L, V('j'))),
                self.setv(V('lw'), item(LW, V('j'))),
                self.if_(self.or_(self.eq(V('lb'), lit(0)), self.eq(V('al'), lit(0))),
                         [self.setv(V('px'), self.add(V('left'), self.div(self.sub(V('boxw'), V('lw')), lit(2))))],
                         [self.if_(self.eq(V('al'), lit(2)),
                                   [self.setv(V('px'), self.sub(self.add(V('left'), V('boxw')), V('lw')))],
                                   [self.setv(V('px'), V('left'))])]),
                self.setv(V('py'), self.sub(V('top'), self.mul(self.sub(V('j'), lit(1)), V('lh')))),
                self.setv(V('i'), lit(1)),
                repeat(length(V('line')), [
                    self.setv(V('ch'), letter(V('i'), V('line'))),
                ] + select_glyph(V('ch')) + [
                    self.if_(self.not_(self.eq(V('ch'), lit(' '))),
                             [goto(V('px'), V('py')), T.new('pen_stamp')]),
                    self.chv(V('px'), glyph_width()),
                    self.chv(V('i'), lit(1))]),
                self.chv(V('j'), lit(1))])]
        T.define_proc('_dt %s', ['who'], [self.if_(self.eq(self.of('_vis', who()), lit(1)), body)], True)


# --------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('source')
    ap.add_argument('output')
    ap.add_argument('--i18n', help='translation table (JSON)')
    ap.add_argument('--report', help='write a JSON report of warnings and untranslated text')
    a = ap.parse_args(argv)
    ent, files = load_ent(a.source)
    tl = Translator(a.i18n)
    conv = Converter(ent, files, tl, print)
    conv.build()
    size = conv.P.write(a.output)
    rep = {'project_json_bytes': size,
           'sprites': len(conv.P.sprites), 'assets': len(conv.P.assets),
           'painted': len(conv.painted),
           'text_modes': {k: sum(1 for v in conv.textmode.values() if v == k) for k in ('static', 'enum', 'dyn')},
           'warnings': {k: sorted(map(str, v))[:50] for k, v in conv.warn.items()},
           'untranslated': sorted(tl.missing)[:400],
           'unused_image_text': conv.imgtext.unused()}
    if a.report:
        with open(a.report, 'w', encoding='utf-8') as f:
            json.dump(rep, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k not in ('warnings', 'untranslated')}))
    for k, v in rep['warnings'].items():
        print('warning: %s (%d): %s' % (k, len(conv.warn[k]), ', '.join(v[:8])))
    if tl.missing:
        print('untranslated strings: %d' % len(tl.missing))
    return 0


if __name__ == '__main__':
    sys.exit(main())
