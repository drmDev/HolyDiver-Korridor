"""KORRIDOR in-game overlay (read-only).

Level: enemy outcome on your lane, lane cost and best lane (kills / key targets / safety), lethal-lane warning
with an arrow, bloodlust radius, troll blasts, gate choice over the gate, boss attack lanes.
Catacombs: shop advice (what to buy, which gem to give), ban wall advice, secret objects.
Also records every level (recordings/<time>/) for offline analysis.
"""
import math
import os
import sys
import threading
import struct
import time
import tkinter as tk
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boss as BS  # noqa: E402
import builder as B  # noqa: E402
import heapscan as HS  # noqa: E402
import live as L  # noqa: E402
import overlay as O  # noqa: E402
import recorder as RC  # noqa: E402
import sim as SIM  # noqa: E402
import unitynative as U  # noqa: E402
from i18n import T as _T  # noqa: E402

CAM_FOV_OFF = 0x170                 # native Camera fieldOfView (Unity 6000.2, checked against screenshots)
LANES = [-2.92, -1.75, -0.58, 0.58, 1.75, 2.92]
# values of key targets (priests: see priest_value - a permanent stat gem outranks a pack of marks)
SPECIAL = {'GoldenImp': (_T('ЗОЛОТО'), '#ffd84a', 3.0), 'MarkImp': (_T('МЕТКА +ОЗ'), '#2fd8ff', 3.0)}
KILL_VALUE = {'Priest': 2.0, 'Priest_Monk': 2.0, 'Priest_Preacher': 2.0, 'Priest_Teleport': 2.0}
BOSS_HIT = 0.3                      # boss strike damage as a share of max HP (estimate; it hurts, it does not one-shot)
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
# feature switches: name -> default (the helper window's Settings tab, saved in config/overlay.json)
DEFAULT_OPTS = dict(detail=False, advice=True, danger=True, hitbox=True, markimp=True, targets=False, hazards=True, boss=True,
                    gates=True, epiphany=True, runes=False, shop=True, route=True, secrets=True, record=True, journal=True, update=True)
GEMS_REQUIRED = 5                  # gems a vendor asks for when its config cannot be read
RUNE_PICK_FALLBACK = 5.0           # seconds after the rune choice opens when canChoose is not seen
RING_DELAY = 10.0                  # seconds into a level before the player ring appears (the camera settles)
RING_LIFT = 0.28                   # the player ring floats this high (25% of the ~1.1 m body)
LOW_HP_SHARE = 0.3                 # below this share of max HP the player marker pulses and the screen edge warns
HP_STOPS = ((0.0, (255, 59, 48)), (0.35, (255, 122, 0)), (0.6, (255, 176, 0)), (1.0, (109, 255, 58)))   # red..green
HOTKEY_VK = 0x76                    # F7: show / hide the overlay in game
CUP_RU = {0: _T('урон'), 1: _T('скорострельность'), 2: _T('реген'), 3: _T('броня'), 4: _T('священный')}
SECRET_CLASSES = {'CatacombsSecretTrivia': (_T('тайна'), '#ff9cf0'), 'CatacombsUniqueObject': (_T('предмет'), '#ffd84a'),
                  'CatacombsTreasureSpot': (_T('клад'), '#6dff3a'), 'CatacombsPathUnlocker': (_T('рычаг'), '#2fd8ff'),
                  'CatacombsDoor': (_T('дверь'), '#ff7a00')}
TREASURE_RU = {0: _T('пусто'), 1: _T('камень урона'), 2: _T('камень скорострельности'), 3: _T('камень регена'), 4: _T('камень брони'),
               5: _T('священный камень'), 6: _T('метка (+10 ОЗ)'), 7: _T('+1 переброс'), 8: _T('страница лора'), 9: _T('золотой бонус')}
UNIQUE_RU = {1: _T('ключ: дверь Рим → Лион'), 2: _T('ключ: дверь Клермон → Париж'), 3: _T('ключ: дверь в Лиссабон'),
             4: _T('огонь: сжигает дверь в Авиньон'), 5: _T('ключ: проход на Мальту'), 6: _T('ключ: дверь в Константинополь'),
             7: _T('глаз'), 8: _T('чаша: +1 переброс на старте'), 9: _T('чаша: +1 переброс на старте'),
             10: _T('чаша: +1 переброс на старте'), 11: _T('кровать: «ключ — во сне»'), 12: _T('водный путь')}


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
        return _T('посередине')
    words = [(_T('сверху'), '', _T('снизу'))[dy + 1] if dy else '', (_T('слева'), '', _T('справа'))[dx + 1] if dx else '']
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


def w_center(r):
    return r[2] / 2


def lane_of(x):
    return min(range(len(LANES)), key=lambda i: abs(LANES[i] - x))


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

    def extra_by_name(self, name):
        for cfg, n in self.names.items():
            if n == name:
                return self.extra.get(cfg, (0.0, 1))
        return (0.0, 1)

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
    seen = self.fx_seen = []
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
            if cls.startswith(('DamageZone', 'FX_')) and len(seen) < 24:     # for the recording: what hit you?
                p_ = nat.position(f)
                if p_ and -3 < p_[2] - pz < 12:
                    seen.append([cls, round(p_[0], 2), round(p_[2] - pz, 2)])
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
                                label=_T('чёрная дыра') if hole else (_T('огонь по линии') if lane else _T('огонь')),
                                pos=pos, r=half))
            elif cls == 'FX_ArcherArrow':
                at = (g.num(f, cls, 'strikeTime', 'f') or 0) - (g.num(f, cls, 't', 'f') or 0)
                rng = g.num(f, cls, 'strikeRange', 'f') or 0.8
                if at >= 0:
                    out.append(dict(kind='strike', x0=pos[0] - rng, x1=pos[0] + rng, z0=pz - 1, z1=pz + 1, at=at,
                                    damage=_num_list(g, g.ptr(f, cls, 'damagePerStage'), stage) or 100,
                                    label=_T('стрела'), pos=pos, r=rng))
            else:
                at = (g.num(f, cls, 'telegraphDuration', 'f') or 0) - (g.num(f, cls, 't', 'f') or 0)
                size = g.num(f, cls, 'size', 'f') or 1.0
                length = g.num(f, cls, 'length', 'f') or 2.0
                if at >= 0:
                    out.append(dict(kind='strike', x0=pos[0] - size / 2, x1=pos[0] + size / 2, z0=pos[2] - length / 2,
                                    z1=pos[2] + length / 2, at=at,
                                    damage=_num_list(g, g.ptr(f, cls, 'damagePerStage'), stage) or 100,
                                    label=_T('удар'), pos=pos, r=size / 2))
    except Exception:
        pass
    return out


Scene.read_hazards = _scene_read_hazards


