"""Procedural art for the overlay's info panel: the panel's iron plate and its small icons (rosary, speed, weight and
the row icons).

Drawn with Pillow at 4x and scaled down. The overlay window has no real alpha (a colour key makes one colour
transparent), so every pixel ends up either opaque or fully transparent; every shape has a black outline, so the
hard outer edge reads as part of the outline.

The art the overlay draws is shipped as PNG files in assets/panel/ (SHIPPED below), exported from this generator at
MASTER px per design unit, so the overlay only downscales them. Real art replaces one by overwriting its PNG. A
missing PNG falls back to the generator. The panel's two frames (FRAMES) are exported the same way and 9-sliced to the window's size.
Run `python tools/panel_art.py [folder]` to re-export the shipped PNGs (default: assets/panel).
"""
import logging
import math
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402

log = logging.getLogger('overlay')

ART_DIR = os.path.join(paths.ROOT, 'assets', 'panel')
SS = 4                                   # supersampling
INK = (8, 3, 4, 255)


# ---------------------------------------------------------------- geometry helpers (design units)
def smooth(pts, n=8):
    """Catmull-Rom through pts: a curve from a few control points."""
    if len(pts) < 3:
        return list(pts)
    p = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    out.append(pts[-1])
    return out


class Pen:
    """ImageDraw on a 4x RGBA canvas, taking design units."""

    def __init__(self, w, h, scale):
        self.k = scale * SS
        self.img = Image.new('RGBA', (max(1, round(w * self.k)), max(1, round(h * self.k))), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def P(self, pts):
        return [(x * self.k, y * self.k) for x, y in pts]

    def line(self, pts, width, fill):
        """A round-jointed polyline (round caps too)."""
        w = max(1, round(width * self.k))
        pp = self.P(pts)
        self.d.line(pp, fill=fill, width=w, joint='curve')
        for x, y in (pp[0], pp[-1]):
            self.d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=fill)

    def poly(self, pts, fill, outline=1.6):
        if outline:                    # a centred stroke around the shape (PIL's polygon outline sits inside it)
            self.d.polygon(self.P(pts), fill=INK)
            self.line(list(pts) + [pts[0]], outline * 2, INK)
        self.d.polygon(self.P(pts), fill=fill)

    def ellipse(self, cx, cy, rx, ry, fill, outline=1.6):
        if outline:
            o = outline
            self.d.ellipse(self._box(cx, cy, rx + o, ry + o), fill=INK)
        self.d.ellipse(self._box(cx, cy, rx, ry), fill=fill)

    def _box(self, cx, cy, rx, ry):
        return ((cx - rx) * self.k, (cy - ry) * self.k, (cx + rx) * self.k, (cy + ry) * self.k)

    def done(self, scale_w, scale_h):
        out = self.img.resize((scale_w, scale_h), Image.LANCZOS)
        a = out.getchannel('A').point(lambda v: 255 if v >= 128 else 0)
        out.putalpha(a)
        return Image.composite(out, Image.new('RGBA', out.size, (0, 0, 0, 0)), a)


