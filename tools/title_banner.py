"""The Holy Diver title banner, drawn small in the title screen's top-right corner (the empty wall).

One logo, one joke, one difficulty picker. The splash tagline (SPLASH, like Minecraft's splash text) is picked once
per session (Title, when the mod starts) and kept until it closes. A themed blessing (BLESSINGS) goes to the log
only, as the mod's 'connected' line: the banner showing is itself the sign that the mod is operational.
The art is rendered with Pillow in the prototype's antique gold, gothic style: the cross, the HOLY DIVER title, the
tagline and the version, outlined text straight on the screen (no plate or frame: nothing on it is clickable).
render() is registered as the 'title_banner' art (panel_art.RUNTIME), so the overlay's 'image' shape draws it like
the other panel art. Under it, a gap, then the difficulty picker as its own section (render_difficulty).

Add messages to the pools freely: each pool is a plain list of strings.
"""
import logging
import os
import random

from PIL import Image, ImageDraw, ImageFont

import paths

log = logging.getLogger('title')

NAME = 'title_banner'                 # the art name the overlay's 'image' shape uses

# the log's 'connected' line, once per session (not drawn)
BLESSINGS = [
    'Divine connection established.',
    'Communion successful.',
    'Your prayers have been answered.',
    'Divine intervention activated.',
    'Sacred rites completed.',
    'Heavenly assistance is online.',
    'The connection has been sanctified.',
    'The sacraments are loaded.',
]

# the splash tagline: religious parody, gameplay humour, software humour
SPLASH = [
    'Making Hell more accessible.',
    'Death is now configurable.',
    'Jesus saves. We log.',
    'Blessed are the min-maxers.',
    'Thou shalt scale thy damage.',
    'Pray harder. Shoot faster.',
    'Now with evidence-based smiting.',
    'Your sins have been logged.',
    'Not approved by the Vatican.',
    'No refunds. Some resurrections.',
    'In RNG we trust.',
    'Eternal salvation is outside the scope of this mod.',
    'Forgive me, Father, for I have min-maxed.',
    'Turning water into telemetry.',
    'Holy hit points, unholy spreadsheets.',
    'Amen. Please reboot.',
    'Salvation successfully injected.',
    'Grace has been mounted.',
    'The Holy Spirit has entered the process.',
    'Your soul has been synchronized.',
]

FONT_DIR = os.path.join(paths.ROOT, 'assets', 'fonts')
DISPLAY_FONT = os.path.join(FONT_DIR, 'PirataOne-Regular.ttf')    # the title, as on the panel
SERIF_FONT = os.path.join(FONT_DIR, 'Cinzel-VariableFont.ttf')    # the lines and the version, as on the panel

HINT_FONTS = (r'C:\Windows\Fonts\seguisb.ttf', r'C:\Windows\Fonts\segoeui.ttf')   # the control hint: a plain sans

# the prototype's palette: antique gold on near-black
GOLD_HI, GOLD, GOLD_LO = (255, 228, 150), (214, 160, 70), (120, 72, 28)
PARCH = (243, 228, 200)
INK = (10, 4, 4)
BASE_W, BASE_H = 520, 236             # the design size; render() scales it to the height asked for
DESIGN_H = 270                        # the design height the overlay's 15% of the window maps to (the scale)


def pick(rng=random):
    """(blessing for the log, tagline for the banner), each from its own pool."""
    return rng.choice(BLESSINGS), rng.choice(SPLASH)


class Title:
    """The banner's tagline, picked once and kept for the whole session; the blessing goes to the log."""

    def __init__(self, version, rng=random):
        self.version = version
        self.blessing, self.tagline = pick(rng)
        log.info('title banner: %s %r (v%s)', self.blessing, self.tagline, version)

    def render(self, height):
        return render(self.tagline, self.version, height)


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


def render(tagline, version, height):
    """The banner as an RGBA image `height` px tall (BASE_W x BASE_H design, scaled): only the cross, the title, the
    tagline and the version under it on the right, outlined text straight on the screen, no plate or frame (it is not
    a panel: nothing on it is clickable). The overlay keys one colour out (overlay.KEY), so the alpha is made
    hard-edged at the end; the dark outlines hide that edge."""
    img = Image.new('RGBA', (BASE_W, BASE_H), (0, 0, 0, 0))
    cx = BASE_W / 2
    d = ImageDraw.Draw(img)
    _cross(d, cx, 6, arm=58, thick=16)
    _centered(d, cx, 72, 'HOLY DIVER', _font(DISPLAY_FONT, 92), GOLD_HI + (255,))
    tf = _fit(d, tagline, SERIF_FONT, 26, BASE_W - 60)
    _centered(d, cx, 180, tagline, tf, (236, 204, 132, 255))
    vf = _font(SERIF_FONT, 16)
    vtxt = 'v%s' % version
    d.text((BASE_W - 8 - d.textlength(vtxt, font=vf), BASE_H - 24), vtxt, font=vf, fill=PARCH + (255,),
           stroke_width=2, stroke_fill=INK + (255,))
    return _finish(img, height)


