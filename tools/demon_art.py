"""Procedural placeholder art for the overlay's advisor: a demonic paperclip ("the demon") that perches on the info
panel and gives the most urgent advice in a speech bubble, plus the panel's row icons.

Drawn with Pillow at 4x and scaled down. The overlay window has no real alpha (a colour key makes one colour
transparent), so every pixel ends up either opaque or fully transparent; every shape has a black outline, so the
hard outer edge reads as part of the outline.

Real art can replace it later: a PNG at assets/demon/<name>.png (e.g. assets/demon/demon.png) is used instead of the
generated one and scaled to the same height. Run `python tools/demon_art.py [folder]` to write the generated
images there for a look (default: assets/demon/preview).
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
DEMON_W, DEMON_H = 150, 162              # design units of the demon (1 unit = 1 px at 1080p)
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
FIRE = [(255, 252, 220), (255, 226, 92), (255, 150, 30), (226, 62, 16), (140, 18, 8)]    # core to rim
FIRE_EDGE = (74, 8, 4, 255)


def tongue(cx, base, w, h, lean, phase, n=16):
    """Outline of one flame tongue: wide at the base, a wavering body, a thin tip curling to the side."""
    left, right = [], []
    for k in range(n + 1):
        t = k / n
        y = base - h * t
        half = w / 2 * (1 - t) ** 0.85 * (1 + 0.18 * math.sin(phase + t * 7.0))
        xc = cx + lean * h * t ** 1.7 + 0.1 * w * math.sin(phase * 1.3 + t * 5.5)
        left.append((xc - half, y))
        right.append((xc + half, y))
    return left + right[::-1]


def fire(p, flames):
    """Layered flames: each tongue drawn rim to core (deep red, orange, yellow, a white-hot heart near the base),
    the inner layers shorter and narrower on the same base; a thin dark-red edge, no black outline."""
    for cx, base, w, h, lean, phase, hot in flames:
        layers = FIRE[1:] if not hot else FIRE
        for i, col in enumerate(reversed(layers)):          # rim first
            f = 1 - i / (len(layers) + 0.6)
            pts = tongue(cx, base, w * f, h * f ** 1.25, lean, phase)
            if i == 0:
                p.line(pts + [pts[0]], 1.4, FIRE_EDGE)
            p.d.polygon(p.P(pts), fill=col + (255,))


def draw_demon(scale=1.0, mood='talk'):
    """PIL RGBA image of the demon at `scale` (1.0 = DEMON_W x DEMON_H px). mood: 'talk' (grin) or 'warn'
    (snarl, angrier brows, white-hot eyes) for danger advice."""
    W, H = max(1, round(DEMON_W * scale)), max(1, round(DEMON_H * scale))
    p = Pen(DEMON_W, DEMON_H, scale)
    hot = mood == 'warn'

    # back flames (darker, taller) rising from the panel edge behind him
    fire(p, [(18, 162, 20, 34, -0.35, 0.3, False), (38, 162, 26, 52, -0.2, 2.6, False),
             (62, 162, 22, 40, -0.1, 4.4, False), (98, 162, 22, 42, 0.1, 1.5, False),
             (120, 162, 26, 54, 0.22, 3.7, False), (140, 162, 20, 36, 0.35, 5.6, False)])

    # tail: a whip from the lower left with a spade tip
    tail = smooth([(60, 132), (40, 142), (22, 134), (14, 118), (20, 102)])
    p.tube(tail, 7, [(80, 8, 10), (170, 26, 22), (220, 60, 44)], outline=3)
    p.poly([(20, 90), (30, 106), (20, 101), (10, 106)], (205, 34, 26, 255))

    # horns: shorter and curved, blood red at the base fading to bone at the tip, with dark ridges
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

    # front flames: shorter, hotter tongues licking up around his base
    fire(p, [(28, 162, 18, 26, -0.3, 1.2, True), (48, 162, 20, 32, -0.15, 3.3, True),
             (66, 162, 16, 22, 0.1, 5.1, True), (80, 162, 18, 28, 0.0, 2.2, True),
             (96, 162, 16, 24, -0.1, 0.7, True), (112, 162, 18, 30, 0.2, 4.6, True),
             (132, 162, 16, 22, 0.3, 6.0, True)])
    for ex, ey, r in ((34, 112, 1.6), (126, 104, 1.3), (62, 104, 1.1), (100, 98, 1.2)):      # embers
        p.ellipse(ex, ey, r, r, (255, 190, 60, 255), outline=0.8)

    # clawed hand gripping the panel edge at the lower right (over the flames)
    arm = smooth([(102, 106), (116, 118), (122, 134)])
    p.tube(arm, 10, [(80, 8, 10), (180, 34, 28), (225, 70, 50)], outline=3)
    p.ellipse(123, 141, 10, 8, (190, 34, 28, 255))
    for fx in (114, 123, 132):
        claw = smooth([(fx, 142), (fx + 1, 152), (fx - 2, 160)])
        p.gradient_poly(taper(claw, 3.4, 0.5), (250, 238, 214, 255), (140, 118, 92, 255), 142, 160, outline=1.2)
    return p.done(W, H)


def draw_icon(kind, size=24):
    """Small panel row icons (PIL RGBA): 'pivot' (two arrows), 'seek' (target), 'risk' (warning triangle),
    'commit' (star), 'stats' (bars), anything else a chevron."""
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
    else:
        p.line([(7, 4), (16, 12), (7, 20)], 5.2, INK)
        p.line([(7, 4), (16, 12), (7, 20)], 3.0, (226, 196, 124))
    return p.done(size, size)


GENERATORS = {
    'demon': lambda h: draw_demon(h / DEMON_H, 'talk'),
    'demon_warn': lambda h: draw_demon(h / DEMON_H, 'warn'),
}
ICONS = ('pivot', 'seek', 'risk', 'commit', 'stats', 'then')
for _k in ICONS:
    GENERATORS['icon_' + _k] = (lambda kind: lambda h: draw_icon(kind, h))(_k)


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


def flatten(img, key=(1, 1, 1)):
    """The image on the overlay's transparent key colour (what the overlay window shows): for tests and previews."""
    bg = Image.new('RGBA', img.size, key + (255,))
    return Image.alpha_composite(bg, img)


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ART_DIR, 'preview')
    os.makedirs(out, exist_ok=True)
    for name, gen in GENERATORS.items():
        gen(DEMON_H * 2 if name.startswith('demon') else 48).save(os.path.join(out, name + '.png'))
    print('wrote', len(GENERATORS), 'images to', out)