def draw_icon(kind, size=24):
    """Small panel row icons (PIL RGBA): 'pivot' (two arrows), 'seek' (target), 'risk' (warning triangle),
    'commit' (star), 'stats' (bars), 'speed' (double chevron, cyan), 'rosary' (a loop of beads with a cross),
    'weight' (a kettlebell, pale iron so it reads on the dark plate), anything else a chevron."""
    s = size / 24.0
    p = Pen(24, 24, s)
    if kind == 'pivot':
        for y, a, b in ((8, 3, 20), (16, 21, 4)):
            p.line([(a, y), (b, y)], 4.6, INK)
            back = b - 6 if b > a else b + 6
            p.poly([(b + (2 if b > a else -2), y), (back, y - 5.5), (back, y + 5.5)], (120, 232, 90, 255), outline=1.0)
            p.line([(a, y), (back, y)], 2.6, (120, 232, 90))
    elif kind == 'seek':
        for r, col in ((10, (226, 196, 124)), (6.2, (60, 20, 16)), (3, (244, 204, 112))):
            p.ellipse(12, 12, r, r, col + (255,), outline=1.0)
        for a, b in (((12, 0.5), (12, 5)), ((12, 19), (12, 23.5)), ((0.5, 12), (5, 12)), ((19, 12), (23.5, 12))):
            p.line([a, b], 3.6, INK)
            p.line([a, b], 1.8, (226, 196, 124))
    elif kind == 'risk':
        p.poly([(12, 2), (23, 22), (1, 22)], (235, 50, 36, 255), outline=1.2)
        p.line([(12, 8.5), (12, 14.5)], 2.8, (255, 240, 220))
        p.ellipse(12, 18.4, 1.7, 1.7, (255, 240, 220, 255), outline=0)
    elif kind == 'commit':
        pts = [(12 + (11 if i % 2 == 0 else 4.6) * math.cos(math.radians(-90 + 36 * i)),
                12.5 + (11 if i % 2 == 0 else 4.6) * math.sin(math.radians(-90 + 36 * i))) for i in range(10)]
        p.poly(pts, (255, 176, 60, 255), outline=1.2)
    elif kind == 'stats':
        for i, hgt in enumerate((8, 13, 18)):
            x = 4 + i * 7
            p.poly([(x, 22), (x + 5, 22), (x + 5, 22 - hgt), (x, 22 - hgt)], (230, 170, 90, 255), outline=1.0)
    elif kind == 'rosary':                                    # drawn upright, then turned 45 degrees about the
        c, d = math.cos(math.radians(-45)), math.sin(math.radians(-45))   # centre: beads top left, cross bottom right

        def turn(x, y):
            return (12 + (x - 12) * c - (y - 12) * d, 12 + (x - 12) * d + (y - 12) * c)
        for i in range(10):                                   # the loop of beads
            a = math.radians(90 + 36 * i)
            bx, by = turn(12 + 7.2 * math.cos(a), 8.5 - 6.2 * math.sin(a))
            p.ellipse(bx, by, 2.1, 2.1, (226, 196, 124, 255), outline=0.9)
        cx, cy = turn(12, 18.6)                               # the cross hangs off it, upright (turned, an X)
        stem, bar = [(cx, cy - 4.2), (cx, cy + 4.6)], [(cx - 3.6, cy - 0.8), (cx + 3.6, cy - 0.8)]
        for wid, col in ((4.4, INK), (2.4, (244, 204, 112))):
            p.line(stem, wid, col)
            p.line(bar, wid, col)
    elif kind == 'weight':                                    # a kettlebell: the handle, then the bell over it
        for wid, col in ((5.0, INK), (2.8, (196, 188, 172))):
            p.line(smooth([(7.5, 11), (7, 5.5), (12, 2.6), (17, 5.5), (16.5, 11)]), wid, col)
        p.ellipse(12, 15.4, 8.6, 7.6, (196, 188, 172, 255), outline=1.2)
        p.ellipse(9.4, 13.2, 2.6, 2.0, (238, 232, 218, 255), outline=0)      # the shine
        p.poly([(6.5, 21.5), (17.5, 21.5), (16, 23.2), (8, 23.2)], (120, 112, 100, 255), outline=1.0)
    elif kind == 'speed':
        for x in (3, 11):
            p.line([(x, 5), (x + 8, 12), (x, 19)], 5.2, INK)
            p.line([(x, 5), (x + 8, 12), (x, 19)], 3.0, (114, 210, 234))
    else:
        p.line([(7, 4), (16, 12), (7, 20)], 5.2, INK)
        p.line([(7, 4), (16, 12), (7, 20)], 3.0, (226, 196, 124))
    return p.done(size, size)


