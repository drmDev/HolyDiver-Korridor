"""KORRIDOR in-game overlay (read-only).

Level: danger marks on enemies that can one-shot you or cost most of your HP, floor hazards, the player's HP ring, the gate check mark and the rune gate reroll plaque.
No boss advice.
Catacombs: shop advice (what to buy, which gem to give), ban wall advice, secret objects.
Everything is a list of shape tuples drawn by overlay.Overlay.draw (the shape kinds are listed in overlay.py).
"""
import logging
import math
import os
import sys
import threading
import struct
import time
import tkinter as tk
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advice as AD  # noqa: E402
import catalog as C  # noqa: E402
import decisions as DEC  # noqa: E402
import heapscan as HS  # noqa: E402
import live as L  # noqa: E402
import overlay as O  # noqa: E402
import unitynative as U  # noqa: E402
from version import __version__ as VERSION  # noqa: E402

log = logging.getLogger('overlay')
_logged = set()


def log_once(what):
    """Log the exception being handled, once per distinct (what, error): this code runs every frame."""
    et, ev, _ = sys.exc_info()
    key = (what, et.__name__ if et else '', str(ev))
    if key not in _logged:
        if len(_logged) > 500:
            _logged.clear()
        _logged.add(key)
        log.warning('%s failed', what, exc_info=True)


class Encounter:
    """Advice for one encounter (a shop shelf, a rune wall, a gem handover), decided ONCE and kept while the player
    acts on it.

    Why this exists: advice that is recomputed every frame from live game state switches as soon as the player
    follows it, because following it changes that state: buy the starred item and the next one gets the star, favor
    the suggested rune and another one is suggested, hand over the suggested gem and a different gem ranks lowest,
    spend a die and the half-refilled shelf gets its own advice. The rule:
      * `key` names the encounter, never the player's progress on it: the shelf's items INCLUDING bought ones, the
        wall's pages INCLUDING acted-on ones, the shop visit. Never the build, purse or gem counts.
      * `compute` runs once per key, after the key held still for `settle` seconds (a reroll refills the shelf one
        display at a time).
      * progress is read live every frame and only ticks things off the plan; it never re-plans.
    get() returns the plan; while the key is still settling `ready` is False (show nothing yet)."""

    def __init__(self, name, settle=0.0):
        self.name, self.settle = name, settle
        self.key = self.since = self.plan = None
        self.ready = False
        self.said = None                  # (scope, payload) of the advice last shown: see say() and held()
        self.lost = None                  # when the plan was lost (a new key), while held() keeps showing the last advice

    def get(self, key, compute, now=None):
        now = time.time() if now is None else now
        if key != self.key:
            self.key, self.since, self.plan, self.ready = key, now, None, False
        if not self.ready and now - self.since >= self.settle:
            self.plan, self.ready = compute(), True
            log.info('%s: planned once for this encounter (settled %.1fs)', self.name, now - self.since)
        if self.ready:
            self.lost = None
        return self.plan

    def say(self, scope, payload):
        """Remember the advice shown for `scope` (the encounter's place, e.g. a shop) so held() can repeat it."""
        self.said = (scope, payload)

    def held(self, scope, ttl, now=None):
        """While the plan is being remade (not ready): the payload last said() for this scope, word for word, for `ttl`
        seconds counted from when the plan was lost (not from the latest change); else None. Never a blank or a
        fallback in between: that read as 'nothing to do here'."""
        now = time.time() if now is None else now
        if not self.said or self.said[0] != scope:
            return None
        if self.lost is None:
            self.lost = now
        return self.said[1] if now - self.lost < ttl else None


CAM_FOV_OFF = 0x170                 # native Camera fieldOfView (Unity 6000.2, checked against screenshots)
PLAYER_HALF = 0.4                   # the player's half width on the floor, metres (the HP ring's radius)
GEM_BY_INDEX = ['gem_damage', 'gem_reload', 'gem_regen', 'gem_armor', 'gem_holy']      # gem id numbers in cups / deals

