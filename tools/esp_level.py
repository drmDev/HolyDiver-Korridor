"""Floor hazards, danger marks, the HP ring, gate marks and rerolls: what is drawn in a level."""
import os
import sys
import logging
import math
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advice as AD  # noqa: E402
import catalog as C  # noqa: E402
import decisions as DEC  # noqa: E402
import overlay as O  # noqa: E402
import unitynative as U  # noqa: E402
from esp_log import log, log_once  # noqa: E402
import esp_style as ST  # noqa: E402
from esp_style import (  # noqa: E402
    PLAQUE_TOP, P_DIM, P_GOLD, P_GREEN, P_PARCH, RED, blend, cross, hp_color, scale, scaled
)

# --- tuning (distances in metres ahead of the player, sizes in screen pixels) ---------------------------------------
PLAYER_HALF = 0.4                   # the player's half width on the floor, metres (the HP ring's radius)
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
GATE_HEIGHT = 1.5                   # height of the gate check mark above the floor, metres (tune in game)
GATE_TEXT_LIFT = 40                 # the gate mark and its word float this many px above the gate point, clear of the
                                    # game's own labels on the gate
GATE_WORD_SIZE = 16                 # the gate's words: outlined serif lettering at 1080p (the title banner's look)
MARK_IMP_ASSET = 'OpponentConfig_MarkImp'   # the green imp whose kill gives a mark (+HPPerMark max HP, 10 base)
MARK_IMP_RANGE = 40.0               # a mark imp gets its marker this far ahead (you pick your lane well before)
MARK_IMP_PLATE_HALF = (0.55, 0.3)  # metres: the flat plate's half width (x its size) and half depth, a bit wider than the imp
MARK_IMP_RING_LIFT = 0.05           # metres above the floor: the plate lies on it, under the imp's feet
MARK_IMP_PLATE_EDGE = 4             # px at 1080p: the plate's ink edge (the ink colour, drawn under the plate)
MARK_IMP_COLOR = '#5ff3ff'          # bright cyan: nothing else in the game is (holy gold, white / red numbers, plague
                                    # green); 2026-12-11: a gold diamond over the head was lost in the holy effects
RING_DELAY = 10.0                  # seconds into a level before the player ring appears (the camera settles)
RING_LIFT = 0.28                    # the player ring floats this high (25% of the ~1.1 m body)
LOW_HP_SHARE = 0.3                  # below this share of max HP the player marker pulses and the HP orb beats
# the game's HP orb in a level (bottom left; px at 1080p, scaled with the height, measured on screenshots at 1920x1080)
ORB_X, ORB_FROM_BOTTOM, ORB_R = 210, 164, 128
HEARTBEAT = 0.9                     # seconds per beat of the low-HP orb warning (two pulses, lub-dub)
ORB_RIPPLE = 46                     # px at 1080p a beat's ripple travels out from the orb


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