def _finish(img, height):
    """Scale to `height` px and make the alpha hard-edged (see render)."""
    w = max(1, round(height * img.width / img.height))
    img = img.resize((w, int(height)), Image.LANCZOS)
    img.putalpha(img.getchannel('A').point(lambda v: 255 if v >= 128 else 0))
    return img


DIFF_W, DIFF_H = BASE_W, 268          # the difficulty picker's design size (same width as the banner, so they scale alike)
DIFF_GAP = 46                         # design units of empty wall between the banner and the picker: its own section
# each difficulty's tint: pale gold, gold, ember (the original game), all in the banner's antique palette
DIFF_TINTS = ((236, 218, 160), GOLD_HI, (244, 150, 96))
DIFF_HINT = 'D-Pad or Arrow Keys'
FLASH_S = 0.45                        # how long the picker's name glows after a change


def _arrow(draw, cx, y, up, fill, h=18, half=17, width=3):
    """An outlined triangle pointing up or down, its tip at y."""
    base = y + h if up else y - h
    draw.polygon([(cx, y), (cx + half, base), (cx - half, base)], fill=fill, outline=INK + (255,), width=width)


def _hint_font(size):
    for path in HINT_FONTS:
        if os.path.exists(path):
            return _font(path, size)
    return _font(SERIF_FONT, size)