def draw_look(kind, size=24):
    """The build icons beside the panel's heading (advice.LOOKS_FOR), one plain mark each so they read at 22 px:
    'armor' a steel shield, 'hp' a red heart, 'lightning' a yellow bolt, 'echo' a dot and two arcs, 'shadow' a pale
    and a dark figure, 'burst' three bullets, 'scar' three red slashes, 'fire' a flame, 'plague' a green
    drop, 'destroyer' a heavy shell, 'pierce' an arrow through a bar; anything else a gold chevron."""
    s = size / 24.0
    p = Pen(24, 24, s)
    gold = (244, 204, 112, 255)
    if kind == 'armor':
        shield = smooth([(3.5, 4), (12, 1.5), (20.5, 4), (19.5, 13), (12, 22.5), (4.5, 13), (3.5, 4)], 6)
        p.poly(shield, (176, 186, 198, 255), outline=1.4)
        p.line([(12, 4.5), (12, 19.5)], 2.0, (110, 120, 134))
        p.line([(6.5, 9.5), (17.5, 9.5)], 2.0, (110, 120, 134))
    elif kind == 'hp':
        heart = smooth([(12, 21.5), (3.5, 12.5), (3, 6.5), (7.5, 3), (12, 7), (16.5, 3), (21, 6.5), (20.5, 12.5),
                        (12, 21.5)], 6)
        p.poly(heart, (220, 40, 44, 255), outline=1.4)
        p.ellipse(8, 7.5, 1.8, 1.4, (255, 170, 160, 255), outline=0)
    elif kind == 'lightning':
        p.poly([(14.5, 1), (4.5, 13.5), (11, 13.5), (8.5, 23), (19.5, 9.5), (13, 9.5)], (255, 226, 70, 255),
               outline=1.3)
    elif kind == 'echo':
        p.ellipse(6, 12, 3, 3, gold, outline=1.2)
        for r in (7.5, 13):
            arc = [(6 + r * math.cos(math.radians(a)), 12 + r * math.sin(math.radians(a))) for a in range(-50, 51, 10)]
            p.line(arc, 4.4, INK)
            p.line(arc, 2.4, gold[:3])
    elif kind == 'shadow':
        for dx, col in ((5, (60, 40, 70, 255)), (0, (226, 214, 190, 255))):
            p.ellipse(9 + dx, 6.5, 3.6, 3.6, col, outline=1.2)
            p.poly([(3.5 + dx, 22.5), (4.5 + dx, 14), (9 + dx, 11), (13.5 + dx, 14), (14.5 + dx, 22.5)], col,
                   outline=1.2)
    elif kind == 'burst':                                     # three bullets side by side, the middle one ahead
        for x, top in ((5, 7), (12, 2.5), (19, 7)):
            p.poly([(x - 2.6, top + 18), (x - 2.6, top + 5), (x, top), (x + 2.6, top + 5), (x + 2.6, top + 18)],
                   (230, 170, 90, 255), outline=1.1)
            p.poly([(x - 2.6, top + 15.5), (x + 2.6, top + 15.5), (x + 2.6, top + 18), (x - 2.6, top + 18)],
                   (200, 130, 50, 255), outline=0)
    elif kind == 'scar':
        for x in (4, 9.5, 15):
            cut = [(x, 21), (x + 3.5, 12), (x + 6, 3)]
            p.line(cut, 4.6, INK)
            p.line(cut, 2.4, (230, 40, 40))
    elif kind == 'fire':
        flame = smooth([(12, 23), (4.5, 17), (5.5, 9.5), (9, 12), (10.5, 3), (16, 9), (17.5, 6.5), (20, 14),
                        (19, 19.5), (12, 23)], 6)
        p.poly(flame, (240, 110, 30, 255), outline=1.3)
        p.poly(smooth([(12, 21.5), (8.5, 17.5), (10, 13), (12, 15), (13.5, 11), (16, 16.5), (12, 21.5)], 5),
               (255, 214, 90, 255), outline=0)
    elif kind == 'plague':
        drop = smooth([(12, 1.5), (16, 9), (19, 14.5), (17.5, 20), (12, 22.5), (6.5, 20), (5, 14.5), (8, 9),
                       (12, 1.5)], 6)
        p.poly(drop, (120, 200, 60, 255), outline=1.3)
        p.ellipse(9.5, 15, 1.8, 2.4, (210, 250, 160, 255), outline=0)
    elif kind == 'destroyer':
        p.poly([(6, 22), (6, 11), (8, 5.5), (12, 1.5), (16, 5.5), (18, 11), (18, 22)], (150, 150, 160, 255),
               outline=1.3)
        p.poly([(6, 19), (18, 19), (18, 22), (6, 22)], (200, 150, 60, 255), outline=1.0)
    elif kind == 'pierce':
        p.poly([(10, 2), (14, 2), (14, 22), (10, 22)], (150, 110, 70, 255), outline=1.2)
        p.line([(1.5, 12), (19, 12)], 4.8, INK)
        p.line([(1.5, 12), (19, 12)], 2.6, (226, 196, 124))
        p.poly([(23, 12), (17, 7.5), (17, 16.5)], gold, outline=1.1)
    else:
        p.line([(7, 4), (16, 12), (7, 20)], 5.2, INK)
        p.line([(7, 4), (16, 12), (7, 20)], 3.0, (226, 196, 124))
    return p.done(size, size)


