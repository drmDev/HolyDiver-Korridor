"""Transparent, click-through overlay window over the KORRIDOR game window. Draws only; reads nothing itself.

Usage from other modules:
    ov = Overlay(root); ov.follow_game(); ov.draw(shapes)
shapes: list of ('path', [x, y, ...], color, width) (a polyline, far cheaper than many lines) | ('rect', x0, y0, x1, y1, color, width) | ('line', x0, y0, x1, y1, color, width)
        | ('text', x, y, str, color, size) | ('circle', x, y, r, color, width)
        | ('plaque', cx, y_top, [(str, color, size, serif), ...][, 'left']): several centred lines of outlined
          lettering (the Holy Diver banner's look, no plate), a gold rule under a kicker or the headline; with 'left',
          cx is the plaque's left edge instead of its centre
        | ('image', x, y, name, height, anchor): procedural / replaceable art (panel_art.Images)
        | ('plate', x0, y0, x1, y1, k, (sx0, sy0, sx1, sy1)): the info panel's iron plaque with its speed slot
        | ('texto', x, y, str, color, size, style, anchor[, stroke, stroke_color]): outlined text, the Holy Diver
          banner's look (the info panel)
        | ('chip', cx, cy, str, color, size, above, above_color, above_size): a compact outlined word in `color`
          over a short hairline of it; `above` (may be '') in small outlined serif just over it (rune wall)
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
TINY = 16                                         # px: a window this narrow hides nothing (1x1 helper windows)
GW_HWNDPREV = 3                                   # GetWindow: the window above in the z-order
DWMWA_EXTENDED_FRAME_BOUNDS, DWMWA_CLOAKED = 9, 14
try:
    dwmapi = ctypes.windll.dwmapi
except OSError:                                   # no DWM: window rects with their invisible borders
    dwmapi = None


# --- house style: the title screen's Holy Diver banner. Lettering straight on the game, outlined in ink (outlined()),
# no plate: plaques, labels and chips are words in the meaning's colour (green good, red bad, gold), with gold rules
# and diamonds as the banner's dividers; Pirata One headlines and Cinzel numbers, as on the panel. The iron (frame(),
# iron()) is left for the small badges and as the fallback of the panel's old plate.
P_EMBER, P_EMBER_DIM = '#ff5a24', '#b8341a'      # the panel's ember hairline, and its dim echo (plaque kicker rule)
P_GOLD, P_AMBER, P_PARCH, P_LABEL, P_DIM = '#ffc95a', '#ff9a3a', '#f3e4c8', '#d0905e', '#9a8478'
P_BRASS = '#9a7a3c'                                 # the banner's rules (esp_style.P_BRASS)
P_GREEN, P_RED, P_CYAN = '#93e06c', '#ff4a3a', '#72d2ea'
INK = '#0b0304'
# the panel's iron (panel_art.draw_frame): the face, and the bevelled band lit from the top left
IRON_FACE, IRON_HI, IRON_LO = '#1e1714', '#544c46', '#24201e'
# hint text arrives in the bright marker colours (green = good, red = bad...): on a plaque it is set in the
# matching tone of the theme, so a hint reads as part of the same UI as the panel
TONE = {'#6dff3a': P_GREEN, '#ff3b30': P_RED, '#ffb000': P_GOLD, '#f2efe6': P_PARCH, '#8d9199': P_DIM,
        '#2fd8ff': P_CYAN}
FONT_FAMILIES = ('Bahnschrift SemiBold Condensed', 'Bahnschrift', 'Segoe UI')
# the info panel's build words: an old-style serif close to the game's own lettering (the game ships no font file,
# its text is baked into texture atlases)
SERIF_FAMILIES = ('Palatino Linotype', 'Book Antiqua', 'Constantia', 'Georgia')
# the aggressive display face (assets/fonts, SIL OFL, loaded privately for this process): 'display' for headlines
# (build name, plaque headlines)
# 'numeral': Cinzel (variable font, bold instance) for the panel's numbers: classical lining figures that read at a glance
FONT_FILES = {'display': ('PirataOne-Regular.ttf', 'Pirata One'), 'numeral': ('Cinzel-VariableFont.ttf', 'Cinzel')}
PLATE_MIN_SIZE = 14           # smaller text stays plain (it sits on top of other marks); bigger gets the diamonds
_fonts = {}


def octagon(x0, y0, x1, y1, c):
    """A box with cut corners (c px): the outline of the panel's iron plates, clockwise from the top left."""
    return [x0 + c, y0, x1 - c, y0, x1, y0 + c, x1, y1 - c, x1 - c, y1, x0 + c, y1, x0, y1 - c, x0, y0 + c]


