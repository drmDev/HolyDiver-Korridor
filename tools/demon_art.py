"""Procedural placeholder art for the overlay's advisor: a demonic paperclip ("the demon") hanging from the info
panel's top edge like a metal charm on a gargoyle clamp, giving the most urgent advice in a speech bubble, plus the
panel's iron plate and small icons. Clean silhouette: horns, the iron clip, eyes and grin, the clamp; no flames.

Drawn with Pillow at 4x and scaled down. The overlay window has no real alpha (a colour key makes one colour
transparent), so every pixel ends up either opaque or fully transparent; every shape has a black outline, so the
hard outer edge reads as part of the outline.

The art the overlay draws is shipped as PNG files in assets/demon/ (SHIPPED below), exported from this generator at
MASTER px per design unit, so the overlay only downscales them. Real art replaces one by overwriting its PNG. A
missing PNG falls back to the generator. The info panel's plate is not exported: it is sized to the window.
Run `python tools/demon_art.py [folder]` to re-export the shipped PNGs (default: assets/demon).
"""
import logging
import math
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402

log = logging.getLogger('overlay')

ART_DIR = os.path.join(paths.ROOT, 'assets', 'demon')
SS = 4                                   # supersampling
DEMON_W, DEMON_H = 118, 162              # design units of the demon (1 unit = 1 px at 1080p)
DEMON_OX = 21                            # the figure is drawn around x = 80: shifted onto the narrower canvas
EDGE_Y = 142                             # the panel's top edge in design units (esp.DEMON_GRIP above the bottom)
INK = (8, 3, 4, 255)


# ---------------------------------------------------------------- geometry helpers (design units)
def arc(cx, cy, r, a0, a1, n=16):
    return [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
            for a in [a0 + (a1 - a0) * i / (n - 1) for i in range(n)]]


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


def taper(pts, r0, r1):
    """Outline polygon of a curve stroked with a radius going from r0 to r1 (round at the start)."""
    n = len(pts)
    left, right = [], []
    for i, (x, y) in enumerate(pts):
        a, b = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        r = r0 + (r1 - r0) * i / (n - 1)
        left.append((x + nx * r, y + ny * r))
        right.append((x - nx * r, y - ny * r))
    return left + right[::-1]


class Pen:
    """ImageDraw on a 4x RGBA canvas, taking design units."""

    def __init__(self, w, h, scale, ox=0.0):
        self.k = scale * SS
        self.ox = ox                                   # design x drawn at the canvas's left edge
        self.img = Image.new('RGBA', (max(1, round(w * self.k)), max(1, round(h * self.k))), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def P(self, pts):
        return [((x - self.ox) * self.k, y * self.k) for x, y in pts]

    def line(self, pts, width, fill):
        """A round-jointed polyline (round caps too)."""
        w = max(1, round(width * self.k))
        pp = self.P(pts)
        self.d.line(pp, fill=fill, width=w, joint='curve')
        for x, y in (pp[0], pp[-1]):
            self.d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=fill)

    def tube(self, pts, width, colors, outline=3.2):
        """A shaded metal tube: black outline, then ever thinner and lighter strokes (dark rim to hot highlight),
        the highlight nudged to the upper left."""
        self.line(pts, width + outline, INK)
        n = len(colors)
        for i, col in enumerate(colors):
            f = 1 - i / n
            off = (i / n) * width * 0.18
            self.line([(x - off, y - off) for x, y in pts], width * f, col)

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
        cx -= self.ox
        return ((cx - rx) * self.k, (cy - ry) * self.k, (cx + rx) * self.k, (cy + ry) * self.k)

    def radial(self, cx, cy, rx, ry, stops, outline=1.6):
        """An ellipse filled with a radial gradient: stops = [(t 0..1 from the centre, rgb)], drawn as rings."""
        if outline:
            self.d.ellipse(self._box(cx, cy, rx + outline, ry + outline), fill=INK)
        steps = 24
        for i in range(steps):
            t = 1 - i / steps
            col = _lerp_stops(stops, t)
            self.d.ellipse(self._box(cx, cy, rx * t, ry * t), fill=col)

    def gradient_poly(self, pts, top, bottom, y0, y1, outline=1.4):
        """A polygon with a vertical gradient from `top` (at y0) to `bottom` (at y1)."""
        if outline:
            self.poly(pts, INK, outline)
        mask = Image.new('L', self.img.size, 0)
        ImageDraw.Draw(mask).polygon(self.P(pts), fill=255)
        grad = Image.linear_gradient('L').resize((self.img.size[0], max(1, round((y1 - y0) * self.k))))
        g = Image.new('L', self.img.size, 255)
        g.paste(grad, (0, round(y0 * self.k)))
        fill = Image.composite(Image.new('RGBA', self.img.size, bottom), Image.new('RGBA', self.img.size, top), g)
        self.img.paste(fill, (0, 0), mask)

    def done(self, scale_w, scale_h):
        out = self.img.resize((scale_w, scale_h), Image.LANCZOS)
        a = out.getchannel('A').point(lambda v: 255 if v >= 128 else 0)
        out.putalpha(a)
        return Image.composite(out, Image.new('RGBA', out.size, (0, 0, 0, 0)), a)


