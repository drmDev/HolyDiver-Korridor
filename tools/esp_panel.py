"""The info panel and its popups: the Holy heading, Rosaries, game speed and damage per second, in the title screen's
Holy Diver look (outlined gold lettering, no plate)."""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advice as AD  # noqa: E402
import holy as H  # noqa: E402
import overlay as O  # noqa: E402
import runlog  # noqa: E402
from esp_log import log, log_once  # noqa: E402
from esp_style import (  # noqa: E402
    PLAQUE_TOP, P_AMBER, P_BRASS, P_CYAN, P_DIM, P_GOLD, P_GREEN, LIVE_COLOURS, P_GUN, P_HOLY, P_LABEL, P_PARCH, P_RED, blend,
    VERSION, cross, kicker, scale, speed_color
)

# Info panel left of the track: the build, Rosaries and game speed as single words and numbers (info_panel_shapes).
PANEL_LEFT = 0.045                 # panel's left edge, share of the width (the game's thin bar is left of it)
PANEL_W = 250                      # px at 1080p: the panel's width (the heading's name may be long: Holy Fervor)
PANEL_TOP = 0.30                   # panel's top edge, share of the height: under the gold counter, so the middle of the
                                   # left wall stays free (2026-12-11: 0.27 sat tight under the golden imp badge)
PANEL_MAX_RIGHT = 0.26             # the panel never reaches past this share of the width (the track is beyond)
SPEED_BANNER = 3.5                 # seconds the boss auto-slow announcement stays up
ROSARY_POPUP = 2.5                 # seconds the 'ROSARIES +3' plaque stays after F1
SPEED_POPUP = 1.4                  # seconds the panel's speed compartment stays lit after + / - changed the speed
NOW_REFRESH = 1.0                  # seconds between updates of the 'Live' column (measured damage per second)
LIVE_CASTS = 1.5                   # the Live window spans this many holy cooldowns (crowd clamps it to 8..20 game s):
                                   # holy hits come in bursts, a shorter window swung with each cast


def star(cx, cy, r, ri):
    """A five-point star's outline (flat x, y list), outer radius r, inner radius ri, one point up."""
    pts = []
    for i in range(10):
        a = math.radians(-90 + 36 * i)
        rr = r if i % 2 == 0 else ri
        pts += [cx + rr * math.cos(a), cy + rr * math.sin(a)]
    return pts


def rule(x0, x1, y, color, k):
    """A thin rule with a diamond in its middle (the banner's divider)."""
    cx, d = (x0 + x1) / 2, 5 * k
    return [('line', x0, y, cx - d - 3 * k, y, color, max(1, round(1.5 * k))),
            ('line', cx + d + 3 * k, y, x1, y, color, max(1, round(1.5 * k))),
            ('poly', [cx, y - d, cx + d, y, cx, y + d, cx - d, y], P_GOLD, O.INK, max(1, round(k)), '')]


def caption(text, cx, y, size, k, tw):
    """A small section heading between two short rules ('---- Damage / sec ----'), like the title screen's
    'Difficulty'."""
    half = tw(text, size, 'serif') / 2
    return [('line', cx - half - 44 * k, y, cx - half - 8 * k, y, P_BRASS, max(1, round(k))),
            ('line', cx + half + 8 * k, y, cx + half + 44 * k, y, P_BRASS, max(1, round(k))),
            ('texto', cx, y, text, P_LABEL, size, 'serif', 'center', 1)]


def per_second(v):
    """A damage per second as the panel shows it: '1,234', '56', '7.5', '0' for nothing (not '0.0' under rows of
    three figures); '–' when unknown."""
    if v is None:
        return '–'
    if v < 0.05:
        return '0'
    return '{:,.0f}'.format(v) if v >= 10 else '%.1f' % v


def steady(v):
    """A measured rate rounded to three significant figures (1,234 -> 1,230), so the Live column does not flicker in
    its last digits; None stays None."""
    if v is None or v < 100:
        return v
    return float(round(v, 2 - int(math.floor(math.log10(v)))))


SHARE_LABEL = 0.15                 # a middle part of the share bar this big gets its share in figures (no room under it)


