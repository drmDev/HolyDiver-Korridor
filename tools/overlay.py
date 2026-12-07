"""Transparent, click-through overlay window over the KORRIDOR game window. Draws only; reads nothing itself.

Usage from other modules:
    ov = Overlay(root); ov.follow_game(); ov.draw(shapes)
shapes: list of ('path', [x, y, ...], color, width) (a polyline, far cheaper than many lines) | ('rect', x0, y0, x1, y1, color, width) | ('line', x0, y0, x1, y1, color, width)
        | ('text', x, y, str, color, size) | ('circle', x, y, r, color, width)
        | ('plaque', cx, y_top, [(str, color, size, serif), ...]): several centred lines in one framed plaque
        | ('image', x, y, name, height, anchor): procedural / replaceable art (demon_art.Images)
        | ('bubble', x0, y0, x1, y1, tail_x, tail_y, [(str, color, size, serif), ...]): the demon's speech bubble
        | ('plate', x0, y0, x1, y1, k, (sx0, sy0, sx1, sy1)): the info panel's iron plaque with its speed slot
"""
import ctypes
import ctypes.wintypes as wt
import math
import tkinter as tk
import tkinter.font as tkfont
import logging

log = logging.getLogger("overlay")

KEY = '#010101'          # transparent color key
user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80000, 0x20, 0x80, 0x08000000


# --- house style: hell. Blood-black plates in a crimson rim with a hot ember edge, spiked banner ends with ember
# chevrons, gold and parchment serif lettering; the demon advisor (demon_art) perches on the info panel and talks
# in a jagged bubble. The info panel, the hint plaques and the rune pick share it.
P_PLATE, P_BAND, P_BRONZE, P_HAIR = '#170606', '#2a0a09', '#8e1c12', '#4a130d'
P_EMBER, P_EMBER_DIM = '#ff5a24', '#b8341a'      # the hot edge of every frame, and its dim echo
P_GOLD, P_AMBER, P_PARCH, P_LABEL, P_DIM = '#ffc95a', '#ff9a3a', '#f3e4c8', '#d0905e', '#9a8478'
P_GREEN, P_RED, P_CYAN = '#93e06c', '#ff4a3a', '#72d2ea'
P_CHIP, P_CHIP_LIT, P_GREEN_DIM = '#220908', '#14240c', '#3f6e2a'   # panel row chips; the lit one
INK = '#0b0304'
# hint text arrives in the bright marker colours (green = good, red = bad...): on a plaque it is set in the
# matching tone of the theme, so a hint reads as part of the same UI as the panel
TONE = {'#6dff3a': P_GREEN, '#ff3b30': P_RED, '#ffb000': P_GOLD, '#f2efe6': P_PARCH, '#8d9199': P_DIM,
        '#2fd8ff': P_CYAN}
FONT_FAMILIES = ('Bahnschrift SemiBold Condensed', 'Bahnschrift', 'Segoe UI')
# the info panel's build words: an old-style serif close to the game's own lettering (the game ships no font file,
# its text is baked into texture atlases)
SERIF_FAMILIES = ('Palatino Linotype', 'Book Antiqua', 'Constantia', 'Georgia')
# the aggressive display face (assets/fonts, SIL OFL, loaded privately for this process): 'display' for headlines
# (build name, the demon's punchline, plaque headlines)
FONT_FILES = {'display': ('PirataOne-Regular.ttf', 'Pirata One')}
PLATE_MIN_SIZE = 14           # smaller text stays plain (it sits on top of other marks)
_fonts = {}


def chamfer(x0, y0, x1, y1, c):
    """Rectangle with the top-left and bottom-right corners cut: the plate shape of every label."""
    return [x0 + c, y0, x1, y0, x1, y1 - c, x1 - c, y1, x0, y1, x0, y0 + c]


def diamond(x, y, r):
    """A small rhombus: the stud of the plaques and of the rune pick ring."""
    return [x, y - r, x + r * 0.75, y, x, y + r, x - r * 0.75, y]


def spiked(x0, y0, x1, y1):
    """Banner outline with pointed ends: the plate shape of every plaque."""
    e, m = (y1 - y0) * 0.38, (y0 + y1) / 2
    return [x0 + e, y0, x1 - e, y0, x1, m, x1 - e, y1, x0 + e, y1, x0, m]


