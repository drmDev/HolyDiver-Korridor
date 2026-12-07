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
import archetypes as A  # noqa: E402
import advice as AD  # noqa: E402
import catalog as C  # noqa: E402
import decisions as DEC  # noqa: E402
import demon as DM  # noqa: E402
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

    def get(self, key, compute, now=None):
        now = time.time() if now is None else now
        if key != self.key:
            self.key, self.since, self.plan, self.ready = key, now, None, False
        if not self.ready and now - self.since >= self.settle:
            self.plan, self.ready = compute(), True
            log.info('%s: planned once for this encounter (settled %.1fs)', self.name, now - self.since)
        return self.plan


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
TREASURE_RING, TREASURE_LIFT, TREASURE_PULSE = 22, 64, 1.2   # px ring radius, label height above it, s
SECRET_LABEL_RANGE = 14.0           # a secret object's text appears when it is this close (metres from the camera)
GATE_HEIGHT = 1.5                   # height of the gate check mark above the floor, metres (tune in game)
GATE_TEXT_LIFT = 40                 # the gate mark and its word float this many px above the gate point, clear of the
                                    # game's own labels on the gate
GATE_WORD_SIZE = 12                 # the gate's word: plain text (under overlay.PLATE_MIN_SIZE: no plaque)
GREEN, RED, YEL, WHITE, DIM, CYAN = '#6dff3a', '#ff3b30', '#ffb000', '#f2efe6', '#8d9199', '#2fd8ff'
# feature switches: name -> default (overridden by config/overlay.json, edited by hand)
DEFAULT_OPTS = dict(panel=True, danger=True, hitbox=True, hazards=True,
                    gates=True, runepick=True, runes=True, shop=True, secrets=True, update=True)
# rune favor / ban / leave: one word per action, always the same colour and symbol (never colour alone); 'leave'
# is small and dim so the two actions stand out: (chip text, colour, size at 1080p)
RUNE_ACTION = {'favor': ('★ Favor', GREEN, 20), 'ban': ('✖ Ban', RED, 20), 'leave': ('Leave', DIM, 14)}
GEMS_REQUIRED = 5                  # gems a vendor asks for (ShopConfig.requireGemsToMakeOffers is only a yes/no flag:
                                   # Rome, Lisbon, Naples yes; Lyon and the others want marks; Mephisto nothing)
SHOP_HOLD = 6.0                    # seconds the last shop advice stays up while a rerolled shelf settles (then gone:
                                   # a shelf that never holds still has no advice worth showing)
SHOP_SETTLE = 1.2                  # seconds the shelf (items, dice) must stay unchanged before advice shows: a
                                   # reroll takes a die first, then refills the displays one by one
RUNE_PICK_FALLBACK = 5.0           # seconds after the rune choice opens when canChoose is not seen
PAGE_SELLER_X, PAGE_SELLER_Y = 0.80, 0.52    # page seller plaque: centre x and top, shares of the window (right side,
                                             # under the inventory, above the stats)
SPEED_BANNER = 3.5                 # seconds the boss auto-slow announcement stays up
PLAQUE_TOP = 0.02                  # top edge of the top-centre plaque, share of the height: one per scene (boss
                                   # auto-slow / speed popup, rune gate reroll, shop, rune wall)
WALL_LINE_SIZE = 16                 # the rune wall's one-line summary at the top edge (pt at 1080p)
PLAQUE_SECOND = 0.17               # a second centre plaque under the shop plaque (gem handover, Turks deal)
RUNE_PICK_RING = 62                # px at 1080p: ring radius around the recommended rune
RING_DELAY = 10.0                  # seconds into a level before the player ring appears (the camera settles)
RING_LIFT = 0.28                   # the player ring floats this high (25% of the ~1.1 m body)
LOW_HP_SHARE = 0.3                 # below this share of max HP the player marker pulses and the screen edge warns
HP_STOPS = ((0.0, (255, 59, 48)), (0.35, (255, 122, 0)), (0.6, (255, 176, 0)), (1.0, (109, 255, 58)))   # red..green
HOTKEY_VK = 0x76                    # F7: show / hide the overlay in game
# Info panel left of the track: the build, Rosaries and game speed as single words and numbers (info_panel_shapes).
# panel look: the game's dungeon palette (warm black stone, bronze frames, gold and parchment lettering), shared
# with the hint plaques and the rune pick (overlay.py)
P_PLATE, P_BAND, P_BRONZE, P_HAIR = O.P_PLATE, O.P_BAND, O.P_BRONZE, O.P_HAIR
P_GOLD, P_AMBER, P_PARCH, P_LABEL, P_DIM = O.P_GOLD, O.P_AMBER, O.P_PARCH, O.P_LABEL, O.P_DIM
P_GREEN, P_RED, P_CYAN = O.P_GREEN, O.P_RED, O.P_CYAN
PANEL_LEFT = 0.045                 # panel's left edge, share of the width (the game's thin bar is left of it)
PANEL_TEXT_W = 220                  # px at 1080p: the panel's text width, the same for every build (the plate never resizes)
PANEL_ROW_MAX = 3                  # the panel's one row names at most this many runes (best first: one line)
PANEL_TOP = 0.37                   # panel's top edge, share of the height: under the gold counter with room for the
                                   # demon perched on it, so the middle of the left wall stays free
DEMON_HEIGHT = 130                 # px at 1080p: the demon advisor on the panel (demon_art)
DEMON_GRIP = 16                    # px at 1080p: how far his clamp reaches down over the panel's top edge
SPEED_POPUP = 1.4                  # seconds the 'SPEED 1.5x' popup stays after + / - changed the game speed
P_HAIR_TEXT = '#6e5a4e'             # the version tag: there, but not read by accident
PANEL_MAX_RIGHT = 0.26             # the panel never reaches past this share of the width (the track is beyond)
PANEL_FEATURES = (('danger', 'danger marks'),
                  ('hazards', 'hazards'), ('gates', 'gate advice'), ('runepick', 'rune pick'),
                  ('runes', 'rune favor/ban'))
CUP_NAMES = {0: 'Damage', 1: 'Fire Rate', 2: 'Regen', 3: 'Armor', 4: 'Holy'}
SECRET_CLASSES = {'CatacombsSecretTrivia': ('trivia', '#ff9cf0'), 'CatacombsUniqueObject': ('item', '#ffd84a'),
                  'CatacombsTreasureSpot': ('treasure', '#6dff3a'), 'CatacombsPathUnlocker': ('lever', '#2fd8ff'),
                  'CatacombsDoor': ('door', '#ff7a00')}
TREASURE_NAMES = {0: 'Empty', 1: 'Damage Gem', 2: 'Fire Rate Gem', 3: 'Regen Gem', 4: 'Armor Gem',
               5: 'Holy Gem', 6: 'Mark (+10 HP)', 7: '+1 Reroll', 8: 'Lore Page', 9: 'Gold Bonus'}
UNIQUE_NAMES = {1: 'Key: door Rome → Lyon', 2: 'Key: door Clermont → Paris', 3: 'Key: door to Lisbon',
             4: 'Fire: burns the door to Avignon', 5: 'Key: passage to Malta', 6: 'Key: door to Constantinople',
             7: 'Eye', 8: 'Cup: +1 reroll at the start', 9: 'Cup: +1 reroll at the start',
             10: 'Cup: +1 reroll at the start', 11: 'Bed: "the key is in a dream"', 12: 'Water way'}


def item_id(g, cfg):
    """The item id (suffix stripped) of an ItemConfig object in game memory."""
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


KEY_RUNE_FIT = 0.45                 # archetypes.fit of a core rune (0.48-1.0); support / flexible runes stay below


def key_rune(row):
    """True when a gate's recommended pick is a rune that shapes the build (a core rune of an archetype: pivot into it
    or stack it). The demon speaks about a gate in combat only then; stat gems and filler runes get the check mark
    on the gate and nothing more. A top rune (Echo: x1.5 on any build) counts too."""
    return bool(row and row.get('value') is not None
                and (row.get('top') or row.get('archetype') and (row.get('fit') or 0) >= KEY_RUNE_FIT))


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
class Scene:
    """Reads one frame of the level from memory."""

    def __init__(self, live, boss_names):
        self.lv = live
        self.g = live.g
        self.nat = U.Native(self.g)
        self.names = {}             # config ptr -> name
        self.extra = {}             # config ptr -> (gold, size)
        self.cls = {}               # enemy ptr -> class name
        self.blocks = {}            # (class, fields) -> block layout
        self.pool_cfg = {}          # OpponentPool ptr -> OpponentConfig ptr
        self.hist = {}              # enemy ptr -> (t, z)
        self.boss_names = boss_names
        self.fxcls = {}
        self.stage = 0

    def camera(self, cam):
        g, nat = self.g, self.nat
        cw = nat.world(nat.transform_of(cam)) if cam else None
        camnat = g.q(cam + 0x10) if cam else 0
        fov = g.f32(camnat + CAM_FOV_OFF) if camnat else 60.0
        return (cw, fov) if cw and 10 < fov < 120 else (None, None)

    def block_layout(self, cls, fields):
        """[(name, offset, struct fmt)], start, size: read several fields of one object in a single call."""
        key = (cls, tuple(fields))
        lay = self.blocks.get(key)
        if lay is None:
            offs = [(f, self.g.off(cls, f), fmt) for f, fmt in fields.items()]
            if any(o is None for _, o, _ in offs):
                return None                     # class not learned yet
            lo = min(o for _, o, _ in offs)
            hi = max(o + struct.calcsize('<' + fmt) for _, o, fmt in offs)
            lay = self.blocks[key] = ([(f, o - lo, '<' + fmt) for f, o, fmt in offs], lo, hi - lo)
        return lay

    def read_block(self, obj, lay):
        if not obj or lay is None:
            return None
        fields, lo, size = lay
        b = self.g.bytes(obj + lo, size)
        if not b:
            return None
        return {f: struct.unpack_from(fmt, b, o)[0] for f, o, fmt in fields}

    def read(self):
        g, lv, nat = self.g, self.lv, self.nat
        om = lv.singleton('OpponentsManager')
        cm = lv.singleton('CameraMovement')
        pm = lv.singleton('PlayerMovement')
        if not (om and cm and pm):
            return None
        ops = [p for p in g.list_ptrs(g.ptr(om, 'OpponentsManager', 'activeOpponents')) if p]
        if not nat.lay:
            for p in ops + [pm]:
                if nat.discover(p):
                    break
            if not nat.lay:
                return None
        cw, fov = self.camera(g.ptr(cm, 'CameraMovement', 'camera'))
        if not cw:
            return None
        ppos = nat.position(pm)
        now = time.time()
        enemies = []
        for p in ops:
            if 'OpponentBehavior' not in g.klasses:
                g.learn(p)
            ob = self.block_layout('OpponentBehavior', dict(dead='B', health='Q', pool='Q', slotID='i'))
            v = self.read_block(p, ob)
            if v is None or v['dead']:
                continue
            h, pool = v['health'], v['pool']
            if h and 'OpponentHealth' not in g.klasses:
                g.learn(h)
            if pool and 'OpponentPool' not in g.klasses:
                g.learn(pool)
            cfg = self.pool_cfg.get(pool) if pool else 0
            if cfg is None:
                cfg = self.pool_cfg[pool] = g.ptr(pool, 'OpponentPool', 'config')   # a pool keeps its config
            if cfg not in self.names:
                if cfg and 'OpponentConfig' not in g.klasses:
                    g.learn(cfg)
                self.names[cfg] = g.mstr(g.ptr(cfg, 'OpponentConfig', 'opponentName')) if cfg else '?'
                # gold per kill and width (OpponentConfig.moneyGiven / size)
                self.extra[cfg] = (g.num(cfg, 'OpponentConfig', 'moneyGiven', 'f') or 0.0,
                                   g.num(cfg, 'OpponentConfig', 'size') or 1) if cfg else (0.0, 1)
            hv = self.read_block(h, self.block_layout('OpponentHealth', dict(hp='f', maxHp='f'))) if h else None
            hp = hv['hp'] if hv else 0
            if hp is None or not hp > 0:
                continue
            pos = nat.position(p)
            if not pos:
                continue
            prev = self.hist.get(p)
            vz = (pos[2] - prev[1]) / (now - prev[0]) if prev and now - prev[0] > 1e-3 else None
            self.hist[p] = (now, pos[2])
            name = self.names.get(cfg) or '?'
            money, size = self.extra.get(cfg, (0.0, 1))
            cls = self.cls.get(p) or g.learn(p) or ''
            self.cls[p] = cls
            item = None
            if cls.startswith('OpponentBehavior_Priest') or name.startswith('Priest'):   # drops a gem
                if 'OpponentBehavior_Priest' not in g.klasses and cls == 'OpponentBehavior_Priest':
                    g.learn(p)
                item = C.norm_id(g.mstr(g.ptr(p, 'OpponentBehavior_Priest', 'itemID'))) or 'gem_damage'
            enemies.append(dict(ptr=p, name=name, pos=pos, hp=hp, maxhp=hv['maxHp'] or hp,
                                slot=v['slotID'], vz=vz, boss=name in self.boss_names,
                                cls=cls, money=money if 0 <= money < 1e4 else 0.0,
                                size=size if 0 < size < 6 else 1, item=item, troll=name.startswith('Troll')))
        if len(self.hist) > 400:
            alive = {e['ptr'] for e in enemies}
            self.hist = {k: v for k, v in self.hist.items() if k in alive}
        # gates ahead with their world position
        gates = []
        lm = lv.singleton('LevelManager')
        if lm:
            for p in g.list_ptrs(g.ptr(lm, 'LevelManager', 'activeSegmentGates')):
                if not p:
                    continue
                if 'SegmentGate' not in g.klasses:
                    g.learn(p)
                if g.num(p, 'SegmentGate', 'entered', 'b'):
                    continue
                gp = nat.position(p)
                gates.append(dict(left=C.norm_id(g.mstr(g.ptr(p, 'SegmentGate', 'leftItemID'))),
                                  right=C.norm_id(g.mstr(g.ptr(p, 'SegmentGate', 'rightItemID'))),
                                  seg=g.num(p, 'SegmentGate', 'segment'), pos=gp))
        hazards = self.read_hazards(pz=ppos[2] if ppos else 0)
        bl = g.q(g.static('Player', 'activeBloodlusts'))
        bl_stacks = g.i32(bl + 0x18) if bl else 0
        return dict(t=now, cam=cw, fov=fov, player=ppos, enemies=enemies, gates=gates, hazards=hazards,
                    bl_stacks=bl_stacks if 0 <= bl_stacks < 50 else 0)

    def read_hazards(self, pz):
        """Fire on the floor (DamageZone), telegraphed arrows (FX_ArcherArrow) and instant attacks (FX_InstantAttack)
        from R.fx.activeFXs. Returns hazards in world coordinates (zone / strike boxes, drawn by hazard_shapes)."""
        g, nat = self.g, self.nat
        out = []
        try:
            fx = g.q(g.static('R', 'fx')) if g.klass('R') else 0
            if not fx:
                return out
            if 'FXManager' not in g.klasses:
                g.learn(fx)
            stage = self.stage
            for f in g.list_ptrs(g.ptr(fx, 'FXManager', 'activeFXs')):
                if not f or not g.q(f + 0x10):
                    continue
                cls = self.fxcls.get(f) or g.learn(f) or ''
                self.fxcls[f] = cls
                if cls not in ('DamageZone', 'FX_ArcherArrow', 'FX_InstantAttack'):
                    continue
                pos = nat.position(f)
                if not pos:
                    continue
                if cls == 'DamageZone':
                    # DamageZone.InRange: |dx| < actualSize and (unless checkOnlyWidth) |dz| < actualSize
                    half = g.num(f, cls, 'actualSize', 'f') or g.num(f, cls, 'size', 'f') or 0.75
                    half = half if 0.1 < half < 20 else 0.75
                    lane = g.bytes(f + g.fields(cls)['checkOnlyWidth'][0], 1) == b'\x01'
                    hole = g.bytes(f + g.fields(cls)['blackhole'][0], 1) == b'\x01'
                    dps = _num_list(g, g.ptr(f, cls, 'damagePerSecondPerStage'), stage) or (0 if hole else 100)
                    tele = (g.num(f, cls, 'telegraphDuration', 'f') or 0) - (g.num(f, cls, 't', 'f') or 0)
                    out.append(dict(kind='zone', x0=pos[0] - half, x1=pos[0] + half,
                                    z0=pz - 2 if lane else pos[2] - half, z1=pz + 40 if lane else pos[2] + half,
                                    dps=dps if not hole else 100, start=max(0.0, tele),
                                    label='black hole' if hole else ('fire along the lane' if lane else 'fire'),
                                    pos=pos, r=half))
                elif cls == 'FX_ArcherArrow':
                    at = (g.num(f, cls, 'strikeTime', 'f') or 0) - (g.num(f, cls, 't', 'f') or 0)
                    rng = g.num(f, cls, 'strikeRange', 'f') or 0.8
                    if at >= 0:
                        out.append(dict(kind='strike', x0=pos[0] - rng, x1=pos[0] + rng, z0=pz - 1, z1=pz + 1, at=at,
                                        damage=_num_list(g, g.ptr(f, cls, 'damagePerStage'), stage) or 100,
                                        label='arrow', pos=pos, r=rng))
                else:
                    at = (g.num(f, cls, 'telegraphDuration', 'f') or 0) - (g.num(f, cls, 't', 'f') or 0)
                    size = g.num(f, cls, 'size', 'f') or 1.0
                    length = g.num(f, cls, 'length', 'f') or 2.0
                    if at >= 0:
                        out.append(dict(kind='strike', x0=pos[0] - size / 2, x1=pos[0] + size / 2, z0=pos[2] - length / 2,
                                        z1=pos[2] + length / 2, at=at,
                                        damage=_num_list(g, g.ptr(f, cls, 'damagePerStage'), stage) or 100,
                                        label='strike', pos=pos, r=size / 2))
        except Exception:
            log_once('floor hazards (fire, arrows, strikes)')
        return out


