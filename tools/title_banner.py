"""The Holy Diver title banner, drawn small in the title screen's top-right corner (the empty wall).

Two lines are picked once per session (pick(), when the mod starts) and kept until it closes:
  line 1, the connection confirmation: an official-sounding status line, only shown once the mod is operational;
  line 2, the splash tagline: a playful line, like Minecraft's splash text.
The art is rendered with Pillow in the prototype's antique gold, gothic style: the cross, the HOLY DIVER title, the
two lines and the version, outlined text straight on the screen (no plate or frame: nothing on it is clickable). render() is registered as the 'title_banner'
art (panel_art.GENERATORS), so the overlay's 'image' shape draws it like the other panel art.

Add messages to the pools freely: each pool is a plain list of strings.
"""
import logging
import os
import random

from PIL import Image, ImageDraw, ImageFont

import paths

log = logging.getLogger('title')

NAME = 'title_banner'                 # the art name the overlay's 'image' shape uses

# line 1: the connection is confirmed (only once the mod is operational)
CONNECTED = [
    'Divine connection established.',
    'Communion successful.',
    'Your prayers have been answered.',
    'Divine intervention activated.',
    'The Holy Spirit has entered the process.',
    'Sacred rites completed.',
    'You have been blessed.',
    'Heavenly assistance is online.',
    'The connection has been sanctified.',
    'Divine presence detected.',
    'Salvation successfully injected.',
    'Your soul has been synchronized.',
    'The sacraments are loaded.',
    'Grace has been mounted.',
]

# line 2: the splash tagline
SPLASH = [
    'Death is now configurable.',
    'Jesus saves. We log.',
    'Blessed are the min-maxers.',
    'Thou shalt scale thy damage.',
    'Pray harder. Shoot faster.',
    'Now with evidence-based smiting.',
    'Salvation is not guaranteed.',
    'Your sins have been logged.',
    'Not approved by the Vatican.',
    'Making Hell more accessible.',
    'No refunds. Some resurrections.',
    'In RNG we trust.',
    'Eternal salvation is outside the scope of this mod.',
    'Resurrection benefits may vary.',
    'Forgive me, Father, for I have min-maxed.',
    'Turning water into telemetry.',
    'Holy hit points, unholy spreadsheets.',
    'Amen. Please reboot.',
]

FONT_DIR = os.path.join(paths.ROOT, 'assets', 'fonts')
DISPLAY_FONT = os.path.join(FONT_DIR, 'PirataOne-Regular.ttf')    # the title, as on the panel
SERIF_FONT = os.path.join(FONT_DIR, 'Cinzel-VariableFont.ttf')    # the lines and the version, as on the panel

# the prototype's palette: antique gold on near-black
GOLD_HI, GOLD, GOLD_LO = (255, 228, 150), (214, 160, 70), (120, 72, 28)
PARCH = (243, 228, 200)
INK = (10, 4, 4)
BASE_W, BASE_H = 520, 270             # the design size; render() scales it to the height asked for


def pick(rng=random):
    """(line 1, line 2) picked independently from their pools."""
    return rng.choice(CONNECTED), rng.choice(SPLASH)


class Title:
    """The banner's two lines, picked once and kept for the whole session."""

    def __init__(self, version, rng=random):
        self.version = version
        self.line1, self.line2 = pick(rng)
        log.info('title banner: %r / %r (v%s)', self.line1, self.line2, version)

    def render(self, height):
        return render(self.line1, self.line2, self.version, height)


def _font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        log.warning('title banner: font %s missing, using the default', path)
        return ImageFont.load_default()


def _fit(draw, text, path, size, max_w):
    """A font of at most `size` px whose `text` fits `max_w` px."""
    while size > 10:
        f = _font(path, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 1
    return _font(path, size)


def _centered(draw, cx, y, text, font, fill):
    """Text centred on cx with a dark outline: no plate behind it, so the outline keeps it readable on the wall and
    hides the hard alpha edge (see render)."""
    w = draw.textlength(text, font=font)
    draw.text((cx - w / 2, y), text, font=font, fill=fill, stroke_width=3, stroke_fill=INK + (255,))


def _cross(draw, cx, top, arm, thick):
    """A Latin cross with a dark outline, the gold body and a light edge on the top left."""
    h = arm * 1.2                     # the long arm (top to foot) is a little longer than the cross bar is wide
    v0, v1 = top, top + h
    bar_y = top + h * 0.32
    pts = [
        (cx - thick / 2, v0), (cx + thick / 2, v0), (cx + thick / 2, bar_y),
        (cx + arm / 2, bar_y), (cx + arm / 2, bar_y + thick), (cx + thick / 2, bar_y + thick),
        (cx + thick / 2, v1), (cx - thick / 2, v1), (cx - thick / 2, bar_y + thick),
        (cx - arm / 2, bar_y + thick), (cx - arm / 2, bar_y), (cx - thick / 2, bar_y),
    ]
    draw.polygon(pts, fill=GOLD + (255,), outline=INK + (255,), width=4)
    light = [(cx - thick / 2 + 4, v0 + 4), (cx - 3, v0 + 4), (cx - 3, bar_y - 2), (cx - arm / 2 + 4, bar_y - 2),
             (cx - arm / 2 + 4, bar_y + 4), (cx - thick / 2 + 4, bar_y + 4)]
    draw.polygon(light, fill=GOLD_HI + (255,))


def _diamond(draw, x, y, r, fill):
    draw.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], fill=fill, outline=INK + (255,), width=2)