def render_difficulty(names, effects, selected, height, flash=False):
    """The title screen's difficulty picker, `height` px tall, centred under the banner as its own section:
        <>----- Difficulty -----<>
                    ^
            Hey, Not Too Penitent
                  1 Rosary
                    v
          ^ v  D-Pad or Arrow Keys
    Only the selected difficulty is shown, in its tint, with its Rosaries; an arrow is dimmed at the end it cannot go
    past. The control hint is in a plain sans, secondary but readable. flash: the moment after a change, the name gets
    a wide amber halo (hard-edged, see render)."""
    img = Image.new('RGBA', (DIFF_W, DIFF_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = DIFF_W / 2
    # the section heading between two long rules ending in diamonds
    hf = _font(DISPLAY_FONT, 34)
    head = 'Difficulty'
    hw = d.textlength(head, font=hf)
    ry = 24
    for sgn in (-1, 1):
        a, b = cx + sgn * (hw / 2 + 14), cx + sgn * (hw / 2 + 120)
        d.line([(a, ry), (b, ry)], fill=INK + (255,), width=6)
        d.line([(a, ry), (b, ry)], fill=GOLD + (255,), width=3)
        _diamond(d, b + sgn * 8, ry, 7, GOLD_HI + (255,))
    _centered(d, cx, ry - 22, head, hf, GOLD_HI + (255,))
    dim = (110, 84, 56, 255)
    _arrow(d, cx, 62, True, GOLD_HI + (255,) if selected > 0 else dim)
    tint = DIFF_TINTS[selected % len(DIFF_TINTS)] + (255,)
    nf = _fit(d, names[selected], DISPLAY_FONT, 50, DIFF_W - 30)
    name_y = 86
    if flash:
        w = d.textlength(names[selected], font=nf)
        d.text((cx - w / 2, name_y), names[selected], font=nf, fill=tint, stroke_width=8,
               stroke_fill=(150, 92, 24, 255))
    _centered(d, cx, name_y, names[selected], nf, tint)
    ef = _font(SERIF_FONT, 25)
    _centered(d, cx, 150, effects[selected], ef, PARCH + (255,))
    _arrow(d, cx, 210, False, GOLD_HI + (255,) if selected < len(names) - 1 else dim)
    tf = _hint_font(22)
    tw = d.textlength(DIFF_HINT, font=tf)
    x0 = cx - (tw + 48) / 2                                  # two small arrows, then the words
    _arrow(d, x0 + 9, 232, True, PARCH + (255,), h=14, half=9, width=2)
    _arrow(d, x0 + 31, 246, False, PARCH + (255,), h=14, half=9, width=2)
    d.text((x0 + 48, 226), DIFF_HINT, font=tf, fill=(232, 220, 196, 255), stroke_width=3, stroke_fill=INK + (255,))
    return _finish(img, height)


def difficulty_art(runtime, names, effects, selected, flash=False):
    """The art name of the picker showing `selected` (glowing when `flash`), registered in `runtime`
    (panel_art.RUNTIME) on first use."""
    name = 'title_difficulty_%d%s' % (selected, '_flash' if flash else '')
    if name not in runtime:
        names, effects = tuple(names), tuple(effects)
        runtime[name] = lambda h: render_difficulty(names, effects, selected, h, flash)
    return name


TARGET_H = 210                        # the target picker's design height (same width as the banner)
TARGET_GAP = 24                       # design units between the difficulty picker and the target picker
TARGET_TINTS = ((236, 218, 160), (150, 196, 236))   # Holy: pale gold; Survival: steel blue
TARGET_HINT = 'D-Pad or Arrow Keys'


def _side_arrow(draw, x, cy, left, fill, w=18, half=17, width=3):
    """An outlined triangle pointing left or right, its tip at x."""
    base = x + w if left else x - w
    draw.polygon([(x, cy), (base, cy - half), (base, cy + half)], fill=fill, outline=INK + (255,), width=width)


def render_target(names, effects, selected, height, flash=False):
    """The title screen's build target picker, under the difficulty picker:
        <>----- Build -----<>
           <   Survival   >
          Armor and regen first
          < >  D-Pad or Arrow Keys
    Only the selected target is shown, in its tint; both arrows are always lit: the picker wraps around (a
    carousel: left on the first gives the last)."""
    img = Image.new('RGBA', (DIFF_W, TARGET_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = DIFF_W / 2
    hf = _font(DISPLAY_FONT, 34)
    head = 'Build'
    hw = d.textlength(head, font=hf)
    ry = 24
    for sgn in (-1, 1):
        a, b = cx + sgn * (hw / 2 + 14), cx + sgn * (hw / 2 + 120)
        d.line([(a, ry), (b, ry)], fill=INK + (255,), width=6)
        d.line([(a, ry), (b, ry)], fill=GOLD + (255,), width=3)
        _diamond(d, b + sgn * 8, ry, 7, GOLD_HI + (255,))
    _centered(d, cx, ry - 22, head, hf, GOLD_HI + (255,))
    tint = TARGET_TINTS[selected % len(TARGET_TINTS)] + (255,)
    nf = _fit(d, names[selected], DISPLAY_FONT, 50, DIFF_W - 140)
    name_y = 56
    nw = d.textlength(names[selected], font=nf)
    if flash:
        d.text((cx - nw / 2, name_y), names[selected], font=nf, fill=tint, stroke_width=8,
               stroke_fill=(150, 92, 24, 255))
    _centered(d, cx, name_y, names[selected], nf, tint)
    ay = name_y + 34
    _side_arrow(d, cx - nw / 2 - 30, ay, True, GOLD_HI + (255,))
    _side_arrow(d, cx + nw / 2 + 30, ay, False, GOLD_HI + (255,))
    ef = _font(SERIF_FONT, 25)
    _centered(d, cx, 124, effects[selected], ef, PARCH + (255,))
    tf = _hint_font(22)
    tw = d.textlength(TARGET_HINT, font=tf)
    x0 = cx - (tw + 48) / 2
    _side_arrow(d, x0, 186, True, PARCH + (255,), w=14, half=9, width=2)
    _side_arrow(d, x0 + 38, 186, False, PARCH + (255,), w=14, half=9, width=2)
    d.text((x0 + 48, 172), TARGET_HINT, font=tf, fill=(232, 220, 196, 255), stroke_width=3, stroke_fill=INK + (255,))
    return _finish(img, height)


def target_art(runtime, names, effects, selected, flash=False):
    """The art name of the target picker showing `selected` (glowing when `flash`), registered in `runtime`."""
    name = 'title_target_%d%s' % (selected, '_flash' if flash else '')
    if name not in runtime:
        names, effects = tuple(names), tuple(effects)
        runtime[name] = lambda h: render_target(names, effects, selected, h, flash)
    return name


def install(runtime, title):
    """Register the banner as the 'title_banner' art: panel_art.load(NAME, h) calls title.render(h)."""
    runtime[NAME] = title.render
    return title
