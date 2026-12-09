"""The info panel and its popups: the Holy heading, Rosaries, game speed (a plaque of single words)."""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advice as AD  # noqa: E402
import holy as H  # noqa: E402
import overlay as O  # noqa: E402
import runlog  # noqa: E402
from esp_common import (
    MIN_PANEL_H, PANEL_LEFT, PANEL_MAX_RIGHT, PANEL_TOP, PLAQUE_TOP, P_AMBER, P_CYAN, P_DIM, P_GOLD, P_GREEN, P_GUN, P_HOLY,
    VERSION, P_BRASS, P_LABEL, P_PARCH, P_RED, ROSARY_POPUP, SPEED_BANNER, SPEED_POPUP, blend, kicker, log,
    log_once, scale, speed_color
)  # noqa: E402


def star(cx, cy, r, ri):
    """A five-point star's outline (flat x, y list), outer radius r, inner radius ri, one point up."""
    pts = []
    for i in range(10):
        a = math.radians(-90 + 36 * i)
        rr = r if i % 2 == 0 else ri
        pts += [cx + rr * math.cos(a), cy + rr * math.sin(a)]
    return pts


class PanelMixin:
    """The info panel and its popups: the Holy heading, Rosaries, game speed (a plaque of single words)."""

    def speed_shapes(self, w, h):
        """The speed and Rosary plaques (speed_plaques), an error logged once and the frame goes on."""
        try:
            return self.speed_plaques(self.mod(), w, h)
        except Exception:
            log_once('speed banner')
            return []

    def panel_model(self, ids, ctx):
        """What the info panel says: the heading (holy.describe: 'Holy' or 'No Holy'), the Rosary count (None until
        the mod has set the run's Rosaries: no stale 0 or partial count), the game speed and whether the mod's keys
        work (the F1 and + / - hints). No difficulty: it does not change a decision during a run."""
        mod = self.mod()
        m = dict(build=None, rosaries=None, speed=None, keys=bool(mod))
        try:
            m['build'] = self.memo('panel_build', self.build_key(ids, ctx), lambda: H.describe(self.cat, ids, ctx))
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
        prev = getattr(self, '_rosary_seen', None)
        self._rosary_seen = ev[0] if ev else None
        if ev and prev is not None and ev[0] != prev:
            self._rosary_pop = (now, ev[1], ev[2])
        pop = getattr(self, '_rosary_pop', None)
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
        prev = getattr(self, '_speed_seen', None)
        self._speed_seen = (sp, bool(mod and mod.get('speed_auto_slow')))
        if prev is not None and sp is not None and prev[0] != sp and prev[1] == self._speed_seen[1]:
            self._speed_pop = (now, sp)

    def speed_flash(self, now=None):
        """How far a speed change announcement has faded, 0 (just now) to 1, or None when there is none (a + / -
        press or the boss auto-slow banner): the panel's speed compartment lights up with it and fades back to its
        bronze, so the eye learns where the speed lives."""
        now = time.time() if now is None else now
        pop, ban = getattr(self, '_speed_pop', None), getattr(self, '_slow_banner', None)
        for ev, span in ((pop, SPEED_POPUP), (ban, SPEED_BANNER)):
            if ev and now - ev[0] <= span:
                return max(0.0, (now - ev[0]) / span)
        return None

    def info_panel_shapes(self, fr, ids, ctx, w, h, now=None):
        """The info panel, left of the track under the gold counter (Info panel setting). Fixed screen position, so
        the game's screen shake does not move it; sizes are points at 1080p, scaled with the window height.

        An iron plaque read at a glance, one row: the heading ('Holy' in gold, 'No Holy' in parchment), a gold star
        in a catacomb room that still holds treasure ('x2' beside it for two or more), the Rosary count with its
        icon and the F1 hint, and the game speed big in its own compartment; the mod's version tiny under the plate
        (to see that an F5 reload took). No sentences, no rune names. The plate
        is as wide as its widest content ('No Holy', or 'Holy' with the star and its count) and keeps that one width
        in every state."""
        k = scale(h)
        now = time.time() if now is None else now
        x0 = round(w * PANEL_LEFT)
        right = w * PANEL_MAX_RIGHT
        if right - x0 < 170 * k:
            log_once('info panel: window too narrow (%dx%d, x0=%.0f)' % (w, h, x0))
            return []
        m = self.panel_model(ids, ctx)
        treasure = None                                     # catacomb rooms only (no frame): treasure still to take here
        if fr is None and self.opt('treasure'):
            try:
                treasure = self.treasure_count() or None
            except Exception:
                log_once('treasure count (panel)')
        tw = self.panel_text_w

        # ---- sizes (1080p points x k)
        pad, gap, rpad = 12 * k, 10 * k, 8 * k              # rpad: the speed compartment's inset from the plate's edge
        slot_w = 78 * k
        hs, num, ricon, ts = int(26 * k), int(22 * k), int(24 * k), int(14 * k)   # heading, count, icon, star count
        hint_size = max(9, int(11 * k))                     # the key hints (9 pt at least: smaller are specks at 720p)
        r = 9 * k                                           # the treasure star
        rosary_w = tw('00', num, 'numeral') + 3 * k + ricon + 4 * k + tw('F1', hint_size, False)
        star_w = 2 * r + 4 * k + tw('x9', ts, True)
        plan = self.build_plan(ids, ctx) if self.opt('plan') else None
        heading = plan['title'] if plan else 'Holy'         # the build's direction ('Holy Bullet') once there is one
        left = max(tw('No Holy', hs, 'display'), tw(heading, hs, 'display') + gap + star_w) + gap + rosary_w
        left = min(left, right - x0 - pad - gap - slot_w - rpad)
        x1 = round(x0 + pad + left + gap + slot_w + rpad)
        y0 = round(h * PANEL_TOP)
        row = round(y0 + max(hs * 1.3 + 18 * k, MIN_PANEL_H * k))   # the top row: tall enough for the speed slot
        plan = self.plan_lines(plan, k, x1 - x0 - 2 * pad) if plan else []
        lead = 1.45                                         # line height / text size in the plan rows
        top, bottom = 13 * k, 14 * k                        # plan rows: room above for the version, below for the rim
        y1 = round(row + (top + sum(r['size'] * lead for r in plan) + bottom if plan else 0))
        slot = (x1 - rpad - slot_w, y0 + rpad, x1 - rpad, row - rpad)
        out = [('plate', x0, y0, x1, y1, round(k, 3), slot)]
        cy = (y0 + row) / 2                                 # the top row, centred in its band

        b = m['build']
        name_end = x0 + pad
        if b:
            name = heading if b['state'] == 'holy' else b['name']
            out.append(('textp', x0 + pad, cy, name, P_GOLD if b['state'] == 'holy' else P_PARCH, hs, 'display'))
            name_end += tw(name, hs, 'display')
        rx = slot[0] - gap - rosary_w                       # the Rosaries start at one spot: a new digit moves nothing
        if m['rosaries'] is not None:
            n = m['rosaries']
            col = P_GREEN if n > 1 else P_AMBER if n == 1 else P_RED
            out.append(('textp', rx, cy, str(n), col, num, 'numeral'))
            ix = rx + tw(str(n), num, 'numeral') + 3 * k
            out.append(('image', ix, cy, 'icon_rosary', ricon, 'w'))    # gold: the game's brown one vanishes on iron
            if m['keys']:                                   # F1 adds 3: small and dim, red with none left
                out.append(('textp', ix + ricon + 4 * k, cy, 'F1', P_RED if n == 0 else P_LABEL, hint_size))
            if n == 0:                                      # dying ends the run: the plate's rim and the icon in red
                i = 3 * k
                out.append(('poly', O.octagon(x0 + i, y0 + i, x1 - i, y1 - i, 9 * k), '', P_RED, max(2, round(2 * k)),
                            ''))
                out.append(('line', ix + 2 * k, cy + ricon * 0.4, ix + ricon - 2 * k, cy - ricon * 0.4, P_RED,
                            max(2, round(3 * k))))
        if treasure:                                        # the player does the finding: just say there is some
            label = 'x%d' % treasure if treasure > 1 else ''
            edge = rx - gap
            sx = edge - (tw(label, ts, True) + 4 * k if label else 0) - r
            if sx - r < name_end + gap and label:           # no room beside 'No Holy': the star alone
                label, sx = '', edge - r
            if sx - r >= name_end:
                out.append(('poly', star(sx, cy, r, r * 0.45), P_GOLD, O.INK, max(1, round(k)), ''))
                if label:
                    out.append(('textp', sx + r + 4 * k, cy, label, P_GOLD, ts, 'serif'))
        if m['speed']:
            out += self.speed_slot_shapes(m['speed'], slot, k, hint_size, now)
        # the version, tiny and dim (an F5 reload shows the new one at once): with plan rows, inside the plate in the
        # gap under the speed slot, above the divider; else just under the plate's left edge
        if plan:                                            # the plan rows under the top row, inside the plate
            out.append(('textp', (slot[0] + slot[2]) / 2, row + 1 * k, 'v' + VERSION, P_LABEL, max(8, int(9 * k)),
                        None, 'center'))
            out.append(('rule', x0 + pad, row + 8 * k, x1 - pad, P_BRASS))
            y = row + top
            cell_w = tw('+100', max(r['size'] for r in plan), True) + 6 * k   # the 'now' column's width
            for r in plan:
                ty = y + r['size'] * lead / 2
                if r.get('parts'):                          # one row in several colours, side by side
                    px = x0 + pad
                    for text, col in r['parts']:
                        out.append(('textp', px, ty, text, col, r['size'], r['style']))
                        px += tw(text, r['size'], True)
                elif r['text']:
                    out.append(('textp', x0 + pad, ty, r['text'], r['color'], r['size'], r['style']))
                for i, (text, col) in enumerate(r['cells'] or ()):              # 'now', then 'run' at the right edge
                    cx = x1 - pad - (len(r['cells']) - 1 - i) * cell_w
                    out.append(('textp', cx, ty, text, col, r['size'], r['style'], 'e'))
                y += r['size'] * lead
        else:
            out.append(('textp', x0 + pad, y1 + 9 * k, 'v' + VERSION, P_LABEL, hint_size))
        return out

    def build_plan(self, ids, ctx):
        """advice.build_plan (Holy Bullet, Holy Fervor), planned once per build (not per purse: gold changes every
        pickup, the plan does not); each new plan is logged ('plan: ...', with the plan's own numbers). None without
        one or on an error."""
        def make():
            plan = AD.build_plan(self.cat, ids, ctx)
            if plan:
                if 'hit' in plan:
                    own = 'hit %s vs HP %s, %s hit' % (plan['hit'], plan['hp'], plan['hits'])
                else:
                    own = 'fervor %.0f%% of the time, %.1f vs %.1f shots/s' % (100 * plan['uptime'], plan['shots_on'],
                                                                               plan['shots_off'])
                log.info('plan: %s: holy %.1f/s, gun %.1f/s, %s, every %.2f s; %s',
                         plan['title'], plan['holy'], plan['gun'], own, plan['interval'],
                         ', '.join('%s now %+.1f%% run %+.1f%%' % (lv['name'], 100 * lv['now'], 100 * lv['run'])
                                   for lv in plan['levers']))
                # the run file keeps a plan only when its title or the runes' order changes (every gem changed it)
                sig = (plan['title'], (ctx or {}).get('stage'), tuple(lv['id'] for lv in plan['levers']))
                if sig != getattr(self, '_plan_sig', None):
                    self._plan_sig = sig
                    runlog.write('plan', {k: v for k, v in plan.items() if k != 'levers'},
                                 stage=((ctx or {}).get('stage') or 0) + 1,
                                 levers=[dict(name=lv['name'], now=round(lv['now'], 4), run=round(lv['run'], 4))
                                         for lv in plan['levers']])
            return plan
        try:
            return self.memo('build plan', (tuple(sorted(ids)), (ctx or {}).get('stage'), (ctx or {}).get('permanent')),
                             make)
        except Exception:
            log_once('info panel: build plan')
            return None

    def plan_lines(self, plan, k, inner):
        """The plan as the panel's lower rows (its title is the panel's heading), a view of what the evaluator sees:
        holy vs gun damage per second (the hit, enemy HP, enemies per bullet and the cast interval go to the log
        only); a 'now / run' header; each rune with its gain share now (a gate's) and over the run (the wall's),
        gold from +10%, dim at nothing. [dict(text, color, size, style, cells=[(text, color)] or None)], set smaller
        when a row would not fit `inner` px (the plate keeps its width)."""
        def pct(p):
            if p is None or abs(p) < 1e-6:
                return '0'
            return '<1' if 0 < p < 0.005 else '%+d' % round(100 * p)

        def tone(p):
            return P_GOLD if p >= AD.FAVOR_SHARE else P_PARCH if p > 1e-6 else P_DIM

        def row(text, color, size, cells=None, parts=None):
            return dict(text=text, color=color, size=size, style='serif', cells=cells, parts=parts)
        holy, gun = 'Holy %d/s' % round(plan['holy']), 'Gun %d/s' % round(plan['gun'])
        rows = [row('%s · %s' % (holy, gun), P_PARCH, 13,                   # each in its own colour
                    parts=[(holy, P_HOLY), (' · ', P_DIM), (gun, P_GUN)])]
        if plan.get('note'):                                # the plan's own numbers (Holy Fervor: its share, shots/s)
            rows.append(row(plan['note'], P_LABEL, 11))
        rows.append(row('', P_LABEL, 10, [('now', P_LABEL), ('run', P_LABEL)]))
        for lv in plan['levers']:
            rows.append(row(lv['name'], P_PARCH if lv['helps'] else P_DIM, 13,
                            [(pct(lv['now']), tone(lv['now'])), (pct(lv['run']), tone(lv['run']))]))
        widest = max(self.panel_text_w(r['text'], r['size'] * k, True)
                     + (len(r['cells']) * self.panel_text_w('+100', r['size'] * k, True) if r['cells'] else 0)
                     for r in rows)
        fit = min(1.0, inner / widest) if widest > 0 else 1.0
        return [dict(r, size=max(8, int(r['size'] * k * fit))) for r in rows]

    def panel_text_w(self, text, size, style):
        """Width in px as drawn: measured with the overlay's real font (style 'display', 'numeral', True = the bold
        serif, False the bold sans); a generous estimate when there is no overlay (tests)."""
        ov = getattr(self, 'ov', None)
        if ov is not None:
            try:
                return ov.measure(text, size, style)
            except Exception:
                log_once('info panel: text measure')
        return len(text) * size * {'display': 0.5, 'numeral': 0.78, True: 0.68}.get(style, 0.6)   # Pirata One is condensed

    def speed_slot_shapes(self, speed, slot, k, hint_size, now):
        """The speed compartment: the number big in its speed colour (numeral face), the chevrons at its top right, the
        keys under it ('+  −', small, label colour) unless the boss auto-slow shows the speed that comes back there.
        While a change is announced the compartment's edge takes the speed colour and fades back to bronze."""
        out = []
        value, scol = speed
        cur, after = (value.split(' → ') + [''])[:2]
        sx = (slot[0] + slot[2]) / 2
        out.append(('image', slot[2] - 12 * k, slot[1] + 11 * k, 'icon_speed', int(13 * k), 'center'))
        big = int((30 if len(cur) <= 3 else 26 if len(cur) <= 4 else 20) * k)
        mid = (slot[1] + slot[3]) / 2 + 1 * k
        out.append(('textp', sx, mid, cur, scol, big, 'numeral', 'center'))
        if after:                                           # the boss auto-slow: the speed that comes back
            out.append(('textp', sx, slot[3] - 8 * k, '→' + after, P_PARCH, int(11 * k), None, 'center'))
        else:
            out.append(('textp', sx, slot[3] - 7 * k, '+  −', P_LABEL, hint_size, None, 'center'))
        fade = self.speed_flash(now)
        if fade is not None:
            out.append(('poly', [slot[0], slot[1], slot[2], slot[1], slot[2], slot[3], slot[0], slot[3]], '',
                        blend(scol, P_BRASS, fade), max(1, int(2 * k)), ''))
        return out