def plan_lanes(fr, st, hp_now, boss_danger=None, gate_bonus=None, approach_default=6.0):
    """Stand on lane L from now on: simulate main gun on L (with pierce), side cannons on L±1 (50% damage each),
    enemies walking at their measured speed. Contacts on L cost (HP left - armor). Returns one row per lane."""
    pz, px = fr['player'][2], fr['player'][0]
    if not any(e['vz'] is not None and e['vz'] < -0.2 for e in fr['enemies']):
        fr = dict(fr, enemies=[dict(e, vz=None) for e in fr['enemies']])     # paused: nothing moves, use default
    movers = [e for e in fr['enemies'] if not e['boss'] and e['pos'][2] > pz - 0.3 and
              (e['vz'] is None or e['vz'] < -0.2)]
    speeds = sorted(-e['vz'] for e in movers if e['vz'] is not None)
    v_def = speeds[len(speeds) // 2] if speeds else approach_default
    bullets = st['damage'] * st['rate'] * st['shots']
    pairs = int(st['S'].get('sideCannonsPairAmount', 0))
    side = 0.5 * bullets * pairs
    k_hit = 1 + int(st['S'].get('pierce', 0))
    armor = st['armor']
    move_speed = max(st['speed'], 1.0)
    by_lane = [[] for _ in LANES]
    for e in movers:
        by_lane[lane_of(e['pos'][0])].append(e)
    out = []
    for li, lx in enumerate(LANES):
        arrive = abs(lx - px) / move_speed
        loss, kills_val, verdict = 0.0, 0.0, {}
        targets = []
        for lj in (li - 1, li, li + 1):
            if not 0 <= lj < len(LANES):
                continue
            dps = bullets if lj == li else side
            sim = []
            for e in by_lane[lj]:
                v = -e['vz'] if e['vz'] is not None and e['vz'] < -0.2 else v_def
                sim.append(dict(e=e, hp=e['hp'], t=max(0.0, (e['pos'][2] - pz) / v)))
            sim.sort(key=lambda s: s['t'])
            alive, t, dt = list(sim), 0.0, 0.05
            while alive and t < 12:
                if t >= arrive and dps > 0:
                    for s in alive[:k_hit]:
                        s['hp'] -= dps * dt
                for s in list(alive):
                    name = s['e']['name']
                    val = SPECIAL[name][2] if name in SPECIAL else KILL_VALUE.get(name, 1.0)
                    if s['hp'] <= 0:
                        verdict[s['e']['ptr']] = ('kill', 0)
                        kills_val += val
                        if name in SPECIAL:
                            targets.append(name)
                        alive.remove(s)
                    elif s['t'] <= t:
                        if lj == li:                        # it walks into you
                            cost = max(0.0, s['hp'] - armor)
                            loss += cost
                            verdict[s['e']['ptr']] = ('body', cost)
                            kills_val += val                # body kill still collects it
                            if name in SPECIAL:
                                targets.append(name)
                        alive.remove(s)
                t += dt
        boss_hit = None
        if boss_danger and li in boss_danger and boss_danger[li][0] < 2.0:
            boss_hit = boss_danger[li]
        lethal = loss >= hp_now * 0.9 or boss_hit is not None
        bonus = (gate_bonus or {}).get(li, 0.0)
        score = kills_val + bonus - 12.0 * loss / max(hp_now, 1) - (1e6 if lethal else 0) - 0.3 * abs(li - lane_of(px))
        out.append(dict(lane=li, x=lx, loss=loss, verdict=verdict, kills=kills_val, targets=targets,
                        lethal=lethal, boss=boss_hit, score=score, bonus=bonus, safe=loss < hp_now * 0.5))
    return out


def boss_lanes(info, horizon=6.0, px=0.0):
    """{slot: (seconds to impact, label)}: the earliest coming boss hit on each lane."""
    danger = {}
    for ev in boss_events(info, px, horizon):
        for s in ev['lanes']:
            if s not in danger or ev['at'] < danger[s][0]:
                danger[s] = (ev['at'], ev['name'])
    return danger


def boss_events(info, px, horizon=6.0):
    """Coming boss IMPACTS in time order: [{'at', 'lanes', 'name', 'ability'}] (see boss.events: running
    strikes stay until they land; the mace lands ~0.7 s after its pattern starts)."""
    out = []
    for ev in BS.events(info, px, horizon):
        ev = dict(ev, name=short_name(ev['pattern']))
        out.append(ev)
    return out


def short_name(pat):
    ab = pat['ability']
    if ab.startswith(('philipstrike', 'tutorialstrike')):
        return _T('булава ') + {'left': _T('слева'), 'center': _T('по центру'), 'right': _T('справа')}.get(ab.rsplit('_', 1)[-1], '')
    if ab == 'simonStrike':
        return _T('удар по твоей линии')
    if pat.get('fx') in BS.ZONES:
        return BS.ZONES[pat['fx']]['ru']
    if ab in BS.ZONES:
        return BS.ZONES[ab]['ru']
    return BS.describe(pat)


# boss spawns: short names, and speeds measured in recordings (relative to the player; walls barely move)
SPAWN_RU = {'Philip Shield': _T('щит'), 'Grunt_Lance': _T('копейщик'), 'Troll_Buff': _T('тролль'), 'Troll_Sick': _T('тролль'),
            'Troll_Sidewalk': _T('тролль'), 'Grunt_Eater': _T('пожиратель'), 'Abomination': _T('мерзость'),
            'RollingJoan': _T('шар Жанны'), 'Cluny Wall': _T('стена'), 'Undertaker': _T('могильщик'), 'Grunt': _T('громила'),
            'Grunt_FireCharge': _T('огненный'), 'Bernard Cross': _T('крест')}
SPAWN_SPEED = {'Cluny Wall': 0.27, 'RollingJoan': 1.15, 'Undertaker': 2.8, 'Grunt_Lance': 4.8, 'Grunt_Eater': 5.6,
               'Philip Shield': 4.3}
SPAWN_Z = -5.0                      # spawns appear 5 m in front of the boss (+ the pattern's zOffset), measured
WALL_HALF = 3.51                    # Hugh's closing wall: size 6 = six lanes of 1.17 m


def spans(lanes):
    """[0,1,2,4] -> [(0,2),(4,4)]"""
    out = []
    for s in sorted(lanes):
        if out and s == out[-1][1] + 1:
            out[-1] = (out[-1][0], s)
        else:
            out.append((s, s))
    return out


def boss_sequence_text(info, horizon=6.0):
    """'булава слева через 1.2 → справа 1.9' for the next attacks."""
    parts = []
    for pat, start in info.get('upcoming') or []:
        if start > horizon:
            break
        if pat['ability'] != 'none':
            side = pat['ability'].rsplit('_', 1)[-1] if pat['ability'].startswith('philipstrike') else ''
            name = {'left': _T('слева'), 'center': _T('центр'), 'right': _T('справа')}.get(side, BS.describe(pat))
            parts.append('%s %.1f' % (name, start))
    return ' → '.join(parts[:4])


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
        self.rec = RC.Recorder()
        self.boss = None
        self.abil = {int(k): v for k, v in self.cat.enums['BossAbility'].items()}
        self.boss_names = {n for n, hp in self.cat.enemies.items() if hp and hp[0] >= 10000} | {'Bernard Cross'}
        self.gate_cache = {}
        self.priest_cache = {}
        self.sim_t, self.sim_last = 0.0, None
        self.planner, self.plan_future, self.plan_sent, self.plan_ms = None, None, 0.0, 0.0
        self.detail = False            # minimal overlay by default; the helper window toggles details
        self.hold = {}                 # advice hysteresis state
        self.boss_learned = {}         # ability -> real damage seen this session
        self.secrets = []              # [(label, color, obj)] found by a background heap scan
        self.secret_scan = None        # thread
        self.secret_scene = None
        self.boss_name = None          # boss seen on screen (the run journal reads it)
        self.opts = dict(DEFAULT_OPTS)  # feature switches (the helper's Settings tab fills them)
        self.key_down = False          # in-game hotkey (F7) shows / hides the overlay
        self.tick()

    def opt(self, name):
        return self.opts.get(name, DEFAULT_OPTS.get(name, True))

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
        return (tuple(ids), ctx.get('gold'), ctx.get('marks'), ctx.get('stage'))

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
            pass
        try:
            self.frame_once()
        except Exception as ex:  # game restarting etc.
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
                self.ov.draw([('text', 300, 20, _T('оверлей: %s') % ex, RED, 10)])
            except Exception:
                pass
        self.root.after(max(1, int(TICK_MS - (time.time() - started) * 1000)), self.tick)   # steady ~30 fps

    # ---------------------------------------------------------------- main loop
    def frame_once(self):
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
            self.boss = BS.BossTracker(self.lv.g, self.abil)
        now = time.time()
        if now - self.last_state_read > 0.25:
            self.state = self.lv.read()
            self.last_state_read = now
        st_ = self.state
        playing = st_.get('in_level') and st_.get('started') and st_.get('state') in ('play', 'boss', 'pause')
        want_rec = playing and self.opt('record')
        if want_rec and not self.rec.active:
            self.rec.start()
        elif not want_rec and self.rec.active:
            self.rec.stop()
        ids = [B.norm_id(i) for i in st_.get('items') or [] if i]
        ctx = dict(gold=st_.get('gold', 0), marks=st_.get('marks', 0) or 0, stage=st_.get('stage', 0) or 0,
                   teeth=st_.get('teeth', 0) or 0)
        if st_.get('state') == 'pause' and st_.get('in_level'):
            self.ov.show(False)                    # the pause menu sits on top of the corridor: keep it clean
            return
        if not playing:
            self._level_since = None                 # the next level starts its own clock
            shapes = self.catacombs_shapes(ids, ctx, r[2], r[3])
            self.ov.show(bool(shapes))
            if shapes:
                self.ov.draw(shapes)
            return
        fr = self.scene.read()
        if not fr:
            self.ov.show(False)
            return
        self.ov.show(True)
        self.boss_name = next((e['name'] for e in fr['enemies'] if e.get('boss')), None)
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
        bossinfo, bossdbg = self.read_boss()
        danger = boss_lanes(bossinfo, px=fr['player'][0]) if bossinfo else None
        self.last_px = fr['player'][0]
        if bossinfo:
            try:
                self.learn_boss_damage(bossinfo, fr['player'][0], st_.get('hp') or 0)
            except Exception:
                pass
        gate, gate_rows, _ = self.gate_advice(fr, ids, ctx, st_.get('segment') or 0)
        self.rate_enemies(fr, ids, ctx)
        hazards = list(fr.get('hazards') or []) + self.boss_hazards(fr, bossinfo, danger, hp_now, st['hp'])
        spawns = self.predicted_spawns(fr, bossinfo, ctx['stage'])
        fr['spawns'] = spawns
        px, pz = fr['player'][0], fr['player'][2]
        self.plan(fr['enemies'] + fr.get('spawns', []), hazards, st, hp_now, px, pz)
        best, res = self.sim_last
        best = SIM.stabilize(self.hold, best, res, time.time())
        here = min(res, key=lambda r_: abs(r_['x'] - px))
        lanes = [min(res, key=lambda r_: abs(r_['x'] - lx)) for lx in LANES]
        guides = self.guide_shapes(fr, r[2], r[3], hp_now, st['armor'],
                                   boss_fight=bool(bossinfo) or st_.get('state') == 'boss')
        if self.detail:
            shapes = self.level_shapes2(fr, best, here, lanes, hazards, st, hp_now, r[2], r[3])
        else:
            shapes = self.minimal_shapes(fr, best, here, hazards, st, hp_now, bossinfo, danger, r[2], r[3])
        shapes = guides + shapes                 # guides go underneath the advice
        if self.opt('hitbox') and self.ring_ready(st_):
            shapes += self.player_shapes(fr, hp_now, st['hp'], r[2], r[3])
        if self.gate_mark_wanted(st_, epi_left, gate):
            shapes += self.gate_shapes(fr, gate, gate_rows, r[2], r[3])
        if bossinfo and self.detail and self.opt('boss'):
            shapes += self.boss_shapes(fr, bossinfo, danger, r[2], r[3])
        self.ov.draw(shapes)
        lane_rows = [dict(loss=l.get('net', l['loss']), lethal=l['lethal']) for l in lanes]
        self.rec.frame(st_, fr, lane_rows, bossinfo, st, r,
                       extra=dict(boss_dbg=bossdbg, bl=fr['bl_stacks'], best_x=round(best['x'], 2),
                                  lethal_here=int(here['lethal']),
                                  hazards=[[h_['label'], round(h_['x0'], 1), round(h_['x1'], 1)] for h_ in hazards][:12],
                                  why=SIM.explain(best, here),
                                  fx=getattr(self.scene, 'fx_seen', None) or None))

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

    def boss_hazards(self, fr, info, danger, hp_now, hp_max=None):
        """Boss attacks for the simulation. They HURT but do not one-shot (taking a strike that leaves you alive
        beats running into a shield): damage = BOSS_HIT share of max HP."""
        if not info:
            return []
        pz, px = fr['player'][2], fr['player'][0]
        out = []
        stage = self.scene.stage if self.scene else 0
        for ev in boss_events(info, px):
            if ev.get('zone'):
                z = BS.ZONES[ev['zone']]
                dps = BS.zone_dps(ev['zone'], stage)
                if ev['zone'] == 'slothBlackHole':
                    dps = 0.1 * max(hp_max or 0, hp_now)      # no damage, but it pulls you: keep away a little
                for s in ev['lanes']:
                    out.append(dict(kind='zone', x0=LANES[s] - z['half'], x1=LANES[s] + z['half'],
                                    z0=pz - 2 if z['lane'] else pz - z['half'], z1=pz + 40 if z['lane'] else pz + z['half'],
                                    start=ev['at'], end=ev['at'] + ev['dur'], dps=dps, label=ev['name'],
                                    ability=ev['ability']))
                continue
            dmg = BS.strike_damage(ev['ability'], stage, self.boss_learned)
            for s in ev['lanes']:
                out.append(dict(kind='strike', x0=LANES[s] - 0.6, x1=LANES[s] + 0.6, z0=pz - 2, z1=pz + 2,
                                at=max(0.05, ev['at']), damage=dmg, label=ev['name'], ability=ev['ability']))
        # Hugh's closing walls: everything outside their inner edges (and where the edges will be soon)
        for e in fr['enemies']:
            if e['name'] == 'Cluny Closing Wall' and abs(e['pos'][0]) > 0.5:
                edge = abs(e['pos'][0]) - WALL_HALF - 0.26          # 1 s ahead at 0.26 m/s
                sgn = 1 if e['pos'][0] > 0 else -1
                x0, x1 = (edge, 9.0) if sgn > 0 else (-9.0, -edge)
                out.append(dict(kind='zone', x0=x0, x1=x1, z0=pz - 2, z1=pz + 2, dps=max(hp_now, 1000), start=0,
                                label=_T('стена')))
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

    def learn_boss_damage(self, info, px, hp_now):
        """When HP drops right as a predicted strike lands on your lane, remember the real damage of that ability."""
        prev = getattr(self, 'boss_prev', None)
        self.boss_prev = (time.time(), hp_now, [(ev['ability'], ev['at'], ev['lanes']) for ev in boss_events(info, px)])
        if not prev:
            return
        t0, hp0, evs = prev
        drop = hp0 - hp_now
        if drop <= 0.03 * max(hp0, 1):
            return
        dt = time.time() - t0
        for ab, at, lanes in evs:
            if abs(at - dt) < 0.35 and lane_of(px) in lanes:
                self.boss_learned[BS.ability_key(ab)] = drop
                break

    def predicted_spawns(self, fr, info, stage):
        """Enemies the boss WILL spawn (spawn waves in the known pattern sequence): virtual enemies placed so that
        they reach you when the real ones will. Shields are two lanes wide (size 2: between slot and slot+1)."""
        if not info:
            return []
        boss = next((e for e in fr['enemies'] if e['boss'] and 'Wall' not in e['name']), None)
        if not boss:
            return []
        z_sp = boss['pos'][2] + SPAWN_Z
        speeds = {}
        for e in fr['enemies']:
            if e['vz'] is not None and e['vz'] < -0.1 and not e['boss']:
                speeds.setdefault(e['name'], []).append(-e['vz'])
        waves = [(pat, -el) for pat, el, _ in info.get('runs') or []]
        waves += list(info.get('upcoming') or [])
        out = []
        for pat, start in waves:
            name = pat.get('opponent')
            if pat['ability'] != 'none' or not name or start > 6.0:
                continue
            tab = self.cat.enemies.get(name) or [400]
            hp = tab[min(stage, len(tab) - 1)]
            ex = self.scene.extra_by_name(name) if self.scene else (0.0, 1)
            size = ex[1] or 1
            obs = sorted(speeds.get(name, []))
            v = obs[len(obs) // 2] if obs else SPAWN_SPEED.get(name, 4.3 if size > 1 else 6.0)
            for i, s in enumerate(pat['slots']):
                if not 0 <= s < len(LANES):
                    continue
                x = (LANES[s] + LANES[min(s + 1, len(LANES) - 1)]) / 2 if size > 1 else LANES[s]
                for k in range(max(1, pat['launch'])):
                    t_sp = start + i * pat['dbs'] + k * pat['dls']
                    if t_sp < 0:
                        continue                          # already spawned: it is a real enemy now
                    out.append(dict(ptr=('spawn', name, i, k, round(start, 1)), name=name,
                                    pos=(x, 0, z_sp + (pat.get('z') or 0.0) + v * t_sp), hp=hp, maxhp=hp, slot=s, vz=-v, boss=False,
                                    cls='', money=0.0, size=size, item=None, troll=False, blocks=False,
                                    value=0.0, urgent=None, virtual=True, t_spawn=t_sp))
        return out

    def minimal_shapes(self, fr, best, here, hazards, st, hp_now, bossinfo, danger, w, h):
        """Calm overlay: one place to stand, key targets, hazards and (on bosses) only the real attacks."""
        P = self.projector(fr, w, h)
        out = []
        px, pz = fr['player'][0], fr['player'][2]
        # boss: the next strike as a filled zone with ONE big countdown, the one after as an outline,
        # and a single clear instruction at the player
        hot = {}
        boss_cmd = None
        events = boss_events(bossinfo, px) if bossinfo else []
        if bossinfo and self.opt('boss'):
            nxt_ev = events[0] if events else None
            if nxt_ev:
                for s in nxt_ev['lanes']:
                    hot[s] = (nxt_ev['at'], nxt_ev['name'])
                col = RED if nxt_ev['at'] < 1.5 else YEL
                half = BS.ZONES[nxt_ev['zone']]['half'] if nxt_ev.get('zone') else 0.58
                for lo, hi in spans(nxt_ev['lanes']):
                    out += self.zone(P, LANES[lo] - half, LANES[hi] + half, pz - 0.6, pz + 9, col, fill=True)
                    c = P(((LANES[lo] + LANES[hi]) / 2, 0, pz + 3.5))
                    if c:
                        out.append(('text', c[0], c[1], '%.1f' % nxt_ev['at'], WHITE, 30))
                # the next strikes of the sequence: outlines with their own (smaller) timers
                for ev in events[1:3]:
                    if ev['at'] - nxt_ev['at'] > 2.5:
                        break
                    for lo, hi in spans(ev['lanes']):
                        out += self.zone(P, LANES[lo] - 0.58, LANES[hi] + 0.58, pz - 0.6, pz + 9, YEL, fill=False)
                        c = P(((LANES[lo] + LANES[hi]) / 2, 0, pz + 7.0))
                        if c:
                            out.append(('text', c[0], c[1], '%.1f' % ev['at'], YEL, 15))
                # header: the whole coming sequence, e.g. "БУЛАВА СЛЕВА 0.2 → по центру 0.7 → справа 1.5"
                head = '%s %.1f' % (nxt_ev['name'].upper(), nxt_ev['at'])
                prev_kind = nxt_ev['name'].split(' ')[0]
                for ev in events[1:3]:
                    if ev['at'] - nxt_ev['at'] > 3.0:
                        break
                    nm = ev['name']
                    if nm.split(' ')[0] == prev_kind and ' ' in nm:
                        nm = nm.split(' ', 1)[1]                 # "булава справа" -> "справа"
                    head += '  →  %s %.1f' % (nm, ev['at'])
                out.append(('text', w / 2, 70, head, col, 20))
            if not nxt_ev:
                hint = None
                for pat, start in bossinfo.get('upcoming') or []:
                    if start > 4.0:
                        break
                    if pat['ability'] == 'joanVomit':
                        hint = _T('рвота через %.1f с — лужи появятся на случайных линиях') % start
                    elif pat['ability'] == 'hughCloseWalls':
                        hint = _T('стены начнут сжиматься через %.1f с — держись ближе к центру') % start
                    if hint:
                        break
                if hint:
                    out.append(('text', w / 2, 70, hint, YEL, 16))
            # the ONE instruction comes from the simulation: it sees shields, spawns and strikes together
            # going INTO a lane that is struck before you can get there: say it is after that strike
            after_txt = ''
            if events and abs(best['x'] - px) > 0.35:
                travel = SIM.REACTION + abs(best['x'] - px) / max(st.get('speed', 4.0), 1.0)
                first = events[0]
                if lane_of(best['x']) in first['lanes'] and first['at'] < travel + 0.2:
                    after_txt = _T(' после удара')
            if here['lethal']:
                arrow = '◀◀' if best['x'] < px else '▶▶'
                boss_cmd = (_T('%s УЙДИ %s%s') % (arrow, _T('ВЛЕВО') if best['x'] < px else _T('ВПРАВО'), after_txt.upper()), RED)
            elif abs(best['x'] - px) > 0.35:
                arrow = '◀' if best['x'] < px else '▶'
                boss_cmd = (_T('%s сюда%s %s') % (arrow, after_txt, arrow), YEL)
            else:
                boss_cmd = (_T('✓ стой тут'), GREEN)
            # upcoming shields: outline where they will come out, with seconds
            shown = set()
            for sp in sorted(fr.get('spawns', []), key=lambda s: s['t_spawn']):
                big = sp['size'] > 1 or sp['hp'] - st['armor'] >= 0.25 * hp_now
                key = (sp['name'], round(sp['pos'][0], 1))
                if sp['t_spawn'] >= 3.0 or not big or key in shown:
                    continue
                shown.add(key)                               # one label per lane, the nearest in time
                half = SIM.ENEMY_HALF * sp['size']
                out += self.zone(P, sp['pos'][0] - half, sp['pos'][0] + half, pz + 6, pz + 9, '#c070ff', fill=False)
                c = P((sp['pos'][0], 0, pz + 7.5))
                if c:
                    out.append(('text', c[0], c[1], '%s %.1f' % (SPAWN_RU.get(sp['name'], sp['name']), sp['t_spawn']),
                                '#c070ff', 13))
            for e in fr['enemies']:                          # Hugh's closing walls: where their inner edge is
                if e['name'] == 'Cluny Closing Wall' and abs(e['pos'][0]) > 0.5:
                    edge = (abs(e['pos'][0]) - WALL_HALF) * (1 if e['pos'][0] > 0 else -1)
                    a_, b_ = P((edge, 0, pz - 0.5)), P((edge, 0, pz + 9))
                    if a_ and b_:
                        out.append(('line', a_[0], a_[1], b_[0], b_[1], RED, 4))
                        out.append(('text', b_[0], b_[1] - 14, _T('стена'), RED, 12))
        if boss_cmd and self.opt('advice'):
            out.append(('text', w / 2, h * 0.80, boss_cmd[0], boss_cmd[1], 24 if boss_cmd[1] == RED else 16))
        mult = getattr(self, 'mult', None)
        if mult and mult[2] > 0 and self.opt('epiphany'):
            out.append(('text', w / 2, 100, _T('ПРОЗРЕНИЕ: скорострельность ×%.1f ещё %.0f с') % (mult[3], mult[2]),
                        '#ffd84a', 15))
        # hazards: outline only (fire on the floor; telegraphed strikes with seconds)
        for hz in (hazards if self.opt('hazards') else []):
            if hz.get('ability') or hz.get('label') == _T('стена'):
                continue                                         # boss attacks / walls are drawn above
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

    def level_shapes2(self, fr, best, here, lanes, hazards, st, hp_now, w, h):
        P = self.projector(fr, w, h)
        out = []
        px, pz = fr['player'][0], fr['player'][2]
        verdict = best['verdict']
        # body kills: decided from current HP, regen, what the chosen spot will cost and the next big hit
        budget_fn, budget, budget_why = SIM.tank_budget(hp_now, st, best, hazards)
        res_all = self.sim_last[1] if self.sim_last else []
        group = SIM.body_group(best, res_all, budget_fn, hp_now, px,
                               enemies_by_ptr={e['ptr']: e for e in fr['enemies']})
        key_ptrs = {e['ptr'] for e in fr['enemies'] if SIM.is_key(e)}
        if group and not set(group['ptrs']) & key_ptrs:
            group = None                                   # body groups only matter for key targets
        group_ptrs = (set(group['ptrs']) & key_ptrs) if group else set()
        for e in fr['enemies']:
            x, y, z = e['pos']
            if z < pz - 0.5 or z > pz + 40:
                continue
            base, top = P((x, y, z)), P((x, y + 1.1, z))
            if not base or not top:
                continue
            hh = max(8, base[1] - top[1])
            ww = hh * 0.6 * e.get('size', 1)
            v = verdict.get(e['ptr'])
            col, label = None, None
            if v and not e['boss']:
                if v[0] in ('kill', 'blast'):
                    col = GREEN if v[0] == 'kill' else YEL
                elif len(v) > 2 and v[2] > 3.0 or not SIM.is_key(e):
                    col, label = None, None                 # far ahead, or an ordinary enemy: no body hint
                elif v[1] < 1:
                    col, label = CYAN, _T('телом')              # armor eats the whole hit
                elif v[1] <= max(budget, 0.0):
                    col, label = CYAN, _T('телом −%d') % v[1]   # affordable now
                else:
                    col, label = RED, ('−%d' % v[1]) if v[1] < hp_now else _T('✖ смерть')
            elif e['ptr'] in group_ptrs and not e['boss']:
                col, label = CYAN, _T('забрать телом')
            if e['name'] in SPECIAL or e.get('item'):
                pass                                    # key targets get the chevron (guide_shapes)
            elif col:
                out.append(('rect', base[0] - ww / 2, top[1], base[0] + ww / 2, base[1], col, 2))
            if label:
                out.append(('text', base[0], top[1] - 10, label, col, 10))
            if e.get('troll'):
                out += self.circle(P, x, z, SIM.TROLL_RADIUS, YEL, 2)
                n = sum(1 for o in fr['enemies'] if o is not e and
                        (o['pos'][0] - x) ** 2 + (o['pos'][2] - z) ** 2 <= SIM.TROLL_RADIUS ** 2)
                good = sum(1 for o in fr['enemies'] if o is not e and (o['name'] in SPECIAL or o.get('item')) and
                           (o['pos'][0] - x) ** 2 + (o['pos'][2] - z) ** 2 <= SIM.TROLL_RADIUS ** 2)
                out.append(('text', base[0], top[1] - 26, _T('взрыв: %d врагов%s') % (n, _T(', есть цели!') if good else ''),
                            YEL, 11))
        # hazards: fire on the floor, telegraphed strikes
        for hz in hazards:
            a, b = P((hz['x0'], 0, max(hz['z0'], pz - 1))), P((hz['x1'], 0, min(hz['z1'], pz + 25)))
            if a and b:
                col = '#ff7a00' if hz['kind'] == 'zone' else RED
                out.append(self.box(a, b, col, 3))
                tag = hz['label'] + ('' if hz['kind'] == 'zone' else ' %.1f' % hz.get('at', 0))
                out.append(('text', (a[0] + b[0]) / 2, min(a[1], b[1]) - 10, tag, col, 11))
        # bloodlust radius (an enemy dying inside starts a stack)
        if st['S'].get('bloodlustReloadSpeedMultiplier', 0) > 0 or st['S'].get('bloodlustDuration', 0) > 0:
            rng = 3.2
            inside = sum(1 for o in fr['enemies'] if (o['pos'][0] - px) ** 2 + (o['pos'][2] - pz) ** 2 <= rng ** 2)
            out += self.circle(P, px, pz, rng, '#ff3b30', 2)
            p = P((px - rng, 0, pz))
            if p:
                out.append(('text', p[0] - 10, p[1], _T('кровь: %d в круге · стаков %d') % (inside, fr['bl_stacks']),
                            '#ff3b30', 10))
        # detour plan: step aside, take the enemies there with the body, come back to keep shooting
        if best.get('back'):
            group = None
            ta, tb = P((best['x'] - 0.45, 0, pz)), P((best['x'] + 0.45, 0, pz + 0.8))
            ra, rb = P((best['back'][1] - 0.45, 0, pz)), P((best['back'][1] + 0.45, 0, pz + 0.8))
            if ta and tb:
                out.append(self.box(ta, tb, CYAN, 4))
                out.append(('text', (ta[0] + tb[0]) / 2, min(ta[1], tb[1]) - 14,
                            _T('1: сначала тут') if best.get('chain') else _T('телом: %d') % best.get('bodies', 0), CYAN, 13))
            if ra and rb:
                out.append(self.box(ra, rb, GREEN, 2))
                out.append(('text', (ra[0] + rb[0]) / 2, max(ra[1], rb[1]) + 16,
                            (_T('2: потом сюда через %.1f с') if best.get('chain') else _T('назад через %.1f с'))
                            % max(0.0, best['back'][0] - (time.time() - self.hold.get('since', time.time())))
                            if self.hold.get('back') else _T('2: потом сюда'), GREEN, 12))
        # best group to take with the body (one side, all of it)
        if group:
            ga, gb = P((group['x'] - 0.45, 0, pz)), P((group['x'] + 0.45, 0, pz + 0.8))
            if ga and gb:
                out.append(self.box(ga, gb, CYAN, 3))
                arrow = '▶' if group['x'] > px else '◀'
                out.append(('text', (ga[0] + gb[0]) / 2, max(ga[1], gb[1]) + 16,
                            _T('%s телом: %d шт, −%d ОЗ') % (arrow, group['n'], group['cost']), CYAN, 12))
        # advised spot + reason
        a, b = P((best['x'] - 0.45, 0, pz)), P((best['x'] + 0.45, 0, pz + 0.8))
        move = abs(best['x'] - px) > 0.3
        if best.get('back'):
            a = b = None                     # detour markers are drawn above
        if a and b:
            out.append(self.box(a, b, GREEN, 4 if move else 2))
            if move:
                out.append(('text', (a[0] + b[0]) / 2, min(a[1], b[1]) - 14, _T('СТОП'), GREEN, 14))
        why = SIM.explain(best, here) if move else _T('стой тут')
        if here['lethal']:
            arrow = '▶▶' if best['x'] > px else '◀◀'
            out.append(('text', w / 2, h * 0.36, _T('⚠ ЗДЕСЬ СМЕРТЬ (%s)') % ('; '.join(
                '%s' % ev[0] for ev in here['events'][:3]) or _T('урон')), RED, 22))
            out.append(('text', w / 2, h * 0.36 + 38, _T('%s  к зелёной рамке  %s') % (arrow, arrow), RED, 22))
        elif move:
            arrow = '▶' if best['x'] > px else '◀'
            out.append(('text', w / 2, h * 0.42, _T('%s сюда: %s %s') % (arrow, why, arrow), YEL, 15))
        out.append(('text', w / 2, h - 30, _T('ОЗ %d · броня %d · урон/с %.0f%s · %s') % (
            hp_now, st['armor'], st['damage'] * st['rate'] * st['shots'],
            _T(' · кровь %d%%') % (st['bl_uptime'] * 100) if st['bl_uptime'] else '', why), WHITE, 11))
        out.append(('text', w / 2, h - 12, _T('на тело можно потратить: %s   (%s)') % (
            (_T('%d ОЗ') % budget) if budget > 0 else _T('нельзя'), budget_why), CYAN if budget > 0 else RED, 9))
        return out

    def read_boss(self):
        """BossSpawner = MainManager.currentBossImpSpawner, or OpponentBehavior_Boss.impSpawner as a fallback."""
        g = self.lv.g
        if not self.state.get('boss'):
            return None, None
        mm = self.lv.singleton('MainManager')
        dbg = {}
        spawner = g.ptr(mm, 'MainManager', 'currentBossImpSpawner') if mm else 0
        dbg['mm_spawner'] = hex(spawner)
        if not spawner:
            boss = g.ptr(mm, 'MainManager', 'currentBoss') if mm else 0
            cls = g.learn(boss) if boss else None
            dbg['boss_cls'] = cls
            if cls and cls.startswith('OpponentBehavior_Boss'):
                spawner = g.ptr(boss, 'OpponentBehavior_Boss', 'impSpawner')
                dbg['boss_spawner'] = hex(spawner)
        if not spawner:
            return None, dbg
        dbg['spawner_cls'] = g.learn(spawner)
        info = self.boss.read(spawner, px=getattr(self, 'last_px', None))
        if info is None:
            cfg = g.ptr(spawner, 'BossSpawner', 'patternConfig')
            dbg['cfg'] = hex(cfg)
            dbg['cfg_cls'] = g.learn(cfg) if cfg else None
        else:
            dbg['ok'] = True
        return info, dbg

    # ---------------------------------------------------------------- gates
    def gate_advice(self, fr, ids, ctx, seg):
        pz = fr['player'][2]
        ahead = [x for x in fr['gates'] if x['pos'] and x['pos'][2] > pz and x['left'] and x['right']]
        if not ahead:
            return None, None, None
        ahead.sort(key=lambda x: x['pos'][2])
        gate = ahead[0]
        nxt = [ahead[1]['left'], ahead[1]['right']] if len(ahead) > 1 else None
        key = (gate['left'], gate['right'], tuple(nxt or ()), tuple(sorted(Counter(ids).items())), ctx['stage'])
        if key not in self.gate_cache:
            self.gate_cache = {key: B.gate_choice(self.cat, ids, ctx, [gate['left'], gate['right']], segment=seg,
                                                  next_options=nxt)}
        rows = self.gate_cache[key]
        best = rows[0]['id'] if rows and rows[0].get('value') is not None else None
        bonus = {}
        if best and gate['left'] != gate['right'] and gate['pos'][2] - pz < 14:
            lanes = (0, 1, 2) if best == gate['left'] else (3, 4, 5)
            for li in lanes:
                bonus[li] = 3.0                      # pull the lane choice toward the better half of the gate
        return gate, rows, bonus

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
                out.append(('text', c[0], c[1] + 34, _T('МАЛО ОЗ') + ' %d%%' % round(frac * 100), col, 16))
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
        return [('badge', px_, py_, 13, GREEN, '✔')]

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

    def boss_shapes(self, fr, info, danger, w, h):
        P = self.projector(fr, w, h)
        out = []
        pz = fr['player'][2]
        for s, (at, label) in (danger or {}).items():
            if not 0 <= s < len(LANES):
                continue
            x = LANES[s]
            col = RED if at < 1.5 else YEL
            a = P((x, 0, pz - 0.5))
            for dx in (-0.45, 0.45):          # two rails marking the lane
                a2, b2 = P((x + dx, 0, pz - 0.5)), P((x + dx, 0, pz + 10))
                if a2 and b2:
                    out.append(('line', a2[0], a2[1], b2[0], b2[1], col, 4))
            if a:
                out.append(('text', a[0], a[1] - 30, '%.1f' % at, col, 16))
        nxt = info['next']
        head = _T('Босс: %s через %.1f с') % (BS.describe(nxt), info['eta'])
        if not info['valid']:
            head += ' (?)'
        out.append(('text', w / 2, 70, head, YEL if info['eta'] > 1.5 else RED, 16))
        return out

    # ---------------------------------------------------------------- catacombs
    def catacombs_shapes(self, ids, ctx, w, h):
        g = self.lv.g
        rc = self.state.get('rune_choice') or {}
        if self.state.get('state') == 'choosePermanentRune' and rc.get('items') and not rc.get('picked'):
            if not self.opt('runes') or not self.rune_picker_ready(rc):
                return []
            opts = [B.norm_id(i) for i in rc['items'] if i]
            rows = self.memo('rune_pick', (self.build_key(ids, ctx), tuple(opts)), lambda: B.choose(
                self.cat, ids, dict(ctx, stage=ctx['stage'] + 1), opts))      # it is for the NEXT floor
            return self.rune_picker_labels(rows, w, h)
        cm = self.lv.singleton('CatacombsManager')
        if not cm:
            self.secrets, self.secret_scene = [], None
            return []
        cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager')
        cls = g.learn(cur) if cur else None
        out, here_offers = [], None
        if cls == 'CatacombsInteractionManager_Shop':
            here_offers = [B.norm_id(g.mstr(g.ptr(c, 'ItemConfig', 'ItemId'))) for c in
                           g.list_ptrs(g.ptr(cur, 'CatacombsInteractionManager_Shop', 'currentOfferings')) if c
                           and (g.learn(c) or True)]
            if self.opt('shop'):
                out += self.shop_shapes(cur, ids, ctx, w, h)
        elif cls == 'CatacombsInteractionManager_BanWall' and self.opt('runes'):
            out += self.banwall_shapes(cur, ids, ctx, w, h)
        if self.opt('secrets'):
            out += self.secret_shapes(w, h)
        lines = self.route_lines(ids, ctx, here_offers) if self.opt('route') else []
        y = max(170, int(h * 0.27))                   # below the game's level / gold / dice HUD (scales with height)
        panel = []
        for text, col, size in lines:
            panel.append(('textl', 20, y, text, col, size))
            y += size + 10
        return panel + self.declutter(out, [self.text_box(t) for t in panel])

    def shop_shapes(self, cur, ids, ctx, w, h):
        """Shop room: marks on the shelves and, while the merchant still wants gems, the list of gems to hand over."""
        out = self.shop_object_shapes(cur, ids, ctx, w, h)
        left, _ = self.gems_still_needed(cur, ids)
        if left > 0:
            picks = self.memo('gems', (self.build_key(ids, ctx), left), lambda: B.gems_to_give(self.cat, ids, ctx, left))
            out += self.gem_list_shapes(picks, left, w, h)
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

        The total comes from the shop's config (ShopConfig.requireGemsToMakeOffers, 5 when unreadable). The game's
        requirementCount is the number handed over so far (logs/shop_debug.txt: 0 on arrival, 1 after one gem, 5 once
        the offers show). What you gave is the largest of three readings: that counter, the game's list of handed-over
        gems (type unverified) and the drop in your gem total since the first look at this shop. The baseline is kept
        for the whole visit and starts over only for another shop or after you gained gems."""
        g = self.lv.g
        cfg = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopConfig')
        total = (g.num(cfg, 'ShopConfig', 'requireGemsToMakeOffers') if cfg else None) or GEMS_REQUIRED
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

    def route_lines(self, ids, ctx, here_offers):
        """Catacomb route from the current room (map from the game files, keys from the save) and spend / save."""
        g = self.lv.g
        sf = g.q(g.static('Data', 'saveFile'))
        if not sf:
            return []
        g.learn(sf)
        visited = g.list_str(g.ptr(sf, 'SaveFile', 'visitedCatacombRooms')) or []
        keys = set()
        for f in ('obtainedUniqueObjects', 'usedUniqueObjects'):
            try:
                keys |= set(g.list_i32(g.ptr(sf, 'SaveFile', f)) or [])
            except Exception:
                pass
        room = B.current_room(self.cat, ctx.get('stage') or 1, visited)
        key = (room, frozenset(keys), self.build_key(ids, ctx), tuple(here_offers or ()))
        return self.memo('route', key, lambda: self.route_text(ids, ctx, room, keys, here_offers))

    def route_text(self, ids, ctx, room, keys, here_offers):
        paths, verdict = B.catacomb_plan(self.cat, ids, ctx, room, keys, here_offers)
        if not paths:
            return []
        out = [(_T('Маршрут из %s:') % B.room_ru(self.cat, room), YEL, 12)]
        out += [('  ' + txt, WHITE, 11) for txt, open_ in paths if open_][:3]        # open ways only
        if verdict:
            out.append((verdict[0], GREEN if verdict[1] is None else CYAN, 11))
            if verdict[1] and verdict[1]['top']:
                out.append((_T('  там: ') + ', '.join('%s %+.0f' % (r['name'], r['delta']) for r in verdict[1]['top']),
                            CYAN, 10))
        return out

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
        g = self.lv.g
        rc = self.lv.singleton('PermanentRuneChoiceManager')
        cm = self.lv.singleton('CameraMovement')
        cam = g.ptr(cm, 'CameraMovement', 'camera') if cm else 0
        if not rc or not cam:
            return []
        ids_ = [B.norm_id(i) for i in g.list_str(g.ptr(rc, 'PermanentRuneChoiceManager', 'itemIDs'))]
        pickers = self.obj_array(g.ptr(rc, 'PermanentRuneChoiceManager', 'pickerDisplays'))
        by = {r['id']: (i, r) for i, r in enumerate(rows)}
        out = []
        for iid, obj in zip(ids_, pickers):
            if not obj or iid not in by:
                continue
            i, r = by[iid]
            if i == 0:                                       # only the best rune: its name with a star
                out += self.obj_label(obj, '★ ' + r['name'], GREEN, 16, w, h, cam=cam, dy=0.8)
        return out

    def gem_list_shapes(self, picks, left, w, h):
        """The gems to hand over, as one list at a fixed spot: a header and one line per gem type ('3 × Armor gem').
        It shrinks as gems go over and is gone when the merchant has enough."""
        if not picks:
            return []
        out = [('text', w / 2, h * 0.17, '★ ' + _T('отдать камней: %d') % left, GREEN, 22)]
        for k, (gem, n) in enumerate(picks):
            out.append(('text', w / 2, h * 0.17 + 40 * (k + 1), '%d × %s' % (n, self.cat.name(gem)), WHITE, 18))
        return out

    def rune_verdict(self, iid, ids, ctx):
        """(text, colour) for one revealed rune: favor it, ban it, or keep it as it is."""
        name = self.cat.name(iid)
        try:
            unlocked, banned, _ = self.rune_pool_state()
            adv, base = B.ban_advice(self.cat, ids, ctx, unlocked, banned, candidates=[iid])
            delta = (B.rune_plan(self.cat, ids, ctx, pool=[iid])[0]['delta'] or 0)
            gain = adv[0]['ban_gain'] if adv else 0.0
            if delta >= base:
                return '★ ' + _T('предпочесть: %s') % name, GREEN
            if gain > 1 and delta < base * 0.6:
                return '✖ ' + _T('запретить: %s') % name, RED
        except Exception:
            pass
        return '= ' + _T('оставить: %s') % name, WHITE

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
            line = 'shown=%s displays=%s requirement=%s of %s listed=%s gems=%d(start %s)' % (
                self._shop_offers_shown, rows, g.num(cur, 'CatacombsInteractionManager_Shop', 'requirementCount'),
                g.num(cfg, 'ShopConfig', 'requireGemsToMakeOffers') if cfg else None,
                self.gems_handed_over(cur), gems_total, base.get('total'))
            if line != getattr(self, '_shop_dbg', None):
                self._shop_dbg = line
                with open(os.path.join(B.ROOT, 'logs', 'shop_debug.txt'), 'a', encoding='utf-8') as f:
                    f.write(time.strftime('%H:%M:%S ') + line + '\n')
        except Exception:
            pass

    def reroll_value(self, cur, ids, ctx):
        """Expected best score gain of a fresh shop: the best of `offeringAmount` items drawn from the shop's pool
        (only items you can afford count). Cached while the build and the purse stay the same."""
        key = (cur, tuple(ids), ctx.get('gold'), ctx.get('marks'))
        if getattr(self, '_rr_key', None) == key:
            return self._rr_val
        g = self.lv.g
        val = None
        try:
            cfg = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopConfig')
            g.learn(cfg)
            pool = [B.norm_id(g.mstr(g.ptr(c, 'ItemConfig', 'ItemId'))) for c in
                    g.list_ptrs(g.ptr(cfg, 'ShopConfig', 'offeredItems')) if c and (g.learn(c) or True)]
            k = max(1, g.num(cfg, 'ShopConfig', 'offeringAmount') or 3)
            pool = [i for i in pool if i in self.cat.items]
            rows = B.rank_shop(self.cat, ids, ctx, pool) if pool else []
            vals = sorted((max(r['delta'], 0.0) if r['affordable'] else 0.0 for r in rows), reverse=True)
            n = len(vals)
            if n and k <= n:
                tot = math.comb(n, k)
                val = sum(v * math.comb(n - 1 - i, k - 1) for i, v in enumerate(vals)) / tot
        except Exception:
            val = None
        self._rr_key, self._rr_val = key, val
        return val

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
        """Vendor deal 'pay gold, then favor or ban a rune': once a page shows its rune, one line at a fixed spot
        says favor / ban / keep (nothing for runes already banned or favored)."""
        g = self.lv.g
        out = []
        unlocked, banned, favored = self.rune_pool_state()
        done = set(banned) | set(favored)
        for page in self.obj_array(g.ptr(deal, kind, 'banPages')):
            pc = (g.learn(page) or 'BanPage') if page else None
            cfg = g.ptr(page, pc, 'currentConfig') if pc else 0
            if not cfg:
                continue
            g.learn(cfg)
            iid = B.norm_id(g.mstr(g.ptr(cfg, 'ItemConfig', 'ItemId')))
            if not iid or iid not in self.cat.items or iid in done:
                continue
            txt, col = self.memo('rune_verdict_' + iid, self.build_key(ids, ctx),
                                 lambda iid=iid: self.rune_verdict(iid, ids, ctx))
            out.append(('text', w / 2, h * 0.17 + 28 * len(out), txt, col, 22))
        return out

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
        items = [(d, i) for d, i in items if i not in bought]
        top = self.best_buy(ids, ctx, items)
        out = []
        for d, iid in items:
            if self.cat.items[iid]['typeName'] == 'rune' and self.opt('runes'):
                txt, col = self.memo('rune_verdict_' + iid, self.build_key(ids, ctx),
                                     lambda iid=iid: self.rune_verdict(iid, ids, ctx))
                out += self.obj_label(d, txt, col, 16, w, h, dy=0.9)
            elif top and iid == top['id']:
                # the displays' own positions do not sit on the items: one line at a fixed spot says which one
                out.append(('text', w / 2, h * 0.17, '★ ' + self.cat.name(iid) + self.shelf_hint(items, d, w, h), GREEN, 22))
        if items or bought:
            out += self.shop_advice_line(cur, ids, ctx, top, w, h)
        return out

    def shelf_hint(self, items, d, w, h):
        """' ↘ bottom right' ...: where the display `d` is on screen relative to the other shelf displays."""
        try:
            pts = [self.obj_screen(o, w, h) for o, _ in items]
            word = shelf_place(pts, [o for o, _ in items].index(d))
        except Exception:
            return ''
        return '  ' + word if word else ''

    def best_buy(self, ids, ctx, items):
        """Rating row of the best affordable item with a positive gain, or None."""
        if not items:
            return None
        offer_ids = tuple(i for _, i in items)
        rows = self.memo('shop_rows', (self.build_key(ids, ctx), offer_ids), lambda: {
            r['id']: r for r in B.rank_shop(self.cat, ids, ctx, list(offer_ids))})
        top = max(rows.values(), key=lambda r: (r['affordable'], r['per1000'] or -1e9))
        return top if top['affordable'] and top['delta'] > 0 else None

    def shop_advice_line(self, cur, ids, ctx, top, w, h):
        """Top-of-screen line: reroll when a fresh shop is expected to beat the best offer clearly, skip when nothing
        is worth buying, nothing when there is a starred item."""
        exp = self.reroll_value(cur, ids, ctx) if (self.state.get('rerolls') or 0) > 0 else None
        best_here = top['delta'] if top else 0.0
        if exp is not None and exp > max(best_here * 1.3, best_here + 3, 3):
            return [('text', w / 2, h * 0.11, _T('↻ Перебросить: новый магазин даёт в среднем %+.0f (здесь %+.0f)')
                     % (exp, best_here), YEL, 18)]
        if not top:
            return [('text', w / 2, h * 0.11, _T('✖ Здесь брать нечего: пропусти'), RED, 18)]
        return []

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
                out += self.obj_label(cup, '★ ' + CUP_RU.get(gid, str(gid)), GREEN, 16, w, h, dy=0.6)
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
        return [('text', w / 2, h * 0.17, _T('✖ сделка не стоит того'), RED, 18)]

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
        found = [(p, i) for p, i in found if i not in done]      # (pages are all covered once `found` runs empty)
        pool = [i for _, i in found]
        if getattr(self, '_ban_room', (None,))[0] != cur:         # a new visit: remember how many bans there were
            self._ban_room = (cur, len(banned))
        can_ban = len(banned) <= self._ban_room[1]                 # one ban per visit: after it, no second suggestion
        verdict = self.memo('banwall', (self.build_key(ids, ctx), tuple(pool), tuple(banned), tuple(favored),
                                        len(unlocked), can_ban),
                            lambda: self.banwall_verdict(ids, ctx, pool, unlocked, banned, can_ban))
        if not verdict:                                  # nothing left to favor and no ban worth making
            return [('text', w / 2, h * 0.17, '✔ ' + _T('всё готово: выходите'), GREEN, 20)]
        out = []
        for p, iid in found:                             # marks above the pages in the world
            if iid in verdict:
                text, col = verdict[iid]
                out += self.obj_label(p, text, col, 16, w, h, dy=1.0)
        # the recommended actions in words, always in the same place: favor this, ban that (or skip the ban)
        favor = next((t for t, c in verdict.values() if c == GREEN), None)
        ban = next((t for t, c in verdict.values() if c == RED), None)
        lines = []
        if favor:
            lines.append(('★ ' + _T('предпочесть: %s') % favor[2:], GREEN))
        if ban:
            lines.append(('✖ ' + _T('запретить: %s') % ban[2:], RED))
        elif can_ban:
            lines.append(('= ' + _T('запрет: пропустить'), WHITE))
        for k, (text, col) in enumerate(lines):
            out.append(('text', w / 2, h * 0.17 + 46 * k, text, col, 20))
        return out

    def banwall_verdict(self, ids, ctx, pool, unlocked, banned, can_ban=True):
        """{rune id: (text, colour)}: the best rune to favor (as long as one helps the next floor; after it is
        favored the next one is suggested) and the ONE rune to ban per visit (whose removal raises the expected gate
        value most; never the favored one)."""
        if not pool:
            return {}
        adv, _ = B.ban_advice(self.cat, ids, ctx, unlocked, banned, candidates=pool)
        adv = {r['id']: r for r in adv}
        rows = {r['id']: r for r in B.rune_plan(self.cat, ids, ctx, pool=pool)}
        fav = max(pool, key=lambda i: rows[i]['delta'] or 0)
        fav = fav if (rows[fav]['delta'] or 0) > 0 else None
        verdict = {fav: ('★ ' + rows[fav]['name'], GREEN)} if fav else {}
        ban = max((i for i in pool if i in adv and i != fav), key=lambda i: adv[i]['ban_gain'], default=None)
        ban = ban if can_ban else None
        if ban:
            verdict[ban] = ('✖ ' + rows[ban]['name'], RED)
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
            return [('text', 140, 60, _T('ищу секреты…') if self.secret_scan and self.secret_scan.is_alive() else '',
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
        for cls, col, obj in self.secrets:
            if not g.q(obj + 0x10):
                continue
            label = self.secret_label(cls, obj)
            if not label:
                continue
            tr = nat.transform_of(obj)
            if room_tr and not U.is_descendant(nat, tr, room_tr):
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
                out.append(('text', x, y - 22, _T('ключ есть: можно открыть'), GREEN, 11))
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
                return _T('клад: ?')
            kind, taken = data
            if taken or kind == 0:              # already collected or nothing inside
                return None
            req = g.mstr(g.ptr(obj, cls, 'requiredTrivia'))
            sf = g.q(g.static('Data', 'saveFile'))
            known = set(g.list_str(g.ptr(sf, 'SaveFile', 'unlockedTrivia'))) if sf else set()
            note = ''
            if req and req not in known:
                note = _T(' — сначала тайна %s') % req
            if kind == 5:                                   # TryObtain: holy gem only if you have a holy effect
                ids = [B.norm_id(i) for i in self.state.get('items') or [] if i]
                S = B.totals(self.cat, ids)
                if not any(k.startswith('holy') and v > 0 for k, v in S.items()):
                    note += _T(' — не дастся без священного эффекта')
            return _T('клад: %s%s') % (TREASURE_RU.get(kind, kind), note)
        if cls == 'CatacombsSecretTrivia':
            tid = g.mstr(g.ptr(obj, cls, 'triviaID')) or '?'
            items = [self.cat.name(i) for i, it in self.cat.items.items() if it['requiredTrivia'] == tid]
            return _T('тайна %s: %s') % (tid, (_T('открывает ') + ', '.join(items)) if items else _T('страница книги, кликни'))
        if cls == 'CatacombsUniqueObject':
            kind = g.num(obj, cls, 'objectName')
            used = self.state_save_ints('usedUniqueObjects') | self.state_save_ints('obtainedUniqueObjects')
            txt = UNIQUE_RU.get(kind, _T('предмет %s') % kind)
            return None if kind in used else txt             # already taken: hide
        if cls == 'CatacombsPathUnlocker':
            return None if g.num(obj, cls, 'open', 'b') else _T('рычаг: открывает проход')
        if cls == 'CatacombsDoor':
            if not g.num(obj, cls, 'locked', 'b'):
                return None
            need = g.num(obj, cls, 'requiredObject')
            return _T('заперто: нужен %s') % UNIQUE_RU.get(need, _T('предмет %s') % need).split(':')[0]
        return cls

    def treasure_data(self):
        """GameSave.treasureSpotData: spot GameObject name -> (treasure kind, obtained). Refreshed every 2 s."""
        now = time.time()
        if now - getattr(self, '_td_t', 0) > 2:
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
        """A list of ints from the save file (cached for a second: every secret object asks every frame)."""
        def read():
            g = self.lv.g
            sf = g.q(g.static('Data', 'saveFile'))
            return set(g.list_i32(g.ptr(sf, 'SaveFile', field))) if sf else set()
        return self.memo('save_ints_' + field, int(time.time()), read)

    def scan_secrets(self):
        try:
            g = self.lv.g
            g.find_klasses_by_name(list(SECRET_CLASSES) + ['Camera'], full_scan=True, namespaces={'Camera': 'UnityEngine'})
            if 'Camera' in g.klasses:
                self.cameras = HS.live_components(g, [g.klasses['Camera']]).get(g.klasses['Camera'], [])
            ks = {g.klasses[n]: n for n in SECRET_CLASSES if n in g.klasses}
            res = HS.live_components(g, list(ks))
            found = []
            for k, objs in res.items():
                _, col = SECRET_CLASSES[ks[k]]
                for o in objs:
                    g.learn(o)
                    found.append((ks[k], col, o))
            self.secrets = found
        except Exception:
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
