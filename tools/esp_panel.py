"""The info panel and its popups: build words, Rosaries, game speed (a plaque of single words)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import archetypes as A  # noqa: E402
import overlay as O  # noqa: E402
from esp_common import (
    PANEL_LEFT, PANEL_MAX_RIGHT, PANEL_TEXT_W, PANEL_TOP, PLAQUE_TOP, P_AMBER, P_CYAN, P_GOLD, P_GREEN,
    P_BRASS, P_LABEL, P_PARCH, P_RED, ROSARY_POPUP, SPEED_BANNER, SPEED_POPUP, blend, fit_stats, kicker, log,
    log_once, scale, speed_color, stat_parts
)  # noqa: E402


class PanelMixin:
    """The info panel and its popups: build words, Rosaries, game speed (a plaque of single words)."""

    def speed_shapes(self, w, h):
        """The speed and Rosary plaques (speed_plaques), an error logged once and the frame goes on."""
        try:
            return self.speed_plaques(self.mod(), w, h)
        except Exception:
            log_once('speed banner')
            return []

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
        if not (mod and mod.get('rosary_pending')):   # hidden until the mod has set the run's Rosaries (no stale 0 or partial count)
            m['status'].append(self.rosary_status(revives, bool(mod)))
        if mod and 'speed' in mod:
            m['speed'] = self.speed_status(mod)                     # on the heading line, 1x too: it costs no row
        return m

    def speed_plaques(self, mod, w, h, now=None):
        """The boss auto-slow banner, else the popup after + / - (both at the same spot)."""
        banner = self.speed_banner(mod, w, h, now)
        popup = self.speed_popup(mod, w, h, now)
        return banner or popup or self.rosary_popup(mod, w, h, now)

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
        """A small 'ROSARIES / +3' plaque for ROSARY_POPUP seconds after F4 (and again when they are added): the press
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
        return [('plaque', w / 2, h * PLAQUE_TOP, [kicker('SPEED', k),
                                                       ('%gx' % pop[1], speed_color(pop[1]), int(30 * k), True)])]

    @staticmethod
    def compact_panel(m):
        """The panel everywhere (fight and catacomb rooms): the build name and its first two stat priorities, one
        word each (the panel draws nothing else of the build). The Rosary count always shows."""
        m = dict(m)
        if m.get('build'):
            m['build'] = dict(m['build'], stats=list(m['build'].get('stats') or ())[:2])
        return m

    def speed_flash(self, now=None):
        """How far a speed change announcement has faded, 0 (just now) to 1, or None when there is none (the + / -
        popup or the boss auto-slow banner): the panel's speed compartment lights up with it and fades back to its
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

        Unga bunga: an iron plaque you read at a glance. The build name is the heading (display face; gold
        committed, amber leaning with a '?', parchment open) with the Rosary count at its right end; under it, on one
        line in amber, what to find more of or less of, each with a triangle for its direction: green up for more
        ('▲ Holy'), red down for less; the build's weight is the last word of that line, text like the stats
        ('▲ Fire Rate  ▼ Weight': keep weight low; green up: heavy is fine), none when the build has no stance or is
        open. No rune names here: the runes are on the gate and the wall. Icons were tried: the game's rune and gem pictures did not say what they
        were. The game speed sits big in its own compartment at the right end (colour by speed, lit and fading while
        a change is announced). The Rosary count and the speed are set in the numeral face (Cinzel). The version is
        in the log, not on the panel.
        The plaque itself has no sentences."""
        k = scale(h)
        now = time.time() if now is None else now
        x0 = round(w * PANEL_LEFT)
        right = w * PANEL_MAX_RIGHT
        if right - x0 < 170 * k:
            log_once('info panel: window too narrow (%dx%d, x0=%.0f)' % (w, h, x0))
            return []
        m = self.compact_panel(self.panel_model(ids, ctx))
        ov = getattr(self, 'ov', None)
        treasure = None                                     # catacomb rooms only (no frame): treasure still to take here
        if fr is None and self.opt('treasure'):
            try:
                treasure = self.treasure_count() or None
            except Exception:
                log_once('treasure count (panel)')

        def text_w(text, size, style):
            """Width in px as drawn: measured with the overlay's real font (style True = the bold serif, False the
            bold sans, or 'display'); a generous estimate when there is no overlay (tests)."""
            if ov is not None:
                try:
                    return ov.measure(text, size, style)
                except Exception:
                    log_once('info panel: text measure')
            return len(text) * size * {'display': 0.5, 'numeral': 0.78, True: 0.68}.get(style, 0.6)   # Pirata One is condensed

        b = m['build']
        # ---- sizes (1080p points x k)
        pad = 12 * k
        rpad = 8 * k                                        # the compartment's inset from the plate's right edge
        top = 9 * k                                         # air above the heading and under the last line (centred)
        hs = int(24 * k)                                    # heading
        head_h = hs * 1.3
        ws = int(15 * k)                                    # the word lines
        line_h = ws * 1.5
        slot_w = 78 * k                                     # the speed compartment
        num = int(22 * k)                                   # the Rosary count (numeral face)
        ricon = int(24 * k)
        hint_size = max(9, int(11 * k))                     # the key hints: F4 by the Rosaries, + - in the slot (9 pt
                                                            # at least: smaller read as specks at 720p)

        name = ''
        col = P_PARCH
        if b:
            name = 'Open' if b['state'] == 'open' else b['name'] + ('?' if b['state'] == 'leaning' else '')
            col = {'committed': P_GOLD, 'leaning': P_AMBER}.get(b['state'], P_PARCH)
        stats = list(b.get('stats') or ()) if b else []      # the panel: the build's name, then what to find more/less of
        weight = b.get('weight') if b and b['state'] != 'open' else None     # 'light' / 'heavy': the last stat word
        rosary = self.rosary_block(m, text_w, num, ricon, hint_size, k)

        room = min(right - x0 - pad - slot_w - 10 * k - rpad, PANEL_TEXT_W * k)    # the widest the left part may get
        arrow = ws * 0.8                                     # a stat's direction triangle (side, px): big enough to read
        arrow_gap = 6 * k                                    # triangle to its word
        stat_gap = 20 * k                                    # between stats
        weight_word = {'light': '−Weight', 'heavy': 'Weight'}.get(weight)     # down: keep it low; up: carry it

        def row_w(items):
            return sum(text_w(stat_parts(w)[0], ws, True) + arrow + arrow_gap for w in items)                 + stat_gap * (len(items) - 1)
        stat_line = fit_stats(stats, weight_word, row_w, room)
        lines = [stat_line] if stat_line else []
        x1 = round(x0 + pad + room + 10 * k + slot_w + rpad)    # one width whatever the content: the plate never changes shape
        y0 = round(h * PANEL_TOP)
        rows = max(1, len(lines)) + (1 if treasure else 0)      # always a stat row: the plate keeps its height too
        y1 = round(y0 + top + head_h + 2 * k + line_h * rows + top)
        slot = (x1 - rpad - slot_w, y0 + rpad, x1 - rpad, y1 - rpad)
        out = [('plate', x0, y0, x1, y1, round(k, 3), slot)]

        xt = x0 + pad
        cy = y0 + top + head_h / 2
        if name:
            out.append(('textp', xt, cy, name, col, hs, 'display'))
        if rosary:                                          # '3' then the rosary, at the heading's right end
            count, hint, rcol, hcol, rw = rosary
            rx = slot[0] - 10 * k - rw
            out.append(('textp', rx, cy, count, rcol, num, 'numeral'))
            ix = rx + text_w(count, num, 'numeral') + 3 * k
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

        if treasure:                                        # a gold diamond and 'Treasure here': the player does the finding
            ly = y + line_h / 2
            d = half * 0.9
            out.append(('poly', [xt + d, ly - d, xt + 2 * d, ly, xt + d, ly + d, xt, ly], P_GOLD, O.INK, max(1, round(k)), ''))
            out.append(('textp', xt + 2 * d + arrow_gap, ly, 'Treasure here' if treasure == 1 else 'Treasure x%d' % treasure,
                        P_GOLD, ws, 'serif'))
            y += line_h

        if m['speed']:
            out += self.speed_slot_shapes(m['speed'], slot, k, hint_size, now)
        return out

    @staticmethod
    def rosary_block(m, text_w, num, ricon, hint_size, k):
        """(count, hint, count colour, hint colour, width) of the panel's Rosary count with its F4 hint, or None when
        the panel has no Rosary status. The width counts the rosary icon after the number."""
        if not m['status']:
            return None
        text, rcol = m['status'][0]
        count, rest = (text.split(' · ', 1) + [''])[:2]      # '0 · F4 +3': the key that adds 3
        rest = rest.split(' ')[0]                            # 'F4'
        # the key that adds Rosaries, always there with the mod: small and dim, red with none left
        hint, hcol = (rest, rcol) if rest else ('F4', P_LABEL) if m.get('keys') else ('', rcol)
        return (count, hint, rcol, hcol, text_w(count, num, 'numeral') + 3 * k + ricon
                + (4 * k + text_w(hint, hint_size, False) if hint else 0))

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