# The holy cue's hammers (esp_holy): a war hammer in the holy runes' grey, lit toward the Holy Gem's pale gold as
# the cast nears, then holy blue with a lightning bolt when the cast is ready. tone -> (steel, light, shade)
HAMMER_TONES = {
    'dim': ((92, 92, 86), (124, 122, 104), (58, 58, 54)),
    'mid': ((146, 144, 132), (196, 190, 146), (96, 94, 86)),
    'lit': ((192, 188, 166), (240, 232, 172), (128, 124, 108)),
    'ready': ((120, 160, 220), (190, 225, 255), (70, 96, 150)),
    'hot': ((246, 246, 236), (255, 255, 255), (196, 196, 184)),
}
# The overlay window has a colour key, not real alpha: a see-through tone drops a screen-door share of its pixels
# (an ordered 2x2 dither), which over the game reads as translucent. tone -> share of pixels kept
HAMMER_OPACITY = {'dim': 0.5, 'mid': 0.75}
BOLT_TONES = ('ready', 'hot')       # the tones with a lightning bolt on the head instead of the cross
BOLT = (255, 236, 120)              # the bolt's fill
HAMMER_LEAN = 14                    # degrees each hammer leans outward (the left one to the left)


def screen_door(img, keep):
    """img with only `keep` (0..1) of its pixels left, in an ordered 2x2 pattern: see-through on a colour-key window."""
    import numpy as np
    a = np.array(img)
    yy, xx = np.indices(a.shape[:2])
    rank = np.array([[0, 2], [3, 1]])[yy % 2, xx % 2]
    a[..., 3][(rank + 0.5) / 4.0 > keep] = 0
    return Image.fromarray(a)


def draw_hammer(tone='mid', size=24, side='l'):
    """A holy war hammer, head up: a broad block head with beveled corners and ridged faces, a cross on its face (a
    lightning bolt when ready), a short wrapped haft and a round pommel. It leans outward (side 'l': to the left; 'r'
    to the right). The early tones are see-through (HAMMER_OPACITY)."""
    steel, light, shade = (c + (255,) for c in HAMMER_TONES.get(tone, HAMMER_TONES['mid']))
    a = math.radians(-HAMMER_LEAN if side == 'l' else HAMMER_LEAN)
    ca, sa = math.cos(a), math.sin(a)

    def R(pts):                                         # lean about the grip, so the head swings outward
        return [(12 + (x - 12) * ca - (y - 15) * sa, 15 + (x - 12) * sa + (y - 15) * ca) for x, y in pts]

    p = Pen(24, 24, size / 24.0)
    p.poly(R([(10.7, 10), (13.3, 10), (13.3, 20.5), (10.7, 20.5)]), shade, outline=1.1)            # the haft
    for y in (12.6, 14.8, 17.0, 19.2):                                                            # its wrap
        p.line(R([(10.7, y + 0.9), (13.3, y - 0.5)]), 0.8, INK)
    pc = R([(12, 21.6)])[0]
    p.ellipse(pc[0], pc[1], 1.8, 1.8, steel, outline=1.0)                                         # the pommel
    p.poly(R([(6.5, 1.5), (17.5, 1.5), (19.5, 3.5), (19.5, 8.5), (17.5, 10.5),
              (6.5, 10.5), (4.5, 8.5), (4.5, 3.5)]), steel, outline=1.3)                          # the head
    for x in (7.2, 16.8):                                                                         # the ridges
        p.line(R([(x, 2.4), (x, 9.6)]), 0.9, INK)
    p.poly(R([(4.5, 3.5), (6.5, 1.5), (17.5, 1.5), (19.5, 3.5)]), light, outline=0.9)            # the lit top
    if tone in BOLT_TONES:                                                                        # the bolt
        p.poly(R([(13.6, 2.6), (9.4, 6.9), (11.8, 6.9), (10.2, 10.4), (14.8, 5.6), (12.3, 5.6), (13.9, 2.6)]),
               BOLT + (255,), outline=0.9)
    else:                                                                                         # the cross
        p.line(R([(12, 4.6), (12, 9.4)]), 1.5, light[:3])
        p.line(R([(9.9, 6.3), (14.1, 6.3)]), 1.5, light[:3])
    img = p.done(size, size)
    keep = HAMMER_OPACITY.get(tone)
    return screen_door(img, keep) if keep is not None else img