def render(line1, line2, version, height):
    """The banner as an RGBA image `height` px tall (BASE_W x BASE_H design, scaled): only the cross, the title, the
    two lines and the version, outlined text straight on the screen, no plate or frame (it is not a panel: nothing
    on it is clickable). The overlay keys one colour out (overlay.KEY), so the alpha is made hard-edged at the end;
    the dark outlines hide that edge."""
    img = Image.new('RGBA', (BASE_W, BASE_H), (0, 0, 0, 0))
    cx = BASE_W / 2
    d = ImageDraw.Draw(img)
    _cross(d, cx, 6, arm=58, thick=16)
    _centered(d, cx, 72, 'HOLY DIVER', _font(DISPLAY_FONT, 92), GOLD_HI + (255,))
    max_w = BASE_W - 60
    # line 1, the status: upright gold between two small diamonds
    f1 = _fit(d, line1, SERIF_FONT, 28, max_w - 50)
    _centered(d, cx, 182, line1, f1, GOLD_HI + (255,))
    half = d.textlength(line1, font=f1) / 2
    _diamond(d, cx - half - 18, 182 + f1.size * 0.62, 6, GOLD + (255,))
    _diamond(d, cx + half + 18, 182 + f1.size * 0.62, 6, GOLD + (255,))
    # line 2, the splash: a warmer, lighter gold
    f2 = _fit(d, line2, SERIF_FONT, 25, max_w)
    _centered(d, cx, 224, line2, f2, (232, 196, 120, 255))
    vf = _font(SERIF_FONT, 16)
    vtxt = 'v%s' % version
    d.text((BASE_W - 8 - d.textlength(vtxt, font=vf), BASE_H - 24), vtxt, font=vf, fill=PARCH + (255,),
           stroke_width=2, stroke_fill=INK + (255,))
    w = max(1, round(height * BASE_W / BASE_H))
    img = img.resize((w, int(height)), Image.LANCZOS)
    img.putalpha(img.getchannel('A').point(lambda v: 255 if v >= 128 else 0))   # hard edge (see the docstring)
    return img


DIFF_W, DIFF_H = BASE_W, 178          # the difficulty picker's design size (same width as the banner, so they scale alike)
# each difficulty's tint: pale gold, gold, ember (the original game), all in the banner's antique palette
DIFF_TINTS = ((236, 218, 160), GOLD_HI, (244, 150, 96))
DIFF_HINT = 'D-Pad or Arrow Up / Down to change'
FLASH_S = 0.45                        # how long the picker's name glows after a change


def _arrow(draw, cx, y, up, fill):
    """A small outlined triangle pointing up (tip at y) or down (tip at y)."""
    h, half = 12, 11
    base = y + h if up else y - h
    draw.polygon([(cx, y), (cx + half, base), (cx - half, base)], fill=fill, outline=INK + (255,), width=2)


def render_difficulty(names, effects, selected, height, flash=False):
    """The title screen's difficulty picker, `height` px tall, centred under the banner as its own section:
        --- Difficulty ---
                ^
         Hey, Not Too Penitent
               1 Rosary
                v
        D-Pad or Arrow Up / Down to change
    Only the selected difficulty is shown, in its tint, with its effect; an arrow is dimmed at the end it cannot go
    past. flash: the moment after a change, the name gets a wide amber halo (hard-edged, see render)."""
    img = Image.new('RGBA', (DIFF_W, DIFF_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = DIFF_W / 2
    # the section heading between two rules: separates the picker from the branding above
    hf = _font(SERIF_FONT, 17)
    head = 'Difficulty'
    hw = d.textlength(head, font=hf)
    d.line([(cx - hw / 2 - 70, 16), (cx - hw / 2 - 12, 16)], fill=GOLD + (255,), width=2)
    d.line([(cx + hw / 2 + 12, 16), (cx + hw / 2 + 70, 16)], fill=GOLD + (255,), width=2)
    _centered(d, cx, 4, head, hf, (210, 170, 110, 255))
    dim = (110, 84, 56, 255)
    _arrow(d, cx, 34, True, GOLD + (255,) if selected > 0 else dim)
    tint = DIFF_TINTS[selected % len(DIFF_TINTS)] + (255,)
    nf = _fit(d, names[selected], DISPLAY_FONT, 40, DIFF_W - 40)
    name_y = 50
    if flash:
        w = d.textlength(names[selected], font=nf)
        d.text((cx - w / 2, name_y), names[selected], font=nf, fill=tint, stroke_width=7,
               stroke_fill=(150, 92, 24, 255))
    _centered(d, cx, name_y, names[selected], nf, tint)
    ef = _font(SERIF_FONT, 20)
    _centered(d, cx, 102, effects[selected], ef, (226, 196, 140, 255))
    _arrow(d, cx, 146, False, GOLD + (255,) if selected < len(names) - 1 else dim)
    tf = _font(SERIF_FONT, 15)
    _centered(d, cx, 154, DIFF_HINT, tf, (170, 140, 104, 255))
    w = max(1, round(height * DIFF_W / DIFF_H))
    img = img.resize((w, int(height)), Image.LANCZOS)
    img.putalpha(img.getchannel('A').point(lambda v: 255 if v >= 128 else 0))   # hard edge (see render)
    return img


def difficulty_art(runtime, names, effects, selected, flash=False):
    """The art name of the picker showing `selected` (glowing when `flash`), registered in `runtime`
    (panel_art.RUNTIME) on first use."""
    name = 'title_difficulty_%d%s' % (selected, '_flash' if flash else '')
    if name not in runtime:
        names, effects = tuple(names), tuple(effects)
        runtime[name] = lambda h: render_difficulty(names, effects, selected, h, flash)
    return name


def install(runtime, title):
    """Register the banner as the 'title_banner' art: panel_art.load(NAME, h) calls title.render(h)."""
    runtime[NAME] = title.render
    return title
