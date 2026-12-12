"""The overlay's house style shared by every feature: colours, the top plaque slots, text sizing and the gold sigil
ring (overlay.py draws the shapes; each feature module keeps its own tuning constants)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import overlay as O  # noqa: E402
from version import __version__ as MOD_VERSION  # noqa: E402

GREEN, RED, DIM = '#6dff3a', '#ff3b30', '#8d9199'
# panel look: blackened iron with gold and parchment lettering, shared by every plate and mark the overlay draws
# (overlay.py's house style)
P_GOLD, P_AMBER, P_PARCH, P_LABEL, P_DIM = O.P_GOLD, O.P_AMBER, O.P_PARCH, O.P_LABEL, O.P_DIM
P_GREEN, P_RED, P_CYAN = O.P_GREEN, O.P_RED, O.P_CYAN
P_BRASS = '#9a7a3c'                # the speed compartment's resting line: antique bronze
P_SLOW, P_FAST, P_FASTER = '#7fb6e6', P_GOLD, '#ff7a2a'     # game speed: below 1x cool blue, above it gold, orange from 2x
# the panel's Live DPS by damage group (crowd.GROUPS): holy sky blue, lightning yellow, fire red, plague green, the
# rest (gun) a pale parchment; checked as one palette (deutan / normal-vision separation), each row also named
P_HOLY, P_LIGHTNING, P_FIRE, P_PLAGUE, P_GUN = '#5cb8ff', '#f5e050', '#ff5a3c', '#6fd64a', '#cfc6b4'
LIVE_COLOURS = dict(holy=P_HOLY, lightning=P_LIGHTNING, fire=P_FIRE, plague=P_PLAGUE, gun=P_GUN)
HP_STOPS = ((0.0, (255, 59, 48)), (0.35, (255, 122, 0)), (0.6, (255, 176, 0)), (1.0, (109, 255, 58)))   # red..green

# The colour of advice to act on: green for Holy, cyan for Survival (target.py), so the two never read alike. The
# core sets the target each frame (Esp.frame_once: set_target); features read pick() for plaques, pick_raw() for
# world labels.
_target = ['holy']


def set_target(target):
    _target[0] = target or 'holy'


def pick():
    return P_CYAN if _target[0] == 'survival' else P_GREEN


def pick_raw():
    return '#2fd8ff' if _target[0] == 'survival' else GREEN


PLAQUE_TOP = 0.02                  # top edge of the top-centre plaque, share of the height: one per scene (boss
                                   # auto-slow / speed popup, rune gate reroll, shop, rune wall)
PLAQUE_SECOND = 0.17               # a second centre plaque under the shop plaque (gem handover, Turks deal)


def speed_color(sp):
    """The speed's colour: cool blue below 1x, parchment at 1x, gold above it, orange from 2x, red from 3x."""
    if sp < 0.995:
        return P_SLOW
    if sp < 1.005:
        return P_PARCH
    return P_FAST if sp < 2 else P_FASTER if sp < 3 else P_RED


def blend(a, b, t):
    """The colour t (0..1) of the way from hex colour a to hex colour b."""
    ca, cb = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return '#%02x%02x%02x' % tuple(round(x + (y - x) * min(1.0, max(0.0, t))) for x, y in zip(ca, cb))


def hp_color(frac):
    """'#rrggbb' along red - orange - amber - green for a health share 0..1."""
    frac = min(1.0, max(0.0, frac))
    for (a, ca), (b, cb) in zip(HP_STOPS, HP_STOPS[1:]):
        if frac <= b:
            t = (frac - a) / (b - a)
            return '#%02x%02x%02x' % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))
    return '#%02x%02x%02x' % HP_STOPS[-1][1]


def scale(h):
    """Size factor for the window height: sizes in the overlay are pixels at 1080p (0.75x .. 2x)."""
    return max(0.75, min(2.0, h / 1080.0))


VERSION = 'v' + MOD_VERSION         # the mod's version, on every screen the overlay draws (to see an F5 reload take)
VERSION_AT = (0.035, 0.985)        # share of the width / height: bottom-left, beside the game's own version


def version_line(k):
    """The version as a plaque line (text, colour, size, serif): small and dim, a plaque's last line."""
    return (VERSION, P_DIM, max(8, int(11 * k)), True)


def shows_version(shapes):
    """True when a shape already carries the version: a text shape of it, or a plaque line of it."""
    for s in shapes:
        if s[0] in ('text', 'textl', 'texto') and s[3] == VERSION:
            return True
        if s[0] == 'plaque' and any(line[0] == VERSION for line in s[3]):
            return True
    return False


def with_version(shapes, w, h):
    """`shapes` with the version added when the overlay draws anything and nothing shows it yet (the info panel and a
    catacomb room's plaque carry it already): small dim lettering at VERSION_AT. Nothing drawn: nothing added."""
    if not shapes or shows_version(shapes):
        return shapes
    k = scale(h)
    return list(shapes) + [('texto', w * VERSION_AT[0], h * VERSION_AT[1], VERSION, P_LABEL, max(8, int(11 * k)),
                            None, 'w', 1)]


def kicker(text, k):
    """The small caps heading line of a plaque (a plaque line: text, colour, size, serif)."""
    return (text, P_LABEL, max(8, int(11 * k)), False)


def scaled(lines, k):
    """(text, colour, size at 1080p) lines as serif plaque lines at the window's scale."""
    return [(t, c, max(8, int(s * k)), True) for t, c, s in lines]


def cross(cx, cy, size, color, k):
    """A small Latin cross outlined in ink (the Holy Diver banner's cross), `size` px tall, centred on (cx, cy)."""
    t, arm = size * 0.26, size * 0.72
    top, bar = cy - size / 2, cy - size / 2 + size * 0.3
    pts = [cx - t / 2, top, cx + t / 2, top, cx + t / 2, bar, cx + arm / 2, bar, cx + arm / 2, bar + t,
           cx + t / 2, bar + t, cx + t / 2, cy + size / 2, cx - t / 2, cy + size / 2, cx - t / 2, bar + t,
           cx - arm / 2, bar + t, cx - arm / 2, bar, cx - t / 2, bar]
    return [('poly', pts, color, O.INK, max(1, round(1.5 * k)), '')]


def sigil_ring(p, why, k, radius, why_dy=None):
    """The gold sigil ring (bronze and gold rings, four diamond studs) around a point: the recommended permanent rune,
    a shelf item to buy, a treasure. Its few words of why ('Starts Holy') go on one label `why_dy` px (at 1080p)
    below the centre, under the game's text box (above it the label covered the rune's name); just the ring without
    them. No name: the game shows it."""
    r = radius * k
    out = [('circle', p[0], p[1], r, O.INK, int(10 * k)), ('circle', p[0], p[1], r, O.IRON_HI, int(6 * k)),
           ('circle', p[0], p[1], r, P_GOLD, max(2, int(2 * k)))]          # one ring, no inner line (user, 2026-12-11)
    for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):            # studs: a sigil, not a target reticle
        sx, sy = p[0] + dx * r, p[1] + dy * r
        out += [('poly', O.diamond(sx, sy, 11 * k), O.INK, '', 0, ''),
                ('poly', O.diamond(sx, sy, 8 * k), P_GOLD, O.IRON_LO, 1, '')]
    if why:                                  # below: the game shows the name above and its text box under the rune
        out.append(('text', p[0], p[1] + (why_dy or 0) * k, why, P_GOLD, int(18 * k)))
    return out