def share_bar(x0, x1, y, parts, k):
    """The Live column's groups as one thin bar: parts = [(damage per second, colour)] in the panel's order (holy from
    the left, the gun to the right), inked, with the shares in small figures in each part's colour: the first and the
    last at the bar's ends (not when 0%), a middle part of SHARE_LABEL or more under its own segment (lightning's 57%
    had no figure when only the ends were labelled, 2026-12-11). Nothing when nothing was dealt."""
    total = sum(v or 0 for v, _ in parts)
    if total <= 0:
        return []
    bh = 4 * k
    out = [('poly', [x0 - 1, y - bh / 2 - 1, x1 + 1, y - bh / 2 - 1, x1 + 1, y + bh / 2 + 1, x0 - 1, y + bh / 2 + 1],
            O.INK, O.INK, max(1, round(k)), '')]
    a = x0
    size, ty = max(8, int(11 * k)), y + 11 * k
    for n, (v, c) in enumerate(parts):
        b = a + (x1 - x0) * (v or 0) / total
        if b - a >= 1:
            out.append(('poly', [a, y - bh / 2, b, y - bh / 2, b, y + bh / 2, a, y + bh / 2], c, '', 0, ''))
        share = (v or 0) / total
        end = n in (0, len(parts) - 1)
        if (end and round(100 * share) >= 1) or (not end and share >= SHARE_LABEL):
            x, anchor = (x0, 'w') if n == 0 else (x1, 'e') if n == len(parts) - 1 else ((a + b) / 2, 'center')
            out.append(('texto', x, ty, '%d%%' % round(100 * share), c, size, 'numeral', anchor, 1))
        a = b
    return out


# The boss model's parts (holy.holy_dps parts) whose hits the game types as holy (crowd.HOLY_TYPES: Bash and Collapse
# holyBash, Cleanse holyHammer, the laser strikes laser), the Live Holy row's like for like. The Holy Bullet and the
# fervor's extra shots are typed bullet (the gun group) unless Holy Laser turns every shot into a laser.
BOSS_HOLY_PARTS = ('bash', 'collapse', 'hammer', 'laser')
BOSS_SHOT_PARTS = ('bullet', 'fervor')


def boss_model_holy(model):
    """(damage per second, with shots) the boss model gives the Live Holy group: its holy-typed parts; with Holy Laser
    (a laser part) also the shots, typed laser then: the Holy Bullet, fervor and gun parts (2026-12-11: 'Now 58,600 x5.3'
    set every laser-typed gun shot against the holy parts only)."""
    parts = model.get('boss_parts') or {}
    shots = (parts.get('laser') or 0) > 0
    v = sum(parts.get(p) or 0 for p in BOSS_HOLY_PARTS)
    if shots:
        v += sum(parts.get(p) or 0 for p in BOSS_SHOT_PARTS) + (model.get('boss_gun') or 0)
    if not parts:                                   # a model without parts: its holy total, as before
        v = model.get('boss') or 0
    return float(v), shots


LIVE_ROWS = (('Holy', 'holy'), ('Lightning', 'lightning'), ('Fire', 'fire'), ('Plague', 'plague'), ('Other', 'gun'))
LIVE_SHOWN = 0.005                 # Lightning, Fire and Plague get a row once they deal this share of the damage


def live_rows(live):
    """The Live DPS rows (word, crowd group) in order: Holy and Other always, Lightning, Fire and Plague while they
    deal LIVE_SHOWN of the damage in the window."""
    total = sum(v or 0 for v in (live or {}).values())
    return [(w, g) for w, g in LIVE_ROWS
            if g in ('holy', 'gun') or (total > 0 and (live.get(g) or 0) >= LIVE_SHOWN * total)]