# --- overlay tuning (distances in metres ahead of the player, sizes in screen pixels) --------------------------------
TICK_MS = 33                        # target time between overlay redraws: smooth markers
ONE_SHOT_RANGE = 12.0               # a one-shot enemy is flagged this close (farther: you may shoot it down first)
HEAVY_HIT_SHARE = 0.75              # a hit costing this share of your current HP (or more) gets a warning
HEAVY_HIT_RANGE = 14.0              # ... when such an enemy is this close
HEAVY_HIT_COLOR = '#ff7a00'
DEADLY_SIZE = (6.0, 10.0, 0.18)     # one-shot triangle half-size in px: min, max, share of the enemy's height on screen
HEAVY_SIZE = (5.0, 8.0, 0.14)       # heavy-hit triangle, the same
MAX_WARNINGS = 3                    # only the nearest threats get a triangle: a crowd of them hid the game
HEAVY_HP_SHARE = 0.6                # heavy-hit (orange) triangles only below this share of max HP
RING_SHOW_SHARE = 0.6               # the HP ring only below this share of max HP (the game shows HP big already)
WARNING_LIFT = 26                   # the warning triangle floats this far above the enemy's head, px
WARNING_RAISE = 0.25                # the warning triangle floats this much higher above the head (share of its height)
GATE_RANGE = 28.0                   # the gate check mark appears when the gate is this close
SECRET_LABEL_RANGE = 14.0           # a secret object's text appears when it is this close (metres from the camera)
GATE_HEIGHT = 1.5                   # height of the gate check mark above the floor, metres (tune in game)
GATE_TEXT_LIFT = 40                 # the gate mark and its word float this many px above the gate point, clear of the
                                    # game's own labels on the gate
GATE_WORD_SIZE = 12                 # the gate's word: plain text (under overlay.PLATE_MIN_SIZE: no plaque)
GREEN, RED, DIM = '#6dff3a', '#ff3b30', '#8d9199'
# feature switches: name -> default (overridden by config/overlay.json, edited by hand)
DEFAULT_OPTS = dict(panel=True, danger=True, hitbox=True, hazards=True,
                    gates=True, runepick=True, runes=True, shop=True, secrets=True, treasure=True, update=True,
                    plan=True)
# rune favor / ban / leave: one word per action, always the same colour and symbol (never colour alone); 'leave'
# is small and dim so the two actions stand out: (chip text, colour, size at 1080p)
WALL_CHIP_DY = 1.15                # metres above a rune wall page for its chip (its why sits just above the chip)
RUNE_ACTION = {'favor': ('✔ Favor', GREEN, 20), 'ban': ('✖ Ban', RED, 20), 'leave': ('Leave', DIM, 14)}
GEMS_REQUIRED = 5                  # gems a vendor asks for (ShopConfig.requireGemsToMakeOffers is only a yes/no flag:
                                   # Rome, Lisbon, Naples yes; Lyon and the others want marks; Mephisto nothing)
SHOP_HOLD = 6.0                    # seconds the last shop advice stays up while a rerolled shelf settles (then gone:
                                   # a shelf that never holds still has no advice worth showing)
SHOP_SETTLE = 1.2                  # seconds the shelf (items, dice) must stay unchanged before advice shows: a
                                   # reroll takes a die first, then refills the displays one by one
RUNE_PICK_FALLBACK = 5.0           # seconds after the rune choice opens when canChoose is not seen
SPEED_BANNER = 3.5                 # seconds the boss auto-slow announcement stays up
PLAQUE_TOP = 0.02                  # top edge of the top-centre plaque, share of the height: one per scene (boss
                                   # auto-slow / speed popup, rune gate reroll, shop, rune wall)
WALL_LINE_SIZE = 16                 # the rune wall's one-line summary at the top edge (pt at 1080p)
PLAQUE_SECOND = 0.17               # a second centre plaque under the shop plaque (gem handover, Turks deal)
ROOM_LEFT = 0.045                  # a catacomb room's advice: one compact plaque on the far left (left edge, share of
ROOM_TOP = 0.29                    # the width; top edge, share of the height), under the game's gold and dice and
                                   # above its HP orb, where the info panel sits in the corridor. The middle of the
                                   # screen stays clear: treasure can be anywhere there. esp.room_plaque gathers the
                                   # room's PLAQUE_TOP / PLAQUE_SECOND plaques into it.