def jagged(x0, y0, x1, y1, tx, ty, teeth=7):
    """The speech bubble: a rounded box whose edge zigzags a little (a demon does not speak in smooth bubbles),
    with a sharp tail to (tx, ty) out of the side nearest to it."""
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    pts = []
    n = teeth * 4
    tail_a = math.atan2((ty - cy) / ry, (tx - cx) / rx)
    for i in range(n):
        a = 2 * math.pi * i / n - math.pi
        da = (a - tail_a + math.pi) % (2 * math.pi) - math.pi
        if abs(da) < math.pi / n * 0.75:                 # a slim tail base: a pointer, not a wedge
            if not any(p == (tx, ty) for p in zip(pts[::2], pts[1::2])):
                pts += [tx, ty]
            continue
        # a squarish superellipse with every other point pushed out: the zigzag edge
        c, s_ = math.cos(a), math.sin(a)
        k = 1.0 + (0.07 if i % 2 else -0.02)
        px = cx + rx * k * math.copysign(abs(c) ** 0.55, c)
        py = cy + ry * k * math.copysign(abs(s_) ** 0.55, s_)
        pts += [px, py]
    return pts


def hexagon(x, y, r):
    return [c for k in range(6) for c in (x + r * math.cos(math.radians(60 * k - 90)),
                                          y + r * math.sin(math.radians(60 * k - 90)))]


def load_private_fonts(font_dir=None):
    """Register the bundled font files for this process only (GDI AddFontResourceEx, FR_PRIVATE), so Tk can use them
    without installing anything. Returns {style: family} for the ones that loaded; each failure is logged."""
    import os
    import paths
    font_dir = font_dir or os.path.join(paths.ROOT, 'assets', 'fonts')
    out = {}
    for style, (fname, family) in FONT_FILES.items():
        path = os.path.join(font_dir, fname)
        try:
            if os.path.exists(path) and ctypes.windll.gdi32.AddFontResourceExW(path, 0x10, 0) > 0:   # FR_PRIVATE
                out[style] = family
            else:
                log.warning('font %s not loaded (%s)', family, path if os.path.exists(path) else 'file missing')
        except Exception:
            log.warning('font %s not loaded', family, exc_info=True)
    return out


def game_rect(title='KORRIDOR'):
    """Client area of the game window in screen pixels: (x, y, w, h) or None."""
    hwnd = user32.FindWindowW(None, title)
    if not hwnd or user32.IsIconic(hwnd):
        return None
    r = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, r.right - r.left, r.bottom - r.top


def game_is_foreground(title='KORRIDOR'):
    return user32.GetForegroundWindow() == user32.FindWindowW(None, title)


def foreground_title():
    """Title of the active window (for logs: why a key pressed elsewhere was ignored)."""
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(user32.GetForegroundWindow(), buf, 256)
    return buf.value


