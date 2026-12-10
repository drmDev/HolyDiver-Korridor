"""The holy runes cheat sheet: one PNG, each holy rune with what it does, what it scales with and what it pairs with,
in the overlay's antique gold look. The pairs are advice.LOOKS_FOR (the panel's build icons); the mechanics are
docs/RUNES.md (read from the game's code).

Usage: python tools/cheat_sheet.py [out.png]          (default docs/holy_cheat_sheet.png)
"""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import panel_art  # noqa: E402
import title_banner as TB  # noqa: E402
from advice import LOOKS_FOR, LOOKS_SHOWN  # noqa: E402

W, H = 1800, 1150
BG_TOP, BG_BOTTOM = (24, 16, 14), (10, 6, 6)
CARD, CARD_EDGE = (34, 24, 20), (120, 84, 40)
IVORY, MUTED = (236, 224, 200), (190, 170, 140)
LOOK_NAMES = {'armor': 'Armor', 'hp': 'Max HP', 'lightning': 'Lightning', 'echo': 'Echo', 'shadow': 'Shadow',
              'burst': 'Burst', 'scar': 'Scar', 'fire': 'Fire', 'plague': 'Plague', 'destroyer': 'Destroyer',
              'pierce': 'Pierce'}

# rune key (LOOKS_FOR) -> (name, what it does, what it scales with, a tip)
RUNES = [
    ('bash', 'Holy Bash', 'Punches the lane ahead: each hit deals 3x your Armor.',
     'Armor (not damage)', 'Copies add hits AND armor. Gem: wider lane.'),
    ('collapse', 'Holy Collapse', 'Crushes all 6 lanes, walls in: 4% of your Max HP per lane.',
     'Max HP x damage', 'The strongest holy rune in every run so far.'),
    ('bullet', 'Holy Bullet', 'Charges your next shot: +800 x damage on every bullet, extra pierce.',
     'Damage, more bullets', 'Every repeat of the shot carries it. Gem: +2 pierce.'),
    ('hammer', 'Holy Cleanse', 'In fervor, smites everything around you about once a second.',
     'Damage, fervor time', 'Short range: wants enemies close.'),
    ('laser', 'Holy Laser', 'In fervor, your bullets become lasers that hit the whole line.',
     'Fervor time, gun hits', 'Status runes ride every strike.'),
    ('fervor', 'Holy Fervor', 'In fervor, +300% fire rate.',
     'Fervor time, gun damage', 'Turns the gun into the holy engine.'),
]
FOOTER = [
    ('One cooldown', 'Every cast fires every holy rune you hold: holy cooldown (Wooden Die, Holy Gems, Candelabra, '
                     'Foot of Saint Jake, Eye of Saint Foy) speeds them all.'),
    ('Fervor', 'With Cleanse, Laser or Fervor, each cast starts 3 s of fervor (longer with fervor duration items); '
               'they work only then.'),
    ('Always good', 'Lightning chains every holy hit; Echo repeats each at 50%.   Skip: Aura and Portals.'),
]


def font(path, size):
    return TB._font(path, size)


def outlined(d, xy, text, f, fill, stroke=3, anchor='la'):
    d.text(xy, text, font=f, fill=fill + (255,), stroke_width=stroke, stroke_fill=TB.INK + (255,), anchor=anchor)


def wrap(d, text, f, width):
    lines, cur = [], ''
    for word in text.split():
        t = (cur + ' ' + word).strip()
        if d.textlength(t, font=f) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = word
    return lines + [cur] if cur else lines


def background():
    img = Image.new('RGBA', (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM)) + (255,))
    return img


def card(img, x, y, w, h, key, name, does, scales, tip):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x, y, x + w, y + h], 14, fill=CARD + (255,), outline=CARD_EDGE + (255,), width=2)
    TB._cross(d, x + 34, y + 20, arm=26, thick=8)
    outlined(d, (x + 62, y + 14), name, font(TB.DISPLAY_FONT, 48), TB.GOLD_HI)
    d.line([(x + 24, y + 82), (x + w - 24, y + 82)], fill=TB.GOLD + (255,), width=2)
    body = TB._hint_font(23)
    cy = y + 96
    for line in wrap(d, does, body, w - 48):
        outlined(d, (x + 24, cy), line, body, IVORY, 2)
        cy += 30
    label = font(TB.SERIF_FONT, 19)
    cy = y + 170
    outlined(d, (x + 24, cy), 'SCALES WITH', label, TB.GOLD, 2)
    outlined(d, (x + 170, cy - 4), scales, TB._hint_font(25), TB.GOLD_HI, 2)
    cy += 44
    outlined(d, (x + 24, cy + 10), 'PAIRS WITH', label, TB.GOLD, 2)
    ix = x + 170
    for look in LOOKS_FOR[key][:LOOKS_SHOWN]:                   # the panel's three
        icon = panel_art.draw_look(look, 40)
        img.alpha_composite(icon, (round(ix), round(cy)))
        outlined(d, (ix + 46, cy + 8), LOOK_NAMES[look], TB._hint_font(22), IVORY, 2)
        ix += 46 + d.textlength(LOOK_NAMES[look], font=TB._hint_font(22)) + 20
    outlined(d, (x + 24, y + h - 40), tip, TB._hint_font(20), MUTED, 2)


def render():
    img = background()
    d = ImageDraw.Draw(img)
    TB._cross(d, W / 2, 22, arm=44, thick=13)
    outlined(d, (W / 2, 82), 'HOLY RUNES', font(TB.DISPLAY_FONT, 84), TB.GOLD_HI, 4, 'ma')
    outlined(d, (W / 2, 176), 'what each one wants', font(TB.SERIF_FONT, 26), (236, 204, 132), 2, 'ma')
    for sgn in (-1, 1):
        a, b = W / 2 + sgn * 250, W / 2 + sgn * 600
        d.line([(a, 194), (b, 194)], fill=TB.GOLD + (255,), width=3)
        TB._diamond(d, b + sgn * 9, 194, 8, TB.GOLD_HI + (255,))
    cw, ch, gap, top = 562, 316, 28, 236
    left = (W - 3 * cw - 2 * gap) / 2
    for i, r in enumerate(RUNES):
        card(img, round(left + (i % 3) * (cw + gap)), top + (i // 3) * (ch + gap), cw, ch, *r)
    fy = top + 2 * ch + gap + 34
    d.line([(left, fy - 12), (W - left, fy - 12)], fill=CARD_EDGE + (255,), width=2)
    for head, text in FOOTER:
        outlined(d, (left, fy), head, font(TB.DISPLAY_FONT, 34), TB.GOLD_HI, 3)
        tf = TB._hint_font(23)
        lines = wrap(d, text, tf, W - 2 * left - 220)
        for j, line in enumerate(lines):
            outlined(d, (left + 220, fy + 8 + 30 * j), line, tf, IVORY, 2)
        fy += max(52, 30 * len(lines) + 22)
    return img.convert('RGB')


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(paths.ROOT, 'docs', 'holy_cheat_sheet.png')
    render().save(out)
    print('wrote', out)


if __name__ == '__main__':
    main()
