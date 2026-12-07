"""Transparent, click-through overlay window over the KORRIDOR game window. Draws only; reads nothing itself.

Usage from other modules:
    ov = Overlay(root); ov.follow_game(); ov.draw(shapes)
shapes: list of ('path', [x, y, ...], color, width) (a polyline, far cheaper than many lines) | ('rect', x0, y0, x1, y1, color, width) | ('line', x0, y0, x1, y1, color, width)
        | ('text', x, y, str, color, size) | ('circle', x, y, r, color, width)
        | ('plaque', cx, y_top, [(str, color, size, serif), ...]): several centred lines in one framed plaque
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


# --- house style: a grim dungeon (Diablo-like): warm black plates with cut corners in a bronze frame, gold and
# parchment serif lettering, small diamond studs. The info panel, the hint plaques and the rune pick share it.
P_PLATE, P_BAND, P_BRONZE, P_HAIR = '#110d0a', '#1e1712', '#8c6a36', '#3b2d1d'
P_GOLD, P_AMBER, P_PARCH, P_LABEL, P_DIM = '#f0c050', '#e0913a', '#ebe1ca', '#b0946a', '#8f8576'
P_GREEN, P_RED, P_CYAN = '#93d46c', '#ff5a4a', '#72d2ea'
INK = '#0b0d10'
# hint text arrives in the bright marker colours (green = good, red = bad...): on a plaque it is set in the
# matching tone of the theme, so a hint reads as part of the same UI as the panel
TONE = {'#6dff3a': P_GREEN, '#ff3b30': P_RED, '#ffb000': P_GOLD, '#f2efe6': P_PARCH, '#8d9199': P_DIM,
        '#2fd8ff': P_CYAN}
FONT_FAMILIES = ('Bahnschrift SemiBold Condensed', 'Bahnschrift', 'Segoe UI')
# the info panel's build words: an old-style serif close to the game's own lettering (the game ships no font file,
# its text is baked into texture atlases)
SERIF_FAMILIES = ('Palatino Linotype', 'Book Antiqua', 'Constantia', 'Georgia')
PLATE_MIN_SIZE = 14           # smaller text stays plain (it sits on top of other marks)
_fonts = {}


def chamfer(x0, y0, x1, y1, c):
    """Rectangle with the top-left and bottom-right corners cut: the plate shape of every label."""
    return [x0 + c, y0, x1, y0, x1, y1 - c, x1 - c, y1, x0, y1, x0, y0 + c]


def diamond(x, y, r):
    """A small rhombus: the stud of the plaques and of the rune pick ring."""
    return [x, y - r, x + r * 0.75, y, x, y + r, x - r * 0.75, y]


def hexagon(x, y, r):
    return [c for k in range(6) for c in (x + r * math.cos(math.radians(60 * k - 90)),
                                          y + r * math.sin(math.radians(60 * k - 90)))]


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
        fams = set(tkfont.families(self.win))
        self.family = next((f for f in FONT_FAMILIES if f in fams), 'Segoe UI')
        self.serif = next((f for f in SERIF_FAMILIES if f in fams), self.family)

    def font(self, size, serif=False):
        key = (size, serif)
        if key not in _fonts:
            fam = getattr(self, 'serif', self.family) if serif else self.family
            _fonts[key] = tkfont.Font(root=self.win, family=fam, size=size, weight='bold')
        return _fonts[key]

    def measure(self, text, size, serif=True):
        tw = self.widths.get((size, serif, text))
        if tw is None:
            if len(self.widths) > 500:
                self.widths.clear()
            tw = self.widths[(size, serif, text)] = self.font(size, serif).measure(text)
        return tw

    def frame(self, x0, y0, x1, y1, accent):
        """The plaque: a hard shadow, a warm black plate with cut corners in a bronze frame, a dark inner hairline,
        and a diamond stud in the accent colour on each side."""
        c, cut = self.canvas, min(10, (y1 - y0) / 3)
        c.create_polygon(chamfer(x0 + 3, y0 + 3, x1 + 3, y1 + 3, cut), fill=INK, outline='')
        c.create_polygon(chamfer(x0, y0, x1, y1, cut), fill=P_PLATE, outline=P_BRONZE, width=2)
        c.create_polygon(chamfer(x0 + 4, y0 + 4, x1 - 4, y1 - 4, max(2, cut - 3)), fill='', outline=P_HAIR, width=1)
        r = min(7, (y1 - y0) / 4)
        for x in (x0, x1):
            c.create_polygon(diamond(x, (y0 + y1) / 2, r + 2), fill=INK, outline='')
            c.create_polygon(diamond(x, (y0 + y1) / 2, r), fill=accent, outline=P_BRONZE, width=1)

    def label(self, x, y, text, col, size, left):
        """Text: big labels sit on a framed plaque in serif (the theme's tone of `col`), small ones get a hard
        shadow only (they sit on top of other marks)."""
        c, col = self.canvas, TONE.get(col, col)
        f = self.font(size, True)
        if size < PLATE_MIN_SIZE or len(text) < 2:
            anchor = 'w' if left else 'center'
            c.create_text(x + 1, y + 1, text=text, fill=INK, font=f, anchor=anchor)
            c.create_text(x, y, text=text, fill=col, font=f, anchor=anchor)
            return
        tw, th = self.measure(text, size), f.metrics('linespace')
        pad = 16 + size * 0.3
        x0 = x - pad if left else x - tw / 2 - pad
        x1, y0, y1 = x0 + tw + 2 * pad, y - th / 2 - 5, y + th / 2 + 5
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
        hs = [self.font(size, serif).metrics('linespace') for _, _, size, serif in lines]
        gap = 8
        pad = 22 + max(size for _, _, size, _ in lines) * 0.4
        tw = max(self.measure(t, size, serif) for t, _, size, serif in lines)
        x0, x1 = cx - tw / 2 - pad, cx + tw / 2 + pad
        y0 = y
        y1 = y0 + 12 + sum(hs) + gap * (len(lines) - 1) + 12
        self.frame(x0, y0, x1, y1, max(lines, key=lambda l: l[2])[1])     # studs in the headline's colour
        yy = y0 + 12
        for n, ((t, col, size, serif), lh) in enumerate(zip(lines, hs)):
            c.create_text(cx + 1, yy + lh / 2 + 1, text=t, fill=INK, font=self.font(size, serif))
            c.create_text(cx, yy + lh / 2, text=t, fill=col, font=self.font(size, serif))
            yy += lh + gap
            if n == 0 and len(lines) > 1 and size < 14:          # kicker: rule  ◆  rule
                ry, half = yy - gap / 2 - 1, min(tw / 2, 120)
                c.create_line(cx - half, ry, cx - 9, ry, fill=P_BRONZE, width=1)
                c.create_line(cx + 9, ry, cx + half, ry, fill=P_BRONZE, width=1)
                c.create_polygon(diamond(cx, ry, 4), fill=P_GOLD, outline='')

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
                f = self.font(s[5], len(s) > 6 and s[6] == 'serif')          # plain text at any size, with a shadow
                anchor = s[7] if len(s) > 7 else 'w'
                c.create_text(s[1] + 1, s[2] + 1, text=s[3], fill=INK, font=f, anchor=anchor)
                c.create_text(s[1], s[2], text=s[3], fill=s[4], font=f, anchor=anchor)
            elif kind in ('text', 'textl'):             # ('text'|'textl', x, y, str, color, size); textl is left-aligned
                self.label(s[1], s[2], s[3], s[4], s[5], kind == 'textl')
            elif kind == 'plaque':                      # ('plaque', cx, y_top, [(str, color, size, serif), ...])
                self.plaque(s[1], s[2], s[3])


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
