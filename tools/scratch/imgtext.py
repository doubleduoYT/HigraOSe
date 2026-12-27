"""Replace Korean text that is drawn into pictures with English text.

The i18n table's optional "images" list holds one entry per picture (or per
series of animation frames).  An entry is matched by the picture file's stem
(the file name without folder and extension, e.g. "a0d7ae29muw8n7...") through
"files", or by the Entry object name through "object".  Its "ops" run in
order on the picture at its original resolution:

  {"erase": [x0, y0, x1, y1], "fill": "auto" | "above" | [r, g, b, a]}
      paint the rectangle.  "auto" uses the median colour of the pixels on
      the rectangle's edge, "above" copies, per column, the pixel just above
      the rectangle (good for vertical gradients).  Fully transparent pixels
      stay transparent, so the shape of the picture is kept.
  {"text": "...", "center": [x, y], "px": 48, "bold": false,
   "color": "#ffffff", "maxw": 400, "shadow": [dx, dy, "#rrggbb"],
   "fam": "s", "lines": 1.25, "align": "center"}
      draw text (one or more lines, "\\n" separated), shrinking it to "maxw".

Series ops (for animated buttons that slide in) take "shift": "bbox_left"
with a "ref" value: every coordinate is moved by (bbox left - ref), where
bbox left is the left edge of the frame's non-transparent area.
"""
import hashlib
import statistics

from PIL import Image, ImageDraw

from textrender import font, parse_color


def _shift(img, entry):
    if entry.get('shift') == 'bbox_left':
        bb = img.getchannel('A').point(lambda a: 255 if a > 100 else 0).getbbox()
        if bb:
            return bb[0] - entry['ref']
    return 0


def _erase(img, op, dx):
    x0, y0, x1, y1 = op['erase']
    x0, x1 = x0 + dx, x1 + dx
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(img.width, x1), min(img.height, y1)
    if x1 <= x0 or y1 <= y0:
        return
    px = img.load()
    fill = op.get('fill', 'auto')
    if fill == 'auto':
        edge = [px[x, y] for x in range(x0, x1) for y in (y0, y1 - 1)]
        edge += [px[x, y] for y in range(y0, y1) for x in (x0, x1 - 1)]
        edge = [c for c in edge if c[3] > 0] or edge
        fill = tuple(int(statistics.median(c[i] for c in edge)) for i in range(4))
    for x in range(x0, x1):
        col = px[x, max(0, y0 - 1)] if fill == 'above' else tuple(fill)
        for y in range(y0, y1):
            if px[x, y][3] > 0 or op.get('solid'):
                px[x, y] = col


def _text(img, op, dx):
    fam = op.get('fam', 's')
    bold = bool(op.get('bold'))
    px_size = int(op.get('px', 40))
    lines = op['text'].split('\n')
    maxw = op.get('maxw')
    while True:
        f = font(fam, bold, px_size)
        widths = [f.getlength(t) for t in lines]
        if not maxw or max(widths) <= maxw or px_size <= 8:
            break
        px_size -= 1
    lh = px_size * float(op.get('lines', 1.25))
    cx, cy = op['center']
    cx += dx
    top = cy - lh * len(lines) / 2
    d = ImageDraw.Draw(img)
    color = parse_color(op.get('color', '#000000'))
    align = op.get('align', 'center')
    for i, (t, w) in enumerate(zip(lines, widths)):
        x = cx - w / 2 if align == 'center' else cx
        y = top + i * lh + (lh - px_size) / 2
        if op.get('shadow'):
            sx, sy, sc = op['shadow']
            d.text((x + sx, y + sy), t, font=f, fill=parse_color(sc) + (255,), anchor='la')
        d.text((x, y), t, font=f, fill=color + (255,), anchor='la')


def apply(img, entry):
    img = img.convert('RGBA').copy()
    dx = _shift(img, entry)
    for op in entry['ops']:
        if 'erase' in op:
            _erase(img, op, dx)
        elif 'text' in op:
            _text(img, op, dx)
    return img


class ImageText:
    def __init__(self, entries):
        self.by_file = {}
        self.by_md5 = {}
        self.by_object = {}
        for e in entries or []:
            for f in e.get('files', []):
                self.by_file[f] = e
            for h in e.get('md5', []):
                self.by_md5[h] = e
            if 'object' in e:
                self.by_object[e['object']] = e
        self.used = set()

    def lookup(self, fileurl, object_name, data=None):
        stem = (fileurl or '').rsplit('/', 1)[-1].rsplit('.', 1)[0]
        e = self.by_file.get(stem) or self.by_object.get(object_name)
        if e is None and data is not None and self.by_md5:
            e = self.by_md5.get(hashlib.md5(data).hexdigest())
        if e is not None:
            self.used.add(id(e))
        return e

    def unused(self):
        out = []
        for e in list(self.by_file.values()) + list(self.by_md5.values()) + list(self.by_object.values()):
            if id(e) not in self.used:
                out.append(e.get('object') or ','.join(e.get('files', [])))
        return sorted(set(out))