ROOM_BIG, ROOM_SMALL = 17, 13      # its line sizes at 1080p: what to do, then notes
RUNE_PICK_RING = 62                # px at 1080p: ring radius around the recommended rune
RUNE_PICK_WHY_DY = 135             # px at 1080p: its why label below the ring centre, under the game's text box
SHELF_RING = 52                    # px at 1080p: the same ring around a shelf item to buy
SHELF_LIFT = 0.11                  # share of the height a shelf ring sits above its spot (the foot of the item's table)
SHELF_BOTTOM = 0.86                # top edge of the plaque under the shop's tables naming the numbered buys
SHELF_SPOTS = ('itemDisplay', 'placeholderParent')   # ShopOfferingDisplay parts tried, in order, for where the item is
RING_DELAY = 10.0                  # seconds into a level before the player ring appears (the camera settles)
RING_LIFT = 0.28                   # the player ring floats this high (25% of the ~1.1 m body)
LOW_HP_SHARE = 0.3                 # below this share of max HP the player marker pulses and the screen edge warns
HP_STOPS = ((0.0, (255, 59, 48)), (0.35, (255, 122, 0)), (0.6, (255, 176, 0)), (1.0, (109, 255, 58)))   # red..green
HOTKEY_VKS = (0x56, 0x76)           # V (visible) or F7: hide / show the overlay in game; the mod keeps running
HIDE_HINT = '[V]: Hide'               # the last line of a catacomb room's plaque
TREASURE_VKS = (0x58,)              # X: show / hide rings around the room's treasure (off at start: finding it is the
TREASURE_HINT = '[X]: Treasure'       # player's job, the rings are for when it cannot be spotted); joins HIDE_HINT
TREASURE_RING_M = 0.7               # metres: the ring's radius around a treasure spot, so it surrounds the item, not on it
TREASURE_RING_MIN, TREASURE_RING_MAX = 26, 110   # px at 1080p: the ring's radius clamped (far away / up close)
# Info panel left of the track: the build, Rosaries and game speed as single words and numbers (info_panel_shapes).
# panel look: blackened iron with gold and parchment lettering, shared by every plate and mark the overlay draws
# (overlay.py's house style)
P_GOLD, P_AMBER, P_PARCH, P_LABEL, P_DIM = O.P_GOLD, O.P_AMBER, O.P_PARCH, O.P_LABEL, O.P_DIM
P_GREEN, P_RED, P_CYAN = O.P_GREEN, O.P_RED, O.P_CYAN
P_BRASS = '#9a7a3c'                # the speed compartment's resting line: antique bronze
P_SLOW, P_FAST, P_FASTER = '#7fb6e6', P_GOLD, '#ff7a2a'     # game speed: below 1x cool blue, above it gold, orange from 2x
P_HOLY, P_GUN = '#8fd0ff', '#e8b070'   # the panel's damage per second: holy a pale sky blue, the gun a warm brass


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
PANEL_LEFT = 0.045                 # panel's left edge, share of the width (the game's thin bar is left of it)
MIN_PANEL_H = 72                    # px at 1080p: the least the plate is tall (the speed compartment needs it)
PANEL_TOP = 0.27                   # panel's top edge, share of the height: under the gold counter, so the middle of the
                                   # left wall stays free
ROSARY_POPUP = 2.5                 # seconds the 'ROSARIES +3' plaque stays after F1
SPEED_POPUP = 1.4                  # seconds the panel's speed compartment stays lit after + / - changed the speed
PANEL_MAX_RIGHT = 0.26             # the panel never reaches past this share of the width (the track is beyond)
CUP_NAMES = {0: 'Damage', 1: 'Fire Rate', 2: 'Regen', 3: 'Armor', 4: 'Holy'}
SECRET_CLASSES = {'CatacombsSecretTrivia': ('trivia', '#ff9cf0'), 'CatacombsUniqueObject': ('item', '#ffd84a'),
                  'CatacombsPathUnlocker': ('lever', '#2fd8ff'),
                  'CatacombsDoor': ('door', '#ff7a00')}
TREASURE_CLASS = 'CatacombsTreasureSpot'    # scanned with the secrets: counted on the plaque, ringed only while X is on
TREASURE_HOLY = 5                           # a holy treasure: TryObtain calls Player.HasHoly, nothing to take without one
UNIQUE_NAMES = {1: 'Key: door Rome → Lyon', 2: 'Key: door Clermont → Paris', 3: 'Key: door to Lisbon',
             4: 'Fire: burns the door to Avignon', 5: 'Key: passage to Malta', 6: 'Key: door to Constantinople',
             7: 'Eye', 8: 'Cup: +1 reroll at the start', 9: 'Cup: +1 reroll at the start',
             10: 'Cup: +1 reroll at the start', 11: 'Bed: "the key is in a dream"', 12: 'Water way'}