def _lerp_stops(stops, t):
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            f = 0 if t1 == t0 else (t - t0) / (t1 - t0)
            return tuple(round(c0[j] + (c1[j] - c0[j]) * f) for j in range(3)) + (255,)
    return tuple(stops[-1][1]) + (255,)


# ---------------------------------------------------------------- the demon
IRON = [(40, 6, 8), (96, 14, 14), (150, 26, 24), (200, 54, 40), (240, 110, 84), (255, 170, 140)]
# a squat clip: short legs, so the whole demon is about 4/5 of the first version's height
CLIP_OUTER = [(58, 120), (58, 54)] + arc(80, 54, 22, 180, 360) + [(102, 54), (102, 118)] + arc(80, 118, 22, 0, 180)
CLIP_INNER = [(68, 118), (68, 63)] + arc(80, 63, 12, 180, 360) + [(92, 63), (92, 102)]
CLAMP = [(150, 128, 118), (92, 74, 70), (46, 36, 36)]      # dark iron: lit top to shadowed bottom
RIVET = (214, 188, 160, 255)


def draw_demon(scale=1.0, mood='talk'):
    """PIL RGBA image of the demon at `scale` (1.0 = DEMON_W x DEMON_H px). mood: 'talk' (grin) or 'warn'
    (snarl, angrier brows, white-hot eyes). He hangs by a ring from an iron clamp biting over the panel's top
    edge (EDGE_Y): a charm on the frame, nothing behind him."""
    W, H = max(1, round(DEMON_W * scale)), max(1, round(DEMON_H * scale))
    p = Pen(DEMON_W, DEMON_H, scale, ox=DEMON_OX)
    hot = mood == 'warn'

    # horns: short and curved, blood red at the base fading to bone at the tip, with dark ridges
    for side in (-1, 1):
        bx = 80 + side * 15
        curve = smooth([(bx, 38), (bx + side * 9, 26), (bx + side * 20, 19), (bx + side * 30, 14), (bx + side * 33, 4)])
        p.gradient_poly(taper(curve, 7, 0.8), (238, 220, 180, 255), (150, 22, 18, 255), 4, 36)
        for t in (0.3, 0.5, 0.7):
            i = int(t * (len(curve) - 1))
            (ax, ay), (cx, cy) = curve[i], curve[i + 1]
            nx, ny = -(cy - ay), cx - ax
            ln = math.hypot(nx, ny) or 1
            r = 7 * (1 - t) + 0.8
            p.line([(ax - nx / ln * r * 0.8, ay - ny / ln * r * 0.8), (ax + nx / ln * r * 0.8, ay + ny / ln * r * 0.8)],
                   1.1, (70, 10, 10))

    # the clamp: a jaw folded over the panel edge and a riveted plate on its face, a ring the clip hangs from
    p.tube(arc(80, 136, 6.5, 0, 360, 24), 3.4, CLAMP)
    p.gradient_poly([(58, EDGE_Y - 8), (102, EDGE_Y - 8), (107, EDGE_Y), (53, EDGE_Y)],
                    CLAMP[0] + (255,), CLAMP[1] + (255,), EDGE_Y - 8, EDGE_Y, outline=1.4)
    p.gradient_poly([(55, EDGE_Y), (105, EDGE_Y), (101, 160), (59, 160)],
                    CLAMP[1] + (255,), CLAMP[2] + (255,), EDGE_Y, 160, outline=1.4)
    p.line([(57, EDGE_Y + 1.2), (103, EDGE_Y + 1.2)], 1.0, (178, 52, 34))       # a crimson glint on the edge
    for rx in (64, 96):
        p.ellipse(rx, 152, 2.6, 2.6, RIVET, outline=1.0)

    # the paperclip body: dark iron with a hot red sheen
    p.tube(CLIP_OUTER, 12, IRON)
    p.tube(CLIP_INNER, 12, IRON)

    # eyes: glowing ovals (yellow core, orange, red rim) with slit pupils and a glint
    core = (255, 255, 200) if hot else (255, 238, 120)
    for side in (-1, 1):
        ex, ey = 80 + side * 13, 72
        p.radial(ex, ey, 11, 12.5, [(0, core), (0.45, (255, 150, 30)), (0.8, (230, 60, 14)), (1, (150, 10, 6))],
                 outline=2.2)
        p.ellipse(ex + side * 1.5, ey + 2, 2.2 if not hot else 1.6, 8, (30, 0, 0, 255), outline=0)
        p.ellipse(ex - side * 3.5, ey - 5.5, 2.1, 1.9, (255, 255, 240, 255), outline=0)
    tilt = 9 if hot else 6
    for side in (-1, 1):
        bx = 80 + side * 13
        p.poly([(bx + side * 15, 53 - tilt), (bx - side * 9, 59 + tilt * 0.4), (bx - side * 9, 64 + tilt * 0.4),
                (bx + side * 15, 59 - tilt)], (24, 4, 6, 255), outline=0.8)

    # grin with fangs (a snarl when warning)
    mouth = arc(80, 85, 12, 20, 160) if not hot else arc(80, 100, 11, 205, 335)
    p.line(mouth, 5.5, INK)
    p.line(mouth, 3.0, (70, 6, 10))
    fy = 95 if not hot else 91
    for fx in (73, 87):
        p.poly([(fx - 3, fy - 1), (fx + 3, fy - 1), (fx, fy + 7)], (250, 244, 226, 255), outline=1.0)
    return p.done(W, H)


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