class Level:
    """Floor hazards, danger marks, the HP ring, gate marks and rerolls: what is drawn in a level. Owns its state (the
    gate reroll advice, the level clock, the marker filters); reaches the game and the run state through `core`."""

    def __init__(self, core):
        self.core = core
        self.gate_reroll = None              # advice.gate_reroll for the rune gate ahead (reroll_advice)
        self._altars = None                  # LevelSettings.altarSegments, read once
        self._level_since = self._level_key = None
        self._level_seg = 0
        self._smooth = {}                    # marker name -> (ident, OneEuro x, OneEuro y)

    def leave(self):
        """Out of the level: the next level starts its own clock (ring_ready)."""
        self._level_since = None

    def altar_segments(self):
        """Segment numbers of the Epiphany altar statues (LevelSettings.altarSegments), read once."""
        if self._altars is None:
            g = self.core.lv.g
            ls = g.q(g.static('R', 'ls'))
            g.learn(ls)
            sp = g.ptr(ls, 'LevelSettings', 'altarSegments')
            data, n = g.array(sp) if sp else (0, 0)
            self._altars = [g.i32(data + 4 * k) for k in range(n)]
        return self._altars

    def corridor_panel_wanted(self, run=None):
        """The info panel in the level (Info panel setting), Epiphany and the boss fight included (in the boss fight
        Live DPS is the boss recorder's: boss.BossFight.recent_rate)."""
        return bool(self.core.opt('panel'))

    @staticmethod
    def markers_wanted(epi_left):
        """Markers on the game world (danger, hazards, HP ring, gates): not during Epiphany, the altar's
        few seconds of all-out shooting; the panel stays."""
        return not epi_left > 0

    def gate_mark_wanted(self, st_, gate):
        """Gate marks are useful only for a real choice ahead: not once the boss fight is on and not
        for a gate that lies beyond an Epiphany altar. The last real gate before the boss keeps its mark even while
        the boss is already in view (recordings: it appears about 40 m ahead of that gate). What follows is a
        placeholder gate the game spawns beyond it, with segment 0: it never gets a mark."""
        return bool(self.core.opt('gates') and gate and gate.get('seg') != 0 and st_.get('state') != 'boss'
                    and not self.altar_between(st_.get('segment') or 0, gate))

    def altar_between(self, segment, gate):
        """True while an Epiphany altar lies between you and the gate (the gate is in a later segment than the altar):
        the last gate before the altar, even one inside the altar's own segment, is still shown."""
        if not gate or gate.get('seg') is None:
            return False
        try:
            return any(segment <= a < gate['seg'] for a in self.altar_segments())
        except Exception:
            log_once('altar between you and the gate')
            return False

    def epiphany_left(self):
        """Seconds of Epiphany (the altar statue's buff) left: Player.epiphanyT, counted down by the game. Gate
        marks are hidden while it runs (gate_mark_wanted)."""
        g = self.core.lv.g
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
        for hz in (hazards if self.core.opt('hazards') else []):
            a, b = P((hz['x0'], 0, max(hz['z0'], pz - 1))), P((hz['x1'], 0, min(hz['z1'], pz + 20)))
            if a and b:
                col = '#ff7a00' if hz['kind'] == 'zone' else RED
                out.append(self.box(a, b, col, 2))
                if hz['kind'] != 'zone':
                    out.append(('text', (a[0] + b[0]) / 2, min(a[1], b[1]) - 8, '%.1f' % hz.get('at', 0), col, 11))
        return out

    def gate_advice(self, fr, ids, ctx, seg):
        pz = fr['player'][2]
        ahead = [x for x in fr['gates'] if x['pos'] and x['pos'][2] > pz and x['left'] and x['right']]
        if not ahead:
            return None, None
        ahead.sort(key=lambda x: x['pos'][2])
        gate = ahead[0]
        key = (gate['left'], gate['right'], tuple(sorted(Counter(ids).items())), ctx.get('permanent'),
               AD.holy.ctx_key(ctx, gold_step=1000),             # stage, level, purses (gold per 1000: its bonuses)
               AD.hurt(self.core.cat, ids, ctx))                 # below 40% HP the fallback heals first

        def choose():
            rows = AD.gate_choice(self.core.cat, ids, ctx, [gate['left'], gate['right']])
            fb = rows[0].get('fallback') if rows else None
            log.debug('gate: %s', '; '.join('%s %s%s' % (
                r.get('name') or r['id'], ('+%.2f holy/s' % r['value']) if r.get('value') is not None else 'no value',
                ' (%s)' % r['why'] if r.get('why') else '') for r in rows)
                     + ('; %s' % rows[0]['either'] if rows and rows[0].get('either') else '')
                     + ('; fallback: %s (%s)' % (fb['name'], fb['why']) if fb else ''))
            return rows
        rows = self.core.plans.memo('gate', key, choose)
        self.gate_reroll = self.reroll_advice(gate, ids, ctx, key)
        rr = self.gate_reroll
        self.core.log_decision(
            'gate', (gate['left'], gate['right'], ctx['stage']),
            options=[DEC.option(r) for r in rows],
            either=rows[0].get('either') if rows else None,
            fallback=rows[0].get('fallback') if rows else None,
            reroll=dict(advised=rr['reroll'], dice=rr['dice'], best=rr['best']['name'], best_value=rr['best']['value'],
                        why=rr['why'])
            if rr else None)
        return gate, rows

    def reroll_advice(self, gate, ids, ctx, key):
        """advice.gate_reroll for a rune gate while you have reroll dice (reroll when neither rune helps Holy),
        computed once per gate, build and dice count. Every new decision is logged ('runes: reroll ...')."""
        dice = self.core.state.get('rerolls') or 0
        if dice <= 0 or C.item_kind(self.core.cat, gate['left']) != 'rune' or C.item_kind(self.core.cat, gate['right']) != 'rune':
            return None

        def advise():
            try:
                info = AD.gate_reroll(self.core.cat, ids, ctx, [gate['left'], gate['right']], dice)
            except Exception:
                log_once('gate reroll advice')
                return None
            if info:
                logging.getLogger('runes').debug(
                    'runes: reroll %s at gate %s / %s (%d dice): best here %s +%.2f holy/s; %s',
                    'YES' if info['reroll'] else 'no', self.core.cat.name(gate['left']), self.core.cat.name(gate['right']),
                    dice, info['best']['name'], info['best']['value'], info['why'])
            return info
        return self.core.plans.memo('reroll', (key, dice), advise)

    def reroll_on(self, fr, gate):
        """The gate ahead is within range and rerolling it beats taking either rune (advice.gate_reroll)."""
        info = self.gate_reroll
        return bool(info and info['reroll'] and gate and gate['pos'][2] - fr['player'][2] <= GATE_RANGE)

    def reroll_shapes(self, fr, gate, w, h, rows=None):
        """One plaque at the top when neither rune of the gate ahead helps Holy and you have dice: the action, its
        few words of why ('Nothing for Bash'), and the fallback pick if you keep your dice (the gate's check mark
        marks it; its own reason line steps aside while this shows)."""
        if not self.reroll_on(fr, gate):
            return []
        info = self.gate_reroll
        k = scale(h)
        lines = [('↻ Reroll', P_GOLD, 22)]
        if info.get('why'):
            lines.append((info['why'], P_PARCH, 14))
        best = (rows or [None])[0]
        if best and best.get('fallback') and not best.get('pick', True):
            lines.append(('Else: %s' % best['fallback']['name'], P_DIM, 12))
        elif best and not best.get('pick', True):            # a tie: no half is better than the other
            lines.append(('Else: either', P_DIM, 12))
        elif best and best.get('name'):
            lines.append(('Else: %s' % best['name'], P_DIM, 12))
        # at the very top, above the gate's own labels (rune names and bonuses sit around 17-28% of the height)
        return [('plaque', w / 2, h * PLAQUE_TOP, scaled(lines, k))]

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
        if not self.core.opt('danger'):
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

    def mark_imp_names(self):
        """The enemy names (OpponentConfig.opponentName) of the mark imp: from the catalog's enemy assets, else the
        game's own name."""
        assets = getattr(self.core.cat, 'enemy_assets', None) or {}
        return {n for n, a in assets.items() if a == MARK_IMP_ASSET} or {'MarkImp'}

    def mark_imp_shapes(self, fr, w, h):
        """A flat cyan plate lying on the floor under each mark imp ahead, like a block the imp stands on (its
        footprint in the world: MARK_IMP_PLATE_HALF x its size, so a far imp's plate is small and a near one's big).
        Only the top face, no ring around the feet: the key targets stand out in a crowd and on the green levels, and
        the plate covers neither the imp nor the numbers over it. Where they are, nothing about how to get there (the
        lane is the player's to choose): no path, no text, no pulse. Option 'markimps'."""
        if not self.core.opt('markimps'):
            return []
        names = self.core.plans.memo('mark_imp_names', id(self.core.cat), self.mark_imp_names)
        P, pz, k = self.projector(fr, w, h), fr['player'][2], scale(h)
        edge = max(2, round(MARK_IMP_PLATE_EDGE * k))
        half_w, half_d = MARK_IMP_PLATE_HALF
        out = []
        for e in fr['enemies']:
            if e.get('name') not in names or not pz - 0.5 <= e['pos'][2] <= pz + MARK_IMP_RANGE:
                continue
            x, y, z = e['pos']
            size = e.get('size') or 1
            corners = [(x + sx * half_w * size, y + MARK_IMP_RING_LIFT, z + sz * half_d * size)
                       for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            pts = [P(c) for c in corners]
            if all(pts):
                out.append(('poly', [v for p in pts for v in p], MARK_IMP_COLOR, O.INK, edge, ''))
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
        since = self._level_since
        if since is None or key != self._level_key or seg < self._level_seg:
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
        label, and the game's HP orb beats like a heart (orb_warning), so a nearly dead player cannot miss it."""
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
            out += self.orb_warning(w, h, now)
        elif frac < 0.6 and c:
            out.append(('text', c[0], c[1] + 26, '%d%%' % round(frac * 100), col, 10))
        return out

    @staticmethod
    def orb_warning(w, h, now):
        """Low HP: the game's own HP orb beats like a heart. A blood-red ring hugs the orb, thicker on each of the two
        pulses of a beat (lub-dub, HEARTBEAT s), and every beat sends a ripple out from it that darkens as it
        travels (the overlay has no transparency: fading is a blend towards ink). Where you already look for HP;
        corner brackets at the screen edge read as a screen recorder."""
        k = scale(h)
        cx, cy, r = ORB_X * k, h - ORB_FROM_BOTTOM * k, ORB_R * k
        p = (now % HEARTBEAT) / HEARTBEAT
        pulse = max(math.exp(-((p - 0.0) / 0.06) ** 2), math.exp(-((p - 1.0) / 0.06) ** 2),
                    0.7 * math.exp(-((p - 0.22) / 0.06) ** 2))
        out = [('circle', cx, cy, r, O.INK, int((6 + 6 * pulse) * k) + 2),
               ('circle', cx, cy, r, blend('#7a0c10', RED, pulse), max(2, int((3 + 5 * pulse) * k)))]
        rr = r + ORB_RIPPLE * k * p
        out += [('circle', cx, cy, rr, O.INK, max(2, int(5 * (1 - p) * k)) + 2),
                ('circle', cx, cy, rr, blend(RED, O.INK, p), max(1, int(3 * (1 - p) * k)))]
        return out

    def gate_shapes(self, fr, gate, rows, w, h):
        """Once the gate is within GATE_RANGE it always says something, in the title banner's look (no plate): over
        the recommended half a small gold cross and its few words in green outlined lettering (nothing on the other
        half); a fallback pick (nothing for Holy) gets a gold diamond and gold words instead, so it never reads as
        Holy advice; with no pick (advice.gate_choice 'either'), 'Either' between two gold diamonds at the gate's
        centre. A reroll worth making has its own plaque (reroll_shapes), which then speaks alone."""
        if not gate or not rows or gate['left'] == gate['right']:
            return []
        if gate['pos'][2] - fr['player'][2] > GATE_RANGE:      # only when you are close to it
            return []
        P = self.projector(fr, w, h)
        pick, holy_pick = rows[0], True
        if not rows[0].get('pick', rows[0].get('value') is not None):
            fb = rows[0].get('fallback')
            if not fb or fb['id'] not in (C.norm_id(gate['left']), C.norm_id(gate['right'])):
                return self.either_shapes(fr, gate, rows[0], P)
            # nothing for Holy: the fallback's half in gold, so it never reads as Holy advice
            pick, holy_pick = dict(id=fb['id'], short=fb['why']), False
        spot = self.gate_spot(P, gate, -1.75 if pick['id'] == C.norm_id(gate['left']) else 1.75)
        if not spot:
            return []
        px_, py_ = spot
        k = scale(h)
        if holy_pick:                                    # the cross: Holy advice, as on the panel's heading
            out = cross(px_, py_, 20 * k, P_GOLD, k)
        else:
            out = [('poly', O.diamond(px_, py_, 8 * k), P_GOLD, O.INK, max(1, round(k)), '')]
        label = pick.get('short') or ''                  # a few words ('+40% holy', 'More shot damage'); why goes to the log
        if label and not self.reroll_on(fr, gate):       # the reroll plaque says it when it shows
            out.append(('texto', px_ + 13 * k, py_, label[:1].upper() + label[1:], ST.pick() if holy_pick else P_GOLD,
                        int(GATE_WORD_SIZE * k), 'serif', 'w', O.Overlay.stroke_for(GATE_WORD_SIZE * k)))
        return out

    def either_shapes(self, fr, gate, row, P):
        """A free choice at the gate: 'Either' in outlined parchment lettering between two small gold diamonds (overlay
        label, the banner's look); the reason (row['either']) goes to the log. Nothing while the reroll plaque says to
        reroll (it is the only reroll hint)."""
        if self.reroll_on(fr, gate):
            return []
        spot = self.gate_spot(P, gate, 0.0)
        if not spot:
            return []
        return [('text', spot[0], spot[1], 'Either', P_PARCH, GATE_WORD_SIZE)]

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
        """A caution triangle with "!" (apex up, no pointer): the panel's iron face, its rim and mark in `col`. Reads
        as "watch out", not as "aim here"."""
        pts = [cx, cy - r * 1.15, cx + r * 1.3, cy + r * 0.95, cx - r * 1.3, cy + r * 0.95]
        return [('poly', pts, O.IRON_FACE, col, 3, ''),
                ('textp', cx, cy + r * 0.2, '!', col, max(9, int(r * 1.1)), 'numeral', 'center')]

    def smoothed(self, name, ident, p):
        """Screen point p run through a One Euro filter per marker (name); a different `ident` (another gate)
        starts a new filter. The overlay redraws about 30 times a second while the game runs faster, so a marker that
        grows closer would otherwise step and shake."""
        slot = self._smooth
        if name not in slot or slot[name][0] != ident:
            slot[name] = (ident, OneEuro(), OneEuro())
        _, fx, fy = slot[name]
        now = time.time()
        return fx(p[0], now), fy(p[1], now)
