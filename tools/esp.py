"""KORRIDOR in-game overlay (read-only).

Level: enemy outcome on your lane, lane cost and best lane (kills / key targets / safety), lethal-lane warning
with an arrow, bloodlust radius, troll blasts, gate choice over the gate. No boss advice.
Catacombs: shop advice (what to buy, which gem to give), ban wall advice, secret objects.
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
import builder as B  # noqa: E402
import demon as DM  # noqa: E402
import heapscan as HS  # noqa: E402
import live as L  # noqa: E402
import overlay as O  # noqa: E402
import sim as SIM  # noqa: E402
import unitynative as U  # noqa: E402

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
LANES = [-2.92, -1.75, -0.58, 0.58, 1.75, 2.92]
# values of key targets (priests: see priest_value - a permanent stat gem outranks a pack of marks)
SPECIAL = {'GoldenImp': ('GOLD', '#ffd84a', 3.0), 'MarkImp': ('MARK +HP', '#2fd8ff', 3.0)}
KILL_VALUE = {'Priest': 2.0, 'Priest_Monk': 2.0, 'Priest_Preacher': 2.0, 'Priest_Teleport': 2.0}
TROLL_RADIUS = 3.0                  # TrollExplosion.range is 2.0-4.5 depending on the troll (approximate)
GEM_BY_INDEX = ['gem_damage', 'gem_reload', 'gem_regen', 'gem_armor', 'gem_holy']      # gem id numbers in cups / deals

# --- overlay tuning (distances in metres ahead of the player, sizes in screen pixels) --------------------------------
TICK_MS = 33                        # target time between overlay redraws: smooth markers
ONE_SHOT_RANGE = 12.0               # a one-shot enemy is flagged this close (farther: you may shoot it down first)
HEAVY_HIT_SHARE = 0.75              # a hit costing this share of your current HP (or more) gets a warning
HEAVY_HIT_RANGE = 14.0              # ... when such an enemy is this close
HEAVY_HIT_COLOR = '#ff7a00'
WARNING_RAISE = 0.25                # the warning triangle floats this much higher above the head (share of its height)
CHEVRON_LIFT = 26                   # key-target chevrons float this far above the enemy's head
GATE_RANGE = 28.0                   # the gate check mark appears when the gate is this close
SECRET_LABEL_RANGE = 14.0           # a secret object's text appears when it is this close (metres from the camera)
GATE_HEIGHT = 1.5                   # height of the gate check mark above the floor, metres (tune in game)
GREEN, RED, YEL, WHITE, DIM, CYAN = '#6dff3a', '#ff3b30', '#ffb000', '#f2efe6', '#8d9199', '#2fd8ff'
# feature switches: name -> default (overridden by config/overlay.json, edited by hand)
DEFAULT_OPTS = dict(panel=True, advice=True, danger=True, hitbox=True, markimp=True, targets=True, hazards=True,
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
SPEED_BANNER_Y = 0.20              # its top edge, share of the height
RUNE_PICK_LINE = 0.60              # 'Take <rune>' line: share of the height, open floor below the runes
RUNE_PICK_RING = 62                # px at 1080p: ring radius around the recommended rune
RING_DELAY = 10.0                  # seconds into a level before the player ring appears (the camera settles)
RING_LIFT = 0.28                   # the player ring floats this high (25% of the ~1.1 m body)
LOW_HP_SHARE = 0.3                 # below this share of max HP the player marker pulses and the screen edge warns
HP_STOPS = ((0.0, (255, 59, 48)), (0.35, (255, 122, 0)), (0.6, (255, 176, 0)), (1.0, (109, 255, 58)))   # red..green
HOTKEY_VK = 0x76                    # F7: show / hide the overlay in game
# Info panel left of the track: only what changes a decision (difficulty, revives left, what the
# build needs, features switched off). Everything at its normal value stays hidden.
PANEL_W = 360                      # px at 1080p (scaled with the window height)
# panel look: the game's dungeon palette (warm black stone, bronze frames, gold and parchment lettering), shared
# with the hint plaques and the rune pick (overlay.py)
P_PLATE, P_BAND, P_BRONZE, P_HAIR = O.P_PLATE, O.P_BAND, O.P_BRONZE, O.P_HAIR
P_GOLD, P_AMBER, P_PARCH, P_LABEL, P_DIM = O.P_GOLD, O.P_AMBER, O.P_PARCH, O.P_LABEL, O.P_DIM
P_GREEN, P_RED, P_CYAN = O.P_GREEN, O.P_RED, O.P_CYAN
PANEL_LEFT = 0.045                 # panel's left edge, share of the width (the game's thin bar is left of it)
PANEL_TOP = 0.385                  # panel's top edge, share of the height: under the gold counter with room for the
                                   # demon perched on it, so the middle of the left wall stays free
DEMON_HEIGHT = 130                 # px at 1080p: the demon advisor on the panel (demon_art)
DEMON_GRIP = 16                    # px at 1080p: how far his claws reach down over the panel's top edge
# row chips: icon (demon_art icon_<name>) and label colour by row label (archetypes.describe rows, Stats)
ROW_ICON = {'Pivot': 'pivot', 'Seek': 'seek', 'Risk': 'risk', 'Commit': 'commit', 'Stats': 'stats',
            'Then': 'then', 'Until': 'then'}
ROW_TONE = {'Pivot': O.P_GREEN, 'Seek': O.P_GOLD, 'Risk': O.P_RED, 'Commit': O.P_AMBER}
# row text colour: what to take reads bright, the stats need in the label tone, the weakness in a muted red
ROW_TEXT = {'Stats': O.P_LABEL, 'Risk': '#d9776a'}
PANEL_MAX_RIGHT = 0.26             # the panel never reaches past this share of the width (the track is beyond)
PANEL_FEATURES = (('advice', 'lane advice'), ('danger', 'danger marks'), ('targets', 'key targets'),
                  ('hazards', 'hazards'), ('gates', 'gate advice'), ('runepick', 'rune pick'),
                  ('runes', 'rune favor/ban'))
CUP_NAMES = {0: 'damage', 1: 'fire rate', 2: 'regen', 3: 'armor', 4: 'holy'}
SECRET_CLASSES = {'CatacombsSecretTrivia': ('trivia', '#ff9cf0'), 'CatacombsUniqueObject': ('item', '#ffd84a'),
                  'CatacombsTreasureSpot': ('treasure', '#6dff3a'), 'CatacombsPathUnlocker': ('lever', '#2fd8ff'),
                  'CatacombsDoor': ('door', '#ff7a00')}
TREASURE_NAMES = {0: 'empty', 1: 'damage gem', 2: 'fire rate gem', 3: 'regen gem', 4: 'armor gem',
               5: 'holy gem', 6: 'mark (+10 HP)', 7: '+1 reroll', 8: 'lore page', 9: 'gold bonus'}
UNIQUE_NAMES = {1: 'key: door Rome → Lyon', 2: 'key: door Clermont → Paris', 3: 'key: door to Lisbon',
             4: 'fire: burns the door to Avignon', 5: 'key: passage to Malta', 6: 'key: door to Constantinople',
             7: 'eye', 8: 'cup: +1 reroll at the start', 9: 'cup: +1 reroll at the start',
             10: 'cup: +1 reroll at the start', 11: 'bed: "the key is in a dream"', 12: 'water way'}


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
    v = g.i32(data + 4 * min(idx, n - 1))
    if cls.startswith('Single'):
        v = g.f32(data + 4 * min(idx, n - 1))
    return v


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
                item = B.norm_id(g.mstr(g.ptr(p, 'OpponentBehavior_Priest', 'itemID'))) or 'gem_damage'
            enemies.append(dict(ptr=p, name=name, pos=pos, hp=hp, maxhp=hv['maxHp'] or hp,
                                slot=v['slotID'], vz=vz, boss=name in self.boss_names,
                                cls=cls, money=money if 0 <= money < 1e4 else 0.0,
                                size=size if 0 < size < 6 else 1, item=item, troll=name.startswith('Troll'),
                                blocks=name.endswith('Shield') and False))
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
                gates.append(dict(left=B.norm_id(g.mstr(g.ptr(p, 'SegmentGate', 'leftItemID'))),
                                  right=B.norm_id(g.mstr(g.ptr(p, 'SegmentGate', 'rightItemID'))),
                                  seg=g.num(p, 'SegmentGate', 'segment'), pos=gp))
        hazards = self.read_hazards(pz=ppos[2] if ppos else 0)
        bl = g.q(g.static('Player', 'activeBloodlusts'))
        bl_stacks = g.i32(bl + 0x18) if bl else 0
        return dict(t=now, cam=cw, fov=fov, player=ppos, enemies=enemies, gates=gates, hazards=hazards,
                    bl_stacks=bl_stacks if 0 <= bl_stacks < 50 else 0)


# ------------------------------------------------------------------------------------------------ planning
def _scene_read_hazards(self, pz):
    """Fire on the floor (DamageZone), telegraphed arrows (FX_ArcherArrow) and instant attacks (FX_InstantAttack)
    from R.fx.activeFXs. Returns sim hazards in world coordinates."""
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


Scene.read_hazards = _scene_read_hazards


# ------------------------------------------------------------------------------------------------ overlay
class Esp:
    def __init__(self, root, cat=None):
        self.root = root
        self.cat = cat or B.Catalog()
        self.ov = O.Overlay(root)
        self.lv = L.Live()
        self.scene = None
        self.enabled = True
        self.state = {}
        self.last_state_read = 0
        self.boss_names = {n for n, hp in self.cat.enemies.items() if hp and hp[0] >= 10000} | {'Bernard Cross'}
        self.gate_cache = {}
        self.gate_reroll = None              # B.gate_reroll for the rune gate ahead (reroll_advice)
        self.priest_cache = {}
        self.sim_t, self.sim_last = 0.0, None
        self.planner, self.plan_future, self.plan_sent, self.plan_ms = None, None, 0.0, 0.0
        self.hold = {}                 # advice hysteresis state
        self.secrets = []              # [(label, color, obj)] found by a background heap scan
        self.secret_scan = None        # thread
        self.secret_scene = None
        self.opts = dict(DEFAULT_OPTS)  # feature switches (build_helper.Mod fills them from config/overlay.json)
        self.key_down = False          # in-game hotkey (F7) shows / hides the overlay
        self.tick()

    def opt(self, name):
        return self.opts.get(name, DEFAULT_OPTS.get(name, True))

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
                    with open(os.path.join(B.ROOT, 'logs', 'overlay_errors.txt'), 'a', encoding='utf-8') as f:
                        f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + tb + '\n')
            except Exception:
                pass
            self.scene = None
            self.lv = L.Live()
            try:
                self.ov.draw([('text', 300, 20, 'overlay: %s' % ex, RED, 10)])
            except Exception:
                pass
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
        if self.scene is None:
            self.lv.attach()
            self.scene = Scene(self.lv, self.boss_names)
        now = time.time()
        if now - self.last_state_read > 0.25:
            self.state = self.lv.read()
            self.last_state_read = now
        st_ = self.state
        playing = st_.get('in_level') and st_.get('started') and st_.get('state') in ('play', 'boss', 'pause')
        ids = [B.norm_id(i) for i in st_.get('items') or [] if i]
        ctx = dict(gold=st_.get('gold', 0), marks=st_.get('marks', 0) or 0, stage=st_.get('stage', 0) or 0,
                   teeth=st_.get('teeth', 0) or 0,
                   # runes kept past the boss ('rune_x-permanent'): the build archetype lives in these
                   permanent=frozenset(B.norm_id(i) for i in st_.get('items') or [] if i and i.endswith('-permanent')))
        if st_.get('state') == 'pause' and st_.get('in_level'):
            self.ov.show(False)                    # the pause menu sits on top of the corridor: keep it clean
            return
        if not playing:
            self._level_since = None                 # the next level starts its own clock
            shapes = self.catacombs_shapes(ids, ctx, r[2], r[3])
            try:                                     # 'Speed back to x2' after the boss (win screen, rune pick)
                shapes += self.speed_banner(self.mod_info() if callable(getattr(self, 'mod_info', None)) else None,
                                            r[2], r[3])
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
        st = B.stats(self.cat, ids, ctx)
        # temporary game multipliers (Player.ReloadSpeed / Regen): Epiphany (altar statue) and the boss fight
        try:
            self.mult = self.game_multipliers(st_)
        except Exception:
            self.mult = (1.0, 1.0, 0.0, 1.0)
        rate_m, regen_m, epi_left, epi_m = self.mult
        if rate_m != 1.0 or regen_m != 1.0:
            st = dict(st, rate=st['rate'] * rate_m, regen=st['regen'] * regen_m)
        hp_now = st_.get('hp') or st['hp']
        if st['hp'] and hp_now is not None and hp_now / st['hp'] < LOW_HP_SHARE:
            self.voice_of().say('danger', DM.flavor('danger', self.state.get('stage')), 'Low HP: %d%%' % round(100 * hp_now / st['hp']),
                                'Dodge everything', mood='warn')
        # no boss advice (strikes, spawns, walls, "move here"): the overlay does not read the boss pattern
        gate, gate_rows, _ = self.gate_advice(fr, ids, ctx, st_.get('segment') or 0)
        self.rate_enemies(fr, ids, ctx)
        hazards = list(fr.get('hazards') or [])
        fr['spawns'] = []
        px, pz = fr['player'][0], fr['player'][2]
        self.plan(fr['enemies'] + fr.get('spawns', []), hazards, st, hp_now, px, pz)
        best, res = self.sim_last
        best = SIM.stabilize(self.hold, best, res, time.time())
        here = min(res, key=lambda r_: abs(r_['x'] - px))
        lanes = [min(res, key=lambda r_: abs(r_['x'] - lx)) for lx in LANES]
        guides = self.guide_shapes(fr, r[2], r[3], hp_now, st['armor'],
                                   boss_fight=st_.get('state') == 'boss')
        shapes = self.minimal_shapes(fr, best, here, hazards, st, hp_now, r[2], r[3])
        shapes = guides + shapes                 # guides go underneath the advice
        if self.opt('hitbox') and self.ring_ready(st_):
            shapes += self.player_shapes(fr, hp_now, st['hp'], r[2], r[3])
        if self.gate_mark_wanted(st_, epi_left, gate):
            shapes += self.gate_shapes(fr, gate, gate_rows, r[2], r[3])
            shapes += self.reroll_shapes(fr, gate, r[2], r[3], gate_rows)
        if self.opt('panel'):
            try:
                shapes += self.info_panel_shapes(fr, ids, ctx, r[2], r[3])
            except Exception:
                log_once('info panel')
        try:
            shapes += self.speed_banner(self.mod_info() if callable(getattr(self, 'mod_info', None)) else None,
                                        r[2], r[3])
        except Exception:
            log_once('speed banner')
        self.ov.draw(shapes)

    def panel_model(self, ids, ctx):
        """What the info panel says, by importance: the build (archetypes.describe: state, name, rows of runes to
        seek and risks), what the stats need, then a small status line (Rosaries, game speed) and the keys. No
        difficulty: it does not change a decision during a run."""
        mod = self.mod_info() if callable(getattr(self, 'mod_info', None)) else None
        m = dict(build=None, stats=None, status=[], off=None)       # keys: README (F7 / F5 / End)
        try:
            m['build'] = self.memo('panel_build', self.build_key(ids, ctx), lambda: A.describe(self.cat, ids, ctx))
        except Exception:
            log_once('info panel: build archetype')
        try:
            m['stats'] = self.memo('panel_need', self.build_key(ids, ctx), lambda: B.need_text(self.cat, ids, ctx))
        except Exception:
            log_once('info panel: stats need')
        revives = sum(1 for i in ids if i.split('-')[0] == 'trinket_revive')
        if not (mod and mod.get('rosary_pending') and not revives):   # hidden while the mod still adds them
            m['status'].append(self.rosary_status(revives, bool(mod)))
        if mod and 'speed' in mod:
            m['status'].append(self.speed_status(mod))
        off = [label for key, label in PANEL_FEATURES if not self.opt(key) and DEFAULT_OPTS.get(key, True)]
        if off:
            m['off'] = 'Off: ' + ', '.join(off)
        return m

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
                                           ('Boss fight: speed ×%g' % sp, P_GOLD, 26, True),
                                           ('×%g comes back after the fight' % round(after, 2), P_PARCH, 15, True)])
            elif not auto and getattr(self, '_slow_banner', None) and self._slow_banner[1][0][0] == 'AUTO-SLOW':
                self._slow_banner = (now, [('BOSS DOWN', P_LABEL, 11, False),
                                           ('Speed back to ×%g' % sp, P_CYAN, 24, True)])
            else:
                self._slow_banner = None
            if self._slow_banner:
                log.info('speed banner: %s', ' / '.join(t for t, *_ in self._slow_banner[1]))
        b = getattr(self, '_slow_banner', None)
        if not b or now - b[0] > SPEED_BANNER:
            return []
        k = max(0.75, min(2.0, h / 1080.0))
        return [('plaque', w / 2, h * SPEED_BANNER_Y, [(t, c, max(8, int(s * k)), serif) for t, c, s, serif in b[1]])]

    @staticmethod
    def rosary_status(revives, mod=True):
        """('✚ 3 Rosaries', colour): green, amber at the last one, red at none (with the key that adds 3)."""
        if revives:
            return ('✚ %d Rosar%s' % (revives, 'y' if revives == 1 else 'ies'), P_GREEN if revives > 1 else P_AMBER)
        return ('✚ No Rosaries · F4 +3' if mod else '✚ No Rosaries', P_RED)

    @staticmethod
    def speed_status(mod):
        """('×1.25 speed', colour): quiet at normal speed, cyan otherwise; the boss auto-slow and a failure said
        briefly (+ / - change it: README and the log)."""
        if mod.get('speed_error'):
            return ('speed n/a', P_RED)
        sp = round(mod['speed'], 2)
        if mod.get('speed_auto_slow'):
            return ('×%g boss · ×%g after' % (sp, round(mod['speed_after'], 2)), P_CYAN)
        return ('×%g speed' % sp, P_DIM if abs(sp - 1.0) < 1e-3 else P_CYAN)

    def info_panel_shapes(self, fr, ids, ctx, w, h):
        """The info panel, top left under the gold counter (Info panel setting). Fixed screen position, so the
        game's screen shake does not move it; sizes are points at 1080p, scaled with the window height.

        Look: a warm black plate with cut corners and a bronze frame like the game's own slots, a darker header band
        with the build state: '◇ NO BUILD YET' (parchment), '◈ LEANING TOWARD' (amber) or '◆ YOUR BUILD · TAKING SHAPE'
        (gold, with how deep the build is in words), then the build name. Rows below carry a small bronze label (SEEK, RISK, PIVOT...) and a serif value; a thin
        status line (Rosaries, speed) and the keys sit at the bottom, small."""
        import textwrap
        k = max(0.75, min(2.0, h / 1080.0))
        x0 = round(w * PANEL_LEFT)
        x1 = round(min(x0 + PANEL_W * k, w * PANEL_MAX_RIGHT))
        if x1 - x0 < 170 * k:
            log_once('info panel: window too narrow (%dx%d, x0=%.0f x1=%.0f)' % (w, h, x0, x1))
            return []
        m = self.panel_model(ids, ctx)
        pad = 14 * k                                        # inner margin
        inner = x1 - x0 - 2 * pad

        def wrap(text, size, width, serif):
            """Lines of `text` that fit `width`; ' · ' lists break between phrases only (no line starts with a dot)."""
            per = max(10, int(width / (size * (0.63 if serif else 0.47))))   # rough char width per point (bold)
            if ' · ' not in text:
                return textwrap.wrap(text, per) or ['']
            lines, cur = [], ''
            for ph in text.split(' · '):
                nxt = cur + ' · ' + ph if cur else ph
                if cur and len(nxt) > per:
                    lines.append(cur)
                    nxt = ph
                cur = nxt
            return lines + [cur]

        # ---- the demon's line: the most urgent advice of this frame (features said theirs earlier in the frame),
        # or news about the build when it just changed; nothing otherwise (he sits on the panel, silent)
        voice = self.voice_of()
        b = m['build']
        news = self.__dict__.setdefault('_build_news', DM.BuildNews()).update(b)
        if news:
            voice.say('news', news['bubble'], news['head'], row=news['row'])
        line = voice.pick()

        # ---- layout: (kind, height, payload). The build name is the heading; how far the build is shows as pips
        # (hollow while leaning, lit by depth once committed); rows are an icon and a phrase, no labels or boxes
        items = []
        hs = int(21 * k)
        if b:
            col = {'committed': P_GOLD, 'leaning': P_AMBER}.get(b['state'], P_PARCH)
            pips = b.get('strength', 0) if b['state'] == 'committed' else (0 if b['state'] == 'leaning' else None)
            for n, part in enumerate(wrap(b['name'], hs, inner - 46 * k, True)):
                items.append(('head', hs * 1.45, (part, col, hs, pips if n == 0 else None)))
            rows = [(lbl, txt, dim) for lbl, txt, dim in b['rows']]
        else:
            rows = []
        if m['stats']:
            rows.insert(1 if rows else 0, ('Stats', m['stats'], False))
        if rows:
            items.append(('rule', 10 * k, None))
        vs = int(14 * k)
        lab = 28 * k                                        # icon column
        for lbl, txt, dim in rows:
            parts = wrap(txt, vs, inner - lab - 6 * k, True)
            lit = bool(line and line.row == lbl)
            items.append(('row', vs * 1.5 * len(parts) + 6 * k, (lbl, parts, dim, vs, lit)))
        if m['status'] or m['off']:
            items.append(('gap', 6 * k, None))
        if m['status']:
            items.append(('status', 12 * k * 1.6, m['status']))
        if m['off']:
            items.append(('small', 11 * k * 1.6, (m['off'], P_DIM, int(11 * k))))

        top = DEMON_GRIP * k + 6 * k                        # the demon's claws and flames sit over the top edge
        total = sum(hh for _, hh, _ in items) + top + pad * 0.8
        y0 = round(h * PANEL_TOP)
        c = 10 * k                                          # cut corners

        def plate(ax0, ay0, ax1, ay1, cc):
            return [ax0 + cc, ay0, ax1 - cc, ay0, ax1, ay0 + cc, ax1, ay1 - cc, ax1 - cc, ay1, ax0 + cc, ay1,
                    ax0, ay1 - cc, ax0, ay0 + cc]

        y1 = y0 + total
        out = [('poly', plate(x0, y0, x1, y1, c), P_PLATE, O.INK, max(3, int(6 * k)), ''),
               ('poly', plate(x0, y0, x1, y1, c), '', P_BRONZE, max(1, int(2 * k)), ''),
               ('poly', plate(x0 + 2 * k, y0 + 2 * k, x1 - 2 * k, y1 - 2 * k, c), '', O.P_EMBER_DIM, 1, '')]

        y = y0 + top
        xt = x0 + pad
        for kind, hh, p in items:
            cy = y + hh / 2
            if kind == 'head':
                text, col, size, pips = p
                out.append(('textp', xt, cy, text, col, size, 'display'))
                if pips is not None:                        # depth: three flame pips at the right of the name
                    for i in range(3):
                        px = x1 - pad - (2 - i) * 13 * k - 5 * k
                        on = i < pips
                        out.append(('poly', O.diamond(px, cy, 6.5 * k), O.P_EMBER if on else P_PLATE, O.INK if on
                                    else P_AMBER, max(1, int((1 if on else 1.5) * k)), ''))
            elif kind == 'row':
                lbl, parts, dim, size, lit = p
                tone = ROW_TONE.get(lbl, P_PARCH)
                if lit:                                     # the row the demon is talking about: an accent bar
                    out.append(('poly', [x0 + 4 * k, y + 2 * k, x0 + 8 * k, y + 2 * k, x0 + 8 * k, y + hh - 4 * k,
                                         x0 + 4 * k, y + hh - 4 * k], P_GREEN, '', 0, ''))
                ly = y + size * 0.85
                out.append(('image', xt, ly, 'icon_' + ROW_ICON.get(lbl, 'then'), max(10, int(17 * k)), 'w'))
                col = P_GREEN if lit else ROW_TEXT.get(lbl) or (P_DIM if dim else P_PARCH)
                for n, part in enumerate(parts):
                    out.append(('textp', xt + lab, ly + n * size * 1.5, part, col, size, 'serif'))
            elif kind == 'rule':
                out.append(('rule', xt, cy, x1 - pad, P_HAIR))
            elif kind == 'status':
                for i, (text, col) in enumerate(p[:2]):
                    if i == 0:
                        out.append(('textp', xt, cy, text, col, int(12 * k)))
                    else:
                        out.append(('textp', x1 - pad, cy, text, col, int(12 * k), None, 'e'))
            elif kind == 'small':
                text, col, size = p
                out.append(('textp', xt, cy, text, col, size))
            y += hh
        out += self.demon_shapes(line, x0, x1, y0, k)      # over the panel: his claws grip its top edge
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
        bx0 = dx + dw + 12 * k
        tw = len(line.bubble) * size * 0.5                  # Pirata One is condensed: about half a point per char
        bx1 = bx0 + max(150 * k, tw + 56 * k)
        by0 = dy + dh * 0.18
        by1 = by0 + size * 1.5 + 28 * k
        mouth = (dx + dw * 0.66, dy + dh * 0.53)            # the tail points at his grin
        out.append(('bubble', bx0, by0, bx1, by1, mouth[0], mouth[1], [(line.bubble, col, size, 'display')]))
        return out

    def rate_enemies(self, fr, ids, ctx):
        """Value of killing each enemy (gold, marks, priest gems; ordinary enemies: key targets decide) and whether
        it is urgent to kill."""
        for e in fr['enemies']:
            if e['name'] in SPECIAL:
                e['value'] = SPECIAL[e['name']][2]
            elif e.get('item'):
                e['value'] = self.priest_value(ids, ctx, e['item'])
            else:
                e['value'] = KILL_VALUE.get(e['name'], 0.15)
            e['urgent'] = SIM.URGENT.get(e['name'])

    def plan(self, enemies, hazards, st, hp_now, px, pz):
        """Where to stand. The simulation takes 0.3-1 s with hundreds of enemies, so it runs in a separate
        process: the overlay keeps drawing every frame and uses the newest finished plan."""
        now = time.time()
        job = (enemies, hazards, st, self.cat.settings, hp_now, px, pz)
        fut = self.plan_future
        if fut is not None and fut.done():
            try:
                self.sim_last = fut.result()
                self.plan_ms = (now - self.plan_sent) * 1000
            except Exception:
                # worker died: try a fresh one, and after repeated failures plan inline for good
                self.plan_fail = getattr(self, 'plan_fail', 0) + 1
                self.planner = None if self.plan_fail < 3 else False
            fut = self.plan_future = None
        if self.sim_last is None or self.planner is False:
            self.sim_last = SIM.choose_spot(*job)         # first frame, or no worker process available
            self.sim_t = now
            return
        if fut is None and now - self.sim_t >= 0.1:
            try:
                if self.planner is None:
                    import concurrent.futures as CF
                    import multiprocessing as MP
                    self.planner = CF.ProcessPoolExecutor(max_workers=1, mp_context=MP.get_context('spawn'))
                self.plan_future = self.planner.submit(SIM.choose_spot, *job)
                self.plan_sent = self.sim_t = now
            except Exception:
                self.planner = False

    def priest_value(self, ids, ctx, item):
        """A priest drops a gem: its value is what the gem adds to the build (gate valuation, whole run)."""
        key = (item, len(ids), ctx['stage'])
        if key not in self.priest_cache:
            rows = B.gate_choice(self.cat, ids, ctx, [item])
            v = rows[0].get('value') if rows else None
            self.priest_cache = {key: max(20.0, 20.0 + (v or 0) / 2.0)}    # priests: top priority
        return self.priest_cache[key]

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

    def gate_mark_wanted(self, st_, epi_left, gate):
        """Gate marks are useful only for a real choice ahead: not once the boss fight is on, not during Epiphany and not
        for a gate that lies beyond an Epiphany altar. The last real gate before the boss keeps its mark even while
        the boss is already in view (recordings: it appears about 40 m ahead of that gate). What follows is a
        placeholder gate the game spawns beyond it, with segment 0: it never gets a mark."""
        return bool(self.opt('gates') and gate and gate.get('seg') != 0 and st_.get('state') != 'boss'
                    and not epi_left > 0 and not self.altar_between(st_.get('segment') or 0, gate))

    def altar_between(self, segment, gate):
        """True while an Epiphany altar lies between you and the gate (the gate is in a later segment than the altar):
        the last gate before the altar, even one inside the altar's own segment, is still shown."""
        if not gate or gate.get('seg') is None:
            return False
        try:
            return any(segment <= a < gate['seg'] for a in self.altar_segments())
        except Exception:
            return False

    def game_multipliers(self, st_):
        """(fire-rate mult, regen mult, Epiphany seconds left, Epiphany mult) from the game code:
        Player.ReloadSpeed: x LevelConfig.epiphanyValues[0 before altar 2 / 1 after] while Player.epiphanyT > 0,
        x PlayerSettings.bossBonusFireRate (3.5) during a boss fight; Player.Regen: x bossBonusRegen (3)."""
        g = self.lv.g
        P = self.cat.settings
        rate_m = regen_m = 1.0
        epi_left, epi_m = 0.0, 1.0
        a = g.static('Player', 'epiphanyT')
        epi_t = g.f32(a) if a else 0.0
        if epi_t and 0 < epi_t < 60:
            if not getattr(self, 'epi_cfg', None):
                ls = g.q(g.static('R', 'ls'))
                g.learn(ls)
                arr = g.ptr(ls, 'LevelSettings', 'levels')
                data, n = g.array(arr)
                cfg = []
                for i in range(min(n, 16)):
                    lc = g.q(data + 8 * i)
                    if lc:
                        g.learn(lc)
                        vp = g.ptr(lc, 'LevelConfig', 'epiphanyValues')
                        d2, n2 = g.array(vp) if vp else (0, 0)
                        dur = g.num(lc, 'LevelConfig', 'epiphanyDuration', 'f') or 15.0
                        cfg.append(([g.f32(d2 + 4 * k) for k in range(n2)], dur))
                    else:
                        cfg.append(([], 15.0))
                self.epi_cfg = cfg
            cfg, altars = self.epi_cfg, self.altar_segments()
            lvl = st_.get('level') or 0
            vals, dur = cfg[lvl] if 0 <= lvl < len(cfg) else ([7.0, 5.0], 15.0)
            seg = st_.get('segment') or 0
            idx = 0 if len(altars) < 2 or seg < altars[1] else 1
            if vals:
                epi_m = vals[min(idx, len(vals) - 1)]
            # Player.StartEpiphany: epiphanyT = epiphanyDuration / Acceleration, EpiphanyUpdate counts it down to 0
            epi_left = epi_t
            # the sim looks ~8 s ahead: weight the bonus by how much of that window it still covers
            rate_m *= 1.0 + (epi_m - 1.0) * min(1.0, epi_left / 4.0)
        if st_.get('boss'):
            rate_m *= P.get('bossBonusFireRate', 3.5)
            regen_m *= P.get('bossBonusRegen', 3.0)
        return rate_m, regen_m, epi_left, epi_m

    def minimal_shapes(self, fr, best, here, hazards, st, hp_now, w, h):
        """Calm overlay: hazards and the troll blast radius (no boss advice)."""
        P = self.projector(fr, w, h)
        out = []
        px, pz = fr['player'][0], fr['player'][2]
        # hazards: outline only (fire on the floor; telegraphed strikes with seconds)
        for hz in (hazards if self.opt('hazards') else []):
            a, b = P((hz['x0'], 0, max(hz['z0'], pz - 1))), P((hz['x1'], 0, min(hz['z1'], pz + 20)))
            if a and b:
                col = '#ff7a00' if hz['kind'] == 'zone' else RED
                out.append(self.box(a, b, col, 2))
                if hz['kind'] != 'zone':
                    out.append(('text', (a[0] + b[0]) / 2, min(a[1], b[1]) - 8, '%.1f' % hz.get('at', 0), col, 11))
        # troll blast: only if key targets are inside (and key targets are being marked)
        for e in (fr['enemies'] if self.opt('hazards') and self.opt('targets') else []):
            if e.get('troll'):
                x, z = e['pos'][0], e['pos'][2]
                if any(SIM.is_key(o) and (o['pos'][0] - x) ** 2 + (o['pos'][2] - z) ** 2 <= SIM.TROLL_RADIUS ** 2
                       for o in fr['enemies'] if o is not e):
                    out += self.circle(P, x, z, SIM.TROLL_RADIUS, YEL, 2)
        return out

    # ---------------------------------------------------------------- gates
    def gate_advice(self, fr, ids, ctx, seg):
        pz = fr['player'][2]
        ahead = [x for x in fr['gates'] if x['pos'] and x['pos'][2] > pz and x['left'] and x['right']]
        if not ahead:
            return None, None, None
        ahead.sort(key=lambda x: x['pos'][2])
        gate = ahead[0]
        nxt = [ahead[1]['left'], ahead[1]['right']] if len(ahead) > 1 else None
        key = (gate['left'], gate['right'], tuple(nxt or ()), tuple(sorted(Counter(ids).items())), ctx['stage'],
               ctx.get('permanent'))
        if key not in self.gate_cache:
            self.gate_cache = {key: B.gate_choice(self.cat, ids, ctx, [gate['left'], gate['right']], segment=seg,
                                                  next_options=nxt)}
            log.info('gate: %s', '; '.join('%s %.1f%s' % (
                r.get('name') or r['id'], r['value'] if r.get('value') is not None else float('nan'),
                ' (%s)' % r['why'] if r.get('why') else '') for r in self.gate_cache[key]))
        rows = self.gate_cache[key]
        self.gate_reroll = self.reroll_advice(gate, ids, ctx, key)
        best = rows[0]['id'] if rows and rows[0].get('value') is not None else None
        bonus = {}
        if best and gate['left'] != gate['right'] and gate['pos'][2] - pz < 14:
            lanes = (0, 1, 2) if best == gate['left'] else (3, 4, 5)
            for li in lanes:
                bonus[li] = 3.0                      # pull the lane choice toward the better half of the gate
        return gate, rows, bonus

    def reroll_advice(self, gate, ids, ctx, key):
        """B.gate_reroll for a rune gate while you have reroll dice, computed once per gate, build and dice count
        (the whole rune pool is ranked). Every new decision is logged ('runes: reroll ...')."""
        dice = self.state.get('rerolls') or 0
        if dice <= 0 or B.item_kind(self.cat, gate['left']) != 'rune' or B.item_kind(self.cat, gate['right']) != 'rune':
            return None
        rkey = (key, dice)
        cache = self.__dict__.setdefault('_reroll_cache', {})
        if rkey not in cache:
            try:
                unlocked, banned, _ = self.rune_pool_state()
                info = B.gate_reroll(self.cat, ids, ctx, [gate['left'], gate['right']], dice, unlocked, banned)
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
        """The gate ahead is within range and rerolling it beats taking either rune (B.gate_reroll)."""
        info = getattr(self, 'gate_reroll', None)
        return bool(info and info['reroll'] and gate and gate['pos'][2] - fr['player'][2] <= GATE_RANGE)

    def reroll_shapes(self, fr, gate, w, h, rows=None):
        """One plaque at the top when rerolling the rune gate ahead beats taking either rune: the action, the
        reason, what a new gate could bring with the dice left, and the fallback pick if you keep your dice (the
        gate's check mark marks it; its own reason line steps aside while this shows)."""
        if not self.reroll_on(fr, gate):
            return []
        info = self.gate_reroll
        self.voice_of().say('reroll', DM.flavor('reroll', '%s|%s' % (gate['left'], gate['right'])), 'Reroll this gate',
                            info['why'])
        k = max(0.75, min(2.0, h / 1080.0))
        dice = '%d %s left' % (info['dice'], 'die' if info['dice'] == 1 else 'dice')
        lines = [('↻ Reroll this gate', P_GOLD, 22), (info['why'][:1].upper() + info['why'][1:], P_PARCH, 14),
                 ('Could bring %s  ·  ⚄ %s' % (' or '.join(info['hope']), dice), P_LABEL, 13)]
        best = (rows or [None])[0]
        if best and best.get('name'):
            lines.append(('Keeping your dice? %s is the %s' % (
                best['name'], 'lesser evil' if (best.get('fit') or 0) < 0 else 'better pick'), P_DIM, 12))
        # at the very top, above the gate's own labels (rune names and bonuses sit around 17-28% of the height)
        return [('plaque', w / 2, h * 0.012, [(t, c, max(8, int(s * k)), True) for t, c, s in lines])]

    # ---------------------------------------------------------------- drawing: level
    @staticmethod
    def threat(e, pz, hp_now, armor):
        """'deadly' (its hit costs all your HP: health minus armor, as sim.simulate charges a body contact),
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

    @staticmethod
    def key_chevron(cx, ty, s_, col):
        return ('poly', [cx - s_, ty - 1.7 * s_, cx, ty - 0.7 * s_, cx + s_, ty - 1.7 * s_,
                         cx + s_, ty - s_, cx, ty, cx - s_, ty - s_], col, '#0b0d10', 1, '')

    def guide_shapes(self, fr, w, h, hp_now=None, armor=0.0, boss_fight=False):
        """Markers above enemies. Danger: a pulsing red caution triangle (and a ring at its feet) on every enemy that
        can one-shot you, a still orange triangle on one whose hit costs a heavy share of your HP (see `threat`).
        They are warnings, not targets: no pointers, a different shape from the key-target chevrons.
        Mark imps (they heal you) get a green chevron: "good to kill" (Mark imps setting).
        Optional (Key targets setting): a chevron on priests and golden imps too. Neither is shown at the boss."""
        danger, loot = self.opt('danger'), self.opt('targets') and not boss_fight
        good = self.opt('markimp') and not boss_fight
        if not (danger or loot or good):
            return []
        out, P, pz = [], self.projector(fr, w, h), fr['player'][2]
        for e in fr['enemies']:
            x, y, z = e['pos']
            if e.get('boss') or z < pz - 0.5 or z > pz + 30:
                continue
            level = self.threat(e, pz, hp_now, armor) if danger else None
            mark = good and e['name'] == 'MarkImp'
            key = mark or (loot and SIM.is_key(e))
            base, top = P((x, y, z)), P((x, y + 1.1, z))
            if not (level or key) or not base or not top:
                continue
            hh = max(10, base[1] - top[1])
            cx, ty = top[0], top[1] - CHEVRON_LIFT
            if key:
                s_ = min(18.0, max(7.0, hh * 0.3))
                col = GREEN if mark else SPECIAL[e['name']][1] if e['name'] in SPECIAL else '#ffd84a'
                out.append(self.key_chevron(cx, ty, s_, col))
                ty -= 2.2 * s_                                   # a warning goes above the key marker
            if level:
                out += self.warning_shapes(P, e, level, cx, ty, top[1], hh)
        return out

    def warning_shapes(self, P, e, level, cx, ty, head_y, hh):
        """The caution triangle for one threatening enemy; deadly ones pulse and get a keep-away ring."""
        out = []
        if level == 'deadly':
            col, r = RED, min(20.0, max(12.0, hh * 0.35))
            r *= 1.0 + 0.12 * math.sin(time.time() * 4 * math.pi)
            out += self.circle(P, e['pos'][0], e['pos'][2], 1.0 * max(1.0, e.get('size', 1)), RED, 3)
        else:
            col, r = HEAVY_HIT_COLOR, min(16.0, max(10.0, hh * 0.28))
        ty -= WARNING_RAISE * (head_y - (ty - r * 1.1))          # floats WARNING_RAISE higher above the head
        return out + self.warning_sign(cx, ty - r * 1.1, r, col)

    def projector(self, fr, w, h):
        cpos, crot = fr['cam']
        return lambda p: U.project(cpos, crot, fr['fov'], w, h, p)

    @staticmethod
    def box(a, b, col, width):
        """Outline rectangle through two projected corners (any order)."""
        return ('rect', min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]), col, width)

    def zone(self, P, x0, x1, z0, z1, col, fill=True):
        """A floor area as a polygon: translucent fill (stipple) or outline only."""
        pts = [P((x0, 0, z0)), P((x1, 0, z0)), P((x1, 0, z1)), P((x0, 0, z1))]
        if not all(pts):
            return []
        flat = [c for p_ in pts for c in p_]
        return [('poly', flat, col if fill else '', col, 4 if fill else 3, 'gray25' if fill else '')]

    @staticmethod
    def polyline(pts, col, width):
        """One 'path' shape through the projected points (None = behind the camera, skipped)."""
        pts = [p for p in pts if p]
        return [('path', [c for p in pts for c in p], col, width)] if len(pts) > 1 else []

    def circle(self, P, x, z, r, col, width):
        return self.polyline([P((x + r * math.cos(a), 0, z + r * math.sin(a)))
                              for a in [i * math.pi / 12 for i in range(25)]], col, width)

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
        r = SIM.PLAYER_HALF * (1.25 + 0.35 * beat if low else 1.0)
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
        """A green check mark above the recommended half of the gate, once it is within GATE_RANGE.
        Nothing on the other half."""
        if not gate or not rows or gate['left'] == gate['right'] or rows[0].get('value') is None:
            return []
        if gate['pos'][2] - fr['player'][2] > GATE_RANGE:      # only when you are close to it
            return []
        P = self.projector(fr, w, h)
        x = -1.75 if rows[0]['id'] == gate['left'] else 1.75
        p = P((x, GATE_HEIGHT, gate['pos'][2]))
        if not p:
            return []
        px_, py_ = self.smoothed('gate', (gate['left'], gate['right'], gate.get('seg')), p)
        out = [('badge', px_, py_, 13, GREEN, '✔')]
        if rows[0].get('why') and not self.reroll_on(fr, gate):   # rune gates: which build the rune serves (the
                                                                  # reroll plaque says it when it shows)
            why = rows[0]['why'].split('. Next:')[0]
            if (rows[0].get('fit') or 0) < 0:                # both halves hurt the build: say it is the lesser evil
                why = 'Lesser evil: ' + why
            out.append(('text', px_, py_ - 38, why[:1].upper() + why[1:], GREEN, 14))   # 14: on a plaque
        side = 'left' if rows[0]['id'] == gate['left'] else 'right'
        lesser = (rows[0].get('fit') or 0) < 0
        self.voice_of().say('gate', DM.flavor('gate_lesser' if lesser else 'gate', rows[0]['id'], side=side),
                            'Take %s' % (rows[0].get('name') or rows[0]['id']),
                            (rows[0].get('why') or '').split('. Next:')[0])
        return out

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
            opts = [B.norm_id(i) for i in rc['items'] if i]
            rows = self.memo('rune_pick', (self.build_key(ids, ctx), tuple(opts)), lambda: A.rank_runes(
                self.cat, ids, ctx, opts, next_floor=True))      # it is for the NEXT floor and stays: by build
            return self.rune_picker_labels(rows, w, h)
        cm = self.lv.singleton('CatacombsManager')
        if not cm:
            self.secrets, self.secret_scene = [], None
            return []
        cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager')
        cls = g.learn(cur) if cur else None
        out, panel = [], []
        if cls == 'CatacombsInteractionManager_Shop':
            if self.opt('shop'):
                out += self.shop_shapes(cur, ids, ctx, w, h)
            if self.opt('panel'):                    # the same panel as in the corridor: what the build looks for
                try:
                    panel = self.info_panel_shapes(None, ids, ctx, w, h)
                except Exception:
                    log_once('info panel (shop)')
        elif cls == 'CatacombsInteractionManager_BanWall' and self.opt('runes'):
            out += self.banwall_shapes(cur, ids, ctx, w, h)
        if self.opt('secrets'):
            out += self.secret_shapes(w, h)
        return self.declutter(out) + panel           # the panel has its own fixed place: never decluttered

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
            got = [B.norm_id(x) for x in g.list_str(ptr)] if ptr else None
        except Exception:
            return None
        return got if got is not None and all(isinstance(x, str) and x.startswith('gem_') for x in got) else None

    def gems_still_needed(self, cur, ids):
        """(gems left to hand over, gems already handed over this visit).

        The total is GEMS_REQUIRED when the shop's config says it wants gems (ShopConfig.requireGemsToMakeOffers, a
        bool: read as one byte, the next byte is requireMarksToMakeOffers), 0 when it does not (Mephisto, marks
        shops), GEMS_REQUIRED when unreadable. The game's
        requirementCount is the number handed over so far (logs/shop_debug.txt: 0 on arrival, 1 after one gem, 5 once
        the offers show). What you gave is the largest of three readings: that counter, the game's list of handed-over
        gems (type unverified) and the drop in your gem total since the first look at this shop. The baseline is kept
        for the whole visit and starts over only for another shop or after you gained gems."""
        g = self.lv.g
        cfg = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopConfig')
        wants = g.num(cfg, 'ShopConfig', 'requireGemsToMakeOffers', 'b') if cfg else None
        total = 0 if wants == 0 else GEMS_REQUIRED
        progress = g.num(cur, 'CatacombsInteractionManager_Shop', 'requirementCount') or 0
        have = sum(1 for i in ids if B.item_kind(self.cat, i) == 'gem')
        base = getattr(self, '_gem_base', None)
        if not base or base['cur'] != cur or have > base['total']:
            base = dict(cur=cur, total=have)                  # first look at this shop visit
        self._gem_base = base
        listed = self.gems_handed_over(cur)
        given = max(base['total'] - have, len(listed or []), progress, 0)
        return max(0, total - given), given

    def text_box(self, s):
        """Screen box (x0, y0, x1, y1) of a 'text' (centred) or 'textl' (left-aligned) shape."""
        import tkinter.font as tkfont
        fonts = self.__dict__.setdefault('_fonts', {})
        f = fonts.get(s[5])
        if f is None:
            f = fonts[s[5]] = tkfont.Font(root=self.root, family='Segoe UI', size=s[5], weight='bold')
        wd, ht = f.measure(s[3]), f.metrics('linespace')
        x0 = s[1] if s[0] == 'textl' else s[1] - wd / 2
        return (x0 - 2, s[2] - ht / 2, x0 + wd + 2, s[2] + ht / 2)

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
            ids_ = [B.norm_id(i) for i in g.list_str(g.ptr(rc, 'PermanentRuneChoiceManager', 'itemIDs'))]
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
        half, the player stands low): a small 'CHOOSE YOUR RUNE', a large gold 'Take <rune>', the reason in
        parchment. Nothing is drawn over the other runes. The plaque shows even when the rune's position is
        unknown, so the advice is never lost. Each new recommendation is logged once."""
        best = next((r for r in rows if r.get('value') is not None), None)
        if not best:
            return []
        k = max(0.75, min(2.0, h / 1080.0))
        why = (best.get('why') or '').split('. Next:')[0]
        out = [('plaque', w / 2, h * RUNE_PICK_LINE - 40 * k,
                [('CHOOSE YOUR RUNE', P_LABEL, max(8, int(11 * k)), False),
                 ('Take %s' % best['name'], P_GOLD, int(30 * k), True),
                 (why[:1].upper() + why[1:], P_PARCH, int(15 * k), True)])]
        p = spots.get(best['id'])
        if p:
            r = RUNE_PICK_RING * k
            out += [('circle', p[0], p[1], r, O.INK, int(10 * k)), ('circle', p[0], p[1], r, P_BRONZE, int(6 * k)),
                    ('circle', p[0], p[1], r, P_GOLD, max(2, int(2 * k))),
                    ('circle', p[0], p[1], r - 9 * k, P_BRONZE, 1)]
            for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):            # studs: a sigil, not a target reticle
                sx, sy = p[0] + dx * r, p[1] + dy * r
                out += [('poly', O.diamond(sx, sy, 11 * k), O.INK, '', 0, ''),
                        ('poly', O.diamond(sx, sy, 8 * k), P_GOLD, P_BRONZE, 1, '')]
            out.append(('text', p[0], p[1] - r - 30 * k, best['name'], P_GOLD, int(18 * k)))
        key = (tuple(r['id'] for r in rows), best['id'])
        if getattr(self, '_rune_pick_logged', None) != key:
            self._rune_pick_logged = key
            log.info('rune pick: take %s (%s); offered %s; marked on screen: %s', best['name'], best.get('why'),
                     ', '.join(r['name'] for r in rows), 'at %.0f,%.0f' % p if p else 'no, position unknown')
        return out

    def cheapest_gem(self, ids, ctx, left):
        """The gem type worth least to the build (builder.gem_to_give ranks by the score lost on the next floor):
        one you hold at least `left` of, else the cheapest one you hold at all. None when you hold no gems."""
        rows = B.gem_to_give(self.cat, ids, ctx, amount=left) or B.gem_to_give(self.cat, ids, ctx, amount=1)
        gem = rows[0]['id'] if rows else None
        log.info('shop: gems suggested %d x %s (ranking: %s)', left, gem,
                 ', '.join('%s %.1f%s' % (r['id'], r['loss'], ' (build gem, kept)' if r.get('protected') else '')
                           for r in rows[:5]) or 'no gems held')
        return gem

    def gem_suggest_shapes(self, gem, left, w, h):
        """One line at a fixed spot in the shop: 'Gems Suggested: 5 Armor gem'. Gone when the merchant has enough."""
        if not gem:
            return []
        self.voice_of().say('gems', DM.flavor('gems', gem, n=left, gem=self.cat.name(gem).replace(' gem', '')),
                            'Hand over %d %s' % (left, self.cat.name(gem)), 'the gems you need least')
        return [('text', w / 2, h * 0.17, 'Gems Suggested: %d %s' % (left, self.cat.name(gem)), GREEN, 22)]

    def rune_verdict(self, iid, ids, ctx):
        """(text, colour) for one revealed rune: favor it, ban it, or keep it as it is."""
        name = self.cat.name(iid)
        try:
            unlocked, banned, _ = self.rune_pool_state()
            adv, base = B.ban_advice(self.cat, ids, ctx, unlocked, banned, candidates=[iid])
            delta = (B.rune_plan(self.cat, ids, ctx, pool=[iid])[0]['value'] or 0)
            gain = adv[0]['ban_gain'] if adv else 0.0
            if delta >= base:
                return '%s %s' % (RUNE_ACTION['favor'][0], name), GREEN
            if gain > 1 and delta < base * 0.6:
                return '%s %s' % (RUNE_ACTION['ban'][0], name), RED
        except Exception:
            log_once('rune advice')
        return '%s %s' % (RUNE_ACTION['leave'][0], name), DIM

    def rune_pool_state(self):
        """(unlocked, banned, favored item ids) from the save: what decides the rune pool on gates. Read at most
        once a second (the overlay asks every frame and every id is a string read from game memory)."""
        return self.memo('rune_pool_state', int(time.time()), self.read_rune_pool_state)

    def read_rune_pool_state(self):
        g = self.lv.g
        sf = g.q(g.static('Data', 'saveFile'))
        unlocked = g.list_str(g.ptr(sf, 'SaveFile', 'unlockedItems')) if sf else []
        gs = g.ptr(sf, 'SaveFile', 'currentGameSave') if sf else 0

        def ids_of(field):
            return [B.norm_id(x) for x in g.list_str(g.ptr(gs, 'GameSave', field))] if gs else []
        return unlocked, ids_of('bannedItems'), ids_of('favoredItems')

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
                    iid = B.norm_id(g.mstr(g.ptr(cfg, 'ItemConfig', 'ItemId'))) if cfg else None
                    rows.append((iid, self.cat.items.get(iid, {}).get('typeName'), iid in ids))
            base = getattr(self, '_gem_base', None) or {}
            gems_total = sum(1 for i in ids if B.item_kind(self.cat, i) == 'gem')
            cfg = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopConfig')
            line = 'shown=%s displays=%s given=%s wants_gems=%s listed=%s gems=%d(start %s)' % (
                self._shop_offers_shown, rows, g.num(cur, 'CatacombsInteractionManager_Shop', 'requirementCount'),
                g.num(cfg, 'ShopConfig', 'requireGemsToMakeOffers', 'b') if cfg else None,
                self.gems_handed_over(cur), gems_total, base.get('total'))
            if line != getattr(self, '_shop_dbg', None):
                self._shop_dbg = line
                log.info('shop: %s', line)
                with open(os.path.join(B.ROOT, 'logs', 'shop_debug.txt'), 'a', encoding='utf-8') as f:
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
            raw = [B.norm_id(g.mstr(g.ptr(c, 'ItemConfig', 'ItemId'))) for c in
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

    def shop_reroll_advice(self, cur, ids, ctx, shelf, seen=()):
        """B.shop_reroll for the shelf in front of you while you have reroll dice; computed once per shelf, build,
        purse and dice count, each new decision logged ('shop: reroll ...')."""
        dice = self.state.get('rerolls') or 0
        if dice <= 0:
            return None
        pool, k = self.shop_pool(cur, seen or shelf)
        key = (tuple(shelf), self.build_key(ids, ctx), ctx.get('gold'), ctx.get('marks'), dice)
        if getattr(self, '_srr_key', None) != key:
            try:
                info = B.shop_reroll(self.cat, ids, ctx, shelf, pool, k, dice)
            except Exception:
                log_once('shop reroll advice')
                info = None
            self._srr_key, self._srr_val = key, info
            if info is None:
                log.info('shop: no reroll advice (%d dice): pool of %d items for %d per shelf (owned items left out)',
                         dice, len(pool), k)
            if info:
                log.info('shop: reroll %s%s (%d dice): best here %s %.0f, fresh shop %.0f avg, margin %.0f, build '
                         'item chance %.0f%% per reroll, %.0f%% with all dice (%s); %s',
                         'YES' if info['reroll'] else 'no', ' after buying' if info['buy_first'] else '', dice,
                         info['best']['name'] if info['best'] else 'nothing', info['best_value'], info['expected'],
                         info['margin'], info['p_build'] * 100, info['p_hunt'] * 100,
                         ', '.join(info['hope']) or 'none', info['why'])
        return self._srr_val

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
            iid = B.norm_id(g.mstr(g.ptr(cfg, 'ItemConfig', 'ItemId')))
            if iid and iid in self.cat.items:
                pages.append(iid)
        # verdicts planned once for this seller's pages (Encounter): paying gold or acting on a page changes nothing
        plan = self.encounter('page seller').get((deal, tuple(pages)), lambda: {
            i: self.rune_verdict(i, ids, ctx) for i in pages if i not in done})
        for iid in pages:
            if iid in done or iid not in plan:
                continue
            txt, col = plan[iid]
            name = self.cat.name(iid)
            if txt.startswith(RUNE_ACTION['leave'][0]):
                lines.append(('%s: not worth paying for' % name, P_DIM))
            else:                                        # the page is hidden until you pay: say what paying gets
                act = 'ban' if txt.startswith(RUNE_ACTION['ban'][0]) else 'favor'
                lines.append(('Pay to %s %s' % (act, name), P_RED if act == 'ban' else P_GREEN))
        if not lines:
            return []
        k = max(0.75, min(2.0, h / 1080.0))
        return [('plaque', w * PAGE_SELLER_X, h * PAGE_SELLER_Y,
                 [('PAGE SELLER', P_LABEL, max(8, int(11 * k)), False)]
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
                iid = B.norm_id(g.mstr(g.ptr(cfg, 'ItemConfig', 'ItemId')))
                if iid:
                    items.append((d, iid))
        return items

    def shelf_shapes(self, cur, ids, ctx, w, h):
        """The best buy on the shelves gets a starred name, a revealed rune gets favor / keep / ban, and one line says
        what to do when nothing is worth it (skip, or spend a reroll). Bought items get nothing."""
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
        """(reroll advice or None, [(item id, build archetype or None)] to buy) for a settled shelf. Logged."""
        rr = self.shop_reroll_advice(cur, ids, ctx, [i for _, i in items], seen) if seen else None
        rows = rr['buys'] if rr else B.shop_buys(B.shop_rows(self.cat, ids, ctx, [i for _, i in items]), ctx)
        buys = [(r['id'], r.get('build')) for r in rows]
        runes = {i: self.rune_verdict(i, ids, ctx) for _, i in items
                 if self.cat.items[i]['typeName'] == 'rune' and self.opt('runes')}
        log.info('shop: plan for this shelf (%s): %s%s%s', ', '.join(seen) or 'empty',
                 'buy ' + ', '.join(i for i, _ in buys) if buys else 'buy nothing',
                 ', then reroll' if rr and rr['reroll'] else '',
                 '; runes: ' + ', '.join(t for t, _ in runes.values()) if runes else '')
        return rr, buys, runes

    def shelf_hint(self, items, d, w, h):
        """' ↘ bottom right' ...: where the display `d` is on screen relative to the other shelf displays."""
        try:
            pts = [self.obj_screen(o, w, h) for o, _ in items]
            word = shelf_place(pts, [o for o, _ in items].index(d))
        except Exception:
            return ''
        return '  ' + word if word else ''

    def shop_advice_line(self, rr, todo, w, h, planned=False):
        """The shop's one instruction, on one plaque at the top: the action with the items NAMED and where they
        are ('Buy Red Mare ↘ bottom right, then reroll', 'Reroll the shop', 'Buy Red Mare ↘ bottom right', 'Nothing
        worth buying: skip', 'Done here' once the planned buys are made), then why in a few words (the gear hunted
        for, or that your gold buys more), then the odds with a die: '⚄ 85% in 5 rerolls'.
        todo: [(item id, where, build archetype or None)] still to buy from the shelf's plan; planned: the plan
        had buys at all."""
        k = max(0.75, min(2.0, h / 1080.0))
        name = ', '.join(self.cat.name(i) + (where or '') for i, where, _ in todo)
        build = next((b for _, _, b in todo if b), None)
        lines = []
        if rr and rr['reroll']:
            lines.append(('Buy %s, then reroll' % name if todo else '↻ Reroll the shop', P_GOLD, 24))
            if rr.get('hunt') and rr.get('hope'):
                lines.append(('Hunting %s gear: %s' % (rr['hunt'], ', '.join(rr['hope'])), P_PARCH, 15))
                lines.append(('⚄ %.0f%% in %d reroll%s' % (rr['p_hunt'] * 100, rr['dice'], '' if rr['dice'] == 1 else 's'),
                              P_LABEL, 14))
            elif rr.get('rich'):
                lines.append(('Nothing here is worth it, and your gold buys more', P_PARCH, 15))
            elif rr.get('after'):
                lines.append(('Your gold buys more than this shelf: roll again', P_PARCH, 15))
            else:
                lines.append(('A new shop is likely better', P_PARCH, 15))
        elif todo:
            lines.append(('★ Buy %s' % name, P_GREEN, 24))
            if build:
                lines.append(('Feeds your %s build' % build, P_PARCH, 15))
        elif planned:
            lines.append(('✔ Done here', P_GREEN, 20))
        else:
            lines.append(('✖ Nothing worth buying: skip', P_RED, 20))
        kind = ('shop_buy_reroll' if todo else 'shop_reroll') if rr and rr['reroll'] else             ('shop_buy' if len(todo) == 1 else 'shop_buy_many') if todo else 'shop_done' if planned else 'shop_skip'
        self.voice_of().say('shop', DM.flavor(kind, name), lines[0][0], lines[1][0] if len(lines) > 1 else '')
        return [('plaque', w / 2, h * 0.025, [(t, c, max(8, int(s * k)), True) for t, c, s in lines])]

    def cups_shapes(self, deal, kind, ids, ctx, w, h):
        """Cups game: a starred name above the cup holding the best gem (only when the cups differ)."""
        g = self.lv.g
        cups = []
        for cup in self.obj_array(g.ptr(deal, kind, 'cups')):
            if cup:
                cups.append((cup, g.num(cup, g.learn(cup) or 'CatacombsCup', 'currentGemID')))
        gem_of = {gid: GEM_BY_INDEX[gid] for _, gid in cups if 0 <= gid < len(GEM_BY_INDEX)}
        opts = sorted(set(gem_of.values()))
        val = {r['id']: r.get('value') or 0 for r in B.gate_choice(self.cat, ids, ctx, opts)} if opts else {}
        if len(val) < 2:
            return []
        best = max(val, key=val.get)
        out = []
        for cup, gid in cups:
            if gem_of.get(gid) == best:
                out += self.obj_label(cup, '★ ' + CUP_NAMES.get(gid, str(gid)), GREEN, 16, w, h, dy=0.6)
        return out

    def turks_shapes(self, deal, kind, ids, ctx, w, h):
        """Turks deal: one line at a fixed spot (the displays' own positions do not sit on the items) with the best
        item and the gems it costs, or that no item is worth the gems."""
        g = self.lv.g
        dm = g.ptr(deal, kind, 'dealMaker')
        dmc = (g.learn(dm) or 'CatacombsDealMaker') if dm else None
        need = (g.num(dm, dmc, 'offerAmount') or 1) if dm else 1
        gem_idx = g.num(dm, dmc, 'gemID') if dm else None
        gem = GEM_BY_INDEX[gem_idx] if gem_idx is not None and 0 <= gem_idx < len(GEM_BY_INDEX) else None
        cost = B.gem_to_give(self.cat, ids, ctx, amount=need, candidates=[gem]) if gem else []
        if not cost:
            return []
        offers = []
        for disp in self.obj_array(g.ptr(deal, kind, 'itemDisplays')):
            cfg = g.ptr(disp, g.learn(disp) or 'DiegeticItemDisplay', 'itemConfig') if disp else 0
            if not cfg:
                continue
            g.learn(cfg)
            iid = B.norm_id(g.mstr(g.ptr(cfg, 'ItemConfig', 'ItemId')))
            if iid in self.cat.items:
                offers.append((B.gate_choice(self.cat, ids, ctx, [iid])[0].get('value') or 0, iid))
        if not offers:
            return []
        gain, iid = max(offers)
        if gain > cost[0]['loss']:
            return [('text', w / 2, h * 0.17, '★ %s  (%dx %s)' % (self.cat.name(iid), need, self.cat.name(gem)),
                     GREEN, 20)]
        return [('text', w / 2, h * 0.17, '✖ the deal is not worth it', RED, 18)]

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
                iid = B.norm_id(g.mstr(g.ptr(cfg, 'ItemConfig', 'ItemId')))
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
        """Every uncovered page gets a chip above it (Favor / Ban / Leave, RUNE_ACTION), and one summary at a fixed
        spot says the same in words: what to favor, what to ban (or that no ban is worth it), how many to leave.
        found: [(page object, rune id)]; verdict: {rune id: (action, rune name)} from banwall_verdict."""
        k = max(0.75, min(2.0, h / 1080.0))
        acts = [a for a, _ in verdict.values()]
        if 'favor' not in acts and 'ban' not in acts:
            return [('text', w / 2, h * 0.12, '✔ All set: leave the rest, you can go', GREEN, int(20 * k))]
        out = []
        for p, iid in found:                             # chips above the pages in the world
            if iid in verdict:
                text, col, size = RUNE_ACTION[verdict[iid][0]]
                out += self.obj_label(p, text, col, int(size * k), w, h, dy=1.0)
        lines = []
        for act in ('favor', 'ban'):
            names = [n for a, n in verdict.values() if a == act]
            if names:
                lines.append(('%s %s' % (RUNE_ACTION[act][0], ', '.join(names)), RUNE_ACTION[act][1], 22))
        if 'ban' not in acts and can_ban:
            lines.append(('No ban worth making', WHITE, 16))
        leave = acts.count('leave')
        if leave:
            lines.append(('Leave the other %d as they are' % leave if leave > 1 else 'Leave the other one as it is',
                          DIM, 15))
        y = h * 0.12
        for text, col, size in lines:
            out.append(('text', w / 2, y, text, col, int(size * k)))
            y += (size * 1.9 + 6) * k
        return out

    def banwall_verdict(self, ids, ctx, pool, unlocked, banned):
        """The whole plan for a wall visit, {rune id: (action, name)} for EVERY page, decided up front: 'favor' up
        to max_favor runes worth at least favor_min (config "wall"), 'ban' the ONE rune whose removal raises the
        expected gate value most (ties: the weakest rune; never a favored one, only if banning gains anything),
        'leave' the rest. Logged with the numbers behind it."""
        if not pool:
            return {}
        cfg = dict({'max_favor': 2, 'favor_min': 15}, **(A.config().get('wall') or {}))
        adv, _ = B.ban_advice(self.cat, ids, ctx, unlocked, banned, candidates=pool)
        adv = {r['id']: r for r in adv}
        rows = {r['id']: r for r in B.rune_plan(self.cat, ids, ctx, pool=pool)}
        val = lambda i: rows[i]['value'] or 0
        favs = [i for i in sorted(pool, key=val, reverse=True) if val(i) >= cfg['favor_min']][:cfg['max_favor']]
        ban = max((i for i in pool if i in adv and i not in favs), key=lambda i: (adv[i]['ban_gain'], -val(i)),
                  default=None)
        ban = ban if ban and adv[ban]['ban_gain'] > 0 else None
        verdict = {i: ('favor' if i in favs else 'ban' if i == ban else 'leave', rows[i]['name']) for i in pool}
        log.info('rune wall plan: %s', '; '.join('%s %s (value %.0f, ban gain %.1f, %s)' % (
            verdict[i][0], rows[i]['name'], rows[i]['value'] or 0, adv[i]['ban_gain'] if i in adv else 0,
            rows[i].get('why', '')) for i in pool))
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
            return [('text', 140, 60, 'searching for secrets…' if self.secret_scan and self.secret_scan.is_alive() else '',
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
            p = U.project(cw[0], cw[1], fov, w, h, pos) if pos else None
            if p and 0 <= p[0] <= w and 0 <= p[1] <= h:
                near = math.dist(cw[0], pos) <= SECRET_LABEL_RANGE
                out += self.secret_marker(cls, obj, label, p, col, near)
        return out

    def secret_marker(self, cls, obj, label, p, col, near):
        """A quiet icon for a secret object, its text only when you are close (progressive disclosure). A locked door
        shows a padlock: bright green with a short note when you hold its key (something you can act on), dim grey
        when you do not (a note only up close)."""
        x, y = p
        if cls == 'CatacombsDoor':
            have = self.has_door_key(obj)
            out = self.lock_icon(x, y, 9, GREEN if have else DIM)
            if have:
                out.append(('text', x, y - 22, 'you have the key: it opens', GREEN, 11))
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

    def secret_label(self, cls, obj):
        """What a secret object gives/does; None = hide it (already taken, open door)."""
        g = self.lv.g
        if cls == 'CatacombsTreasureSpot':
            name = HS.go_name(g, obj) or ''
            data = self.treasure_data().get(name)
            if data is None:
                return 'treasure: ?'
            kind, taken = data
            if taken or kind == 0:              # already collected or nothing inside
                return None
            req = g.mstr(g.ptr(obj, cls, 'requiredTrivia'))
            sf = g.q(g.static('Data', 'saveFile'))
            known = set(g.list_str(g.ptr(sf, 'SaveFile', 'unlockedTrivia'))) if sf else set()
            note = ''
            if req and req not in known:
                note = ' — trivia %s first' % req
            if kind == 5:                                   # TryObtain: holy gem only if you have a holy effect
                ids = [B.norm_id(i) for i in self.state.get('items') or [] if i]
                S = B.totals(self.cat, ids)
                if not any(k.startswith('holy') and v > 0 for k, v in S.items()):
                    note += ' — needs a holy effect'
            return 'treasure: %s%s' % (TREASURE_NAMES.get(kind, kind), note)
        if cls == 'CatacombsSecretTrivia':
            tid = g.mstr(g.ptr(obj, cls, 'triviaID')) or '?'
            items = [self.cat.name(i) for i, it in self.cat.items.items() if it['requiredTrivia'] == tid]
            return 'trivia %s: %s' % (tid, ('opens ' + ', '.join(items)) if items else 'book page, click it')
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
            return 'locked: needs %s' % UNIQUE_NAMES.get(need, 'item %s' % need).split(':')[0]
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
            sf = g.q(g.static('Data', 'saveFile'))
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
            sf = g.q(g.static('Data', 'saveFile'))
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
        c = g.ptr(cm, 'CameraMovement', 'camera') if cm else 0
        n = g.q(c + 0x10) if c else 0
        if n and 10 < g.f32(n + CAM_FOV_OFF) < 120:
            return c
        for c in getattr(self, 'cameras', []):
            n = g.q(c + 0x10)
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