# The two frames of the info panel. cut/band/inner are design units x k; rivets: a stud in each corner; hair: the thin
# line inside the band (ember on the plate, bronze on the speed bay); lo/hi: the face's dark and light end; seed: its pitting.
FRAME_STYLES = {
    'plate': dict(cut=9, band=2, inner=4, rivets=True, hair=(92, 28, 16, 255), lo=18, hi=30, seed=7),
    'bay': dict(cut=5, band=1.5, inner=3, rivets=False, hair=(150, 108, 48, 255), lo=9, hi=15, seed=11),
}
# name -> (master width, master height, corner, style): drawn at MASTER x the design size. The corner is the part the
# 9-slice keeps as drawn (cut + rim + rivet); the rest stretches. A PNG of the same name in assets/panel replaces
# the generated one (keep its corner size).
FRAMES = {'panel_frame': (160, 160, 60, 'plate'), 'speed_frame': (96, 120, 36, 'bay')}


def draw_frame(w, h, k=1.0, style='plate'):
    """A blackened iron frame, w x h px, with beveled (cut) corners. A black rim, a beveled iron band (lit from the
    top left), a pitted face with a thin hairline, and (plate) a rivet in each corner. Hard outer edge (the overlay's
    colour key), soft inside. The face is drawn into the frame: text and icons go on top of it."""
    import numpy as np
    st = FRAME_STYLES[style]
    w, h = max(8, int(w)), max(8, int(h))
    c = max(4, round(st['cut'] * k))                          # the cut corners
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def octagon(i, cc):
        return [(i + cc, i), (w - 1 - i - cc, i), (w - 1 - i, i + cc), (w - 1 - i, h - 1 - i - cc),
                (w - 1 - i - cc, h - 1 - i), (i + cc, h - 1 - i), (i, h - 1 - i - cc), (i, i + cc)]
    d.polygon(octagon(0, c), fill=INK)                        # the rim
    band = max(2, round(st['band'] * k))
    face = band + max(3, round(st['inner'] * k))
    # the band: light on the top and left edges, dark on the bottom and right (a bevel), drawn as two halves
    d.polygon(octagon(band, c), fill=(36, 32, 30, 255))
    d.polygon([(band + c, band), (w - 1 - band - c, band), (w - 1 - band, band + c), (band, h - 1 - band - c),
               (band, band + c)], fill=(84, 76, 70, 255))
    d.polygon(octagon(face, max(2, c - face // 2)), fill=INK)
    # the face: blackened iron, a slight vertical falloff and pitting (fixed seed: the same frame every time)
    fx0, fy0 = face + 1, face + 1
    fw, fh = w - 2 * face - 2, h - 2 * face - 2
    if fw > 0 and fh > 0:
        rng = np.random.default_rng(st['seed'])
        base = np.linspace(st['hi'], st['lo'], fh)[:, None] + np.zeros((1, fw))
        noise = rng.normal(0, 3.2, (fh, fw)) + np.repeat(np.repeat(rng.normal(0, 2.5, (fh // 3 + 1, fw // 3 + 1)),
                                                                   3, 0), 3, 1)[:fh, :fw]
        v = np.clip(base + noise, 4, 60)
        rgb = np.stack([v * 1.08, v * 0.9, v * 0.82], -1).clip(0, 255).astype('uint8')
        tex = Image.fromarray(rgb, 'RGB').convert('RGBA')
        mask = Image.new('L', (w, h), 0)
        ImageDraw.Draw(mask).polygon(octagon(fx0, max(2, c - face // 2)), fill=255)
        full = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        full.paste(tex, (fx0, fy0))
        img.paste(full, (0, 0), mask)
    d = ImageDraw.Draw(img)
    d.polygon(octagon(face + 1, max(2, c - face // 2)), outline=st['hair'], width=max(1, round(k)))            # the hairline
    if st['rivets']:
        r = max(1.5, 2.4 * k)
        for x, y in ((face + 2 + c * 0.6, face + 2 + c * 0.6), (w - face - 3 - c * 0.6, face + 2 + c * 0.6),
                     (face + 2 + c * 0.6, h - face - 3 - c * 0.6), (w - face - 3 - c * 0.6, h - face - 3 - c * 0.6)):
            d.ellipse((x - r - 1, y - r - 1, x + r + 1, y + r + 1), fill=INK)
            d.ellipse((x - r, y - r, x + r, y + r), fill=(96, 88, 80, 255))
            d.ellipse((x - r * 0.9, y - r * 0.9, x + r * 0.1, y + r * 0.1), fill=(170, 158, 144, 255))
    return img


def frame_master(name, art_dir=None):
    """(image, corner) of the frame `name` at master size: assets/panel/<name>.png when it exists, else generated."""
    w, h, corner, style = FRAMES[name]
    path = os.path.join(art_dir or ART_DIR, name + '.png')
    if os.path.exists(path):
        try:
            return Image.open(path).convert('RGBA'), corner
        except Exception:
            log.warning('art: %s unreadable, using the generated one', path, exc_info=True)
    return draw_frame(w, h, MASTER, style), corner


def nine_slice(src, corner, w, h, k):
    """`src` (a master frame, `corner` px of it kept as drawn) stretched to w x h px at scale k: the four corners
    scaled to k / MASTER, the edges and the middle stretched between them. Hard alpha, like every image here."""
    w, h = max(8, int(w)), max(8, int(h))
    f = k / MASTER
    cs = max(2, round(corner * f))
    cs = min(cs, w // 2, h // 2)
    sw, sh = src.size
    cols = [(0, corner, 0, cs), (corner, sw - corner, cs, w - cs), (sw - corner, sw, w - cs, w)]
    rows = [(0, corner, 0, cs), (corner, sh - corner, cs, h - cs), (sh - corner, sh, h - cs, h)]
    out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    for sy0, sy1, dy0, dy1 in rows:
        for sx0, sx1, dx0, dx1 in cols:
            if dx1 > dx0 and dy1 > dy0:
                piece = src.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0), Image.LANCZOS)
                out.paste(piece, (dx0, dy0))
    out.putalpha(out.getchannel('A').point(lambda v: 255 if v >= 128 else 0))
    return out


def draw_plate(w, h, k=1.0, socket=None, art_dir=None):
    """The info panel's plaque, w x h px: the panel frame (9-slice) and, when `socket` (x0, y0, x1, y1 in px) is given,
    the speed compartment's own frame set into it."""
    src, corner = frame_master('panel_frame', art_dir)
    img = nine_slice(src, corner, w, h, k)
    if socket:
        x0, y0, x1, y1 = (round(v) for v in socket)
        src, corner = frame_master('speed_frame', art_dir)
        bay = nine_slice(src, corner, x1 - x0, y1 - y0, k)
        img.paste(bay, (x0, y0), bay)
    return img


GENERATORS = {}
RUNTIME = {}                 # art made at run time by a feature (title_banner): name -> generator(height), like GENERATORS
ICONS = ('pivot', 'seek', 'risk', 'commit', 'stats', 'speed', 'then', 'rosary', 'weight')
for _k in ICONS:
    GENERATORS['icon_' + _k] = (lambda kind: lambda h: draw_icon(kind, h))(_k)
LOOKS = ('armor', 'hp', 'lightning', 'echo', 'shadow', 'burst', 'scar', 'fire', 'plague', 'destroyer', 'pierce')
for _k in LOOKS:                                         # the build icons (advice.LOOKS_FOR): icon_look_<key>
    GENERATORS['icon_look_' + _k] = (lambda kind: lambda h: draw_look(kind, h))(_k)
for _t in HAMMER_TONES:                                  # the holy cue's hammers (esp_holy): hammer_<tone>_<l|r>
    for _s in ('l', 'r'):
        GENERATORS['hammer_%s_%s' % (_t, _s)] = (lambda t, sd: lambda h: draw_hammer(t, h, sd))(_t, _s)


SHIPPED = ('icon_rosary', 'icon_speed', 'icon_weight') + tuple('icon_look_' + k for k in LOOKS)   # the overlay draws
MASTER = 4                                                        # PNG px per design unit: downscaled at runtime


def export(out_dir=ART_DIR, names=SHIPPED):
    """Write the named generated images as PNGs (RGBA, hard alpha) into out_dir: the shipped art (icons and frames)."""
    os.makedirs(out_dir, exist_ok=True)
    paths_out = []
    for name, (w, h, corner, style) in FRAMES.items():
        img = draw_frame(w, h, MASTER, style)
        path = os.path.join(out_dir, name + '.png')
        img.save(path, optimize=True)
        paths_out.append((path, img.size))
    for name in names:
        img = GENERATORS[name](24 * MASTER)
        path = os.path.join(out_dir, name + '.png')
        img.save(path, optimize=True)
        paths_out.append((path, img.size))
    return paths_out


def size_of(name, height):
    """(width, height) in px of the image `name` drawn at `height` px: the icons are square."""
    return round(height), round(height)


def load(name, height, art_dir=ART_DIR):
    """PIL RGBA image `name` at `height` px: assets/panel/<name>.png when that file exists (real art, scaled to the
    height and hard-edged like the generated art), otherwise generated."""
    path = os.path.join(art_dir, name + '.png')
    if os.path.exists(path):
        try:
            src = Image.open(path).convert('RGBA')
            w = max(1, round(src.width * height / src.height))
            img = src.resize((w, height), Image.LANCZOS)
            img.putalpha(img.getchannel('A').point(lambda v: 255 if v >= 128 else 0))
            log.debug('art: %s from %s (%dx%d)', name, path, w, height)
            return img
        except Exception:
            log.warning('art: %s unreadable, using the generated one', path, exc_info=True)
    gen = GENERATORS.get(name) or RUNTIME.get(name)
    if gen is None:
        raise KeyError('no art named %r' % name)
    img = gen(height)
    log.debug('art: %s generated at %d px', name, height)
    return img


class Images:
    """Tk PhotoImages by (name, height), made on first use (load()). Keeps the references alive: Tk drops an image
    that Python forgets."""

    def __init__(self, master, art_dir=ART_DIR):
        self.master, self.art_dir = master, art_dir
        self.cache = {}
        self.in_frame = set()          # plate keys drawn since new_frame(): never dropped (Tk would blank them)

    def new_frame(self):
        """A new overlay frame starts: the plates of the last one may be dropped from now on."""
        self.in_frame = set()

    def get(self, name, height):
        key = (name, int(height))
        img = self.cache.get(key)
        if img is None:
            from PIL import ImageTk
            img = self.cache[key] = ImageTk.PhotoImage(load(name, int(height), self.art_dir), master=self.master)
        return img

    def plate(self, w, h, k, socket):
        """The panel plaque (draw_plate) as a PhotoImage, made once per size."""
        key = ('plate', int(w), int(h), round(k, 3), tuple(int(v) for v in socket) if socket else None)
        self.in_frame.add(key)
        img = self.cache.get(key)
        if img is None:
            from PIL import ImageTk
            if sum(1 for c in self.cache if c[0] == 'plate') >= 48:         # plaques of many sizes, or a resized window
                for c in [c for c in self.cache if c[0] == 'plate' and c not in self.in_frame]:
                    del self.cache[c]
            img = self.cache[key] = ImageTk.PhotoImage(draw_plate(w, h, k, socket, self.art_dir), master=self.master)
            log.debug('art: panel plate %dx%d', w, h)
        return img


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else ART_DIR
    for path, size in export(out):
        print('wrote', path, '%dx%d' % size)