# ------------------------------------------------------------------------------------------------ overlay
class Esp:
    def __init__(self, root, cat=None, live=None):
        self.root = root
        self.cat = cat or C.Catalog()
        self.ov = O.Overlay(root)
        self.lv = live or L.Live()          # shared with the mod (build_helper.Mod)
        self.scene = None
        self.enabled = True
        self.state = {}
        self.boss_names = {n for n, hp in self.cat.enemies.items() if hp and hp[0] >= 10000} | {'Bernard Cross'}
        self.gate_cache = {}
        self.gate_reroll = None              # advice.gate_reroll for the rune gate ahead (reroll_advice)
        self.secrets = []              # [(label, color, obj)] found by a background heap scan
        self.secret_scan = None        # thread
        self.secret_scene = None
        self.opts = dict(DEFAULT_OPTS)  # feature switches (build_helper.Mod fills them from config/overlay.json)
        self.key_down = False          # in-game hotkey (F7) shows / hides the overlay
        self.tick()

    def opt(self, name):
        return self.opts.get(name, DEFAULT_OPTS.get(name, True))

    def mod(self):
        """What the mod reports for the overlay (build_helper.TestKeys.overlay_info), or None without the mod."""
        info = getattr(self, 'mod_info', None)
        return info() if callable(info) else None

    def encounter(self, name, settle=0.0):
        """The Encounter (plan-once advice) for one kind of encounter, created on first use."""
        return self.__dict__.setdefault('_encounters', {}).setdefault(name, Encounter(name, settle))

    def memo(self, name, key, compute):
        """One-slot cache per name: the catacomb ratings only change when the build, purse or offers change, so they
        are not recomputed every frame."""
        slot = self.__dict__.setdefault('_memo', {})
        hit = slot.get(name)
        if hit is None or hit[0] != key:
            hit = slot[name] = (key, compute())
        return hit[1]

    @staticmethod
    def build_key(ids, ctx):
        return (tuple(ids), ctx.get('gold'), ctx.get('marks'), ctx.get('stage'), ctx.get('permanent'))

    def decision_context(self, ids, ctx):
        """What a decision was made in, for the decision log (decisions.record fields): stage (as the run lines show
        it, from 1), gold, marks, dice, the build the panel names, and what the build holds (runes and trinkets
        by name, 40 at most; the gems only as a count: there are dozens)."""
        perm = ctx.get('permanent') or ()
        held = Counter()
        for i in ids:
            if C.item_kind(self.cat, i) in ('rune', 'trinket'):
                held[C.title(self.cat.name(i)) + (' (permanent)' if i in perm else '')] += 1
        d = A.describe(self.cat, ids, ctx)
        return dict(stage=(ctx.get('stage') or 0) + 1, gold=ctx.get('gold'), marks=ctx.get('marks'),
                    rerolls=(getattr(self, 'state', None) or {}).get('rerolls'), build=d['name'], build_state=d['state'],
                    owned=['%s x%d' % (n, c) if c > 1 else n for n, c in held.most_common(40)],
                    gems=sum(1 for i in ids if C.item_kind(self.cat, i) == 'gem'))

    def log_decision(self, kind, key, **fields):
        """decisions.record with the context of this frame. Never raises: a failure is logged once, and a context that
        cannot be built leaves the record without it."""
        try:
            try:
                base = self.decision_context(getattr(self, '_dec_ids', []), getattr(self, '_dec_ctx', {}))
            except Exception:
                log_once('decision log: context')
                base = {}
            return DEC.record(kind, key, **dict(base, **fields))
        except Exception:
            log_once('decision log: ' + kind)
            return None

    def poll_hotkey(self):
        import ctypes
        down = bool(ctypes.windll.user32.GetAsyncKeyState(HOTKEY_VK) & 0x8000)
        if down and not self.key_down and O.game_is_foreground():
            self.enabled = not self.enabled
        self.key_down = down

    def tick(self):
        started = time.time()
        try:
            self.poll_hotkey()
        except Exception:
            log_once('overlay hotkey F7')
        try:
            self.frame_once()
        except Exception as ex:  # game restarting etc.
            log_once('overlay frame')
            try:                 # keep the reason: the text on screen is easy to miss
                import traceback
                tb = traceback.format_exc()
                if tb != getattr(self, '_last_tb', None):
                    self._last_tb = tb
                    with open(os.path.join(C.ROOT, 'logs', 'overlay_errors.txt'), 'a', encoding='utf-8') as f:
                        f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + tb + '\n')
            except OSError:
                log_once('writing logs/overlay_errors.txt')
            self.scene = None
            if not self.lv.alive():          # the game went away: everyone reattaches (a drawing bug keeps it)
                self.lv.reset('overlay frame failed and the game is not running')
            try:
                self.ov.draw([('text', 300, 20, 'overlay: %s' % ex, RED, 10)])
            except Exception:
                log_once('overlay error line')
        self.root.after(max(1, int(TICK_MS - (time.time() - started) * 1000)), self.tick)   # steady ~30 fps

    # ---------------------------------------------------------------- main loop
    def frame_once(self):
        self.voice_of().begin()                  # features say their advice this frame; the panel's demon picks
        if not self.enabled:
            self.ov.show(False)
            return
        r = self.ov.follow_game()
        if not r or not O.game_is_foreground():
            self.ov.show(False)
            return
        self.lv.attach()
        if self.scene is None or self.scene.g is not self.lv.g:     # first frame, or the game was reattached
            self.scene = Scene(self.lv, self.boss_names)
        self.state = self.lv.state(max_age=0.25)
        st_ = self.state
        playing = st_.get('in_level') and st_.get('started') and st_.get('state') in ('play', 'boss', 'pause')
        ids = [C.norm_id(i) for i in st_.get('items') or [] if i]
        ctx = dict(gold=st_.get('gold', 0), marks=st_.get('marks', 0) or 0, stage=st_.get('stage', 0) or 0,
                   teeth=st_.get('teeth', 0) or 0,
                   # runes kept past the boss ('rune_x-permanent'): the build archetype lives in these
                   permanent=frozenset(C.norm_id(i) for i in st_.get('items') or [] if i and i.endswith('-permanent')))
        self._dec_ids, self._dec_ctx = ids, ctx                # what the decision log records a decision against
        if st_.get('state') == 'pause' and st_.get('in_level'):
            self.ov.show(False)                    # the pause menu sits on top of the corridor: keep it clean
            return
        if not playing:
            self._level_since = None                 # the next level starts its own clock
            shapes = self.catacombs_shapes(ids, ctx, r[2], r[3])
            try:                                     # 'Speed back to x2' after the boss (win screen, rune pick)
                shapes += self.speed_plaques(self.mod(), r[2], r[3])
            except Exception:
                log_once('speed banner')
            self.ov.show(bool(shapes))
            if shapes:
                self.ov.draw(shapes)
            return
        fr = self.scene.read()
        if not fr:
            self.ov.show(False)
            return
        self.ov.show(True)
        self.scene.stage = ctx['stage']
        st = self.memo('vitals', self.build_key(ids, ctx), lambda: C.vitals(self.cat, ids, ctx))   # max HP, armor
        try:
            epi_left = self.epiphany_left()
        except Exception:
            log_once('epiphany timer')
            epi_left = 0.0
        hp_now = st_.get('hp') or st['hp']          # low HP: the pulsing ring and screen edge say it (player_shapes);
                                                    # the demon stays quiet in combat except for key runes / rerolls
        # no boss advice (strikes, spawns, walls, "move here"): the overlay does not read the boss pattern
        gate, gate_rows = self.gate_advice(fr, ids, ctx, st_.get('segment') or 0)
        shapes = []
        if self.markers_wanted(epi_left):           # Epiphany: the panel alone, no markers on the game world
            shapes += self.guide_shapes(fr, r[2], r[3], hp_now, st['armor'], boss_fight=st_.get('state') == 'boss',
                                        hp_max=st['hp'])
            shapes += self.hazard_shapes(fr, r[2], r[3])     # markers first, the advice goes on top
            if self.opt('hitbox') and self.ring_wanted(hp_now, st['hp']) and self.ring_ready(st_):
                shapes += self.player_shapes(fr, hp_now, st['hp'], r[2], r[3])
            if self.gate_mark_wanted(st_, gate):
                shapes += self.gate_shapes(fr, gate, gate_rows, r[2], r[3])
                shapes += self.reroll_shapes(fr, gate, r[2], r[3], gate_rows)
        if self.corridor_panel_wanted():
            try:
                shapes += self.info_panel_shapes(fr, ids, ctx, r[2], r[3])
            except Exception:
                log_once('info panel')
        try:
            shapes += self.speed_plaques(self.mod(), r[2], r[3])
        except Exception:
            log_once('speed banner')
        self.ov.draw(shapes)

    def panel_model(self, ids, ctx):
        """What the info panel says, by importance: the build (archetypes.describe: state, name, rows of runes to
        seek and risks), then a small status line (Rosaries, game speed) and the keys. No
        difficulty: it does not change a decision during a run."""
        mod = self.mod()
        m = dict(build=None, status=[], speed=None, off=None, keys=bool(mod))   # keys: the F4 and + / - hints
        try:
            m['build'] = self.memo('panel_build', self.build_key(ids, ctx), lambda: A.describe(self.cat, ids, ctx))
        except Exception:
            log_once('info panel: build archetype')
        revives = sum(1 for i in ids if i.split('-')[0] == 'trinket_revive')
        if not (mod and mod.get('rosary_pending') and not revives):   # hidden while the mod still adds them
            m['status'].append(self.rosary_status(revives, bool(mod)))
        if mod and 'speed' in mod:
            m['speed'] = self.speed_status(mod)                     # on the heading line, 1x too: it costs no row
        off = [label for key, label in PANEL_FEATURES if not self.opt(key) and DEFAULT_OPTS.get(key, True)]
        if off:
            m['off'] = 'Off: ' + ', '.join(off)
        return m

    def speed_plaques(self, mod, w, h, now=None):
        """The boss auto-slow banner, else the popup after + / - (both at the same spot)."""
        banner = self.speed_banner(mod, w, h, now)
        popup = self.speed_popup(mod, w, h, now)
        return banner or popup

    def speed_banner(self, mod, w, h, now=None):
        """A plaque for SPEED_BANNER seconds when the boss auto-slow starts ('Boss fight: speed x1', with the speed
        that comes back after) and when it ends ('Speed back to x2'). Nothing when the speed does not actually
        change (already at the slow speed). Each announcement is logged."""
        now = time.time() if now is None else now
        auto = bool(mod and mod.get('speed_auto_slow'))
        prev = getattr(self, '_slow_prev', None)
        self._slow_prev = auto
        if prev is not None and auto != prev:
            sp, after = round(mod.get('speed') or 1.0, 2), mod.get('speed_after')
            if auto and after is not None and abs(after - sp) > 1e-3:
                self._slow_banner = (now, [('AUTO-SLOW', P_LABEL, 11, False),
                                           ('Boss: %gx' % sp, P_GOLD, 26, True),
                                           ('Then %gx' % round(after, 2), P_PARCH, 15, True)])
            elif not auto and getattr(self, '_slow_banner', None) and self._slow_banner[1][0][0] == 'AUTO-SLOW':
                self._slow_banner = (now, [('BOSS DOWN', P_LABEL, 11, False),
                                           ('Speed %gx' % sp, P_CYAN, 24, True)])
            else:
                self._slow_banner = None
            if self._slow_banner:
                log.info('speed banner: %s', ' / '.join(t for t, *_ in self._slow_banner[1]))
        b = getattr(self, '_slow_banner', None)
        if not b or now - b[0] > SPEED_BANNER:
            return []
        k = scale(h)
        return [('plaque', w / 2, h * PLAQUE_TOP, [(t, c, max(8, int(s * k)), serif) for t, c, s, serif in b[1]])]

    @staticmethod
    def rosary_status(revives, mod=True):
        """('3', colour): the Rosary count (the panel draws the rosary icon after it): green, amber at the last one,
        red at none (with the key that adds 3)."""
        if revives:
            return ('%d' % revives, P_GREEN if revives > 1 else P_AMBER)
        return ('0 · F4 +3' if mod else '0', P_RED)

    @staticmethod
    def speed_status(mod):
        """The value of the panel's SPEED row and its colour: '1x' parchment at normal speed, cyan otherwise; the
        boss auto-slow and a failure said briefly (+ / - change it: README and the log)."""
        if mod.get('speed_error'):
            return ('n/a', P_RED)
        sp = round(mod['speed'], 2)
        if mod.get('speed_auto_slow'):
            return ('%gx → %gx' % (sp, round(mod['speed_after'], 2)), P_CYAN)
        return ('%gx' % sp, P_PARCH if abs(sp - 1.0) < 1e-3 else P_CYAN)

    def speed_popup(self, mod, w, h, now=None):
        """A small 'SPEED / 1.5x' plaque for SPEED_POPUP seconds after the speed changed (+ / -). Not for the boss
        auto-slow: speed_banner announces that. Nothing on the first look (the speed the mod started with)."""
        now = time.time() if now is None else now
        sp = round(mod['speed'], 2) if mod and 'speed' in mod and not mod.get('speed_error') else None
        prev = getattr(self, '_speed_seen', None)
        self._speed_seen = (sp, bool(mod and mod.get('speed_auto_slow')))
        if prev is not None and sp is not None and prev[0] != sp and prev[1] == self._speed_seen[1]:
            self._speed_pop = (now, sp)
        pop = getattr(self, '_speed_pop', None)
        if not pop or now - pop[0] > SPEED_POPUP:
            return []
        k = scale(h)
        return [('plaque', w / 2, h * PLAQUE_TOP, [('SPEED', P_LABEL, max(8, int(11 * k)), False),
                                                       ('%gx' % pop[1], P_CYAN, int(30 * k), True)])]

    def compact_panel(self, m, now=None):
        """The panel everywhere (fight and catacomb rooms): the build name, the runes it seeks (at most PANEL_ROW_MAX)
        and its stat priorities, one word each. The other rows and the 'Off:' line are left out (in a room
        they covered the runes on the wall; the log lists what is off). The Rosary count always shows."""
        m = dict(m)
        if m.get('build'):
            b = m['build']
            rows = [(lbl, ' · '.join(txt.split(' · ')[:PANEL_ROW_MAX]), dim) for lbl, txt, dim in b['rows'][:1]]
            m['build'] = dict(b, rows=rows, seek=list(b.get('seek') or ())[:PANEL_ROW_MAX],
                              stats=list(b.get('stats') or ())[:2])
        m['off'] = None
        return m

    def speed_flash(self, now=None):
        """True while a speed change is being announced (the + / - popup or the boss auto-slow banner): the panel's
        speed slot lights up with it, so the eye learns where the speed lives."""
        now = time.time() if now is None else now
        pop, ban = getattr(self, '_speed_pop', None), getattr(self, '_slow_banner', None)
        return bool(pop and now - pop[0] <= SPEED_POPUP or ban and now - ban[0] <= SPEED_BANNER)

    def info_panel_shapes(self, fr, ids, ctx, w, h, now=None):
        """The info panel, left of the track under the gold counter (Info panel setting). Fixed screen position, so
        the game's screen shake does not move it; sizes are points at 1080p, scaled with the window height.

        Unga bunga: an iron plaque you read at a glance. The build name is the heading (display face; gold
        committed, amber leaning with a '?', parchment open) with the Rosary count at its right end; under it, on one
        line in amber, what to find more of or less of, each with a triangle for its direction: green up for more
        ('▲ Holy'), red down for less; the build's weight is the last word of that line, text like the stats
        ('▲ Fire Rate  ▼ Weight': keep weight low; green up: heavy is fine), none when the build has no stance or is
        open. No rune names here: the runes are on the gate and the wall. Icons were tried: the game's rune and gem pictures did not say what they
        were. The game speed sits big in its own slot at the right end, lit while a change is announced. The
        version, tiny, under the slot. The demon perches on the top edge and talks in his bubble; the plaque itself
        has no sentences."""
        k = scale(h)
        now = time.time() if now is None else now
        x0 = round(w * PANEL_LEFT)
        right = w * PANEL_MAX_RIGHT
        if right - x0 < 170 * k:
            log_once('info panel: window too narrow (%dx%d, x0=%.0f)' % (w, h, x0))
            return []
        m = self.compact_panel(self.panel_model(ids, ctx), now)
        ov = getattr(self, 'ov', None)

        def text_w(text, size, style):
            """Width in px as drawn: measured with the overlay's real font (style True = the bold serif, False the
            bold sans, or 'display'); a generous estimate when there is no overlay (tests)."""
            if ov is not None:
                try:
                    return ov.measure(text, size, style)
                except Exception:
                    log_once('info panel: text measure')
            return len(text) * size * {'display': 0.5, True: 0.68}.get(style, 0.6)   # Pirata One is condensed

        # ---- the demon's line: the most urgent advice of this frame (features said theirs earlier in the frame),
        # or news about the build when it just changed; nothing otherwise (he sits on the panel, silent)
        voice = self.voice_of()
        b = m['build']
        if fr is None:                                      # build news waits for the catacombs: quiet in combat
            news = self.__dict__.setdefault('_build_news', DM.BuildNews()).update(b)
            if news:
                voice.say('news', news['bubble'], news['head'], row=news['row'])
        line = voice.pick()

        # ---- sizes (1080p points x k)
        pad = 12 * k
        top = DEMON_GRIP * k + 4 * k                        # the demon's clamp bites the top edge
        hs = int(24 * k)                                    # heading
        head_h = hs * 1.3
        ws = int(15 * k)                                    # the word lines
        line_h = ws * 1.5
        slot_w = 62 * k                                     # the speed slot
        num = int(17 * k)                                   # the Rosary count
        ricon = int(22 * k)
        hint_size = max(9, int(11 * k))                     # the key hints: F4 by the Rosaries, + - in the slot (9 pt
                                                            # at least: smaller read as specks at 720p)
        foot = 13 * k                                       # under the row: the version line

        name = ''
        col = P_PARCH
        if b:
            name = 'Open' if b['state'] == 'open' else b['name'] + ('?' if b['state'] == 'leaning' else '')
            col = {'committed': P_GOLD, 'leaning': P_AMBER}.get(b['state'], P_PARCH)
        stats = list(b.get('stats') or ()) if b else []      # the panel: the build's name, then what to find more/less of
        weight = b.get('weight') if b and b['state'] != 'open' else None     # 'light' / 'heavy': the last stat word
        rosary = None
        if m['status']:
            text, rcol = m['status'][0]
            count, rest = (text.split(' · ', 1) + [''])[:2]      # '0 · F4 +3': the key that adds 3
            rest = rest.split(' ')[0]                            # 'F4'
            # the key that adds Rosaries, always there with the mod: small and dim, red with none left
            hint, hcol = (rest, rcol) if rest else ('F4', P_LABEL) if m.get('keys') else ('', rcol)
            rosary = (count, hint, rcol, hcol, text_w(count, num, False) + 3 * k + ricon
                      + (4 * k + text_w(hint, hint_size, False) if hint else 0))

        room = min(right - x0 - 2 * pad - slot_w - 12 * k, PANEL_TEXT_W * k)    # the widest the left part may get
        arrow = ws * 0.8                                     # a stat's direction triangle (side, px): big enough to read
        arrow_gap = 6 * k                                    # triangle to its word
        stat_gap = 20 * k                                    # between stats
        weight_word = {'light': '−Weight', 'heavy': 'Weight'}.get(weight)     # down: keep it low; up: carry it

        def stat_parts(word):
            """'−Weight' -> ('Weight', False): the stat's name and whether to go up (False: go down, less)."""
            return (word[1:], False) if word.startswith('−') else (word, True)

        def row_w(items):
            return sum(text_w(stat_parts(w)[0], ws, True) + arrow + arrow_gap for w in items) \
                + stat_gap * (len(items) - 1)

        def fit(items):
            """The first stats that fit the room: the rest are dropped from the end."""
            while len(items) > 1 and row_w(items) > room:
                items = items[:-1]
            return items
        # the weight word always shows: the stats make room for it (dropped from the end), then it goes last
        if weight_word:
            stat_line = fit(stats + [weight_word]) if stats else [weight_word]
            if weight_word not in stat_line:
                stat_line = stat_line[:-1] + [weight_word]
        else:
            stat_line = fit(stats)
        lines = [stat_line] if stat_line else []
        left_w = room                           # one width whatever the content: the plate never changes shape
        x1 = round(x0 + pad + left_w + 12 * k + slot_w + pad)
        y0 = round(h * PANEL_TOP)
        y1 = round(y0 + top + head_h + 2 * k + line_h * len(lines) + 8 * k + foot)    # air under the last line
        slot = (x1 - pad - slot_w, y0 + pad, x1 - pad, y1 - foot)
        out = [('plate', x0, y0, x1, y1, round(k, 3), slot)]

        xt = x0 + pad
        cy = y0 + top + head_h / 2
        if name:
            out.append(('textp', xt, cy, name, col, hs, 'display'))
        if rosary:                                          # '3' then the rosary, at the heading's right end
            count, hint, rcol, hcol, rw = rosary
            rx = slot[0] - 10 * k - rw
            out.append(('textp', rx, cy, count, rcol, num))
            ix = rx + text_w(count, num, False) + 3 * k
            out.append(('image', ix, cy, 'icon_rosary', ricon, 'w'))    # gold: the game's brown one vanishes on iron
            if hint:
                out.append(('textp', ix + ricon + 4 * k, cy, hint, hcol, hint_size))

        half = arrow / 2

        def triangle(cx, cy, up):
            """A direction triangle: green up (more), red down (less)."""
            tri = ([cx, cy - half, cx + half, cy + half, cx - half, cy + half] if up
                   else [cx, cy + half, cx + half, cy - half, cx - half, cy - half])
            return ('poly', tri, P_GREEN if up else P_RED, O.INK, max(1, round(k)), '')

        y = y0 + top + head_h + 2 * k                       # the stats: what to find more of (up) or less of (down)
        for items in lines:
            ly = y + line_h / 2
            x = xt
            for word in items:
                name_, up = stat_parts(word)
                out.append(triangle(x + half, ly, up))
                tx = x + arrow + arrow_gap
                out.append(('textp', tx, ly, name_, P_AMBER, ws, 'serif'))
                x = tx + text_w(name_, ws, True) + stat_gap
            y += line_h

        # ---- the speed slot: the number big, lit (cyan) when it is not 1x; its chevrons on top; the keys under it
        #      ('+  −', small, label colour) unless the boss auto-slow shows the speed that comes back there
        if m['speed']:
            value, scol = m['speed']
            cur, after = (value.split(' → ') + [''])[:2]
            sx = (slot[0] + slot[2]) / 2
            out.append(('image', sx, slot[1] + 9 * k, 'icon_speed', int(14 * k), 'center'))
            big = int((26 if len(cur) <= 3 else 20 if len(cur) <= 4 else 16) * k)
            mid = (slot[1] + slot[3]) / 2 + 1 * k
            out.append(('textp', sx, mid, cur, scol if scol != P_PARCH else P_DIM, big, None, 'center'))
            if after:                                       # the boss auto-slow: the speed that comes back
                out.append(('textp', sx, slot[3] - 8 * k, '→' + after, P_PARCH, int(11 * k), None, 'center'))
            else:
                out.append(('textp', sx, slot[3] - 7 * k, '+  −', P_LABEL, hint_size, None, 'center'))
            if self.speed_flash(now):
                out.append(('poly', [slot[0], slot[1], slot[2], slot[1], slot[2], slot[3], slot[0], slot[3]], '',
                            P_CYAN, max(1, int(2 * k)), ''))
        out.append(('textp', x1 - pad, y1 - foot / 2 - 1 * k, 'v' + VERSION, P_HAIR_TEXT, max(7, int(8 * k)), None,
                    'e'))
        out += self.demon_shapes(line, x0, x1, y0, k)      # over the panel: his clamp bites its top edge
        return out

    def voice_of(self):
        """The demon's voice (demon.Voice), created on first use."""
        v = self.__dict__.get('voice')
        if v is None:
            v = self.voice = DM.Voice()
        return v

    def demon_shapes(self, line, x0, x1, y0, k):
        """The demon perched on the panel's top edge (claws over it) and, only when he has something to say, his
        jagged speech bubble to the right. A snarling demon for danger advice."""
        import demon_art
        dh = int(DEMON_HEIGHT * k)
        dw = demon_art.size_of('demon', dh)[0]
        dx, dy = x0 - 4 * k, y0 - dh + DEMON_GRIP * k
        out = [('image', dx, dy, 'demon_warn' if line and line.mood == 'warn' else 'demon', dh, 'nw')]
        if not line:
            return out
        size = int(22 * k)
        col = P_RED if line.mood == 'warn' else P_GOLD
        bx0 = dx + dw + 30 * k                              # clear of him: the bubble floats beside, not on his face
        tw = len(line.bubble) * size * 0.5                  # Pirata One is condensed: about half a point per char
        bx1 = bx0 + max(150 * k, tw + 56 * k)
        by0 = dy + dh * 0.18
        by1 = by0 + size * 1.5 + 28 * k
        # the tail points TOWARD him and stops a gap short of his right side: from his nose it read as a snout
        mouth = (dx + dw + 8 * k, dy + dh * 0.5)
        out.append(('bubble', bx0, by0, bx1, by1, mouth[0], mouth[1], [(line.bubble, col, size, 'display')]))
        return out

    def altar_segments(self):
        """Segment numbers of the Epiphany altar statues (LevelSettings.altarSegments), read once."""
        if getattr(self, '_altars', None) is None:
            g = self.lv.g
            ls = g.q(g.static('R', 'ls'))
            g.learn(ls)
            sp = g.ptr(ls, 'LevelSettings', 'altarSegments')
            data, n = g.array(sp) if sp else (0, 0)
            self._altars = [g.i32(data + 4 * k) for k in range(n)]
        return self._altars

    def corridor_panel_wanted(self):
        """The info panel (and the demon on it) in the corridor: always (Info panel setting), Epiphany included."""
        return bool(self.opt('panel'))

    @staticmethod
    def markers_wanted(epi_left):
        """Markers on the game world (danger, hazards, HP ring, gates): not during Epiphany, the altar's
        few seconds of all-out shooting; the panel and the demon stay."""
        return not epi_left > 0

    def gate_mark_wanted(self, st_, gate):
        """Gate marks are useful only for a real choice ahead: not once the boss fight is on and not
        for a gate that lies beyond an Epiphany altar. The last real gate before the boss keeps its mark even while
        the boss is already in view (recordings: it appears about 40 m ahead of that gate). What follows is a
        placeholder gate the game spawns beyond it, with segment 0: it never gets a mark."""
        return bool(self.opt('gates') and gate and gate.get('seg') != 0 and st_.get('state') != 'boss'
                    and not self.altar_between(st_.get('segment') or 0, gate))

    def altar_between(self, segment, gate):
        """True while an Epiphany altar lies between you and the gate (the gate is in a later segment than the altar):
        the last gate before the altar, even one inside the altar's own segment, is still shown."""
        if not gate or gate.get('seg') is None:
            return False
        try:
            return any(segment <= a < gate['seg'] for a in self.altar_segments())
        except Exception:
            return False

    def epiphany_left(self):
        """Seconds of Epiphany (the altar statue's buff) left: Player.epiphanyT, counted down by the game. Gate
        marks are hidden while it runs (gate_mark_wanted)."""
        g = self.lv.g
        a = g.static('Player', 'epiphanyT')
        t = g.f32(a) if a else 0.0
        return t if t and 0 < t < 60 else 0.0

    def hazard_shapes(self, fr, w, h):
        """Floor hazards (outline; telegraphed strikes with their seconds)."""
        P = self.projector(fr, w, h)
        out = []
        hazards = fr.get('hazards') or []
        pz = fr['player'][2]
        # hazards: outline only (fire on the floor; telegraphed strikes with seconds)
        for hz in (hazards if self.opt('hazards') else []):
            a, b = P((hz['x0'], 0, max(hz['z0'], pz - 1))), P((hz['x1'], 0, min(hz['z1'], pz + 20)))
            if a and b:
                col = '#ff7a00' if hz['kind'] == 'zone' else RED
                out.append(self.box(a, b, col, 2))
                if hz['kind'] != 'zone':
                    out.append(('text', (a[0] + b[0]) / 2, min(a[1], b[1]) - 8, '%.1f' % hz.get('at', 0), col, 11))
        return out

    # ---------------------------------------------------------------- gates
    def gate_advice(self, fr, ids, ctx, seg):
        pz = fr['player'][2]
        ahead = [x for x in fr['gates'] if x['pos'] and x['pos'][2] > pz and x['left'] and x['right']]
        if not ahead:
            return None, None
        ahead.sort(key=lambda x: x['pos'][2])
        gate = ahead[0]
        key = (gate['left'], gate['right'], tuple(sorted(Counter(ids).items())), ctx['stage'], ctx.get('permanent'))
        if key not in self.gate_cache:
            rows = AD.gate_choice(self.cat, ids, ctx, [gate['left'], gate['right']])
            self.gate_cache = {key: rows}
            log.info('gate: %s', '; '.join('%s %.1f%s' % (
                r.get('name') or r['id'], r['value'] if r.get('value') is not None else float('nan'),
                ' (%s)' % r['why'] if r.get('why') else '') for r in rows)
                     + ('; either is fine: %s' % rows[0]['either'] if rows and rows[0].get('either') else ''))
        rows = self.gate_cache[key]
        self.gate_reroll = self.reroll_advice(gate, ids, ctx, key)
        rr = self.gate_reroll
        self.log_decision(
            'gate', (gate['left'], gate['right'], ctx['stage']),
            options=[dict(id=r['id'], name=r.get('name'), value=r.get('value'), why=r.get('why')) for r in rows],
            either=rows[0].get('either') if rows else None,
            reroll=dict(advised=rr['reroll'], dice=rr['dice'], best=rr['best']['name'], best_value=rr['best']['value'],
                        expected=rr['expected'], margin=rr['margin'], p_better=rr['p_better'], why=rr['why'])
            if rr else None)
        return gate, rows

    def reroll_advice(self, gate, ids, ctx, key):
        """advice.gate_reroll for a rune gate while you have reroll dice, computed once per gate, build and dice count
        (the whole rune pool is ranked). Every new decision is logged ('runes: reroll ...')."""
        dice = self.state.get('rerolls') or 0
        if dice <= 0 or C.item_kind(self.cat, gate['left']) != 'rune' or C.item_kind(self.cat, gate['right']) != 'rune':
            return None
        rkey = (key, dice)
        cache = self.__dict__.setdefault('_reroll_cache', {})
        if rkey not in cache:
            try:
                unlocked, banned, _ = self.rune_pool_state()
                info = AD.gate_reroll(self.cat, ids, ctx, [gate['left'], gate['right']], dice, unlocked, banned)
            except Exception:
                log_once('gate reroll advice')
                info = None
            cache.clear()
            cache[rkey] = info
            if info:
                logging.getLogger('runes').info(
                    'runes: reroll %s at gate %s / %s (%d dice): best here %s %.0f, fresh gate %.0f avg, margin %.0f, '
                    '%.0f%% chance of better, best in pool %s; %s', 'YES' if info['reroll'] else 'no',
                    self.cat.name(gate['left']), self.cat.name(gate['right']), dice, info['best']['name'],
                    info['best']['value'], info['expected'], info['margin'], info['p_better'] * 100,
                    ', '.join(info['hope']), info['why'])
        return cache[rkey]

    def reroll_on(self, fr, gate):
        """The gate ahead is within range and rerolling it beats taking either rune (advice.gate_reroll)."""
        info = getattr(self, 'gate_reroll', None)
        return bool(info and info['reroll'] and gate and gate['pos'][2] - fr['player'][2] <= GATE_RANGE)

    def reroll_shapes(self, fr, gate, w, h, rows=None):
        """One plaque at the top when rerolling the rune gate ahead beats taking either rune: the action, the
        reason, what a new gate could bring with the dice left, and the fallback pick if you keep your dice (the
        gate's check mark marks it; its own reason line steps aside while this shows)."""
        if not self.reroll_on(fr, gate):
            return []
        info = self.gate_reroll
        self.voice_of().say('reroll', DM.flavor('reroll', '%s|%s' % (gate['left'], gate['right'])), 'Reroll',
                            info['why'])
        k = scale(h)
        lines = [('↻ Reroll', P_GOLD, 22)]                  # just the word: the reason is the demon's line
        best = (rows or [None])[0]
        if best and not best.get('pick', True):              # a tie: no half is better than the other
            lines.append(('Else: either', P_DIM, 12))
        elif best and best.get('name'):
            lines.append(('Else: %s' % best['name'], P_DIM, 12))
        # at the very top, above the gate's own labels (rune names and bonuses sit around 17-28% of the height)
        return [('plaque', w / 2, h * PLAQUE_TOP, [(t, c, max(8, int(s * k)), True) for t, c, s in lines])]

    # ---------------------------------------------------------------- drawing: level
    @staticmethod
    def threat(e, pz, hp_now, armor):
        """'deadly' (its hit costs all your HP: health minus armor: what a body contact costs),
        'heavy' (HEAVY_HIT_SHARE of it or more) or None. Deadly ones are only flagged within ONE_SHOT_RANGE, heavy
        ones (and deadly ones just beyond) within HEAVY_HIT_RANGE: far away you may still shoot them down."""
        if e.get('boss') or not hp_now:
            return None
        ahead, cost = e['pos'][2] - pz, e['hp'] - armor
        if cost >= hp_now and ahead <= ONE_SHOT_RANGE:
            return 'deadly'
        if cost >= HEAVY_HIT_SHARE * hp_now and ahead <= HEAVY_HIT_RANGE:
            return 'heavy'
        return None

    def guide_shapes(self, fr, w, h, hp_now=None, armor=0.0, boss_fight=False, hp_max=None):
        """The only marks on enemies: a pulsing red caution triangle on one that can one-shot you, a still orange one
        on one whose hit costs HEAVY_HIT_SHARE of your HP (see `threat`). Priests and imps get nothing: the game
        marks them itself.
        Quiet by design: small triangles, only the MAX_WARNINGS nearest, orange ones only below HEAVY_HP_SHARE of max HP
        (hp_max unknown: shown). None during Epiphany (markers_wanted)."""
        if not self.opt('danger'):
            return []
        out, P, pz = [], self.projector(fr, w, h), fr['player'][2]
        hurt = not hp_max or hp_now is None or hp_now < HEAVY_HP_SHARE * hp_max
        near = [e for e in fr['enemies'] if not e.get('boss') and pz - 0.5 <= e['pos'][2] <= pz + 30]
        levels = {}
        for i, e in enumerate(near):
            lv = self.threat(e, pz, hp_now, armor)
            if lv and (lv == 'deadly' or hurt):
                levels[i] = lv
        keep = set(sorted(levels, key=lambda i: near[i]['pos'][2])[:MAX_WARNINGS])
        for i in sorted(keep):
            x, y, z = near[i]['pos']
            base, top = P((x, y, z)), P((x, y + 1.1, z))
            if not base or not top:
                continue
            hh = max(10, base[1] - top[1])
            out += self.warning_shapes(levels[i], top[0], top[1] - WARNING_LIFT, top[1], hh)
        return out

    def warning_shapes(self, level, cx, ty, head_y, hh):
        """The caution triangle for one threatening enemy (no ring on the floor); deadly ones pulse."""
        lo, hi, share = DEADLY_SIZE if level == 'deadly' else HEAVY_SIZE
        r = min(hi, max(lo, hh * share))
        if level == 'deadly':
            col = RED
            r *= 1.0 + 0.12 * math.sin(time.time() * 4 * math.pi)
        else:
            col = HEAVY_HIT_COLOR
        ty -= WARNING_RAISE * (head_y - (ty - r * 1.1))          # floats WARNING_RAISE higher above the head
        return self.warning_sign(cx, ty - r * 1.1, r, col)

    def projector(self, fr, w, h):
        cpos, crot = fr['cam']
        return lambda p: U.project(cpos, crot, fr['fov'], w, h, p)

    @staticmethod
    def box(a, b, col, width):
        """Outline rectangle through two projected corners (any order)."""
        return ('rect', min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]), col, width)

    @staticmethod
    def polyline(pts, col, width):
        """One 'path' shape through the projected points (None = behind the camera, skipped)."""
        pts = [p for p in pts if p]
        return [('path', [c for p in pts for c in p], col, width)] if len(pts) > 1 else []

    def ring_ready(self, st_, now=None):
        """The player ring waits RING_DELAY seconds into a level: at the start the camera is still settling (stage
        transition) and the ring would drift off the player. A new level (stage change, or the segment counter going
        back) starts the clock again; pausing keeps it running."""
        now = time.time() if now is None else now
        key, seg = (st_.get('level'), st_.get('stage')), st_.get('segment') or 0
        since = getattr(self, '_level_since', None)
        if since is None or key != getattr(self, '_level_key', None) or seg < getattr(self, '_level_seg', 0):
            since = self._level_since = now
        self._level_key, self._level_seg = key, seg
        return now - since >= RING_DELAY

    @staticmethod
    def ring_wanted(hp_now, hp_max):
        """The HP ring only once you are hurt (below RING_SHOW_SHARE; the game shows HP big already)."""
        return bool(hp_max and hp_now is not None and hp_now / hp_max < RING_SHOW_SHARE)

    def player_shapes(self, fr, hp_now, hp_max, w, h, now=None):
        """The player's hitbox on the floor: a ring (PLAYER_HALF wide) that is also a health gauge - the coloured arc
        is the share of HP left, green to red. Below LOW_HP_SHARE it pulses larger, gets a second ring and an HP
        label, and the screen edge flashes, so a nearly dead player cannot miss it."""
        if not hp_max or hp_now is None:
            return []
        frac = min(1.0, max(0.0, hp_now / hp_max))
        px, _, pz = fr['player']
        P = self.projector(fr, w, h)
        now = time.time() if now is None else now
        low = frac < LOW_HP_SHARE
        beat = 0.5 + 0.5 * math.sin(now * 9) if low else 0.0
        r = PLAYER_HALF * (1.25 + 0.35 * beat if low else 1.0)
        col = hp_color(frac)

        def arc(radius, share, color, width):
            n = max(2, int(24 * share) + 1)
            pts = [P((px + radius * math.sin(2 * math.pi * share * i / (n - 1)), RING_LIFT,
                      pz - radius * math.cos(2 * math.pi * share * i / (n - 1)))) for i in range(n)]
            return self.polyline(pts, color, width)
        out = arc(r, 1.0, '#3a3f47', 3) + arc(r, max(frac, 0.02), col, 6 if low else 4)
        c = P((px, RING_LIFT, pz))
        if low:
            out += arc(r * 1.45, 1.0, col, 2 + int(2 * beat))
            if c:
                out.append(('text', c[0], c[1] + 34, 'LOW HP' + ' %d%%' % round(frac * 100), col, 16))
            out += self.edge_warning(w, h, col, beat)
        elif frac < 0.6 and c:
            out.append(('text', c[0], c[1] + 26, '%d%%' % round(frac * 100), col, 10))
        return out

    @staticmethod
    def edge_warning(w, h, col, beat):
        """Corner brackets at the screen edge, thicker on the beat."""
        t, m, n = 3 + int(4 * beat), 14, min(w, h) * 0.12
        out = []
        for x, y, dx, dy in ((m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)):
            out += [('line', x, y, x + dx * n, y, col, t), ('line', x, y, x, y + dy * n, col, t)]
        return out

    def gate_shapes(self, fr, gate, rows, w, h):
        """Once the gate is within GATE_RANGE it always says something: a green check mark above the recommended
        half (nothing on the other half), or, with no pick (advice.gate_choice 'either'), one line at its centre that
        it is a free choice and, with dice, that no reroll is needed. A reroll worth making has its own plaque
        (reroll_shapes), which then speaks alone."""
        if not gate or not rows or gate['left'] == gate['right']:
            return []
        if gate['pos'][2] - fr['player'][2] > GATE_RANGE:      # only when you are close to it
            return []
        P = self.projector(fr, w, h)
        if not rows[0].get('pick', rows[0].get('value') is not None):
            return self.either_shapes(fr, gate, rows[0], P)
        spot = self.gate_spot(P, gate, -1.75 if rows[0]['id'] == gate['left'] else 1.75)
        if not spot:
            return []
        px_, py_ = spot
        out = [('badge', px_, py_, 11, GREEN, '✔')]
        label = rows[0].get('short') or rows[0].get('why', '').split('. Next:')[0]     # a few words; why goes to the log
        if label and not self.reroll_on(fr, gate):       # the reroll plaque says it when it shows
            if (rows[0].get('fit') or 0) < 0:                # both halves hurt the build: the lesser evil
                label = 'Lesser evil'
            out.append(('textl', px_ + 16, py_, label[:1].upper() + label[1:], GREEN, GATE_WORD_SIZE))
        if key_rune(rows[0]):                    # the demon speaks in combat only for a rune that shapes the build
            name = rows[0].get('name') or rows[0]['id']
            self.voice_of().say('gate', DM.flavor('gate', rows[0]['id'], rune=name), 'Take %s' % name,
                                rows[0].get('short') or rows[0].get('build') or '')     # one word: 'Holy'
        return out

    def either_shapes(self, fr, gate, row, P):
        """A free choice at the gate: 'Either' on a small plaque (the panel's plate, ember rim, serif); the reason (row['either']) goes to the log.
        Nothing while the reroll plaque says to reroll (it is the only reroll hint)."""
        if self.reroll_on(fr, gate):
            return []
        spot = self.gate_spot(P, gate, 0.0)
        if not spot:
            return []
        return [('plaque', spot[0], spot[1] - 20, [('Either', P_PARCH, GATE_WORD_SIZE, True)])]   # a small house-style tag

    def gate_spot(self, P, gate, x):
        """Screen point for a gate mark at world x (a half's centre, or 0 for the middle): GATE_HEIGHT above the
        floor, smoothed per gate and lifted GATE_TEXT_LIFT px. None when it is behind the camera."""
        p = P((x, GATE_HEIGHT, gate['pos'][2]))
        if not p:
            return None
        px_, py_ = self.smoothed('gate', (gate['left'], gate['right'], gate.get('seg')), p)
        return px_, py_ - GATE_TEXT_LIFT

    @staticmethod
    def warning_sign(cx, cy, r, col):
        """A caution triangle with "!" (apex up, white rim, no pointer): reads as "watch out", not as "aim here"."""
        pts = [cx, cy - r * 1.15, cx + r * 1.3, cy + r * 0.95, cx - r * 1.3, cy + r * 0.95]
        return [('poly', pts, col, '#ffffff', 3, ''), ('text', cx, cy + r * 0.2, '!', '#ffffff', max(9, int(r * 1.1)))]

    def smoothed(self, name, ident, p):
        """Screen point p run through a One Euro filter per marker (name); a different `ident` (another gate)
        starts a new filter. The overlay redraws about 30 times a second while the game runs faster, so a marker that
        grows closer would otherwise step and shake."""
        slot = self.__dict__.setdefault('_smooth', {})
        if name not in slot or slot[name][0] != ident:
            slot[name] = (ident, OneEuro(), OneEuro())
        _, fx, fy = slot[name]
        now = time.time()
        return fx(p[0], now), fy(p[1], now)

    # ---------------------------------------------------------------- catacombs
    def catacombs_shapes(self, ids, ctx, w, h):
        """Off the corridor: the rune pick, or a catacomb room (shop, rune wall, treasure rooms...). The info panel,
        with the demon on it, shows in all of them, on top of the room's own advice."""
        out = self.catacomb_room_shapes(ids, ctx, w, h)
        if out is None:                              # not in the catacombs (menus, win screen): nothing at all
            return []
        if self.opt('panel'):                        # the same panel as in the corridor: what the build looks for
            try:
                out = out + self.info_panel_shapes(None, ids, ctx, w, h)
            except Exception:
                log_once('info panel (catacombs)')
        return out

    def catacomb_room_shapes(self, ids, ctx, w, h):
        """The room's own advice (the panel has its own fixed place: never decluttered); None outside the catacombs
        and the rune pick."""
        g = self.lv.g
        rc = self.state.get('rune_choice') or {}
        if self.state.get('state') == 'choosePermanentRune':
            why = ('turned off (runepick in config/overlay.json)' if not self.opt('runepick') else
                   'PermanentRuneChoiceManager not found' if not rc else
                   'no runes offered yet' if not rc.get('items') else
                   'a rune was already picked' if rc.get('picked') else
                   'waiting for the runes to appear' if not self.rune_picker_ready(rc) else None)
            self.rune_pick_status(why, rc)
            if why:
                return []
            opts = [C.norm_id(i) for i in rc['items'] if i]
            rows = self.memo('rune_pick', (self.build_key(ids, ctx), tuple(opts)), lambda: A.rank_runes(
                self.cat, ids, ctx, opts, next_floor=True))      # it is for the NEXT floor and stays: by build
            return self.rune_picker_labels(rows, w, h)
        cm = self.lv.singleton('CatacombsManager')
        if not cm:
            self.secrets, self.secret_scene = [], None
            return None
        cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager')
        cls = g.learn(cur) if cur else None
        out = []
        if self.opt('secrets'):                      # before the panel: the demon may point at a treasure
            out += self.secret_shapes(w, h)
        if cls == 'CatacombsInteractionManager_Shop' and self.opt('shop'):
            out += self.shop_shapes(cur, ids, ctx, w, h)
        elif cls == 'CatacombsInteractionManager_BanWall' and self.opt('runes'):
            out += self.banwall_shapes(cur, ids, ctx, w, h)
        return self.declutter(out)

    def shop_shapes(self, cur, ids, ctx, w, h):
        """Shop room: marks on the shelves and, while the merchant still wants gems, the list of gems to hand over."""
        out = self.shop_object_shapes(cur, ids, ctx, w, h)
        left, _ = self.gems_still_needed(cur, ids)
        if left > 0 and not self._shop_offers_shown:          # gone once the offers are out (gems given, or none
                                                              # wanted: Mephisto, marks shops)
            # one gem for the whole handover: chosen for the full count on arrival, never re-ranked as you give
            gem = self.encounter('shop gems').get((cur,), lambda: self.cheapest_gem(ids, ctx, left))
            out += self.gem_suggest_shapes(gem, left, w, h)
        self.shop_debug(cur, ids)
        return out

    def gems_handed_over(self, cur):
        """Gem ids the game lists in Shop.currentGems, or None when that list cannot be read as gem ids."""
        g = self.lv.g
        try:
            ptr = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'currentGems')
            got = [C.norm_id(x) for x in g.list_str(ptr)] if ptr else None
        except Exception:
            return None
        return got if got is not None and all(isinstance(x, str) and x.startswith('gem_') for x in got) else None

    def gems_still_needed(self, cur, ids):
        """(gems left to hand over, gems already handed over this visit).

        The total is GEMS_REQUIRED when the shop's config says it wants gems (ShopConfig.requireGemsToMakeOffers, a
        bool: read as one byte, the next byte is requireMarksToMakeOffers), 0 when it does not (Mephisto, marks
        shops) or cannot be read (no handover advice beats a wrong one). The game's
        requirementCount is the number handed over so far (logs/shop_debug.txt: 0 on arrival, 1 after one gem, 5 once
        the offers show). What you gave is the largest of three readings: that counter, the game's list of handed-over
        gems (type unverified) and the drop in your gem total since the first look at this shop. The baseline is kept
        for the whole visit and starts over only for another shop or after you gained gems."""
        g = self.lv.g
        cfg = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopConfig')
        if cfg:
            g.learn(cfg)                                      # ShopConfig's fields are known only once one is seen
        wants = g.num(cfg, 'ShopConfig', 'requireGemsToMakeOffers', 'b') if cfg else None
        total = GEMS_REQUIRED if wants else 0                 # unknown is not 'wants gems': say nothing
        progress = g.num(cur, 'CatacombsInteractionManager_Shop', 'requirementCount') or 0
        have = sum(1 for i in ids if C.item_kind(self.cat, i) == 'gem')
        base = getattr(self, '_gem_base', None)
        if not base or base['cur'] != cur or have > base['total']:
            base = dict(cur=cur, total=have)                  # first look at this shop visit
        self._gem_base = base
        listed = self.gems_handed_over(cur)
        given = max(base['total'] - have, len(listed or []), progress, 0)
        return max(0, total - given), given

    def text_box(self, s):
        """Screen box (x0, y0, x1, y1) of a 'text' (centred) or 'textl' (left-aligned) shape as the overlay draws
        it (overlay.label_box: a big label's banner, not just its letters; they were measured in another font)."""
        x0, y0, x1, y1, _ = self.ov.label_box(s[1], s[2], s[3], s[5], s[0] == 'textl')
        return (x0 - 2, y0, x1 + 2, y1)

    def declutter(self, shapes, taken=()):
        """Move labels that would overlap other labels (or the side panel) up or down, with a thin line back to
        the object they belong to. Larger / starred labels keep their place first."""
        taken = list(taken)
        texts = [s for s in shapes if s[0] == 'text']
        rest = [s for s in shapes if s[0] != 'text']
        out = []

        def hits(b):
            return any(b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3] for o in taken)
        for s in sorted(texts, key=lambda t: (-t[5], t[2])):
            box = self.text_box(s)
            ht = box[3] - box[1] + 2
            for k in (0, -1, 1, -2, 2, -3, 3, -4, 4, -5, -6):
                b = (box[0], box[1] + k * ht, box[2], box[3] + k * ht)
                if not hits(b):
                    break
            taken.append(b)
            if k:
                y = s[2] + k * ht
                out.append(('line', s[1], s[2], s[1], y + (ht / 2 if k < 0 else -ht / 2), s[4], 1))
                s = (s[0], s[1], y) + tuple(s[3:])
            out.append(s)
        return rest + out

    def obj_screen(self, obj, w, h, cam=None, dy=0.0):
        """Screen position of a world object (managed component) `dy` metres above it, or None."""
        nat = self.scene.nat
        if not nat.lay:
            nat.discover(obj)
        cam = cam or self.find_camera()
        if not cam:
            return None
        cw, fov = self.scene.camera(cam)
        pos = nat.position(obj) if cw else None
        return U.project(cw[0], cw[1], fov, w, h, (pos[0], pos[1] + dy, pos[2])) if pos else None

    def obj_label(self, obj, text, col, size, w, h, cam=None, dy=1.2):
        """Text above a world object (managed component) using the given or the catacomb camera."""
        s = self.obj_screen(obj, w, h, cam, dy)
        if text in ('✔', '✖') and s:                # the recommendation marks: a bright badge that reads on any background
            return [('badge', s[0], s[1], size * 0.85, col, text)]
        return [('text', s[0], s[1], text, col, size)] if s else []

    def obj_array(self, ptr):
        g = self.lv.g
        if not ptr:
            return []
        cls = g.learn(ptr) or ''
        if cls.startswith('List'):
            return g.list_ptrs(ptr)
        data, n = g.array(ptr)
        return [g.q(data + 8 * i) for i in range(min(n, 32))]

    def rune_pick_status(self, why, rc):
        """Log each change of why the rune pick shows nothing (or that it shows), with what the game offers."""
        if why != getattr(self, '_rune_pick_why', 0):
            self._rune_pick_why = why
            log.info('rune pick: %s (offered %s, canChoose=%s, picked=%s)', why or 'showing the recommendation',
                     rc.get('items'), rc.get('can_choose'), rc.get('picked'))

    def rune_picker_ready(self, rc):
        """True once the runes have finished appearing after the boss: the game sets PermanentRuneChoiceManager.canChoose
        when they can be picked. If that flag never comes (unverified), the mark shows RUNE_PICK_FALLBACK seconds
        after the choice opened anyway."""
        now = time.time()
        since = getattr(self, '_rune_pick_since', None)
        if since is None or now - getattr(self, '_rune_pick_seen', 0) > 2:     # a new choice: start the clock
            since = self._rune_pick_since = now
        self._rune_pick_seen = now
        return bool(rc.get('can_choose')) or now - since >= RUNE_PICK_FALLBACK

    def rune_picker_labels(self, rows, w, h):
        """The permanent rune choice after a boss: where each offered rune is on screen (PermanentRuneChoiceManager
        pickerDisplays, seen through the level camera), then rune_pick_marks."""
        g = self.lv.g
        rc = self.lv.singleton('PermanentRuneChoiceManager')
        cm = self.lv.singleton('CameraMovement')
        cam = g.ptr(cm, 'CameraMovement', 'camera') if cm else 0
        spots = {}
        if rc and cam:
            ids_ = [C.norm_id(i) for i in g.list_str(g.ptr(rc, 'PermanentRuneChoiceManager', 'itemIDs'))]
            pickers = self.obj_array(g.ptr(rc, 'PermanentRuneChoiceManager', 'pickerDisplays'))
            for iid, obj in zip(ids_, pickers):
                if obj:
                    try:
                        spots[iid] = self.obj_screen(obj, w, h, cam=cam, dy=0.8)
                    except Exception:
                        log_once('rune pick: picker position')
        else:
            log_once('rune pick: no %s' % ('PermanentRuneChoiceManager' if not rc else 'level camera'))
        return self.rune_pick_marks(rows, spots, w, h)

    def rune_pick_marks(self, rows, spots, w, h):
        """The recommended permanent rune (rows from archetypes.rank_runes, best first). Which rune matters most:
        a gold sigil ring around it (bronze and gold rings, four diamond studs) with its name on a plaque above,
        and one framed plaque in the open floor between the runes and the player (the runes float in the upper
        half, the player stands low). What to take, the demon says in his bubble ('Holy Bullet. Forever.'): no plaque
        in the middle of the screen. When another build's core rune is about as good (advice.pick_alternative: early
        in an open run), both are ringed and he names both ('Holy Bullet or Plague.').
         Nothing is drawn over the other runes. He says it even when the rune's position is unknown, so the advice
        is never lost. Each new recommendation is logged once."""
        best = next((r for r in rows if r.get('value') is not None), None)
        if not best:
            return []
        alt = AD.pick_alternative(rows)
        picks = [best] + ([alt] if alt else [])
        k = scale(h)
        why = ' or '.join(r.get('short') or '' for r in picks) if alt else best.get('short') or ''   # the build(s) in
        if alt:                                                                                        # a word: 'Holy'
            bubble = DM.flavor('pick_or', '%s|%s' % (best['id'], alt['id']), rune=best['name'], alt=alt['name'])
        else:
            bubble = DM.flavor('pick', best['id'], rune=best['name'])
        self.voice_of().say('pick', bubble, 'Take ' + ' or '.join(r['name'] for r in picks), why)
        out = []
        marked = []
        for pick in picks:
            p = spots.get(pick['id'])
            if p:
                out += self.rune_pick_ring(p, pick['name'], k)
            marked.append('%s at %.0f,%.0f' % (pick['name'], p[0], p[1]) if p else '%s: position unknown' % pick['name'])
        key = (tuple(r['id'] for r in rows), best['id'], alt and alt['id'])
        if getattr(self, '_rune_pick_logged', None) != key:
            self._rune_pick_logged = key
            log.info('rune pick: take %s (%s)%s; offered %s; marked on screen: %s', best['name'], best.get('why'),
                     '; or %s (%s, %.0f vs %.0f)' % (alt['name'], alt.get('why'), alt['value'], best['value'])
                     if alt else '', ', '.join(r['name'] for r in rows), '; '.join(marked))
            self.log_decision('rune_pick', key, advised=best['name'], alt=alt['name'] if alt else None,
                              options=[dict(id=r['id'], name=r.get('name'), value=r.get('value'), why=r.get('why'))
                                       for r in rows])
        return out

    @staticmethod
    def rune_pick_ring(p, name, k):
        """The gold sigil ring around a recommended permanent rune (bronze and gold rings, four diamond studs) and
        its name above it."""
        r = RUNE_PICK_RING * k
        out = [('circle', p[0], p[1], r, O.INK, int(10 * k)), ('circle', p[0], p[1], r, P_BRONZE, int(6 * k)),
               ('circle', p[0], p[1], r, P_GOLD, max(2, int(2 * k))),
               ('circle', p[0], p[1], r - 9 * k, P_BRONZE, 1)]
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):            # studs: a sigil, not a target reticle
            sx, sy = p[0] + dx * r, p[1] + dy * r
            out += [('poly', O.diamond(sx, sy, 11 * k), O.INK, '', 0, ''),
                    ('poly', O.diamond(sx, sy, 8 * k), P_GOLD, P_BRONZE, 1, '')]
        out.append(('text', p[0], p[1] - r - 30 * k, name, P_GOLD, int(18 * k)))
        return out

    def cheapest_gem(self, ids, ctx, left):
        """The gem type to hand over (advice.gems_to_hand_over: never the build's own gems while others cover it,
        then the biggest pile). None when you hold no gems."""
        gem = AD.gems_to_hand_over(self.cat, ids, ctx, left)
        log.info('shop: gems suggested %d x %s (held: %s)', left, gem, ', '.join(
            '%s %d' % (g, n) for g, n in Counter(i for i in ids if C.item_kind(self.cat, i) == 'gem').most_common())
            or 'no gems')
        return gem

    def gem_suggest_shapes(self, gem, left, w, h):
        """One plaque at a fixed spot in the shop: 'GIVE / 5 Armor gem'. Gone when the
        merchant has enough."""
        if not gem:
            return []
        self.voice_of().say('gems', DM.flavor('gems', gem, n=left, gem=C.title(self.cat.name(gem)).replace(' Gem', '')),
                            'Give %d %s' % (left, C.title(self.cat.name(gem))), 'least needed')
        k = scale(h)
        return [('plaque', w / 2, h * PLAQUE_SECOND, [('GIVE', P_LABEL, max(8, int(11 * k)), False),
                                             ('%d %s' % (left, C.title(self.cat.name(gem))), P_GREEN, int(24 * k), True)])]

    def rune_verdict(self, iid, ids, ctx):
        """(text, colour) for one revealed rune (page seller, shop shelf): favor it when it is worth wall.favor_min
        to the build, as on the rune wall (favoring only makes it show up more often: any build rune is worth it,
        not only one that beats an average gate), ban it when banning raises next floor's gates and it is weak,
        else leave it. Logged with the numbers."""
        name = C.title(self.cat.name(iid))
        try:
            unlocked, banned, _ = self.rune_pool_state()
            favor_min = AD.wall_config()['favor_min']
            adv, base = AD.ban_advice(self.cat, ids, ctx, unlocked, banned, candidates=[iid])
            value = (AD.rune_plan(self.cat, ids, ctx, pool=[iid])[0]['value'] or 0)
            gain = adv[0]['ban_gain'] if adv else 0.0
            act = ('favor' if value >= favor_min else 'ban' if gain > 1 and value < base * 0.6 else 'leave')
            log.info('rune verdict: %s %s (value %.0f, favor from %d, ban gain %.1f, gate average %.1f)',
                     act, name, value, favor_min, gain, base)
            if act != 'leave':
                self.log_decision(act, (iid, 'verdict', (ctx or {}).get('stage')), id=iid, name=name, value=value,
                                  ban_gain=gain, gate_average=base, favor_min=favor_min)
            return '%s %s' % (RUNE_ACTION[act][0], name), {'favor': GREEN, 'ban': RED, 'leave': DIM}[act]
        except Exception:
            log_once('rune advice')
        return '%s %s' % (RUNE_ACTION['leave'][0], name), DIM

    def save_file(self):
        """The game's SaveFile object (static Data.saveFile), 0 when there is none yet."""
        g = self.lv.g
        return g.q(g.static('Data', 'saveFile'))

    def rune_pool_state(self):
        """(unlocked, banned, favored item ids) from the save: what decides the rune pool on gates. Read at most
        once a second (the overlay asks every frame and every id is a string read from game memory)."""
        return self.memo('rune_pool_state', int(time.time()), self.read_rune_pool_state)

    def read_rune_pool_state(self):
        g = self.lv.g
        sf = self.save_file()
        unlocked = g.list_str(g.ptr(sf, 'SaveFile', 'unlockedItems')) if sf else []
        gs = g.ptr(sf, 'SaveFile', 'currentGameSave') if sf else 0

        def ids_of(field):
            return [C.norm_id(x) for x in g.list_str(g.ptr(gs, 'GameSave', field))] if gs else []
        banned, favored = ids_of('bannedItems'), ids_of('favoredItems')
        DEC.note_pool(banned, favored)                       # a favor or ban the player just did resolves its record
        return unlocked, banned, favored

    def shop_debug(self, cur, ids):
        """What the shop room looks like to the helper (logs/shop_debug.txt, written when it changes)."""
        now = time.time()
        if now - getattr(self, '_shop_dbg_t', 0) < 2:
            return
        self._shop_dbg_t = now
        try:
            g = self.lv.g
            disp = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopDisplay')
            rows = []
            for d in self.obj_array(g.ptr(disp, 'CatacombsShopDisplay', 'displays')) if disp else []:
                if d:
                    dcls = g.learn(d) or 'ShopOfferingDisplay'
                    cfg = g.ptr(d, dcls, 'currentItem')
                    iid = item_id(g, cfg) if cfg else None
                    rows.append((iid, self.cat.items.get(iid, {}).get('typeName'), iid in ids))
            base = getattr(self, '_gem_base', None) or {}
            gems_total = sum(1 for i in ids if C.item_kind(self.cat, i) == 'gem')
            cfg = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopConfig')
            line = 'shown=%s displays=%s given=%s wants_gems=%s listed=%s gems=%d(start %s)' % (
                self._shop_offers_shown, rows, g.num(cur, 'CatacombsInteractionManager_Shop', 'requirementCount'),
                g.num(cfg, 'ShopConfig', 'requireGemsToMakeOffers', 'b') if cfg else None,
                self.gems_handed_over(cur), gems_total, base.get('total'))
            if line != getattr(self, '_shop_dbg', None):
                self._shop_dbg = line
                log.info('shop: %s', line)
                with open(os.path.join(C.ROOT, 'logs', 'shop_debug.txt'), 'a', encoding='utf-8') as f:
                    f.write(time.strftime('%H:%M:%S ') + line + '\n')
        except Exception:
            log_once('shop debug')

    def shop_pool(self, cur, seen=()):
        """(pool item ids, items per shelf) of the shop's config, read once per shop room (it does not change).
        When the live ShopConfig gives no items, the pool comes from the game files instead (catalog 'shops'): the
        shop whose offeredItems hold most of the items `seen` on its shelves (bought ones too). Logged once."""
        if getattr(self, '_pool_key', None) == cur and self._pool_val[0]:
            return self._pool_val
        g = self.lv.g
        val, raw = ([], 3), None
        try:
            cfg = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopConfig')
            g.learn(cfg)
            raw = [item_id(g, c) for c in
                   g.list_ptrs(g.ptr(cfg, 'ShopConfig', 'offeredItems')) if c and (g.learn(c) or True)]
            val = ([i for i in raw if i in self.cat.items], max(1, g.num(cfg, 'ShopConfig', 'offeringAmount') or 3))
        except Exception:
            log_once('shop: pool for the reroll advice')
        src = 'live ShopConfig'
        if not val[0] and seen:
            shops = getattr(self.cat, 'shops', None) or {}
            name = max(shops, key=lambda n: len(set(seen) & set(shops[n])), default=None)
            if name and set(seen) & set(shops[name]):
                val = ([i for i in shops[name] if i in self.cat.items], self.cat.shop_slots.get(name, 3))
                src = 'game files, shop %s (live read gave %s)' % (name, 'an error' if raw is None else
                                                                  '%d ids' % len(raw))
        if getattr(self, '_pool_logged', None) != (cur, src):
            self._pool_logged = (cur, src)
            log.info('shop: pool of %d items, %d per shelf, from %s', len(val[0]), val[1], src)
        self._pool_key, self._pool_val = cur, val
        return val

    def shop_only_one(self, cur):
        """True when this shop sells one item per visit (CatacombsInteractionManager_Shop.onlyOneChoice). Read once
        per shop room and logged; False when it cannot be read."""
        if getattr(self, '_only_one_key', None) != cur:
            val = False
            try:
                val = bool(self.lv.g.num(cur, 'CatacombsInteractionManager_Shop', 'onlyOneChoice', 'b'))
            except Exception:
                log_once('shop: onlyOneChoice')
            self._only_one_key, self._only_one = cur, val
            log.info('shop: %s', 'one item per visit (onlyOneChoice)' if val else 'buy as many as you like')
        return self._only_one

    def shop_plan(self, cur, ids, ctx, shelf, seen=()):
        """advice.shop_plan for the shelf in front of you (what to buy, and whether to reroll for build gear), with
        the shop's pool when you have dice. Each new plan is logged ('shop: ...')."""
        dice = self.state.get('rerolls') or 0
        try:
            pool, k = self.shop_pool(cur, seen or shelf) if dice > 0 else ([], 3)
            info = AD.shop_plan(self.cat, ids, ctx, shelf, pool, k, dice, only_one=self.shop_only_one(cur))
        except Exception:
            log_once('shop plan')                    # no advice for this shelf; cups, gems and the panel still show
            return dict(buys=[], reroll=False, hunt=None, hope=[], p_build=0.0, p_hunt=0.0, dice=int(dice), why='')
        log.info('shop: %s%s (%d dice, pool of %d for %d per shelf, gear chance %.0f%% per reroll, %.0f%% with all '
                 'dice); %s', 'buy ' + ', '.join(r['id'] for r in info['buys']) if info['buys'] else 'buy nothing',
                 ', then reroll' if info['reroll'] else '', dice, len(pool), k, info['p_build'] * 100,
                 info['p_hunt'] * 100, info['why'])
        return info

    def shop_object_shapes(self, cur, ids, ctx, w, h):
        """Marks on the shop shelves, the cups game and the hidden second shop (Turks deal)."""
        g = self.lv.g
        out = self.shelf_shapes(cur, ids, ctx, w, h)
        for deal in self.obj_array(g.ptr(cur, 'CatacombsInteractionManager_Shop', 'deals')):
            if not deal or not g.q(deal + 0x10):
                continue
            kind = g.learn(deal) or ''
            if kind == 'CatacombsDeal_Cups':
                out += self.cups_shapes(deal, kind, ids, ctx, w, h)
            elif kind == 'CatacombsDeal_Turks':
                out += self.turks_shapes(deal, kind, ids, ctx, w, h)
            elif kind == 'CatacombsDeal_BanPages' and self.opt('runes'):
                out += self.ban_pages_shapes(deal, kind, ids, ctx, w, h)
        return out

    def ban_pages_shapes(self, deal, kind, ids, ctx, w, h):
        """Vendor deal 'pay gold, then favor or ban a rune': one small plaque on the right side of the room (clear of
        the vendor in the middle and of the shop plaque on top) with a line per page: 'Pay to ban Damocles' (the
        page is hidden until you pay, so it says what paying gets) or 'Noise: not worth paying for'. Nothing for
        runes already banned or favored."""
        g = self.lv.g
        lines = []
        unlocked, banned, favored = self.rune_pool_state()
        done = set(banned) | set(favored)
        pages = []
        for page in self.obj_array(g.ptr(deal, kind, 'banPages')):
            pc = (g.learn(page) or 'BanPage') if page else None
            cfg = g.ptr(page, pc, 'currentConfig') if pc else 0
            if not cfg:
                continue
            g.learn(cfg)
            iid = item_id(g, cfg)
            if iid and iid in self.cat.items:
                pages.append(iid)
        # verdicts planned once for this seller's pages (Encounter): paying gold or acting on a page changes nothing
        plan = self.encounter('page seller').get((deal, tuple(pages)), lambda: {
            i: self.rune_verdict(i, ids, ctx) for i in pages if i not in done})
        for iid in pages:
            if iid in done or iid not in plan:
                continue
            txt, col = plan[iid]
            name = C.title(self.cat.name(iid))
            if txt.startswith(RUNE_ACTION['leave'][0]):
                lines.append(('Skip %s' % name, P_DIM))
            else:                                        # the page is hidden until you pay: say what paying gets
                act = 'ban' if txt.startswith(RUNE_ACTION['ban'][0]) else 'favor'
                lines.append(('%s %s' % ('Ban' if act == 'ban' else 'Favor', name), P_RED if act == 'ban' else P_GREEN))
        if not lines:
            return []
        k = scale(h)
        return [('plaque', w * PAGE_SELLER_X, h * PAGE_SELLER_Y,
                 [('PAGES', P_LABEL, max(8, int(11 * k)), False)]
                 + [(t, c, max(8, int(17 * k)), True) for t, c in lines])]

    def shelf_items(self, disp):
        """[(display object, item id)] for the items currently on the shop shelves."""
        g = self.lv.g
        g.learn(disp)
        items = []
        for d in self.obj_array(g.ptr(disp, 'CatacombsShopDisplay', 'displays')):
            if not d:
                continue
            dcls = g.learn(d) or 'ShopOfferingDisplay'           # per-city subclass, e.g. ShopOfferingDisplay_Rome
            cfg = g.ptr(d, dcls, 'currentItem')
            if cfg:
                g.learn(cfg)
                iid = item_id(g, cfg)
                if iid:
                    items.append((d, iid))
        return items

    def shelf_shapes(self, cur, ids, ctx, w, h):
        """The best buy on the shelves gets a starred name, a revealed rune gets favor / keep / ban, and one line says
        what to do when nothing is worth it (skip, or spend a reroll). Bought items get nothing. A shop that sells one
        item per visit says Done once one is bought."""
        self._shop_offers_shown = False
        disp = self.lv.g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopDisplay')
        if not disp:
            return []
        items = self.shelf_items(disp)
        self._shop_offers_shown = bool(items)                # offers on the shelves: the vendor already has its gems
        owned = Counter(ids)
        bought = {i for _, i in items if owned[i] > 0}       # in your build = bought
        seen = [i for _, i in items]
        items = [(d, i) for d, i in items if i not in bought]
        # the shelf's plan (Encounter): made once the shelf (displays, items incl. bought ones, dice) held still for
        # SHOP_SETTLE (a reroll takes the die first, then refills the displays one by one), then kept as you buy:
        # bought items drop off it and it never switches to another item
        enc = self.encounter('shop shelf', SHOP_SETTLE)
        plan = enc.get((cur, self.shelf_slots(disp, seen), tuple(seen), self.state.get('rerolls') or 0),
                       lambda: self.shelf_plan(cur, ids, ctx, items, seen))
        if not enc.ready:
            # mid-reroll: keep the last advice word for word (plaque and the demon's line) until the new shelf is
            # planned; never blank or a fallback line in between, which read as 'nothing to do here'. Held for
            # SHOP_HOLD seconds from when the plan was lost (not from the latest shelf change)
            held = getattr(self, '_shelf_said', None)
            if held and held[0] == cur:
                if getattr(self, '_shelf_lost', None) is None:
                    self._shelf_lost = time.time()
                if time.time() - self._shelf_lost < SHOP_HOLD:
                    return self.shop_advice_line(held[1], held[2], w, h, planned=held[3])
            return []
        self._shelf_lost = None
        rr, buys, runes = plan
        out = []
        disp = {i: d for d, i in items}
        for d, iid in items:
            if iid in runes:
                txt, col = runes[iid]
                out += self.obj_label(d, txt, col, 16, w, h, dy=0.9)
        # the displays' positions do not sit on the items: each item to buy gets a word for where it is
        todo = [(i, self.shelf_hint(items, disp[i], w, h), b) for i, b in buys if i in disp]
        if bought and self.shop_only_one(cur):              # one item per visit, and it is bought: nothing left to do
            todo = []
        if items or bought:
            out += self.shop_advice_line(rr, todo, w, h, planned=bool(buys))
            if getattr(self, '_shelf_said', None) != (cur, rr, todo, bool(buys)):
                self._shelf_said = (cur, rr, todo, bool(buys))
        return out

    def shelf_slots(self, disp, seen):
        """Number of shelf displays (a reroll empties and refills them): part of the shelf's encounter key."""
        try:
            return sum(1 for d in self.obj_array(self.lv.g.ptr(disp, 'CatacombsShopDisplay', 'displays')) if d)
        except Exception:
            return len(seen)

    def shelf_plan(self, cur, ids, ctx, items, seen):
        """(shop plan, [(item id, build name)] to buy, rune verdicts) for a settled shelf. Logged."""
        rr = self.shop_plan(cur, ids, ctx, [i for _, i in items], seen)
        buys = [(r['id'], r.get('build')) for r in rr['buys']]
        runes = {i: self.rune_verdict(i, ids, ctx) for _, i in items
                 if C.item_kind(self.cat, i) == 'rune' and self.opt('runes')}
        log.info('shop: plan for this shelf (%s): %s%s%s', ', '.join(seen) or 'empty',
                 'buy ' + ', '.join(r['id'] + (' (short: sell first)' if r.get('sell') else '') for r in rr['buys'])
                 if buys else 'buy nothing',
                 ', then reroll' if rr and rr['reroll'] else '',
                 '; runes: ' + ', '.join(t for t, _ in runes.values()) if runes else '')
        self.log_decision('shop', (cur, tuple(seen), rr.get('dice')), shelf=list(seen), buys=[i for i, _ in buys],
                          reroll=bool(rr.get('reroll')), dice=rr.get('dice'), p_build=rr.get('p_build'),
                          p_hunt=rr.get('p_hunt'), why=rr.get('why'))
        return rr, buys, runes

    def shelf_hint(self, items, d, w, h):
        """'  ↘' ...: where the display `d` is on screen relative to the other shelf displays (the arrow alone)."""
        try:
            pts = [self.obj_screen(o, w, h) for o, _ in items]
            word = shelf_place(pts, [o for o, _ in items].index(d))
        except Exception:
            return ''
        return '  ' + word.split()[0] if word else ''         # the arrow alone: '↘'

    def shop_advice_line(self, rr, todo, w, h, planned=False):
        """The shop's one instruction, on one plaque at the top: the action with the items NAMED and where they
        are ('Buy Red Mare ↘, Reroll', '↻ Reroll', '★ Buy Red Mare ↘', '✖ Skip', '✔ Done' once the planned buys
        are made). Nothing under a reroll: the reason is the demon's line, the odds are not shown.
        todo: [(item id, where, build archetype or None)] still to buy from the shelf's plan; planned: the plan
        had buys at all."""
        k = scale(h)
        name = ', '.join(C.title(self.cat.name(i)) + (where or '') for i, where, _ in todo)
        build = next((b for _, _, b in todo if b), None)
        left = {i for i, _, _ in todo}
        short = any(r.get('sell') and r['id'] in left for r in (rr or {}).get('buys', ()))   # bought on credit
        lines = []
        if rr and rr['reroll']:
            lines.append(('Buy %s, Reroll' % name if todo else '↻ Reroll', P_GOLD, 24))     # nothing under it
        elif todo:
            lines.append(('★ Buy %s' % name, P_GREEN, 24))
        elif planned:
            lines.append(('✔ Done', P_GREEN, 20))
        else:
            lines.append(('✖ Skip', P_RED, 20))
        if todo and short:                           # the purse is short: what to sell is the player's choice
            lines.append(('Sell teeth and gems first', P_PARCH, 15))
        kind = (('shop_buy_reroll' if todo else 'shop_reroll') if rr and rr['reroll'] else
                'shop_sell' if short else
                ('shop_buy' if len(todo) == 1 else 'shop_buy_many') if todo else 'shop_done' if planned else 'shop_skip')
        self.voice_of().say('shop', DM.flavor(kind, name), lines[0][0], lines[1][0] if len(lines) > 1 else '',
                            prio=DM.PRIORITY['leave'] if kind in ('shop_done', 'shop_skip') else None)
        return [('plaque', w / 2, h * PLAQUE_TOP, [(t, c, max(8, int(s * k)), True) for t, c, s in lines])]

    def cups_shapes(self, deal, kind, ids, ctx, w, h):
        """Cups game: a starred name above the cup holding the build gem worth most; nothing when no cup holds one."""
        g = self.lv.g
        cups = []
        for cup in self.obj_array(g.ptr(deal, kind, 'cups')):
            if cup:
                cups.append((cup, g.num(cup, g.learn(cup) or 'CatacombsCup', 'currentGemID')))
        gem_of = {gid: GEM_BY_INDEX[gid] for _, gid in cups if 0 <= gid < len(GEM_BY_INDEX)}
        best = AD.pick_gem(self.cat, ids, ctx, list(gem_of.values())) if len(set(gem_of.values())) > 1 else None
        if not best:
            return []
        out = []
        for cup, gid in cups:
            if gem_of.get(gid) == best:
                out += self.obj_label(cup, '★ ' + CUP_NAMES.get(gid, str(gid)), GREEN, 16, w, h, dy=0.6)
        return out

    def turks_shapes(self, deal, kind, ids, ctx, w, h):
        """Turks deal: one line at a fixed spot (the displays' own positions do not sit on the items) with the best
        build-gear item and the gems it costs, or that your build's gems are not worth paying (advice.turks_deal).
        Nothing when no offer is build gear or you hold too few of the gem."""
        g = self.lv.g
        dm = g.ptr(deal, kind, 'dealMaker')
        dmc = (g.learn(dm) or 'CatacombsDealMaker') if dm else None
        need = (g.num(dm, dmc, 'offerAmount') or 1) if dm else 1
        gem_idx = g.num(dm, dmc, 'gemID') if dm else None
        gem = GEM_BY_INDEX[gem_idx] if gem_idx is not None and 0 <= gem_idx < len(GEM_BY_INDEX) else None
        offers = []
        for disp in self.obj_array(g.ptr(deal, kind, 'itemDisplays')):
            cfg = g.ptr(disp, g.learn(disp) or 'DiegeticItemDisplay', 'itemConfig') if disp else 0
            if not cfg:
                continue
            g.learn(cfg)
            iid = item_id(g, cfg)
            if iid in self.cat.items:
                offers.append(iid)
        deal = AD.turks_deal(self.cat, ids, ctx, offers, gem, need)
        if not deal:
            return []
        iid = deal['pick']['id']
        k = scale(h)
        kicker = ('TURKS', P_LABEL, max(8, int(11 * k)), False)
        if deal['ok']:
            return [('plaque', w / 2, h * PLAQUE_SECOND, [kicker, ('★ %s' % C.title(self.cat.name(iid)), P_GREEN, int(22 * k), True),
                                                 ('%d× %s' % (need, C.title(self.cat.name(gem))), P_PARCH, int(15 * k), True)])]
        return [('plaque', w / 2, h * PLAQUE_SECOND, [kicker, ('✖ Skip', P_RED, int(20 * k), True)])]

    def banwall_shapes(self, cur, ids, ctx, w, h):
        """Ban/favor advice above each uncovered page: favor the best rune for the next floor, ban the weakest."""
        g = self.lv.g
        pk = g.ptr(cur, 'CatacombsInteractionManager_BanWall', 'pickers')
        if not pk:
            return []
        found = []
        for p in self.obj_array(pk):
            if not p:
                continue
            pc = g.learn(p)
            cfg = g.ptr(p, pc, 'currentConfig') if pc else 0
            if cfg:
                g.learn(cfg)
                iid = item_id(g, cfg)
                if iid:
                    found.append((p, iid))
        if not found:
            return []
        # pool model (R.RandomItemIDsFromPool): banning a weak rune raises the chance of strong ones on gates
        unlocked, banned, favored = self.rune_pool_state()
        done = set(banned) | set(favored)                # already banned / favored: nothing more to say about them
        # the plan (Encounter) is made ONCE per visit (this wall, its pages incl. acted-on ones) and kept
        pool = [i for _, i in found if i not in done]
        plan = self.encounter('rune wall').get((cur, tuple(i for _, i in found)),
                                               lambda: self.banwall_verdict(ids, ctx, pool, unlocked, banned))
        found = [(p, i) for p, i in found if i not in done]      # acted on: no chip any more
        verdict = {i: plan[i] for _, i in found if i in plan}
        return self.banwall_marks(found, verdict, 'ban' not in (a for a, _ in plan.values()), w, h)

    def banwall_marks(self, found, verdict, can_ban, w, h):
        """Every uncovered page gets a chip above it (Favor / Ban / Leave, RUNE_ACTION), and one small line at the top
        edge sums it up out of the way ('★ Haste  ✖ Scar', or '✔ Done'), for pages off screen.
        found: [(page object, rune id)]; verdict: {rune id: (action, rune name)} from banwall_verdict."""
        k = scale(h)
        acts = [a for a, _ in verdict.values()]
        size = max(8, int(WALL_LINE_SIZE * k))
        if 'favor' not in acts and 'ban' not in acts:
            return [('plaque', w / 2, h * PLAQUE_TOP, [('✔ Done', P_GREEN, size, True)])]
        out = []
        for p, iid in found:                             # chips above the pages in the world
            if iid in verdict:
                text, col, csize = RUNE_ACTION[verdict[iid][0]]
                out += self.obj_label(p, text, col, int(csize * k), w, h, dy=1.0)
        parts = []                                       # one small line at the top edge: the chips say the rest
        for act in ('favor', 'ban'):
            names = [n for a, n in verdict.values() if a == act]
            if names:
                parts.append('%s %s' % (RUNE_ACTION[act][0].split()[0], ', '.join(names)))
        col = RUNE_ACTION['favor'][1] if 'favor' in acts else RUNE_ACTION['ban'][1]
        out.append(('plaque', w / 2, h * PLAQUE_TOP, [('  '.join(parts), col, size, True)]))
        return out

    def banwall_verdict(self, ids, ctx, pool, unlocked, banned):
        """The whole plan for a wall visit, {rune id: (action, name)} for EVERY page, decided up front: 'favor' up
        to max_favor runes worth at least favor_min (config "wall"), 'ban' the ONE rune whose removal raises the
        expected gate value most (ties: the weakest rune; never a favored one, only if banning gains anything),
        'leave' the rest. Logged with the numbers behind it."""
        if not pool:
            return {}
        cfg = AD.wall_config()
        adv, _ = AD.ban_advice(self.cat, ids, ctx, unlocked, banned, candidates=pool)
        adv = {r['id']: r for r in adv}
        rows = {r['id']: r for r in AD.rune_plan(self.cat, ids, ctx, pool=pool)}
        val = lambda i: rows[i]['value'] or 0
        favs = [i for i in sorted(pool, key=val, reverse=True) if val(i) >= cfg['favor_min']][:cfg['max_favor']]
        ban = max((i for i in pool if i in adv and i not in favs), key=lambda i: (adv[i]['ban_gain'], -val(i)),
                  default=None)
        ban = ban if ban and adv[ban]['ban_gain'] > 0 else None
        verdict = {i: ('favor' if i in favs else 'ban' if i == ban else 'leave', rows[i]['name']) for i in pool}
        log.info('rune wall plan: %s', '; '.join('%s %s (value %.0f, ban gain %.1f, %s)' % (
            verdict[i][0], rows[i]['name'], rows[i]['value'] or 0, adv[i]['ban_gain'] if i in adv else 0,
            rows[i].get('why', '')) for i in pool))
        names = {rows[i]['name']: verdict[i][0] for i in pool}
        for i in pool:
            if verdict[i][0] != 'leave':
                self.log_decision(verdict[i][0], (i, 'wall', (ctx or {}).get('stage')), id=i, name=rows[i]['name'],
                                  value=rows[i]['value'] or 0, ban_gain=adv[i]['ban_gain'] if i in adv else 0.0,
                                  favor_min=cfg['favor_min'], why=rows[i].get('why', ''), verdict=names)
        return verdict

    def secret_shapes(self, w, h):
        """Secret objects in the catacombs, found by a one-time background heap scan per visit."""
        g = self.lv.g
        scene_key = self.lv.singleton('CatacombsManager')
        if scene_key != self.secret_scene and (self.secret_scan is None or not self.secret_scan.is_alive()):
            self.secret_scene = scene_key
            self.secret_scan = threading.Thread(target=self.scan_secrets, daemon=True)
            self.secret_scan.start()
        if not self.secrets:
            return [('text', 140, 60, 'Searching for secrets…' if self.secret_scan and self.secret_scan.is_alive() else '',
                     DIM, 10)]
        cam = self.find_camera()
        if not cam:
            return []
        nat = self.scene.nat
        if not nat.lay:
            nat.discover(cam)
        cw, fov = self.scene.camera(cam)
        if not cw:
            return []
        out = []
        # all catacomb rooms are loaded at once in the same place: keep objects under the current room's root
        cm = self.lv.singleton('CatacombsManager')
        cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager') if cm else 0
        if cur and not nat.lay:
            nat.discover(cur)
        room_tr = nat.transform_of(cur) if cur else 0       # the room manager is the root of the room hierarchy
        # which room an object belongs to never changes: cached, and checked BEFORE the label (most secrets are in
        # other rooms, and a label costs several string reads); labels are re-read at most once a second
        rooms = self.__dict__.setdefault('_secret_rooms', {})
        if len(rooms) > 5000:
            rooms.clear()
        tick, sig = int(time.time()), self.pickup_sig()      # labels: re-read each second, and at once on a pickup
        treasures = []                                       # (camera-space x, label) of the room's open treasures
        for cls, col, obj in self.secrets:
            if not g.q(obj + 0x10):
                continue
            tr = nat.transform_of(obj)
            if room_tr:
                inside = rooms.get((obj, room_tr))
                if inside is None:
                    inside = rooms[(obj, room_tr)] = U.is_descendant(nat, tr, room_tr)
                if not inside:
                    continue
            label = self.memo('secret_label_%x' % obj, (tick, sig),
                              lambda cls=cls, obj=obj: self.secret_label(cls, obj))
            if not label:
                continue
            pos = nat.position(obj)
            if not pos:
                continue
            p = U.project(cw[0], cw[1], fov, w, h, pos)
            on_screen = bool(p and 0 <= p[0] <= w and 0 <= p[1] <= h)
            if cls == 'CatacombsTreasureSpot':
                v = U.qrot((-cw[1][0], -cw[1][1], -cw[1][2], cw[1][3]),
                           (pos[0] - cw[0][0], pos[1] - cw[0][1], pos[2] - cw[0][2]))   # camera space
                if ' — ' not in label and not label.endswith('?'):                       # one you can take now (no trivia or holy effect missing)
                    treasures.append((v, label))
                out += (self.treasure_marker(p, label, time.time()) if on_screen
                        else self.treasure_edge_arrow(v, w, h))
            elif on_screen:
                near = math.dist(cw[0], pos) <= SECRET_LABEL_RANGE
                out += self.secret_marker(cls, obj, label, p, col, near)
        self.treasure_voice(treasures)
        return out

    def treasure_marker(self, p, label, now):
        """A treasure you can still take: a pulsing gold ring AROUND the spot (the game's own gem stays visible
        inside it), the label lifted well above with a thin stem. The old small diamond and label sat right on the
        gem, so a treasure at the edge of the room went unnoticed."""
        x, y = p
        k = TREASURE_RING * (1 + 0.18 * math.sin(now * 2 * math.pi / TREASURE_PULSE))
        out = [('circle', x, y, k + 3, '#0b0d10', 4), ('circle', x, y, k, P_GOLD, 2.5),
               ('line', x, y - k, x, y - TREASURE_LIFT + 9, P_GOLD, 1.5)]
        out.append(('text', x, y - TREASURE_LIFT, label.replace('Treasure: ', '◆ '), P_GOLD, 13))
        return out

    @staticmethod
    def treasure_edge_arrow(v, w, h):
        """A treasure of this room out of view (or behind you): a gold arrow at the screen's left or right edge,
        pointing the way to turn."""
        right = v[0] >= 0
        x, y, s = (w - 34 if right else 34), h * 0.55, 16
        d = 1 if right else -1
        return [('poly', [x + d * s, y, x - d * s * 0.6, y - s, x - d * s * 0.6, y + s], P_GOLD, '#0b0d10', 2, ''),
                ('text', x - d * 18, y + s + 14, 'Treasure', P_GOLD, 12)]

    def treasure_voice(self, treasures):
        """The demon points at the room's treasure you can take, the nearest first: which side, and what it is."""
        if not treasures:
            return
        v, label = min(treasures, key=lambda t: t[0][0] ** 2 + t[0][2] ** 2)
        where = ('behind you' if v[2] <= 0.05 else 'on the right' if v[0] > abs(v[2]) * 0.35
                 else 'on the left' if v[0] < -abs(v[2]) * 0.35 else 'ahead')
        what = label.replace('Treasure: ', '')
        self.voice_of().say('treasure', DM.flavor('treasure', what, what=what, where=where),
                            'Treasure %s' % where, what)

    def secret_marker(self, cls, obj, label, p, col, near):
        """A quiet icon for a secret object, its text only when you are close (progressive disclosure). A locked door
        shows a padlock: bright green with a short note when you hold its key (something you can act on), dim grey
        when you do not (a note only up close)."""
        x, y = p
        if cls == 'CatacombsDoor':
            have = self.has_door_key(obj)
            out = self.lock_icon(x, y, 9, GREEN if have else DIM)
            if have:
                out.append(('text', x, y - 22, 'You have the key: it opens', GREEN, 11))
            elif near:
                out.append(('text', x, y - 22, label, DIM, 10))
            return out
        out = [('poly', [x, y - 6, x + 5, y, x, y + 6, x - 5, y], col, '#0b0d10', 1, '')]     # small diamond
        if near:
            out.append(('text', x, y - 18, label, col, 11))
        return out

    @staticmethod
    def lock_icon(x, y, s, col):
        """A padlock drawn from shapes (no font needed): a U-shaped shackle above a filled body."""
        top, mid = y - s * 0.9, y - s * 0.2
        left, right = x - s * 0.6, x + s * 0.6
        return [('line', left, mid, left, top, col, 2.5), ('line', left, top, right, top, col, 2.5),
                ('line', right, top, right, mid, col, 2.5),
                ('poly', [x - s, mid, x + s, mid, x + s, y + s * 0.9, x - s, y + s * 0.9], col, '#0b0d10', 1, '')]

    def has_door_key(self, door):
        """True when the key this door needs is in your hands (picked up and not used yet)."""
        g = self.lv.g
        need = g.num(door, 'CatacombsDoor', 'requiredObject')
        return need in self.state_save_ints('obtainedUniqueObjects') and need not in self.state_save_ints('usedUniqueObjects')

    def unlocked_trivia(self):
        """Trivia ids already in the player's book (SaveFile.unlockedTrivia: kept across runs)."""
        g = self.lv.g
        sf = self.save_file()
        return set(g.list_str(g.ptr(sf, 'SaveFile', 'unlockedTrivia')) or []) if sf else set()

    def secret_label(self, cls, obj):
        """What a secret object gives/does; None = hide it (already taken, open door)."""
        g = self.lv.g
        if cls == 'CatacombsTreasureSpot':
            name = HS.go_name(g, obj) or ''
            data = self.treasure_data().get(name)
            if data is None:
                return 'Treasure: ?'
            kind, taken = data
            if taken or kind == 0:              # already collected or nothing inside
                return None
            req = g.mstr(g.ptr(obj, cls, 'requiredTrivia'))
            note = ''
            if req and req not in self.unlocked_trivia():
                note = ' — trivia %s' % req
            if kind == 5:               # TryObtain calls Player.HasHoly: no holy effect, nothing to take: hide it
                ids = [C.norm_id(i) for i in self.state.get('items') or [] if i]
                if not C.has_holy(C.totals(self.cat, ids)):    # holy gems' cooldown alone is not a holy effect
                    return None
            return 'Treasure: %s%s' % (TREASURE_NAMES.get(kind, kind), note)
        if cls == 'CatacombsSecretTrivia':
            tid = g.mstr(g.ptr(obj, cls, 'triviaID')) or '?'
            if tid in self.unlocked_trivia():       # the game hides an unlocked page (CatacombsSecretTrivia.Update:
                return None                          # parent.SetActive(!unlockedTrivia.Contains(triviaID)))
            items = [C.title(self.cat.name(i)) for i, it in self.cat.items.items() if it['requiredTrivia'] == tid]
            return 'Trivia %s: %s' % (tid, ('opens ' + ', '.join(items)) if items else 'click')
        if cls == 'CatacombsUniqueObject':
            kind = g.num(obj, cls, 'objectName')
            used = self.state_save_ints('usedUniqueObjects') | self.state_save_ints('obtainedUniqueObjects')
            txt = UNIQUE_NAMES.get(kind, 'item %s' % kind)
            return None if kind in used else txt             # already taken: hide
        if cls == 'CatacombsPathUnlocker':
            return None if g.num(obj, cls, 'open', 'b') else 'lever: opens a passage'
        if cls == 'CatacombsDoor':
            if not g.num(obj, cls, 'locked', 'b'):
                return None
            need = g.num(obj, cls, 'requiredObject')
            return 'Locked: needs %s' % UNIQUE_NAMES.get(need, 'item %s' % need).split(':')[0].lower()
        return cls

    def pickup_sig(self):
        """What a pickup changes, from the run state read every frame (items, gold, marks, rerolls, teeth): the
        secret caches refresh the moment it changes, so a taken treasure's label goes at once."""
        st = self.state or {}
        return (len(st.get('items') or ()), st.get('gold'), st.get('marks'), st.get('rerolls'), st.get('teeth'))

    def treasure_data(self):
        """GameSave.treasureSpotData: spot GameObject name -> (treasure kind, obtained). Re-read when a pickup
        changed the run state (pickup_sig), else every 2 s (a pickup that changes none of it, like a lore page)."""
        now, sig = time.time(), self.pickup_sig()
        if now - getattr(self, '_td_t', 0) > 2 or sig != getattr(self, '_td_sig', None):
            self._td_sig = sig
            g = self.lv.g
            sf = self.save_file()
            gs = g.ptr(sf, 'SaveFile', 'currentGameSave') if sf else 0
            out = {}
            for p in g.list_ptrs(g.ptr(gs, 'GameSave', 'treasureSpotData')) if gs else []:
                c = g.learn(p)
                out[g.mstr(g.ptr(p, c, 'uniqueID'))] = (g.num(p, c, 'treasure'), bool(g.num(p, c, 'obtained', 'b')))
            self._td, self._td_t = out, now
        return self._td

    def state_save_ints(self, field):
        """A list of ints from the save file (cached for a second, or until a pickup changes the run state: every
        secret object asks every frame)."""
        def read():
            g = self.lv.g
            sf = self.save_file()
            return set(g.list_i32(g.ptr(sf, 'SaveFile', field))) if sf else set()
        return self.memo('save_ints_' + field, (int(time.time()), self.pickup_sig()), read)

    def scan_secrets(self):
        """One background pass over the game heap per catacomb visit: the secret objects and the cameras (the
        camera fallback) together. Timed in the log: about 2 s for a 3 GB heap."""
        t0 = time.time()
        try:
            g = self.lv.g
            g.find_klasses_by_name(list(SECRET_CLASSES) + ['Camera'], full_scan=True, namespaces={'Camera': 'UnityEngine'})
            t1 = time.time()
            ks = {g.klasses[n]: n for n in list(SECRET_CLASSES) + ['Camera'] if n in g.klasses}
            res = HS.live_components(g, list(ks))
            found = []
            for k, objs in res.items():
                if ks[k] == 'Camera':
                    self.cameras = objs
                    continue
                _, col = SECRET_CLASSES[ks[k]]
                for o in objs:
                    g.learn(o)
                    found.append((ks[k], col, o))
            self.secrets = found
            log.info('secrets: %d found in %.1fs (classes %.1fs, heap pass %.1fs): %s', len(found), time.time() - t0,
                     t1 - t0, time.time() - t1, ', '.join(sorted({n for n, _, _ in found})) or 'none')
        except Exception:
            log.warning('secrets: scan failed after %.1fs', time.time() - t0, exc_info=True)
            self.secrets = []

    def find_camera(self):
        g = self.lv.g
        # the game camera is reachable directly (no heap scan needed): CameraMovement.camera
        cm = self.lv.singleton('CameraMovement')
        direct = g.ptr(cm, 'CameraMovement', 'camera') if cm else 0
        for c in [direct] + list(getattr(self, 'cameras', [])):   # then the heap scan's cameras (scan_secrets)
            n = g.q(c + 0x10) if c else 0
            if n and 10 < g.f32(n + CAM_FOV_OFF) < 120:
                return c
        return None


def main():
    root = tk.Tk()
    root.withdraw()
    Esp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