class Panel:
    """The info panel and its popups: the Holy heading, Rosaries, game speed (a plaque of single words). Owns the
    popups' state and the evaluator view; reaches the game, the mod and the treasure count through `core`."""

    def __init__(self, core):
        self.core = core
        self._slow_prev = self._slow_banner = None      # boss auto-slow: last seen, and the banner shown
        self._rosary_seen = self._rosary_pop = None     # F1: last Rosary event seen, and the popup shown
        self._speed_seen = self._speed_pop = None       # + / -: last speed seen, and the flash shown
        self._eval_sig = None                           # what the run file last got as 'eval'
        self._looks_seen = None                         # the build icons last logged (looks)
        self._now_dps = None                            # (wall time, value) the 'Live' column shows until NOW_REFRESH

    def speed_shapes(self, w, h):
        """The speed and Rosary plaques (speed_plaques), an error logged once and the frame goes on."""
        try:
            return self.speed_plaques(self.core.mod(), w, h)
        except Exception:
            log_once('speed banner')
            return []

    def panel_model(self, ids, ctx):
        """What the info panel says: the heading (holy.describe: 'Holy' or 'No Holy'), the Rosary count (None until
        the mod has set the run's Rosaries: no stale 0 or partial count), the game speed and whether the mod's keys
        work (the F1 and + / - hints). No difficulty: it does not change a decision during a run."""
        mod = self.core.mod()
        m = dict(build=None, rosaries=None, speed=None, keys=bool(mod))
        try:
            m['build'] = self.core.plans.memo('panel_build', self.core.plans.build_key(ids, ctx), lambda: AD.measure(ctx).describe(self.core.cat, ids, ctx))
        except Exception:
            log_once('info panel: holy heading')
        if not (mod and mod.get('rosary_pending')):
            m['rosaries'] = sum(1 for i in ids if i.split('-')[0] == 'trinket_revive')
        if mod and 'speed' in mod:
            m['speed'] = self.speed_status(mod)
        return m

    def speed_plaques(self, mod, w, h, now=None):
        """The boss auto-slow banner, else the Rosary popup (the same spot). A + / - press draws no plaque: the
        panel's speed compartment shows the new speed and lights up (speed_change, speed_flash)."""
        banner = self.speed_banner(mod, w, h, now)
        self.speed_change(mod, now)
        return banner or self.rosary_popup(mod, w, h, now)

    def speed_banner(self, mod, w, h, now=None):
        """A plaque for SPEED_BANNER seconds when the boss auto-slow starts ('Boss fight: speed x1', with the speed
        that comes back after) and when it ends ('Speed back to x2'). Nothing when the speed does not actually
        change (already at the slow speed). Each announcement is logged."""
        now = time.time() if now is None else now
        auto = bool(mod and mod.get('speed_auto_slow'))
        prev = self._slow_prev
        self._slow_prev = auto
        if prev is not None and auto != prev:
            sp, after = round(mod.get('speed') or 1.0, 2), mod.get('speed_after')
            if auto and after is not None and abs(after - sp) > 1e-3:
                self._slow_banner = (now, [('AUTO-SLOW', P_LABEL, 11, False),
                                           ('Boss: %gx' % sp, P_GOLD, 26, True),
                                           ('Then %gx' % round(after, 2), P_PARCH, 15, True)])
            elif not auto and self._slow_banner and self._slow_banner[1][0][0] == 'AUTO-SLOW':
                self._slow_banner = (now, [('BOSS DOWN', P_LABEL, 11, False),
                                           ('Speed %gx' % sp, P_CYAN, 24, True)])
            else:
                self._slow_banner = None
            if self._slow_banner:
                log.debug('speed banner: %s', ' / '.join(t for t, *_ in self._slow_banner[1]))
        b = self._slow_banner
        if not b or now - b[0] > SPEED_BANNER:
            return []
        k = scale(h)
        return [('plaque', w / 2, h * PLAQUE_TOP, [(t, c, max(8, int(s * k)), serif) for t, c, s, serif in b[1]])]

    @staticmethod
    def speed_status(mod):
        """The value of the panel's speed compartment and its colour (speed_color): '1x' parchment at normal speed,
        cool below it, warming as it rises; the boss auto-slow and a failure said briefly (+ / - change it: README
        and the log)."""
        if mod.get('speed_error'):
            return ('n/a', P_RED)
        sp = round(mod['speed'], 2)
        if mod.get('speed_auto_slow'):
            return ('%gx → %gx' % (sp, round(mod['speed_after'], 2)), speed_color(sp))
        return ('%gx' % sp, speed_color(sp))

    def rosary_popup(self, mod, w, h, now=None):
        """A small 'ROSARIES / +3' plaque for ROSARY_POPUP seconds after F1 (and again when they are added): the press
        is answered at once, even while the game's own counter lags (it catches up on the next wave). Nothing on the
        first look (an event from before the overlay started)."""
        now = time.time() if now is None else now
        ev = (mod or {}).get('rosary_event')
        prev = self._rosary_seen
        self._rosary_seen = ev[0] if ev else None
        if ev and prev is not None and ev[0] != prev:
            self._rosary_pop = (now, ev[1], ev[2])
        pop = self._rosary_pop
        if not pop or now - pop[0] > ROSARY_POPUP:
            return []
        k = scale(h)
        return [('plaque', w / 2, h * PLAQUE_TOP, [kicker('ROSARIES', k),
                                                       (pop[1], P_GOLD, int(30 * k), True),
                                                       (pop[2], P_PARCH, max(8, int(13 * k)), False)])]

    def speed_change(self, mod, now=None):
        """Note a speed change from + / - (not the boss auto-slow: speed_banner announces that; nothing on the first
        look, the speed the mod started with): the panel's speed compartment lights up for SPEED_POPUP seconds."""
        now = time.time() if now is None else now
        sp = round(mod['speed'], 2) if mod and 'speed' in mod and not mod.get('speed_error') else None
        prev = self._speed_seen
        self._speed_seen = (sp, bool(mod and mod.get('speed_auto_slow')))
        if prev is not None and sp is not None and prev[0] != sp and prev[1] == self._speed_seen[1]:
            self._speed_pop = (now, sp)

    def speed_flash(self, now=None):
        """How far a speed change announcement has faded, 0 (just now) to 1, or None when there is none (a + / -
        press or the boss auto-slow banner): the panel's speed compartment lights up with it and fades back to its
        bronze, so the eye learns where the speed lives."""
        now = time.time() if now is None else now
        pop, ban = self._speed_pop, self._slow_banner
        for ev, span in ((pop, SPEED_POPUP), (ban, SPEED_BANNER)):
            if ev and now - ev[0] <= span:
                return max(0.0, (now - ev[0]) / span)
        return None

    def info_panel_shapes(self, fr, ids, ctx, w, h, now=None):
        """The info panel, left of the track under the gold counter (Info panel setting), in the title screen's Holy
        Diver look: outlined gold lettering straight on the game, no plate (title_banner.py). Fixed screen position,
        so the game's screen shake does not move it; sizes are points at 1080p, scaled with the window height.

             + Holy Bullet [i][i][i]       *x2      the heading (a small cross; the plan's title, 'Holy', 'No Holy'),
            ----------<>----------                  up to 3 icons of what the build looks for (looks: armor,
                                                    Lightning...), a gold star in a catacomb room that holds treasure
            3 (rosary) F1          >> 2x  + -       Rosaries with the F1 key, the game speed with its keys
            ----- Live DPS -----
            Holy                 980            what you dealt per game second over the last 1.5 holy cooldowns (8 to
            Lightning            240            20 s; crowd.recent_rate), split by hit type, three figures, updated
            Other                610            each NOW_REFRESH; Lightning, Fire and Plague rows only while they deal
            [==holy==|=lt=|==gun==]             (live_rows), each in its colour (LIVE_COLOURS); the bar: the shares
            braces 54%            33%           (share_bar), the first and last at its ends
                   v0.9090                      the mod's version, small (to see an F5 reload take)

        0 Rosaries: dying ends the run, the count, the key and the rule go red and the icon is struck through. A
        speed change lights the speed (its outline glows in the speed colour and fades)."""
        k = scale(h)
        now = time.time() if now is None else now
        x0 = round(w * PANEL_LEFT)
        width = min(PANEL_W * k, w * PANEL_MAX_RIGHT - x0)
        if width < 170 * k:
            log_once('info panel: window too narrow (%dx%d, x0=%.0f)' % (w, h, x0))
            return []
        x1 = x0 + width
        m = self.panel_model(ids, ctx)
        treasure = None                                     # catacomb rooms only (no frame): treasure still to take here
        if fr is None and self.core.opt('treasure'):
            try:
                treasure = self.core.secrets.treasure_count() or None
            except Exception:
                log_once('treasure count (panel)')
        tw = self.panel_text_w
        plan = self.evaluation(ids, ctx) if self.core.opt('plan') else None
        stroke = max(2, round(2 * k))
        hs, num, ricon, hint = int(28 * k), int(22 * k), int(22 * k), max(9, int(11 * k))
        out = []

        # ---- the heading: a small gold cross and the build's name
        b = m['build']
        holy = bool(b and b['state'] == 'holy')
        surv = bool(b and b['state'] == 'survival')        # Survival (target.py): its name, in the survival colour
        name = ((plan or {}).get('title') or b['name']) if holy else (b['name'] if b else 'No Holy')
        col = P_GOLD if holy else P_CYAN if surv else P_PARCH
        cy = round(h * PANEL_TOP) + hs * 0.55
        out += cross(x0 + 7 * k, cy, 18 * k, col, k)
        out.append(('texto', x0 + 20 * k, cy, name, col, hs, 'display', 'w', stroke))
        name_end = x0 + 20 * k + tw(name, hs, 'display')
        if holy:                                            # what the build looks for (looks): icons only, no words
            isz, gap = int(22 * k), 5 * k
            ix = name_end + 8 * k
            for key in self.looks(b, plan, ids):          # may pass the panel's edge, not PANEL_MAX_RIGHT
                if ix + isz > w * PANEL_MAX_RIGHT:
                    log_once('info panel: no room for the build icons (%dx%d)' % (w, h))
                    break
                out.append(('image', ix, cy, 'icon_look_' + key, isz, 'w'))
                ix += isz + gap
                name_end = ix
        if treasure:                                        # the player does the finding: just say there is some
            r, label, ts = 9 * k, ('x%d' % treasure if treasure > 1 else ''), int(14 * k)
            sx = x1 - (tw(label, ts, True) + 4 * k if label else 0) - r
            if sx - r > name_end:
                out.append(('poly', star(sx, cy, r, r * 0.45), P_GOLD, O.INK, max(1, round(k)), ''))
                if label:
                    out.append(('texto', sx + r + 4 * k, cy, label, P_GOLD, ts, 'serif', 'w', stroke))

        # ---- a gold rule, red with no Rosary left
        n = m['rosaries']
        y = cy + hs * 0.62 + 4 * k
        out += rule(x0, x1, y, P_RED if n == 0 else P_BRASS, k)

        # ---- Rosaries (left) and the game speed (right)
        cy = y + 20 * k
        if n is not None:
            rc = P_GREEN if n > 1 else P_AMBER if n == 1 else P_RED
            out.append(('texto', x0, cy, str(n), rc, num, 'numeral', 'w', stroke))
            ix = x0 + tw(str(n), num, 'numeral') + 4 * k
            out.append(('image', ix, cy, 'icon_rosary', ricon, 'w'))
            if m['keys']:                                   # F1 adds 3: small and dim, red with none left
                out.append(('texto', ix + ricon + 5 * k, cy, 'F1', P_RED if n == 0 else P_LABEL, hint, None, 'w',
                            1))
            if n == 0:
                out.append(('line', ix + 2 * k, cy + ricon * 0.4, ix + ricon - 2 * k, cy - ricon * 0.4, P_RED,
                            max(2, round(3 * k))))
        if m['speed']:
            out += self.speed_row(m['speed'], x1, cy, k, num, hint, stroke, now)

        # ---- live damage per second, holy and the gun (measured), right-aligned to a fixed edge
        y = cy + 30 * k                                     # room between the Rosary / speed row and the numbers
        cap = max(9, int(12 * k))
        out += caption('Live DPS', (x0 + x1) / 2, y, cap, k, tw)
        dps = self.damage(ids, ctx)                         # the model: only its holy cooldown, for the window
        live = self.live_damage(now, (dps or {}).get('cooldown'))
        rows = live_rows(live)
        for i, (word, key) in enumerate(rows):
            ry = y + (22 + 24 * i) * k
            c = LIVE_COLOURS[key]
            out.append(('texto', x0, ry, word, c, int(20 * k), 'display', 'w', stroke))
            out.append(('texto', x1, ry, per_second(steady(live.get(key)) if live else None), c, int(20 * k),
                        'numeral', 'e', stroke))
        bar = y + (22 + 24 * (len(rows) - 1) + 22) * k
        if live:
            out += share_bar(x0, x1, bar, [(live.get(key), LIVE_COLOURS[key]) for _, key in rows], k)
        version_y = bar + 30 * k
        boss_rows = self.boss_rows(live, x0, x1, bar + 46 * k, k, int(16 * k), stroke, tw)
        if boss_rows:                                       # the boss fight only: the boss model beside what it deals
            out += boss_rows
            version_y = bar + 46 * k + 2 * 22 * k + 30 * k
        out.append(('texto', (x0 + x1) / 2, version_y, VERSION, P_LABEL, hint, None, 'center', 1))
        return out

    def boss_rows(self, live, x0, x1, y, k, size, stroke, tw):
        """In the boss fight, two rows under the Live bar: what the boss model says the Holy group should deal per
        second (boss_model_holy: boss.py's 'boss' model, one target with the boss fight's bonuses, at the fight's
        start) and what the boss recorder's Holy group deals now, with the ratio. With Holy Laser the gun's shots
        are typed laser, so they count as holy now and the model counts the gun too: the caption says 'Boss: holy +
        shots'. Nothing outside a fight or without its model."""
        fight = getattr(self.core, 'boss', None)
        model = (getattr(fight, 'fight', None) or {}).get('model') or {}
        if not model or model.get('boss') is None:
            return []
        now = (live or {}).get('holy')
        model_v, shots = boss_model_holy(model)
        ratio = '' if now is None or model_v <= 0 else '  x%.1f' % (now / model_v)
        out = caption('Boss: holy + shots' if shots else 'Boss: holy', (x0 + x1) / 2, y, size, k, tw)
        y1, y2 = y + 22 * k, y + 44 * k
        out.append(('texto', x0, y1, 'Model', P_HOLY, size, 'display', 'w', stroke))
        out.append(('texto', x1, y1, per_second(steady(model_v)) + '/s', P_HOLY, size, 'numeral', 'e', stroke))
        out.append(('texto', x0, y2, 'Now', P_HOLY, size, 'display', 'w', stroke))
        out.append(('texto', x1, y2, per_second(steady(now)) + '/s' + ratio, P_HOLY, size, 'numeral', 'e', stroke))
        return out

    def looks(self, build, plan, ids):
        """The icon keys beside the build's name (advice.looks_for): for a plan's title its holy part, else the
        heading's biggest part (holy.describe 'top'); logged when they change."""
        part = build.get('top')
        title = (plan or {}).get('title')
        for _rune, ptitle, ppart, _runes in AD.PLANS:
            if title == ptitle:
                part = ppart
        keys = AD.looks_for(part, ids)
        if keys != self._looks_seen:
            self._looks_seen = keys
            log.debug('info panel: %s looks for %s', title or build.get('name'), ', '.join(keys) or 'nothing')
        return keys

    def live_damage(self, now, cooldown=None):
        """The 'Live' column: the crowd sampler's damage dealt per game second, holy and gun by hit type
        (crowd.recent_rate: measured, not the model), over LIVE_CASTS holy cooldowns (crowd clamps it to 8..20 game
        s), read once per NOW_REFRESH so the numbers can be read; None out of level combat. In a boss fight it is the
        boss recorder's (boss.BossFight.recent_rate: the boss and its adds, same groups and window)."""
        if self._now_dps is None or not 0 <= now - self._now_dps[0] < NOW_REFRESH:
            try:
                fight = getattr(self.core, 'boss', None)
                src = fight if fight is not None and fight.fight is not None else self.core.crowd
                value = src.recent_rate(LIVE_CASTS * (cooldown or 0))
            except Exception:
                log_once('info panel: damage now')
                value = None
            self._now_dps = (now, value)
        return self._now_dps[1]

    def damage(self, ids, ctx):
        """holy.holy_dps of the build, made once per build and stage (plans.build_key): the panel reads only its holy
        cooldown (the Live window); None on an error (logged once)."""
        try:
            return self.core.plans.memo('panel_dps', self.core.plans.build_key(ids, ctx or {}),
                                        lambda: H.holy_dps(self.core.cat, ids, ctx or H.context()))
        except Exception:
            log_once('info panel: damage per second')
            return None

    def evaluation(self, ids, ctx):
        """advice.evaluate (the evaluator view: holy and shots, the holy split, held runes, what it wants), made once
        per build and stage (not per purse: gold changes every pickup, the view does not) and logged each time it
        changes ('eval: ...'); the run file keeps it when its title, stage, held runes or wants change. None without
        holy or on an error."""
        def make():
            ev = AD.evaluate(self.core.cat, ids, ctx)
            if not ev:
                return None
            pc = lambda v: '-' if v is None else '%+.1f%%' % (100 * v)            # noqa: E731
            plan = ev['plan'] or {}
            own = ''
            if 'hit' in plan:
                own = '; hit %s vs HP %s, %s hit, every %.2f s' % (plan['hit'], plan['hp'], plan['hits'],
                                                                   plan['interval'])
            elif 'uptime' in plan:
                own = '; fervor %.0f%% of the time, %.1f vs %.1f shots/s' % (100 * plan['uptime'], plan['shots_on'],
                                                                             plan['shots_off'])
            log.debug('eval: %s: holy %.1f/s (%s), shots %.1f/s%s; held %s; wants %s', ev['title'] or 'no plan',
                     ev['holy'], ', '.join('%s %.1f' % pv for pv in ev['parts']), ev['shots'], own,
                     ', '.join('%s now %s run %s%s' % (h['name'], pc(h['now']), pc(h['run']),
                                                       ' (defense %s, damage %s)' % (pc(h['defense']), pc(h['damage']))
                                                       if 'defense' in h else '') for h in ev['held']),
                     ', '.join('%s now %s run %s' % (w['name'], pc(w['now']), pc(w['run'])) for w in ev['wants']))
            sig = (ev['title'], (ctx or {}).get('stage'), tuple(h['id'] for h in ev['held']),
                   tuple(w['id'] for w in ev['wants']))
            if sig != self._eval_sig:
                self._eval_sig = sig
                r4 = lambda v: None if v is None else round(v, 4)                     # noqa: E731
                runlog.write('eval', title=ev['title'], stage=((ctx or {}).get('stage') or 0) + 1,
                             **({'target': 'survival', 'note': ev['note']} if ev.get('survival') else {}),
                             holy=round(ev['holy'], 1), shots=round(ev['shots'], 1),
                             parts={w: round(v, 1) for w, v in ev['parts']},
                             plan={k: v for k, v in plan.items() if k not in ('levers', 'title')} or None,
                             held=[dict(name=h['name'], now=r4(h['now']), run=r4(h['run']),
                                        **({'defense': r4(h['defense']), 'damage': r4(h['damage'])}
                                           if 'defense' in h else {})) for h in ev['held']],
                             wants=[dict(name=w['name'], now=r4(w['now']), run=r4(w['run'])) for w in ev['wants']])
            return ev
        try:
            return self.core.plans.memo('evaluate', (tuple(sorted(ids)), (ctx or {}).get('stage'), (ctx or {}).get('permanent'),
                                                     (ctx or {}).get('target')),
                             make)
        except Exception:
            log_once('info panel: evaluate')
            return None

    def panel_text_w(self, text, size, style):
        """Width in px as drawn: measured with the overlay's real font (style 'display', 'numeral', True = the bold
        serif, False the bold sans); a generous estimate when there is no overlay (tests). Tk fonts take whole sizes
        only: a size like 13 x k (9.75) failed and every plan row was measured by the estimate."""
        ov = self.core.ov
        if ov is not None:
            try:
                return ov.measure(text, max(1, int(round(size))), style)
            except Exception:
                log_once('info panel: text measure')
        return len(text) * size * {'display': 0.5, 'numeral': 0.78, True: 0.68}.get(style, 0.6)   # Pirata One is condensed

    def speed_row(self, speed, right, cy, k, num, hint, stroke, now):
        """The game speed, right-aligned on the Rosary row: the speed icon, the number in its speed colour (numeral
        face) and the keys ('+ −', small) after it, or the speed that comes back during the boss auto-slow. While a
        change is announced (speed_flash) the number's outline glows in the speed colour and fades back to ink."""
        tw = self.panel_text_w
        value, scol = speed
        cur, after = (value.split(' → ') + [''])[:2]
        tail = ('→' + after) if after else '+ −'
        tail_col = P_PARCH if after else P_LABEL
        out = [('texto', right, cy, tail, tail_col, hint, None, 'e', 1)]
        vx = right - tw(tail, hint, False) - 6 * k
        fade = self.speed_flash(now)
        if fade is not None:                                # a halo in the speed colour round the ink outline, fading
            halo = blend(scol, O.INK, 0.35 + 0.65 * fade)
            out.append(('texto', vx, cy, cur, halo, num, 'numeral', 'e', stroke + max(2, round(3 * k)), halo))
        out.append(('texto', vx, cy, cur, scol, num, 'numeral', 'e', stroke))
        out.append(('image', vx - tw(cur, num, 'numeral') - 4 * k, cy, 'icon_speed', int(15 * k), 'e'))
        return out