def item_id(g, cfg):
    """The item id (suffix stripped) of an ItemConfig object in game memory (its class is learned first)."""
    g.learn(cfg)
    return C.norm_id(g.mstr(g.ptr(cfg, 'ItemConfig', 'ItemId')))


def _num_list(g, ptr, idx):
    """element idx of an int[] / List<int> / float[] (damagePerStage-like fields)"""
    if not ptr:
        return 0
    cls = g.learn(ptr) or ''
    if cls.startswith('List'):
        vals = g.list_i32(ptr)
        return vals[min(idx, len(vals) - 1)] if vals else 0
    data, n = g.array(ptr)
    if not n:
        return 0
    at = data + 4 * min(idx, n - 1)
    return g.f32(at) if cls.startswith('Single') else g.i32(at)


ARROWS = {(-1, -1): '↖', (0, -1): '↑', (1, -1): '↗', (-1, 0): '←', (1, 0): '→', (-1, 1): '↙', (0, 1): '↓', (1, 1): '↘'}


def shelf_place(points, index, min_span=40.0, share=0.2):
    """Where item `index` stands among several items, from their SCREEN positions: an arrow plus words such as
    '↘ bottom right' or '↑ top'; 'middle' when it sits in the centre of the group. '' when it cannot be told.
    An axis counts only when the items spread over at least `min_span` px on it, and the item is off the group's
    centre by at least `share` of that spread."""
    if len(points) < 2 or any(p is None for p in points):
        return ''
    step = []
    for axis in (0, 1):
        vals = [p[axis] for p in points]
        span = max(vals) - min(vals)
        off = (points[index][axis] - sum(vals) / len(vals)) / span if span >= min_span else 0.0
        step.append(0 if abs(off) < share else (1 if off > 0 else -1))
    dx, dy = step
    if not dx and not dy:
        return 'middle'
    words = [('top', '', 'bottom')[dy + 1] if dy else '', ('left', '', 'right')[dx + 1] if dx else '']
    return '%s %s' % (ARROWS[(dx, dy)], ' '.join(w for w in words if w))


def scale(h):
    """Size factor for the window height: sizes in this module are pixels at 1080p (0.75x .. 2x)."""
    return max(0.75, min(2.0, h / 1080.0))


def kicker(text, k):
    """The small caps heading line of a plaque (a plaque line: text, colour, size, serif)."""
    return (text, P_LABEL, max(8, int(11 * k)), False)


def scaled(lines, k):
    """(text, colour, size at 1080p) lines as serif plaque lines at the window's scale."""
    return [(t, c, max(8, int(s * k)), True) for t, c, s in lines]


def hp_color(frac):
    """'#rrggbb' along red - orange - amber - green for a health share 0..1."""
    frac = min(1.0, max(0.0, frac))
    for (a, ca), (b, cb) in zip(HP_STOPS, HP_STOPS[1:]):
        if frac <= b:
            t = (frac - a) / (b - a)
            return '#%02x%02x%02x' % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))
    return '#%02x%02x%02x' % HP_STOPS[-1][1]


class OneEuro:
    """One Euro filter for a screen coordinate: heavy smoothing while the value is nearly still (kills jitter), light
    smoothing while it moves fast (no visible lag behind a marker that really travels, e.g. a gate you run towards).
    cutoff = min_cutoff + beta * |speed|  (Hz; speed in px/s)"""

    def __init__(self, min_cutoff=1.5, beta=0.02, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.x = self.dx = self.t = None

    @staticmethod
    def _alpha(cutoff, dt):
        return 1.0 / (1.0 + 1.0 / (2 * math.pi * cutoff) / dt)

    def __call__(self, x, t):
        if self.t is None or t - self.t > 0.5:           # first sample, or a long gap: start over
            self.x, self.dx, self.t = x, 0.0, t
            return x
        dt = max(t - self.t, 1e-3)
        dx = (x - self.x) / dt
        self.dx += self._alpha(self.d_cutoff, dt) * (dx - self.dx)
        cutoff = self.min_cutoff + self.beta * abs(self.dx)
        self.x += self._alpha(cutoff, dt) * (x - self.x)
        self.t = t
        return self.x


# ------------------------------------------------------------------------------------------------ reading
