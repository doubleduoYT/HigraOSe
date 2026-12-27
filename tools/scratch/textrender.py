"""Text rendering for the Scratch port: static text costumes and pen glyphs.

Entry text boxes have no Scratch equivalent. Text that never changes, or only
switches between known literal strings, becomes ordinary costumes rendered
here. Text that is built at run time is drawn with pen stamps of glyph
costumes; this module renders those glyphs and their advance widths.
"""

import io
import os

from PIL import Image, ImageDraw, ImageFont

FONT_DIR = os.environ.get('HIGRA_FONT_DIR', os.path.join(os.path.dirname(__file__), 'fonts'))

FAMILIES = {
    # code: (regular file, bold file)
    's': ('NanumGothic-Regular.ttf', 'NanumGothic-Bold.ttf'),
    'm': ('NanumGothicCoding-Regular.ttf', 'NanumGothicCoding-Bold.ttf'),
    # fallbacks for symbols the Nanum fonts lack (block elements, arrows...)
    's2': ('DejaVuSans.ttf', 'DejaVuSans-Bold.ttf'),
    'm2': ('DejaVuSansMono.ttf', 'DejaVuSansMono-Bold.ttf'),
}

GLYPH_PX = 64          # font size glyphs are rendered at
GLYPH_RES = 2          # bitmapResolution of glyph costumes
LINE = 1.25            # line height as a multiple of the font size

_font_cache = {}


def font(fam, bold, px):
    key = (fam, bold, px)
    if key not in _font_cache:
        fn = FAMILIES[fam][1 if bold else 0]
        _font_cache[key] = ImageFont.truetype(os.path.join(FONT_DIR, fn), px)
    return _font_cache[key]


def family_of(entry_font):
    """Map an Entry font string such as 'bold 20px D2 Coding' to (family, bold)."""
    f = (entry_font or '').lower()
    bold = 'bold' in f
    fam = 'm' if ('coding' in f or 'd2' in f) else 's'
    return fam, bold


def parse_color(c, default=(0, 0, 0)):
    if not isinstance(c, str):
        return default
    c = c.strip()
    if c.startswith('#') and len(c) in (4, 7):
        if len(c) == 4:
            c = '#' + ''.join(ch * 2 for ch in c[1:])
        try:
            return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
        except ValueError:
            return default
    named = {'white': (255, 255, 255), 'black': (0, 0, 0), 'red': (255, 0, 0)}
    return named.get(c.lower(), default)


def png_bytes(img):
    b = io.BytesIO()
    img.save(b, 'PNG', optimize=True)
    return b.getvalue()


def wrap_lines(text, fnt, width, line_break):
    lines = []
    for para in str(text).split('\n'):
        if not line_break:
            lines.append(para)
            continue
        # Entry wraps by character (fine for Korean); English text reads
        # better wrapped at spaces, so break there when a word would overflow
        cur = ''
        for ch in para:
            if cur and fnt.getlength(cur + ch) > width:
                sp = cur.rfind(' ')
                if ch == ' ':
                    lines.append(cur)
                    cur = ''
                    continue
                if sp > 0:
                    lines.append(cur[:sp])
                    cur = cur[sp + 1:] + ch
                else:
                    lines.append(cur)
                    cur = ch
            else:
                cur += ch
        lines.append(cur)
    return lines


def render_textbox(text, entity, scale=2):
    """Render an Entry text box. Returns (png bytes, w, h, cx, cy) in image px
    at `scale` pixels per stage unit (use bitmapResolution=scale)."""
    fam, bold = family_of(entity.get('font'))
    fs = float(entity.get('fontSize') or 20)
    px = max(4, int(round(fs * scale)))
    fnt = font(fam, bold, px)
    lb = bool(entity.get('lineBreak'))
    bw = float(entity.get('width') or 0) * scale
    bh = float(entity.get('height') or 0) * scale
    lines = wrap_lines(text, fnt, bw if lb else 1e9, lb)
    lh = px * LINE
    widths = [fnt.getlength(l) for l in lines]
    tw = max(widths + [1])
    th = lh * max(1, len(lines))
    if lb:
        W, H = max(bw, 2), max(bh, th, 2)
    else:
        W, H = tw + 2, th
    W, H = int(round(W)), int(round(H))
    img = Image.new('RGBA', (max(W, 2), max(H, 2)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bg = entity.get('bgColor')
    if bg and bg != 'transparent':
        d.rectangle([0, 0, W, H], fill=parse_color(bg) + (255,))
    col = parse_color(entity.get('colour'), (0, 0, 0)) + (255,)
    align = entity.get('textAlign') or 0   # 0 center, 1 left, 2 right
    asc, desc = fnt.getmetrics()
    top = (lh - (asc + desc)) / 2
    for i, (l, w) in enumerate(zip(lines, widths)):
        if not lb or align == 0:
            x = (W - w) / 2
        elif align == 1:
            x = 0
        else:
            x = W - w
        d.text((x, i * lh + top), l, font=fnt, fill=col)
    return png_bytes(img), W, H, W / 2.0, H / 2.0


def glyph(fam, bold, ch, color):
    """One glyph cell: returns (png bytes, advance as a fraction of the font size)."""
    if not has_glyph(fam, bold, ch) and has_glyph(fam + '2', bold, ch):
        fam = fam + '2'
    fnt = font(fam, bold, GLYPH_PX)
    adv = fnt.getlength(ch) if ch != '\n' else 0
    asc, desc = fnt.getmetrics()
    lh = int(round(GLYPH_PX * LINE))
    w = max(2, int(round(adv)) + 2)
    img = Image.new('RGBA', (w, lh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    top = (lh - (asc + desc)) / 2
    d.text((0, top), ch, font=fnt, fill=color + (255,))
    return png_bytes(img), adv / GLYPH_PX


def has_glyph(fam, bold, ch):
    """True if the font draws something for ch (not a tofu or empty box)."""
    if ch == ' ':
        return True
    if fam + '2' in FAMILIES and len(fam) == 1 and _has(fam + '2', bold, ch) and not _has(fam, bold, ch):
        return False
    return _has(fam, bold, ch)


def any_glyph(fam, bold, ch):
    return _has(fam, bold, ch) or (fam + '2' in FAMILIES and _has(fam + '2', bold, ch))


def _has(fam, bold, ch):
    if ch == ' ':
        return True
    fnt = font(fam, bold, 32)
    try:
        mask = fnt.getmask(ch)
    except Exception:
        return False
    if mask.size[0] == 0:
        return False
    # compare with a known missing glyph
    miss = fnt.getmask('\U000F0000')
    return not (mask.size == miss.size and bytes(mask) == bytes(miss))