class Overlay:
    def __init__(self, master):
        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes('-topmost', True)
        self.win.configure(bg=KEY)
        self.win.attributes('-transparentcolor', KEY)
        self.canvas = tk.Canvas(self.win, bg=KEY, highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.win.update_idletasks()
        hwnd = user32.GetParent(self.win.winfo_id())
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW
                              | WS_EX_NOACTIVATE)
        self.rect = None
        self.visible = True
        self.last = None                    # shapes of the previous frame: an unchanged frame is not redrawn
        self.widths = {}                    # (size, serif, text) -> measured width
        loaded = load_private_fonts()
        fams = set(tkfont.families(self.win))
        self.family = next((f for f in FONT_FAMILIES if f in fams), 'Segoe UI')
        self.serif = next((f for f in SERIF_FAMILIES if f in fams), self.family)
        # display falls back to the serif when the bundled font is missing
        self.styles = {'display': loaded.get('display') if loaded.get('display') in fams else self.serif}
        log.info('overlay fonts: sans %s, serif %s, display %s', self.family, self.serif, self.styles['display'])
        self.images = None                  # demon_art.Images, made on the first 'image' shape

    def font(self, size, serif=False):
        """serif: False (condensed sans), True (old-style serif), or the style name 'display'."""
        key = (size, serif)
        if key not in _fonts:
            styles = getattr(self, 'styles', {})
            if isinstance(serif, str) and serif in styles:
                fam, weight = styles[serif], 'normal'            # the display faces are heavy already
            else:
                fam, weight = (getattr(self, 'serif', self.family) if serif else self.family), 'bold'
            _fonts[key] = tkfont.Font(root=self.win, family=fam, size=size, weight=weight)
        return _fonts[key]

    def measure(self, text, size, serif=True):
        tw = self.widths.get((size, serif, text))
        if tw is None:
            if len(self.widths) > 500:
                self.widths.clear()
            tw = self.widths[(size, serif, text)] = self.font(size, serif).measure(text)
        return tw

    def frame(self, x0, y0, x1, y1, accent):
        """The plaque: a banner with pointed ends. A hard shadow, a thick black rim, a crimson band with a hot ember
        edge (the glow, faked with solid strokes: the window has no alpha), a blood-black plate, a dark inner
        hairline; little horns at both ends and an ember chevron beyond each point, in the accent colour."""
        c, m = self.canvas, (y0 + y1) / 2
        hh = y1 - y0
        e = hh * 0.38
        c.create_polygon(spiked(x0 + 3, y0 + 4, x1 + 3, y1 + 4), fill=INK, outline=INK, width=6)
        for side in (-1, 1):                     # horns: spikes rising from both ends of the top edge
            bx = x0 + e if side < 0 else x1 - e
            for dy, sgn in ((y0, -1), (y1, 1)):
                tip = (bx + side * hh * 0.42, dy + sgn * hh * 0.26)
                pts = [bx - side * hh * 0.05, dy, bx + side * hh * 0.22, dy, *tip]
                c.create_polygon(pts, fill=P_BRONZE, outline=INK, width=2)
        c.create_polygon(spiked(x0, y0, x1, y1), fill=P_PLATE, outline=INK, width=6)
        c.create_polygon(spiked(x0, y0, x1, y1), fill='', outline=P_BRONZE, width=3)
        c.create_polygon(spiked(x0, y0, x1, y1), fill='', outline=P_EMBER, width=1)
        c.create_polygon(spiked(x0 + 6, y0 + 5, x1 - 6, y1 - 5), fill='', outline=P_HAIR, width=1)
        r = min(9, hh / 4)
        for x, side in ((x0, -1), (x1, 1)):      # chevrons pointing out of the banner's ends
            cx = x + side * (r + 6)
            pts = [cx - side * r * 0.5, m - r, cx + side * r * 0.5, m, cx - side * r * 0.5, m + r]
            c.create_line(*pts, fill=INK, width=6, capstyle='round', joinstyle='miter')
            c.create_line(*pts, fill=accent, width=3, capstyle='round', joinstyle='miter')

    def label_box(self, x, y, text, size, left=False):
        """(x0, y0, x1, y1, plated) of a 'text' / 'textl' label as label() draws it: the banner's frame for a big
        label, the bare text for a small one. esp.declutter uses it, so labels are kept apart by their real size."""
        f = self.font(size, True)
        tw, th = self.measure(text, size), f.metrics('linespace')
        if size < PLATE_MIN_SIZE or len(text) < 2:
            x0 = x if left else x - tw / 2
            return x0, y - th / 2, x0 + tw, y + th / 2, False
        pad = 16 + size * 0.3 + th * 0.35                 # room for the pointed ends
        x0 = x - pad if left else x - tw / 2 - pad
        return x0, y - th / 2 - 5, x0 + tw + 2 * pad, y + th / 2 + 5, True

    def label(self, x, y, text, col, size, left):
        """Text: big labels sit on a framed plaque in serif (the theme's tone of `col`), small ones get a hard
        shadow only (they sit on top of other marks)."""
        c, col = self.canvas, TONE.get(col, col)
        f = self.font(size, True)
        x0, y0, x1, y1, plated = self.label_box(x, y, text, size, left)
        if not plated:
            anchor = 'w' if left else 'center'
            c.create_text(x + 1, y + 1, text=text, fill=INK, font=f, anchor=anchor)
            c.create_text(x, y, text=text, fill=col, font=f, anchor=anchor)
            return
        pad = 16 + size * 0.3 + f.metrics('linespace') * 0.35
        self.frame(x0, y0, x1, y1, col)
        c.create_text(x0 + pad + 1, y + 1, text=text, fill=INK, font=f, anchor='w')
        c.create_text(x0 + pad, y, text=text, fill=col, font=f, anchor='w')

    def plaque(self, cx, y, lines):
        """Several centred lines on one plaque (a kicker, a headline, a reason): [(text, colour, size, serif)].
        A bronze rule with a stud separates the first line when it is a small kicker."""
        c = self.canvas
        lines = [(t, TONE.get(col, col), size, serif) for t, col, size, serif in lines if t]
        if not lines:
            return
        top = max(size for _, _, size, _ in lines)                # the headline is set in the display face
        lines = [(t, col, int(size * 1.15), 'display') if serif is True and size == top and size >= 18
                 else (t, col, size, serif) for t, col, size, serif in lines]
        hs = [self.font(size, serif).metrics('linespace') for _, _, size, serif in lines]
        gap = 8
        tw = max(self.measure(t, size, serif) for t, _, size, serif in lines)
        y0 = y
        y1 = y0 + 12 + sum(hs) + gap * (len(lines) - 1) + 12
        pad = 22 + max(size for _, _, size, _ in lines) * 0.4 + (y1 - y0) * 0.3     # room for the pointed ends
        x0, x1 = cx - tw / 2 - pad, cx + tw / 2 + pad
        self.frame(x0, y0, x1, y1, max(lines, key=lambda l: l[2])[1])     # studs in the headline's colour
        yy = y0 + 12
        for n, ((t, col, size, serif), lh) in enumerate(zip(lines, hs)):
            c.create_text(cx + 1, yy + lh / 2 + 1, text=t, fill=INK, font=self.font(size, serif))
            c.create_text(cx, yy + lh / 2, text=t, fill=col, font=self.font(size, serif))
            yy += lh + gap
            if n == 0 and len(lines) > 1 and size < 14:          # kicker: rule  ◆  rule
                ry, half = yy - gap / 2 - 1, min(tw / 2, 120)
                c.create_line(cx - half, ry, cx - 9, ry, fill=P_EMBER_DIM, width=1)
                c.create_line(cx + 9, ry, cx + half, ry, fill=P_EMBER_DIM, width=1)
                c.create_polygon(diamond(cx, ry, 4), fill=P_EMBER, outline='')

    def bubble(self, x0, y0, x1, y1, tx, ty, lines):
        """The demon's speech bubble: a jagged box with a tail to the demon's mouth, a blood-black fill in a thick
        black rim with an ember edge; lines centred, [(text, colour, size, serif)]."""
        c = self.canvas
        pts = jagged(x0, y0, x1, y1, tx, ty)
        c.create_polygon([v + 3 for v in pts], fill=INK, outline=INK, width=5)
        c.create_polygon(pts, fill=P_BAND, outline=INK, width=6)
        c.create_polygon(pts, fill='', outline=P_EMBER, width=2)
        lines = [l for l in lines if l[0]]
        hs = [self.font(size, serif).metrics('linespace') for _, _, size, serif in lines]
        yy = (y0 + y1) / 2 - sum(hs) / 2
        cx = (x0 + x1) / 2
        for (t, col, size, serif), lh in zip(lines, hs):
            f = self.font(size, serif)
            c.create_text(cx + 2, yy + lh / 2 + 2, text=t, fill=INK, font=f)
            c.create_text(cx, yy + lh / 2, text=t, fill=col, font=f)
            yy += lh

    def image(self, x, y, name, height, anchor='nw'):
        if self.images is None:
            import demon_art
            self.images = demon_art.Images(self.win)
        self.canvas.create_image(x, y, image=self.images.get(name, height), anchor=anchor)

    def plate(self, x0, y0, x1, y1, k, slot=None):
        """The info panel's iron plaque (demon_art.draw_plate), slot in screen px (the speed slot)."""
        if self.images is None:
            import demon_art
            self.images = demon_art.Images(self.win)
        rel = (slot[0] - x0, slot[1] - y0, slot[2] - x0, slot[3] - y0) if slot else None
        self.canvas.create_image(x0, y0, image=self.images.plate(x1 - x0, y1 - y0, k, rel), anchor='nw')

    def follow_game(self):
        r = game_rect()
        if r and r[2] > 0 and r != self.rect:
            self.rect = r
            self.win.geometry('%dx%d+%d+%d' % (r[2], r[3], r[0], r[1]))
        return self.rect

    def show(self, on):
        """Hide by clearing the canvas, never by withdraw(): a withdrawn overrideredirect window that comes back
        (deiconify) can flash at the top-left corner with its old size and stale content before follow_game moves
        it, which showed as a glitchy copy of the info panel when the overlay toggled fast (boss intro, Epiphany).
        An empty canvas on the transparent, click-through window shows nothing."""
        if on != self.visible:
            self.visible = on
            log.debug('overlay %s', 'shown' if on else 'hidden')
            if not on:
                self.canvas.delete('all')
                self.last = None                # the next draw repaints everything

    def draw(self, shapes):
        if not self.visible or shapes == self.last:
            return
        self.last = list(shapes)
        c = self.canvas
        c.delete('all')
        for s in shapes:
            kind = s[0]
            if kind == 'rect':
                c.create_rectangle(s[1], s[2], s[3], s[4], outline=s[5], width=s[6])
            elif kind == 'line':
                c.create_line(s[1], s[2], s[3], s[4], fill=INK, width=s[6] + 3)      # dark under-stroke
                c.create_line(s[1], s[2], s[3], s[4], fill=s[5], width=s[6])
            elif kind == 'path':                        # ('path', [x0,y0,x1,y1,...], color, width): ONE polyline item
                c.create_line(*s[1], fill=INK, width=s[3] + 3)
                c.create_line(*s[1], fill=s[2], width=s[3])
            elif kind == 'circle':
                c.create_oval(s[1] - s[3], s[2] - s[3], s[1] + s[3], s[2] + s[3], outline=s[4], width=s[5])
            elif kind == 'poly':                        # ('poly', [x0,y0,...], fill, outline, width, stipple)
                c.create_polygon(*s[1], fill=s[2], outline=s[3], width=s[4], stipple=s[5])
            elif kind == 'badge':                       # ('badge', x, y, r, color, symbol): neon hexagon with a mark
                r = s[3]
                c.create_polygon(hexagon(s[1], s[2], r + 5), fill=INK, outline='')
                c.create_polygon(hexagon(s[1], s[2], r + 1), fill=s[4], outline='#f4f4ec', width=2)
                c.create_text(s[1], s[2], text=s[5], fill=INK, font=('Segoe UI Symbol', max(8, int(r * 1.0)), 'bold'))
            elif kind == 'rule':                        # ('rule', x0, y, x1, color): a thin flat line (panel divider)
                c.create_line(s[1], s[2], s[3], s[2], fill=s[4], width=1)
            elif kind == 'textp':                       # ('textp', x, y, str, color, size[, 'serif'][, anchor])
                style = s[6] if len(s) > 6 else None                       # plain text at any size, with a shadow
                f = self.font(s[5], style if style == 'display' else style == 'serif')
                anchor = s[7] if len(s) > 7 else 'w'
                c.create_text(s[1] + 1, s[2] + 1, text=s[3], fill=INK, font=f, anchor=anchor)
                c.create_text(s[1], s[2], text=s[3], fill=s[4], font=f, anchor=anchor)
            elif kind in ('text', 'textl'):             # ('text'|'textl', x, y, str, color, size); textl is left-aligned
                self.label(s[1], s[2], s[3], s[4], s[5], kind == 'textl')
            elif kind == 'plaque':                      # ('plaque', cx, y_top, [(str, color, size, serif), ...])
                self.plaque(s[1], s[2], s[3])
            elif kind == 'image':                       # ('image', x, y, name, height, anchor)
                try:
                    self.image(*s[1:])
                except Exception:
                    if s[3] not in getattr(self, '_bad_art', set()):
                        self.__dict__.setdefault('_bad_art', set()).add(s[3])
                        log.warning('art %s could not be drawn', s[3], exc_info=True)
            elif kind == 'bubble':                      # ('bubble', x0, y0, x1, y1, tail_x, tail_y, lines)
                self.bubble(*s[1:])
            elif kind == 'plate':                       # ('plate', x0, y0, x1, y1, k, slot): the panel's plaque
                try:
                    self.plate(*s[1:])
                except Exception:
                    if not getattr(self, '_bad_plate', False):
                        self._bad_plate = True
                        log.warning('panel plate could not be drawn', exc_info=True)
                    c.create_rectangle(s[1], s[2], s[3], s[4], fill=P_PLATE, outline=INK, width=3)


if __name__ == '__main__':
    # visual self-test: frame + crosshair over the game window for 5 seconds
    root = tk.Tk()
    root.withdraw()
    ov = Overlay(root)
    r = ov.follow_game()
    print('game rect', r)
    if r:
        w, h = r[2], r[3]
        ov.draw([('rect', 4, 4, w - 4, h - 4, '#7bd88f', 3), ('line', w / 2 - 30, h / 2, w / 2 + 30, h / 2, '#ffcc66', 2),
                 ('line', w / 2, h / 2 - 30, w / 2, h / 2 + 30, '#ffcc66', 2),
                 ('text', w / 2, 40, 'KORRIDOR overlay test', '#ffcc66', 16)])
    root.after(5000, root.destroy)
    root.mainloop()