def draw_plate(w, h, k=1.0, socket=None):
    """The info panel's plaque, w x h px: a blackened iron plate with beveled (cut) corners. A black rim, a beveled
    iron band (lit from the top left), a pitted face with a faint ember hairline, a rivet in each corner, and
    `socket` (x0, y0, x1, y1 in px, or None): a recessed slot for the game speed. Hard outer edge (the overlay's
    colour key), soft inside."""
    import numpy as np
    w, h = max(8, int(w)), max(8, int(h))
    c = max(4, round(9 * k))                                  # the cut corners
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def octagon(i, cc):
        return [(i + cc, i), (w - 1 - i - cc, i), (w - 1 - i, i + cc), (w - 1 - i, h - 1 - i - cc),
                (w - 1 - i - cc, h - 1 - i), (i + cc, h - 1 - i), (i, h - 1 - i - cc), (i, i + cc)]
    d.polygon(octagon(0, c), fill=INK)                        # the rim
    band = max(2, round(2 * k))
    face = band + max(3, round(4 * k))
    # the band: light on the top and left edges, dark on the bottom and right (a bevel), drawn as two halves
    d.polygon(octagon(band, c), fill=(36, 32, 30, 255))
    d.polygon([(band + c, band), (w - 1 - band - c, band), (w - 1 - band, band + c), (band, h - 1 - band - c),
               (band, band + c)], fill=(84, 76, 70, 255))
    d.polygon(octagon(face, max(2, c - face // 2)), fill=INK)
    # the face: blackened iron, a slight vertical falloff and pitting (fixed seed: the same plate every frame)
    fx0, fy0 = face + 1, face + 1
    fw, fh = w - 2 * face - 2, h - 2 * face - 2
    if fw > 0 and fh > 0:
        rng = np.random.default_rng(7)
        base = np.linspace(30, 18, fh)[:, None] + np.zeros((1, fw))
        noise = rng.normal(0, 3.2, (fh, fw)) + np.repeat(np.repeat(rng.normal(0, 2.5, (fh // 3 + 1, fw // 3 + 1)),
                                                                   3, 0), 3, 1)[:fh, :fw]
        v = np.clip(base + noise, 8, 60)
        rgb = np.stack([v * 1.08, v * 0.9, v * 0.82], -1).clip(0, 255).astype('uint8')
        tex = Image.fromarray(rgb, 'RGB').convert('RGBA')
        mask = Image.new('L', (w, h), 0)
        ImageDraw.Draw(mask).polygon(octagon(fx0, max(2, c - face // 2)), fill=255)
        full = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        full.paste(tex, (fx0, fy0))
        img.paste(full, (0, 0), mask)
    d = ImageDraw.Draw(img)
    d.polygon(octagon(face + 1, max(2, c - face // 2)), outline=(92, 28, 16, 255))     # the ember hairline
    r = max(1.5, 2.4 * k)
    for x, y in ((face + 2 + c * 0.6, face + 2 + c * 0.6), (w - face - 3 - c * 0.6, face + 2 + c * 0.6),
                 (face + 2 + c * 0.6, h - face - 3 - c * 0.6), (w - face - 3 - c * 0.6, h - face - 3 - c * 0.6)):
        d.ellipse((x - r - 1, y - r - 1, x + r + 1, y + r + 1), fill=INK)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(96, 88, 80, 255))
        d.ellipse((x - r * 0.9, y - r * 0.9, x + r * 0.1, y + r * 0.1), fill=(170, 158, 144, 255))
    if socket:
        x0, y0, x1, y1 = (round(v) for v in socket)
        sc = max(2, round(5 * k))
        pts = [(x0 + sc, y0), (x1 - sc, y0), (x1, y0 + sc), (x1, y1 - sc), (x1 - sc, y1), (x0 + sc, y1),
               (x0, y1 - sc), (x0, y0 + sc)]
        d.polygon(pts, fill=(9, 7, 7, 255), outline=INK)
        d.line([(x0 + sc, y1), (x1 - sc, y1), (x1, y1 - sc), (x1, y0 + sc)], fill=(70, 62, 56, 255), width=1)  # lit lip
        d.line([(x0 + 1, y1 - sc), (x0 + 1, y0 + sc), (x0 + sc, y0 + 1), (x1 - sc, y0 + 1)], fill=(0, 0, 0, 255),
               width=max(1, round(2 * k)))                                                   # inner shadow
    return img


GENERATORS = {
    'demon': lambda h: draw_demon(h / DEMON_H, 'talk'),
    'demon_warn': lambda h: draw_demon(h / DEMON_H, 'warn'),
}
ICONS = ('pivot', 'seek', 'risk', 'commit', 'stats', 'speed', 'then', 'rosary', 'weight')
for _k in ICONS:
    GENERATORS['icon_' + _k] = (lambda kind: lambda h: draw_icon(kind, h))(_k)


SHIPPED = ('demon', 'demon_warn', 'icon_rosary', 'icon_speed', 'icon_weight')   # the images the overlay draws (esp.py)
MASTER = 4                                                        # PNG px per design unit: downscaled at runtime


def export(out_dir=ART_DIR, names=SHIPPED):
    """Write the named generated images as PNGs (RGBA, hard alpha) into out_dir: the shipped art."""
    os.makedirs(out_dir, exist_ok=True)
    paths_out = []
    for name in names:
        img = GENERATORS[name](DEMON_H * MASTER if name.startswith('demon') else 24 * MASTER)
        path = os.path.join(out_dir, name + '.png')
        img.save(path, optimize=True)
        paths_out.append((path, img.size))
    return paths_out


def size_of(name, height):
    """(width, height) in px of the image `name` drawn at `height` (generated art keeps its aspect)."""
    if name.startswith('demon'):
        return round(DEMON_W * height / DEMON_H), round(height)
    return round(height), round(height)


def load(name, height, art_dir=ART_DIR):
    """PIL RGBA image `name` at `height` px: assets/demon/<name>.png when that file exists (real art, scaled to the
    height and hard-edged like the generated art), otherwise generated."""
    path = os.path.join(art_dir, name + '.png')
    if os.path.exists(path):
        try:
            src = Image.open(path).convert('RGBA')
            w = max(1, round(src.width * height / src.height))
            img = src.resize((w, height), Image.LANCZOS)
            img.putalpha(img.getchannel('A').point(lambda v: 255 if v >= 128 else 0))
            log.info('art: %s from %s (%dx%d)', name, path, w, height)
            return img
        except Exception:
            log.warning('art: %s unreadable, using the generated one', path, exc_info=True)
    gen = GENERATORS.get(name)
    if gen is None:
        raise KeyError('no art named %r' % name)
    img = gen(height)
    log.info('art: %s generated at %d px', name, height)
    return img


class Images:
    """Tk PhotoImages by (name, height), made on first use (load()). Keeps the references alive: Tk drops an image
    that Python forgets."""

    def __init__(self, master, art_dir=ART_DIR):
        self.master, self.art_dir = master, art_dir
        self.cache = {}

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
        img = self.cache.get(key)
        if img is None:
            from PIL import ImageTk
            if sum(1 for c in self.cache if c[0] == 'plate') > 12:          # a resized window: drop old plates
                for c in [c for c in self.cache if c[0] == 'plate']:
                    del self.cache[c]
            img = self.cache[key] = ImageTk.PhotoImage(draw_plate(w, h, k, socket), master=self.master)
            log.info('art: panel plate %dx%d', w, h)
        return img


def flatten(img, key=(1, 1, 1)):
    """The image on the overlay's transparent key colour (what the overlay window shows): for tests and previews."""
    bg = Image.new('RGBA', img.size, key + (255,))
    return Image.alpha_composite(bg, img)


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else ART_DIR
    for path, size in export(out):
        print('wrote', path, '%dx%d' % size)