def plate_k(h):
    """The panel_art scale of an iron plate h px tall (the panel's own plate is about 48 px at k 1)."""
    return min(1.5, max(0.5, h / 48))


def diamond(x, y, r):
    """A small rhombus: the stud of the plaques and of the rune pick ring."""
    return [x, y - r, x + r * 0.75, y, x, y + r, x - r * 0.75, y]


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


def window_title(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return buf.value


def foreground_title():
    """Title of the active window (for logs: why a key pressed elsewhere was ignored)."""
    return window_title(user32.GetForegroundWindow())


def _dwm(hwnd, attr, out):
    return dwmapi is not None and dwmapi.DwmGetWindowAttribute(hwnd, attr, ctypes.byref(out), ctypes.sizeof(out)) == 0


def _bounds(hwnd):
    """The window's visible rect (DWM's frame bounds: GetWindowRect adds the invisible resize borders)."""
    r = wt.RECT()
    if not _dwm(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, r):
        user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def overlaps(a, b):
    """Two (left, top, right, bottom) rects share some area."""
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def covering_window(title='KORRIDOR'):
    """The title of the first window above the game in the z-order that hides part of it, '' for an untitled one,
    None when nothing does (the game is in full view, e.g. the console on another monitor or beside it). Hidden,
    minimised, tiny (TINY) and cloaked windows (other virtual desktops, suspended apps) and click-through overlays (this one,
    Steam's, Discord's) hide nothing."""
    hwnd = user32.FindWindowW(None, title)
    rect = game_rect(title)
    if not hwnd or not rect:
        return ''
    x, y, w, h = rect
    game = (x, y, x + w, y + h)
    above = user32.GetWindow(hwnd, GW_HWNDPREV)
    for _ in range(2000):                         # the z-order can change under the walk: never loop forever
        if not above:
            return None
        cloaked = ctypes.c_int(0)
        if user32.IsWindowVisible(above) and not user32.IsIconic(above) and not (
                _dwm(above, DWMWA_CLOAKED, cloaked) and cloaked.value):
            ex = user32.GetWindowLongW(above, GWL_EXSTYLE)
            r = _bounds(above)
            if (not (ex & WS_EX_LAYERED and ex & WS_EX_TRANSPARENT) and min(r[2] - r[0], r[3] - r[1]) >= TINY
                    and overlaps(r, game)):
                return window_title(above)
        above = user32.GetWindow(above, GW_HWNDPREV)
    return ''


def game_in_view(title='KORRIDOR'):
    """(shown, cover): the overlay is drawn while the game is the active window, or while no window hides any of
    it (it was started from a console beside the game: no click into the game needed). cover: the covering window's
    title when hidden."""
    if game_is_foreground(title):
        return True, None
    cover = covering_window(title)
    return cover is None, cover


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
        self.styles = {'display': loaded.get('display') if loaded.get('display') in fams else self.serif,
                       'numeral': loaded.get('numeral') if loaded.get('numeral') in fams else self.family}
        log.debug('overlay fonts: sans %s, serif %s, display %s, numeral %s', self.family, self.serif,
                 self.styles['display'], self.styles['numeral'])
        self.images = None                  # panel_art.Images, made on the first 'image' shape

    def font(self, size, serif=False):
        """serif: False (condensed sans), True (old-style serif), or the style name 'display'."""
        key = (size, serif)
        if key not in _fonts:
            styles = getattr(self, 'styles', {})
            if isinstance(serif, str) and serif in styles:
                fam, weight = styles[serif], 'bold' if serif == 'numeral' else 'normal'   # the display face is heavy already
            else:
                fam, weight = (getattr(self, 'serif', self.family) if serif else self.family), 'bold'
            _fonts[key] = tkfont.Font(root=self.win, family=fam, size=size, weight=weight)
        return _fonts[key]

    def outlined(self, x, y, text, color, size, style=None, anchor='w', stroke=2, stroke_color=INK):
        """Text with a dark outline all round, as on the title screen's Holy Diver banner (title_banner.py): no plate
        under it, the outline keeps it readable on the game. style: 'display', 'numeral', 'serif' or None (sans)."""
        f = self.font(size, style if style in ('display', 'numeral') else style == 'serif')
        c = self.canvas
        r = max(1, int(stroke))
        for dx, dy in ((-r, 0), (r, 0), (0, -r), (0, r), (-r, -r), (r, -r), (-r, r), (r, r)):
            c.create_text(x + dx, y + dy, text=text, fill=stroke_color, font=f, anchor=anchor)
        c.create_text(x, y, text=text, fill=color, font=f, anchor=anchor)

    def measure(self, text, size, serif=True):
        tw = self.widths.get((size, serif, text))
        if tw is None:
            if len(self.widths) > 500:
                self.widths.clear()
            tw = self.widths[(size, serif, text)] = self.font(size, serif).measure(text)
        return tw

    def frame(self, x0, y0, x1, y1, accent):
        """The plaque: the info panel's own iron plate (panel_art's panel_frame, 9-sliced to this size) with a thin
        hairline in `accent` inside the band, so the plaque's meaning (green, red, gold) shows on neutral iron. Should
        the image fail, the flat iron of iron() stands in (logged once)."""
        k = plate_k(y1 - y0)
        try:
            self.plate(x0, y0, x1, y1, k)
        except Exception:
            if not getattr(self, '_bad_plate', False):
                self._bad_plate = True
                log.warning('iron plate could not be drawn, using the flat one', exc_info=True)
            self.iron(x0, y0, x1, y1, accent)
            return
        i = 6 * k + 1                            # the face's edge in panel_art (band + inner, design units x k)
        self.canvas.create_polygon(octagon(x0 + i, y0 + i, x1 - i, y1 - i, max(2, 6 * k)), fill='', outline=accent,
                                   width=max(1, round(k)))

    @staticmethod
    def label_pad(size):
        """Room left and right of a big label's text: a gold diamond each side and a little air."""
        return 12 + size * 0.4

    @staticmethod
    def stroke_for(size):
        """The ink outline of lettering `size` points tall (thicker for big words, as on the banner)."""
        return max(2, round(size / 10))

    def gold_rule(self, cx, y, half):
        """The banner's divider: two brass lines and a gold diamond between them, inked."""
        c = self.canvas
        for xa, xb in ((cx - half, cx - 9), (cx + 9, cx + half)):
            c.create_line(xa, y, xb, y, fill=INK, width=4)
            c.create_line(xa, y, xb, y, fill=P_BRASS, width=2)
        c.create_polygon(diamond(cx, y, 5), fill=P_GOLD, outline=INK, width=1)

    def iron(self, x0, y0, x1, y1, accent, cut=None):
        """A small iron plate drawn with flat shapes (too small for the panel's texture to show): a hard shadow, a
        black rim, the bevelled band (light top left, dark bottom right), the dark face and a hairline in `accent`."""
        c = self.canvas
        k = min(8, (y1 - y0) / 4) if cut is None else cut
        c.create_polygon(octagon(x0 + 2, y0 + 3, x1 + 2, y1 + 3, k), fill=INK, outline=INK, width=4)
        c.create_polygon(octagon(x0, y0, x1, y1, k), fill=INK, outline=INK, width=3)
        b0, b1 = (x0 + 2, y0 + 2), (x1 - 2, y1 - 2)
        c.create_polygon(octagon(*b0, *b1, k - 1), fill=IRON_LO, outline='')
        c.create_polygon([b0[0] + k - 1, b0[1], b1[0] - k + 1, b0[1], b1[0], b0[1] + k - 1, b0[0], b1[1] - k + 1,
                          b0[0], b0[1] + k - 1], fill=IRON_HI, outline='')
        c.create_polygon(octagon(x0 + 4, y0 + 4, x1 - 4, y1 - 4, max(1, k - 2)), fill=IRON_FACE, outline=INK, width=1)
        c.create_polygon(octagon(x0 + 5, y0 + 5, x1 - 5, y1 - 5, max(1, k - 3)), fill='', outline=accent, width=1)

    def label_box(self, x, y, text, size, left=False):
        """(x0, y0, x1, y1, plated) of a 'text' / 'textl' label as label() draws it: the banner's frame for a big
        label, the bare text for a small one. esp.declutter uses it, so labels are kept apart by their real size."""
        f = self.font(size, True)
        tw, th = self.measure(text, size), f.metrics('linespace')
        if size < PLATE_MIN_SIZE or len(text) < 2:
            x0 = x if left else x - tw / 2
            return x0, y - th / 2, x0 + tw, y + th / 2, False
        pad = self.label_pad(size)
        x0 = x - pad if left else x - tw / 2 - pad
        return x0, y - th / 2 - 5, x0 + tw + 2 * pad, y + th / 2 + 5, True

    def label(self, x, y, text, col, size, left):
        """Text: big labels are outlined serif lettering in the theme's tone of `col` between two small gold
        diamonds (the banner's lines), small ones get a hard shadow only (they sit on top of other marks)."""
        c, col = self.canvas, TONE.get(col, col)
        f = self.font(size, True)
        x0, y0, x1, y1, plated = self.label_box(x, y, text, size, left)
        if not plated:
            anchor = 'w' if left else 'center'
            c.create_text(x + 1, y + 1, text=text, fill=INK, font=f, anchor=anchor)
            c.create_text(x, y, text=text, fill=col, font=f, anchor=anchor)
            return
        pad, r = self.label_pad(size), max(3, size * 0.22)
        for dx in (x0 + pad / 2, x1 - pad / 2):
            c.create_polygon(diamond(dx, y, r), fill=P_GOLD, outline=INK, width=1)
        self.outlined(x0 + pad, y, text, col, size, 'serif', 'w', self.stroke_for(size))

    def plaque(self, cx, y, lines, anchor='center'):
        """Several centred lines (a kicker, a headline, a reason): [(text, colour, size, serif)], outlined lettering
        straight on the game as on the title banner. A gold rule with a diamond follows the first line (a small
        kicker or the headline) when more lines follow. anchor 'left': cx is the left edge (the catacomb room plaque on the far
        left). The box (and so the layout) is the same as the old iron plaque's."""
        lines = [(t, TONE.get(col, col), size, serif) for t, col, size, serif in lines if t]
        if not lines:
            return
        top = max(size for _, _, size, _ in lines)                # the headline is set in the display face
        lines = [(t, col, int(size * 1.15), 'display') if serif is True and size == top and size >= 18
                 else (t, col, size, serif) for t, col, size, serif in lines]
        hs = [self.font(size, serif).metrics('linespace') for _, _, size, serif in lines]
        gap = 8
        tw = max(self.measure(t, size, serif) for t, _, size, serif in lines)
        if anchor == 'left':
            cx = cx + 22 + max(size for _, _, size, _ in lines) * 0.4 + tw / 2
        yy = y + 12
        for n, ((t, col, size, serif), lh) in enumerate(zip(lines, hs)):
            style = serif if isinstance(serif, str) else ('serif' if serif else None)
            self.outlined(cx, yy + lh / 2, t, col, size, style, 'center', self.stroke_for(size))
            yy += lh + gap
            if n == 0 and len(lines) > 1:                         # rule  ◆  rule, with room around it
                self.gold_rule(cx, yy - gap / 2 + 2, max(30, min(tw / 2, 120)))
                yy += 6

    def chip(self, cx, cy, text, col, size, above='', above_col=P_PARCH, above_size=10):
        """A compact mark: outlined serif lettering in the theme's tone of `col` over a short hairline of that colour
        (the banner's look, no plate); `above` sits just over it. For many marks side by side (the rune wall)."""
        c, col = self.canvas, TONE.get(col, col)
        f = self.font(size, True)
        tw, th = self.measure(text, size), f.metrics('linespace')
        py = size * 0.12 + 3
        y0, y1 = cy - th / 2 - py, cy + th / 2 + py
        self.outlined(cx, cy, text, col, size, 'serif', 'center', self.stroke_for(size))
        ly, half = y1 - 2, tw / 2
        c.create_line(cx - half, ly, cx + half, ly, fill=INK, width=4)
        c.create_line(cx - half, ly, cx + half, ly, fill=col, width=2)
        if above:
            fa = self.font(above_size, True)
            ay = y0 - 3 - fa.metrics('linespace') / 2
            self.outlined(cx, ay, above, TONE.get(above_col, above_col), above_size, 'serif', 'center',
                          self.stroke_for(above_size))

    def badge(self, x, y, r, col, symbol):
        """A mark on a small square iron plate (iron()): a rim and the mark in the theme's tone of `col`."""
        c, col = self.canvas, TONE.get(col, col)
        h = r + 4
        self.iron(x - h, y - h, x + h, y + h, col, cut=h * 0.45)
        c.create_polygon(octagon(x - h + 4, y - h + 4, x + h - 4, y + h - 4, h * 0.3), fill='', outline=col, width=2)
        c.create_text(x + 1, y + 1, text=symbol, fill=INK, font=('Segoe UI Symbol', max(8, int(r * 1.0)), 'bold'))
        c.create_text(x, y, text=symbol, fill=col, font=('Segoe UI Symbol', max(8, int(r * 1.0)), 'bold'))

    def image(self, x, y, name, height, anchor='nw'):
        if self.images is None:
            import panel_art
            self.images = panel_art.Images(self.win)
        self.canvas.create_image(x, y, image=self.images.get(name, height), anchor=anchor)

    def plate(self, x0, y0, x1, y1, k, slot=None):
        """The info panel's iron plaque (panel_art.draw_plate), slot in screen px (the speed slot)."""
        if self.images is None:
            import panel_art
            self.images = panel_art.Images(self.win)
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
        if self.images is not None:
            self.images.new_frame()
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
                if s[2] == IRON_FACE:                   # an iron mark (warning, secret): the black rim under its colour
                    c.create_polygon(*s[1], fill=INK, outline=INK, width=s[4] + 4)
                c.create_polygon(*s[1], fill=s[2], outline=s[3], width=s[4], stipple=s[5])
            elif kind == 'badge':                       # ('badge', x, y, r, color, symbol): an iron stud with a mark
                self.badge(*s[1:])
            elif kind == 'rule':                        # ('rule', x0, y, x1, color): a thin flat line (panel divider)
                c.create_line(s[1], s[2], s[3], s[2], fill=s[4], width=1)
            elif kind == 'textp':                       # ('textp', x, y, str, color, size[, 'serif'][, anchor])
                style = s[6] if len(s) > 6 else None                       # plain text at any size, with a shadow
                f = self.font(s[5], style if style in ('display', 'numeral') else style == 'serif')
                anchor = s[7] if len(s) > 7 else 'w'
                c.create_text(s[1] + 1, s[2] + 1, text=s[3], fill=INK, font=f, anchor=anchor)
                c.create_text(s[1], s[2], text=s[3], fill=s[4], font=f, anchor=anchor)
            elif kind == 'texto':                       # ('texto', x, y, str, color, size, style, anchor[, stroke, stroke colour])
                self.outlined(*s[1:])
            elif kind in ('text', 'textl'):             # ('text'|'textl', x, y, str, color, size); textl is left-aligned
                self.label(s[1], s[2], s[3], s[4], s[5], kind == 'textl')
            elif kind == 'plaque':                      # ('plaque', cx, y_top, [(str, color, size, serif), ...])
                self.plaque(s[1], s[2], s[3], s[4] if len(s) > 4 else 'center')
            elif kind == 'chip':                        # ('chip', cx, cy, str, color, size, above, above_color, above_size)
                self.chip(*s[1:])
            elif kind == 'image':                       # ('image', x, y, name, height, anchor)
                try:
                    self.image(*s[1:])
                except Exception:
                    if s[3] not in getattr(self, '_bad_art', set()):
                        self.__dict__.setdefault('_bad_art', set()).add(s[3])
                        log.warning('art %s could not be drawn', s[3], exc_info=True)
            elif kind == 'plate':                       # ('plate', x0, y0, x1, y1, k, slot): the panel's plaque
                try:
                    self.plate(*s[1:])
                except Exception:
                    if not getattr(self, '_bad_plate', False):
                        self._bad_plate = True
                        log.warning('panel plate could not be drawn', exc_info=True)
                    self.iron(s[1], s[2], s[3], s[4], P_EMBER_DIM)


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
