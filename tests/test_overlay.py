"""Overlay drawing logic without the game: warnings on dangerous enemies, memo cache, box helper.
python -m unittest discover tests"""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import esp  # noqa: E402

RED, GOLD = esp.RED, '#ffd84a'
GEM_RED = '#ff4a3a'                          # the old priest chevron colour (damage gem)


def make_esp(**opts):
    e = esp.Esp.__new__(esp.Esp)
    e.opts = dict(esp.DEFAULT_OPTS, **opts)
    e.projector = lambda fr, w, h: (lambda p: (p[0] * 100 + 500, 800 - p[1] * 100 - p[2] * 10))   # fake camera
    return e


def enemy(name='Imp', hp=10, z=5.0, item=None, boss=False):
    return dict(name=name, hp=hp, pos=(0.0, 0.0, z), item=item, boss=boss, size=1)


def frame(*enemies):
    return dict(player=(0.0, 0.0, 0.0), enemies=list(enemies))


def badges(shapes):
    return badges_of(shapes, RED)


def badges_of(shapes, col):
    """warning signs of one colour: the caution triangles (white rim) as opposed to key-target chevrons"""
    return [s for s in shapes if s[0] == 'poly' and s[2] == col and s[3] == '#ffffff']


def plaque_lines(shapes):
    """The text lines of every plaque, in order (the shape tuple layout is known here only)."""
    return [line[0] for s in shapes if s[0] == 'plaque' for line in s[3]]


def polys(shapes, col):
    return [s for s in shapes if s[0] == 'poly' and s[2] == col]


class GuideShapes(unittest.TestCase):
    def test_one_shot_enemy_gets_a_red_badge(self):
        out = make_esp().guide_shapes(frame(enemy(hp=500)), 1000, 800, hp_now=400, armor=50)
        self.assertEqual(len(badges(out)), 1)

    def test_armor_can_save_you(self):
        out = make_esp().guide_shapes(frame(enemy(hp=420)), 1000, 800, hp_now=400, armor=50)
        self.assertEqual(badges(out), [])
        self.assertEqual(len(badges_of(out, esp.HEAVY_HIT_COLOR)), 1)          # 370 of 400: still a heavy hit

    def test_heavy_hit_gets_an_orange_warning_not_a_red_one(self):
        out = make_esp().guide_shapes(frame(enemy(hp=320)), 1000, 800, hp_now=400)      # 80% of your HP
        self.assertEqual((len(badges(out)), len(badges_of(out, esp.HEAVY_HIT_COLOR))), (0, 1))

    def test_no_rings_on_the_floor(self):
        """The triangle says it; a ring at the feet of every deadly enemy buried the screen in a crowd."""
        deadly = make_esp().guide_shapes(frame(enemy(hp=500)), 1000, 800, hp_now=400)
        self.assertFalse([s for s in deadly if s[0] == 'path'])

    def test_triangles_are_small(self):
        out = make_esp().guide_shapes(frame(enemy(hp=500, z=1.0)), 1000, 800, hp_now=400)   # close: big on screen
        tri = [s[1] for s in out if s[0] == 'poly'][0]
        self.assertLessEqual(max(tri[0::2]) - min(tri[0::2]), 2 * 1.3 * esp.DEADLY_SIZE[1] * 1.13)

    def test_only_the_nearest_threats_are_marked(self):
        crowd = [enemy(hp=500, z=z) for z in (6.0, 2.0, 5.0, 3.0, 4.0)]
        out = make_esp().guide_shapes(frame(*crowd), 1000, 800, hp_now=400)
        self.assertEqual(len(badges(out)), esp.MAX_WARNINGS)
        self.assertEqual(esp.MAX_WARNINGS, 3)

    def test_heavy_hits_are_marked_only_when_you_are_hurt(self):
        hurt = make_esp().guide_shapes(frame(enemy(hp=320)), 1000, 800, hp_now=400, hp_max=1000)    # 40% HP
        fine = make_esp().guide_shapes(frame(enemy(hp=320)), 1000, 800, hp_now=400, hp_max=500)     # 80% HP
        self.assertEqual(len(badges_of(hurt, esp.HEAVY_HIT_COLOR)), 1)
        self.assertEqual(fine, [])

    def test_warnings_are_triangles_with_no_pointer(self):
        out = make_esp().guide_shapes(frame(enemy(hp=500)), 1000, 800, hp_now=400)
        self.assertEqual([len(s[1]) for s in out if s[0] == 'poly'], [6])      # one 3-point triangle, nothing else
        self.assertTrue([s for s in out if s[0] == 'text' and s[3] == '!'])

    def test_a_hit_below_the_share_gets_no_warning(self):
        self.assertEqual(make_esp().guide_shapes(frame(enemy(hp=280)), 1000, 800, hp_now=400), [])   # 70%

    def test_heavy_warning_range_is_longer_than_the_one_shot_range(self):
        z = (esp.ONE_SHOT_RANGE + esp.HEAVY_HIT_RANGE) / 2
        lethal = make_esp().guide_shapes(frame(enemy(hp=500, z=z)), 1000, 800, hp_now=400)
        self.assertEqual((len(badges(lethal)), len(badges_of(lethal, esp.HEAVY_HIT_COLOR))), (0, 1))
        far = make_esp().guide_shapes(frame(enemy(hp=320, z=esp.HEAVY_HIT_RANGE + 1)), 1000, 800, hp_now=400)
        self.assertEqual(far, [])

    def test_far_enemy_is_not_flagged_yet(self):
        far = enemy(hp=500, z=esp.ONE_SHOT_RANGE + 3)
        self.assertEqual(make_esp().guide_shapes(frame(far), 1000, 800, hp_now=400), [])

    def test_boss_is_never_flagged(self):
        out = make_esp().guide_shapes(frame(enemy(hp=9999, boss=True)), 1000, 800, hp_now=400)
        self.assertEqual(out, [])

    def test_every_feature_is_on_by_default(self):
        self.assertEqual([k for k, v in esp.DEFAULT_OPTS.items() if not v], [])

    def test_priests_and_imps_get_no_mark(self):
        """The game marks them itself; the chevrons were noise. Only a dangerous hit gets a mark."""
        crowd = frame(enemy('Priest', item='gem_damage'), enemy('GoldenImp'), enemy('MarkImp'))
        self.assertEqual(make_esp().guide_shapes(crowd, 1000, 800, hp_now=400), [])
        self.assertNotIn('targets', esp.DEFAULT_OPTS)

    def test_a_deadly_priest_gets_the_warning_only(self):
        out = make_esp().guide_shapes(frame(enemy('Priest', item='gem_damage', hp=500)), 1000, 800, hp_now=400)
        self.assertEqual((len(polys(out, GEM_RED)), len(badges(out))), (0, 1))

    def test_no_troll_blast_ring(self):
        e = make_esp()
        troll = dict(enemy('Troll', z=6.0), troll=True)
        self.assertEqual(e.hazard_shapes(frame(troll, enemy('Priest', item='gem_damage', z=6.5)), 1000, 800), [])

    def test_danger_switch_turns_the_warning_off(self):
        out = make_esp(danger=False).guide_shapes(frame(enemy(hp=500)), 1000, 800, hp_now=400)
        self.assertEqual(out, [])


class GateMark(unittest.TestCase):
    ROWS = [dict(id='a', value=5.0), dict(id='b', value=1.0)]

    def gate(self, z):
        return dict(left='a', right='b', pos=(0.0, 0.0, z))

    def test_mark_appears_only_close_to_the_gate(self):
        e = make_esp()
        near = e.gate_shapes(frame(), self.gate(esp.GATE_RANGE - 1), self.ROWS, 1000, 800)
        far = e.gate_shapes(frame(), self.gate(esp.GATE_RANGE + 1), self.ROWS, 1000, 800)
        self.assertEqual((len(near), far), (1, []))

    NO_PICK = [dict(id='a', value=None, pick=False, either='neither feeds your build'), dict(id='b', value=None)]

    def test_a_gate_without_a_pick_says_either_is_fine(self):
        """No pick is still advice: a free choice, said at the gate's centre, with no check mark on either half."""
        e = make_esp()
        e.state = {'rerolls': 0}
        out = e.gate_shapes(frame(), self.gate(5), self.NO_PICK, 1000, 800)
        self.assertEqual(len(out), 1)                                      # one small plaque in the house style
        kind, cx, top, lines = out[0]
        self.assertEqual((kind, cx, [(t, serif) for t, _, _, serif in lines]), ('plaque', 500, [('Either', True)]))
        self.assertLess(lines[0][2], esp.O.PLATE_MIN_SIZE)                 # small: one word, not a banner

    def test_gate_word_is_small_plain_text_beside_the_mark(self):
        """No plaque: the word sits right of the badge, small enough to stay unframed, both lifted over the gate."""
        e = make_esp()
        e.smoothed = lambda name, ident, p: p
        badge, word = e.gate_shapes(frame(), self.gate(5), [dict(self.ROWS[0], short='Holy'), self.ROWS[1]], 1000, 800)
        mark = e.projector(frame(), 1000, 800)((1.75 if self.ROWS[0]['id'] == 'b' else -1.75, esp.GATE_HEIGHT, 5))
        self.assertAlmostEqual(badge[2], mark[1] - esp.GATE_TEXT_LIFT, places=3)
        self.assertEqual((word[0], word[2], word[3]), ('textl', badge[2], 'Holy'))
        self.assertGreater(word[1], badge[1])
        self.assertLess(word[5], esp.O.PLATE_MIN_SIZE)

    def test_with_dice_it_says_no_need_to_reroll(self):
        e = make_esp()
        e.state = {'rerolls': 2}
        out = e.gate_shapes(frame(), self.gate(5), self.NO_PICK, 1000, 800)
        self.assertEqual(out[0][3][0][0], 'Either')                        # dice or not: just 'Either'

    def test_a_pick_shows_its_short_label_not_the_reason(self):
        rows = [dict(self.ROWS[0], fit=0.9, short='Plague',
                     why='pivot into Plague propagation (core rune), away from your Holy build. Next: x'), self.ROWS[1]]
        out = make_esp().gate_shapes(frame(), self.gate(5), rows, 1000, 800)
        self.assertEqual(out[1][3], 'Plague')
        bad = [dict(self.ROWS[0], fit=-0.3, short='Off-build', why='off-build: dilutes'), self.ROWS[1]]
        self.assertEqual(make_esp().gate_shapes(frame(), self.gate(5), bad, 1000, 800)[1][3], 'Lesser evil')

    def test_when_a_reroll_is_advised_the_plaque_speaks_alone(self):
        e = make_esp()
        e.state = {'rerolls': 2}
        e.gate_reroll = dict(reroll=True, why='both runes work against your build', hope=['Holy Bash'], dice=2)
        self.assertEqual(e.gate_shapes(frame(), self.gate(5), self.NO_PICK, 1000, 800), [])
        lines = plaque_lines(e.reroll_shapes(frame(), self.gate(5), 1000, 800, self.NO_PICK))
        self.assertEqual(lines[0], '↻ Reroll')
        self.assertEqual(lines[-1], 'Else: either')

    def test_far_gate_says_nothing_yet(self):
        e = make_esp()
        e.state = {'rerolls': 0}
        self.assertEqual(e.gate_shapes(frame(), self.gate(esp.GATE_RANGE + 1), self.NO_PICK, 1000, 800), [])

    def test_mark_sits_on_the_recommended_half(self):
        e = make_esp()
        left = e.gate_shapes(frame(), self.gate(5), self.ROWS, 1000, 800)[0]
        right = e.gate_shapes(frame(), self.gate(5), self.ROWS[::-1], 1000, 800)[0]
        self.assertLess(left[1], right[1])


def panel_esp(build, mod=None):
    e = make_esp()
    e.mod_info = (lambda: mod) if mod is not None else None
    e.memo = lambda key, bk, fn: build if key == 'panel_build' else None
    e.build_key = lambda ids, ctx: 0
    return e


STATUS = dict(state='committed', name='Status', strength=1, rows=[('Seek', 'Fire · Plague · Aura · Spread', False)],
              seek=['Fire', 'Plague', 'Aura', 'Spread'], stats=['Fire Rate', 'Bash'], weight='light')


def serif_esp(build, mod=None):
    """panel_esp with a font measure about as wide as the overlay's bold serif (the no-overlay estimate is wider)."""
    e = panel_esp(build, mod)
    e.ov = types.SimpleNamespace(measure=lambda text, size, style=True: len(text) * size * 0.5)
    return e


def plate_of(shapes):
    return next(s for s in shapes if s[0] == 'plate')


class InfoPanel(unittest.TestCase):
    """Unga bunga: an iron plaque read at a glance. Name, Rosaries, the runes to seek and the stat priorities one
    word each, the speed big in its own slot, the version tiny. No sentences on the plaque."""

    def test_camera_shake_does_not_move_the_panel(self):
        e = panel_esp(dict(state='open', name='Open build', strength=0, rows=[('Until', 'Focus · Pierce', False)],
                           seek=['Focus'], stats=[]))
        still = e.info_panel_shapes(frame(), [], {}, 1920, 1080)
        e.projector = lambda fr, w, h: (lambda p: (p[0] * 100 + 537, 790 - p[2] * 12))     # the camera shook
        self.assertEqual(e.info_panel_shapes(frame(), [], {}, 1920, 1080), still)
        self.assertTrue(still)

    def test_the_build_name_is_the_heading_and_open_says_open(self):
        for b, word in ((STATUS, 'Status'), (dict(STATUS, state='leaning'), 'Status?'),
                        (dict(state='open', name='Open build', strength=0, rows=[], seek=[], stats=[]), 'Open')):
            texts = [s[3] for s in panel_esp(b).info_panel_shapes(None, [], {}, 1920, 1080) if s[0] == 'textp']
            self.assertEqual(texts[0], word)

    def test_runes_then_stats_one_word_each(self):
        """The panel: the build's name, then one line in amber of what to find more of (green up) or less of (red
        down). No rune names on the plaque, no dot separators."""
        out = serif_esp(dict(STATUS, weight=None)).info_panel_shapes(None, [], {}, 1920, 1080)   # weight: its own test
        texts = [s for s in out if s[0] == 'textp']
        self.assertFalse([s for s in texts if s[3] in ('Fire', 'Plague', 'Aura', 'Spread')])   # no runes
        stats = [s for s in texts if s[3] in ('Fire Rate', 'Bash')]
        self.assertEqual([s[3] for s in stats], ['Fire Rate', 'Bash'])
        self.assertTrue(all(s[4] == esp.P_AMBER for s in stats))
        self.assertEqual(stats[0][2], stats[1][2])                      # one line
        self.assertLess(stats[0][1], stats[1][1])                       # left to right
        self.assertFalse([s for s in texts if '·' in s[3] or '−' in s[3]])
        tris = [s for s in out if s[0] == 'poly' and s[2] in (esp.P_GREEN, esp.P_RED)]
        self.assertEqual([t[2] for t in tris][:2], [esp.P_GREEN, esp.P_GREEN])   # more Fire Rate, more Bash
        self.assertLess(tris[0][1][1], tris[0][1][3])                    # the up triangle's apex is above its base
        self.assertFalse([s for s in out if s[0] == 'image' and s[3].startswith('item_')])

    def test_the_weight_mark(self):
        """Weight divides fire rate: the panel says per build whether to keep it low (red down) or carry it (green
        up), as the word 'Weight' right after the stats on their line, like a stat ('▲ Fire Rate  ▼ Weight'). No
        icon. Open and unjudged builds: no word."""
        for stance, col in (('light', esp.P_RED), ('heavy', esp.P_GREEN)):
            out = serif_esp(dict(STATUS, weight=stance)).info_panel_shapes(None, [], {}, 1920, 1080)
            self.assertFalse([s for s in out if s[0] == 'image' and s[3] == 'icon_weight'], stance)
            words = [s for s in out if s[0] == 'textp' and s[3] in ('Fire Rate', 'Bash', 'Weight')]
            self.assertEqual(words[-1][3], 'Weight', stance)                    # last on the line
            self.assertEqual(len({w[2] for w in words}), 1, stance)             # one line
            self.assertEqual(words[-1][4], esp.P_AMBER)                         # text like the stats
            mark = [s for s in out if s[0] == 'poly' and s[2] in (esp.P_GREEN, esp.P_RED)][-1]
            self.assertEqual(mark[2], col, stance)
            apex, base = mark[1][1], mark[1][3]
            self.assertTrue(apex > base if stance == 'light' else apex < base, stance)
            self.assertLess(words[-2][1], mark[1][0])                           # after the stat before it
            self.assertLess(mark[1][0], words[-1][1])                           # the triangle, then the word
        for b in (dict(STATUS, weight=None), dict(STATUS, state='open', weight='light')):
            out = panel_esp(b).info_panel_shapes(None, [], {}, 1920, 1080)
            self.assertFalse([s for s in out if s[0] == 'textp' and s[3] == 'Weight'])

    def test_the_weight_word_survives_a_narrow_panel(self):
        """Stats are dropped from the end to make room: the weight word itself always shows."""
        wide = lambda text, size, style=True: len(text) * size * 0.72
        e = panel_esp(dict(STATUS, stats=['Supercalifragilistic', 'Expialidocious'], weight='light'))
        e.ov = types.SimpleNamespace(measure=wide)
        texts = [s[3] for s in e.info_panel_shapes(None, [], {}, 1280, 720) if s[0] == 'textp']
        self.assertIn('Weight', texts)

    def test_the_plate_keeps_one_width_whatever_the_content(self):
        """The screenshot: the panel jumped wider and narrower as the build changed. Its width is the window's, not
        the text's: Open, one rune and a full build all draw the same plate."""
        builds = [dict(state='open', name='Open build', strength=0, rows=[], seek=[], stats=[]),
                  dict(STATUS, seek=['Fire']), STATUS]
        widths = {plate_of(panel_esp(b).info_panel_shapes(None, [], {}, 1920, 1080))[3]
                  - plate_of(panel_esp(b).info_panel_shapes(None, [], {}, 1920, 1080))[1] for b in builds}
        self.assertEqual(len(widths), 1, widths)

    def test_words_that_do_not_fit_are_dropped_from_the_end(self):
        wide = lambda text, size, style=True: len(text) * size * 0.72
        e = panel_esp(dict(STATUS, stats=['Supercalifragilistic', 'Expialidocious', 'Antidisestablishment'],
                           weight=None))
        e.ov = types.SimpleNamespace(measure=wide)
        texts = [s[3] for s in e.info_panel_shapes(None, [], {}, 1280, 720) if s[0] == 'textp']
        self.assertIn('Supercalifragilistic', texts)
        self.assertNotIn('Antidisestablishment', ' '.join(texts))

    def test_speed_has_its_own_slot_big_and_lit_when_not_1x(self):
        for sp, col in ((1.0, esp.P_DIM), (2.0, esp.P_CYAN)):
            out = panel_esp(STATUS, dict(speed=sp)).info_panel_shapes(None, [], {}, 1920, 1080)
            slot = plate_of(out)[6]
            num = next(s for s in out if s[0] == 'textp' and s[3] == '%gx' % sp)
            self.assertEqual(num[4], col)
            self.assertTrue(slot[0] < num[1] < slot[2] and slot[1] < num[2] < slot[3])
            name = next(s for s in out if s[0] == 'textp' and s[3] == 'Status')
            self.assertGreater(num[5], name[5])                         # bigger than the heading

    def test_the_slot_lights_while_a_speed_change_is_announced(self):
        e = panel_esp(STATUS, dict(speed=2.0))
        lit = lambda out: [s for s in out if s[0] == 'poly' and s[3] == esp.P_CYAN]
        self.assertFalse(lit(e.info_panel_shapes(None, [], {}, 1920, 1080, now=100.0)))
        e._speed_pop = (100.0, 2.0)
        self.assertTrue(lit(e.info_panel_shapes(None, [], {}, 1920, 1080, now=100.5)))
        self.assertFalse(lit(e.info_panel_shapes(None, [], {}, 1920, 1080, now=100 + esp.SPEED_POPUP + 1)))

    def test_boss_auto_slow_shows_the_speed_that_comes_back(self):
        out = panel_esp(STATUS, dict(speed=1.0, speed_auto_slow=True, speed_after=2.5)).info_panel_shapes(
            None, [], {}, 1920, 1080)
        texts = [s[3] for s in out if s[0] == 'textp']
        self.assertIn('1x', texts)
        self.assertIn('→2.5x', texts)

    def test_the_version_is_there_small(self):
        out = panel_esp(STATUS).info_panel_shapes(None, [], {}, 1920, 1080)
        v = [s for s in out if s[0] == 'textp' and s[3] == 'v' + esp.VERSION]
        self.assertEqual(len(v), 1)
        self.assertLessEqual(v[0][5], 9)
        p = plate_of(out)
        self.assertTrue(p[1] < v[0][1] <= p[3] and p[2] < v[0][2] < p[4])

    def test_the_lit_row_when_the_demon_talks_about_it(self):
        e = panel_esp(STATUS)
        e.voice_of().say('news', 'Status. Burn.', row='Seek')
        out = e.info_panel_shapes(frame(), [], {}, 1920, 1080)
        self.assertTrue([s for s in out if s[0] == 'poly' and s[2] == esp.P_GREEN])

    def test_nothing_runs_past_the_plate(self):
        wide = lambda text, size, style=True: len(text) * size * 0.72
        b = dict(STATUS, name='Supercalifragilistic', seek=['Lightning', 'Collapse', 'Destroyer'])
        for w, h in ((1920, 1080), (1280, 720), (2560, 1440), (1280, 1024)):
            e = panel_esp(b, dict(speed=1.25))
            e.ov = types.SimpleNamespace(measure=wide)
            out = e.info_panel_shapes(None, [], {}, w, h)
            p = plate_of(out)
            self.assertLessEqual(p[3], w * esp.PANEL_MAX_RIGHT + 1, (w, h))
            for s in out:
                if s[0] == 'textp' and s[5] == int(15 * esp.scale(h)):
                    self.assertLessEqual(s[1] + wide(s[3], s[5]), p[6][0], (w, s[3]))   # left of the slot

    def test_the_panel_is_small(self):
        out = panel_esp(STATUS, dict(speed=1.0)).info_panel_shapes(None, ['trinket_revive'] * 3, {}, 1920, 1080)
        p = plate_of(out)
        self.assertLessEqual(p[4] - p[2], 120)
        self.assertLessEqual(p[3] - p[1], 330)

    def test_panel_sits_high_enough(self):
        self.assertLessEqual(esp.PANEL_TOP, 0.37)

    def test_rosaries_always_show_as_a_number_and_an_icon(self):
        e = panel_esp(STATUS)
        for fr in (frame(), None):
            for n, col in ((3, esp.P_GREEN), (1, esp.P_AMBER)):
                e.info_panel_shapes(fr, ['trinket_revive'] * n, {}, 1920, 1080)
                out = e.info_panel_shapes(fr, ['trinket_revive'] * n, {}, 1920, 1080, now=1e9)
                num = [s for s in out if s[0] == 'textp' and s[3] == str(n)]
                icon = [s for s in out if s[0] == 'image' and s[3] == 'icon_rosary']
                self.assertEqual((len(num), len(icon), num[0][4]), (1, 1, col), (fr, n))
                self.assertGreater(icon[0][1], num[0][1])                 # the number, then the icon

    def test_no_rosaries_says_the_key(self):
        self.assertEqual(esp.Esp.rosary_status(0, True), ('0 · F4 +3', esp.P_RED))
        self.assertEqual(esp.Esp.rosary_status(0, False), ('0', esp.P_RED))
        out = panel_esp(STATUS, dict(speed=1.0)).info_panel_shapes(None, [], {}, 1920, 1080)
        self.assertIn('F4', [s[3] for s in out if s[0] == 'textp'])

    def test_the_keys_are_hinted_small(self):
        """F4 (adds Rosaries) by the Rosary count and + - (game speed) in the speed slot: small, in the label colour, there
        whenever the mod runs. Without the mod neither key does anything: no hints."""
        out = panel_esp(STATUS, dict(speed=1.0)).info_panel_shapes(None, ['trinket_revive'] * 3, {}, 1920, 1080)
        texts = {s[3]: s for s in out if s[0] == 'textp'}
        icon = next(s for s in out if s[0] == 'image' and s[3] == 'icon_rosary')
        self.assertEqual(texts['F4'][4], esp.P_LABEL)
        self.assertGreater(texts['F4'][1], icon[1])                          # after the rosary icon
        self.assertLess(texts['F4'][5], texts['3'][5])                       # smaller than the count
        slot = plate_of(out)[6]
        keys = texts['+  −']
        self.assertTrue(slot[0] < keys[1] < slot[2] and slot[1] < keys[2] < slot[3])   # inside the speed slot
        self.assertGreater(keys[2], texts['1x'][2])                          # under the speed
        self.assertEqual(keys[4], esp.P_LABEL)
        bare = [s[3] for s in panel_esp(STATUS).info_panel_shapes(None, ['trinket_revive'] * 3, {}, 1920, 1080)
                if s[0] == 'textp']
        self.assertNotIn('F4', bare)
        self.assertNotIn('+  −', bare)

    def test_the_rosary_icon_is_drawn(self):
        import demon_art
        self.assertIn('icon_rosary', demon_art.GENERATORS)
        self.assertEqual(demon_art.GENERATORS['icon_rosary'](24).size, (24, 24))

    def test_the_rosary_hangs_diagonally(self):
        """Turned 45 degrees: the loop of beads at the top left, the cross (upright) at the bottom right."""
        import demon_art
        a = demon_art.GENERATORS['icon_rosary'](48).getchannel('A')
        ink = lambda box: sum(a.crop(box).tobytes())
        tl, tr, bl, br = ink((0, 0, 24, 24)), ink((24, 0, 48, 24)), ink((0, 24, 24, 48)), ink((24, 24, 48, 48))
        self.assertGreater(tl, tr * 1.2)
        self.assertGreater(br, bl * 1.2)

    def test_panel_shows_in_the_shop(self):
        e = make_esp()
        e.state = {}
        e.lv = types.SimpleNamespace(singleton=lambda name: 1,
                                     g=types.SimpleNamespace(ptr=lambda *a: 2,
                                                             learn=lambda p: 'CatacombsInteractionManager_Shop'))
        e.shop_shapes = lambda cur, ids, ctx, w, h: [('text', 960, 180, '★ Candelabra', '#6dff3a', 22)]
        e.info_panel_shapes = lambda fr, ids, ctx, w, h: [('rule', 1, 2, 3, '#8c6a36')]
        e.secret_shapes = lambda w, h: []
        e.declutter = lambda out: out
        out = e.catacombs_shapes([], {}, 1920, 1080)
        self.assertIn(('rule', 1, 2, 3, '#8c6a36'), out)
        self.assertIn('★ Candelabra', [s[3] for s in out if s[0] == 'text'])

    def catacombs(self, room, **state):
        e = make_esp()
        e.state = dict(state)
        e.lv = types.SimpleNamespace(singleton=lambda name: 1,
                                     g=types.SimpleNamespace(ptr=lambda *a: 2, learn=lambda p: room))
        e.info_panel_shapes = lambda fr, ids, ctx, w, h: [('rule', 1, 2, 3, '#8c6a36')]
        e.secret_shapes = lambda w, h: []
        e.banwall_shapes = lambda cur, ids, ctx, w, h: []
        e.declutter = lambda out: out
        return e

    def test_panel_shows_in_every_catacomb_room(self):
        """The screenshot: a treasure room with a 'gold bonus' ring, but no panel, so the demon pointing at it was
        silent. The panel (and the demon on it) belongs in every room, not only the shop."""
        for room in (None, 'CatacombsInteractionManager_BanWall', 'CatacombsInteractionManager_Something'):
            out = self.catacombs(room).catacombs_shapes([], {}, 1920, 1080)
            self.assertIn(('rule', 1, 2, 3, '#8c6a36'), out, room)

    def test_panel_shows_at_the_permanent_rune_pick(self):
        e = self.catacombs(None, state='choosePermanentRune')
        e.rune_pick_status = lambda why, rc: None
        out = e.catacombs_shapes([], {}, 1920, 1080)          # no runes offered yet: no pick advice, still the panel
        self.assertIn(('rule', 1, 2, 3, '#8c6a36'), out)

    def test_panel_can_still_be_turned_off_in_the_catacombs(self):
        e = self.catacombs(None)
        e.opts['panel'] = False
        self.assertEqual(e.catacombs_shapes([], {}, 1920, 1080), [])


class SecretLabels(unittest.TestCase):
    def esp_with_trivia(self, unlocked):
        e = make_esp()
        e.cat = types.SimpleNamespace(items={})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(
            ptr=lambda *a: a[-1], mstr=lambda p: 'S3' if p == 'triviaID' else None,
            q=lambda p: 1, static=lambda *a: 1, list_str=lambda p: list(unlocked)))
        return e

    def test_an_unlocked_trivia_page_is_not_labelled(self):
        """The screenshot: 'trivia S3: click' over a spot with nothing to click. The game hides the
        page once its trivia is unlocked (CatacombsSecretTrivia.Update: parent.SetActive(!unlockedTrivia.Contains(
        triviaID))), and S3 was unlocked in an earlier run."""
        self.assertIsNone(self.esp_with_trivia(['A1', 'S3']).secret_label('CatacombsSecretTrivia', 0x10))

    def test_a_trivia_page_still_to_find_is_labelled(self):
        self.assertEqual(self.esp_with_trivia(['A1']).secret_label('CatacombsSecretTrivia', 0x10),
                         'Trivia S3: click')


class HolyGemTreasure(unittest.TestCase):
    """A holy gem spot gives something only with a holy effect (CatacombsTreasureSpot.TryObtain calls
    Player.HasHoly). The screenshot: 'holy gem' ringed in a Status run holding holy gems, and nothing to take."""

    def esp(self, bonuses):
        e = make_esp()
        e.cat = types.SimpleNamespace(items={'x': {'typeName': 'trinket', 'bonuses': [
            {'type': t, 'amount': 1} for t in bonuses]}})
        e.state = {'items': ['x']}
        e.treasure_data = lambda: {'spot': (5, False)}
        e.unlocked_trivia = lambda: set()
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 0, mstr=lambda p: None))
        hs = sys.modules['heapscan']
        self.addCleanup(setattr, hs, 'go_name', hs.go_name)
        hs.go_name = lambda g, obj: 'spot'
        return e

    def test_hidden_without_a_holy_effect(self):
        # holy cooldown from holy gems is a 'holy...' bonus, but not a holy effect
        self.assertIsNone(self.esp(['holyCooldown']).secret_label('CatacombsTreasureSpot', 1))

    def test_shown_with_a_holy_effect(self):
        self.assertEqual(self.esp(['holyBashAmount']).secret_label('CatacombsTreasureSpot', 1),
                         'Treasure: Holy Gem')


class ShelfPlan(unittest.TestCase):
    def test_an_item_the_catalog_does_not_know_does_not_break_the_plan(self):
        """A game update can put a new item on the shelf before the data is rebuilt: the rest still gets advice."""
        e = make_esp()
        e.cat = types.SimpleNamespace(items={'trinket_known': {'typeName': 'trinket'}})
        e.shop_plan = lambda cur, ids, ctx, shelf, seen=(): dict(buys=[], reroll=False)
        rr, buys, runes = e.shelf_plan(1, [], {}, [('d1', 'trinket_new'), ('d2', 'trinket_known')], ['trinket_new'])
        self.assertEqual((buys, runes), ([], {}))


class ShopPlanGuard(unittest.TestCase):
    def test_a_failing_plan_is_logged_and_means_no_advice(self):
        """An error in the shop advice drops the advice, not the whole shop frame (cups, gems, the panel)."""
        e = make_esp()
        e.state = {'rerolls': 0}
        e.cat = types.SimpleNamespace(items={})
        real = esp.AD.shop_plan
        esp.AD.shop_plan = lambda *a, **kw: 1 / 0
        self.addCleanup(setattr, esp.AD, 'shop_plan', real)
        info = e.shop_plan(1, [], {}, ['t_a'])
        self.assertEqual((info['buys'], info['reroll']), ([], False))


class PlaqueSlots(unittest.TestCase):
    """Centre plaques share two heights: the top slot (one per scene: boss auto-slow, speed popup, rune gate reroll,
    shop, rune wall) and the slot under the shop plaque (gem handover, Turks deal). The auto-slow banner sat at 20%
    of the height, over the corridor."""
    def tops(self, out):
        return [s[2] for s in out if s[0] == 'plaque']

    def test_top_slot(self):
        e = make_esp()
        h = 1080
        e.speed_banner(dict(speed_auto_slow=False, speed=2.0), 1920, h, now=0)
        banner = e.speed_banner(dict(speed_auto_slow=True, speed=1.0, speed_after=2.0), 1920, h, now=1)
        e.speed_popup(dict(speed=1.0), 1920, h, now=0)
        popup = e.speed_popup(dict(speed=1.5), 1920, h, now=1)
        e.cat = types.SimpleNamespace(name=lambda i: 'Red Mare')
        shop = e.shop_advice_line(None, [], 1920, h)
        wall = e.banwall_marks([], {'rune_a': ('favor', 'A')}, True, 1920, h)
        for out in (banner, popup, shop, wall):
            self.assertEqual(self.tops(out), [h * esp.PLAQUE_TOP])

    def test_second_slot_under_the_shop_plaque(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: 'Armor gem')
        self.assertEqual(self.tops(e.gem_suggest_shapes('gem_armor', 5, 1920, 1080)), [1080 * esp.PLAQUE_SECOND])
        self.assertLess(esp.PLAQUE_TOP, esp.PLAQUE_SECOND)


class ShopPool(unittest.TestCase):
    def test_pool_from_game_files_when_the_live_read_is_empty(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(items={'a': {}, 'b': {}, 'c': {}, 'x': {}}, shop_slots={'rome': 3, 'lyon': 2},
                                      shops={'rome': ['a', 'b', 'c'], 'lyon': ['x', 'a']})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1, learn=lambda p: None,
                                                             list_ptrs=lambda p: [], num=lambda *a: 3))
        self.assertEqual(e.shop_pool(7, ['b', 'c']), (['a', 'b', 'c'], 3))      # the shelf matches rome


class EncounterRule(unittest.TestCase):
    """esp.Encounter: advice for an encounter is planned once per key and kept while the player acts on it."""

    def test_plans_once_per_key(self):
        enc, calls = esp.Encounter('t'), []
        plan = lambda: calls.append(1) or len(calls)
        self.assertEqual(enc.get('shelf A', plan, now=0), 1)
        self.assertEqual(enc.get('shelf A', plan, now=5), 1)          # the player acting changes nothing
        self.assertEqual(enc.get('shelf B', plan, now=6), 2)          # a new encounter: a new plan
        self.assertEqual(len(calls), 2)

    def test_waits_until_the_key_holds_still(self):
        enc = esp.Encounter('t', settle=1.0)
        self.assertIsNone(enc.get('half', lambda: 'plan half', now=0))
        self.assertFalse(enc.ready)
        enc.get('full', lambda: 'plan full', now=0.6)                 # still changing: the clock starts over
        self.assertFalse(enc.ready)
        self.assertIsNone(enc.get('full', lambda: 'plan full', now=1.2))
        self.assertEqual(enc.get('full', lambda: 'plan full', now=1.7), 'plan full')
        self.assertTrue(enc.ready)


class FollowTheAdvice(unittest.TestCase):
    """Doing exactly what the overlay says must never make it change its mind (the bug class esp.Encounter exists
    for). Each test plays an encounter step by step with an evaluator that WOULD pick something else as the state
    changes, and checks the advice only ever ticks items off the first plan."""

    def clock(self):
        clock = [100.0]
        real = esp.time.time
        esp.time.time = lambda: clock[0]
        self.addCleanup(setattr, esp.time, 'time', real)
        return clock

    def test_shop_buys_then_reroll_then_waits_for_the_new_shelf(self):
        clock = self.clock()
        e = make_esp()
        names = {'t_mare': 'Red Mare', 't_paint': 'Ochre Paint', 't_die': 'Wooden Die', 't_x': 'X', 't_y': 'Y',
                 't_z': 'Z'}
        e.cat = types.SimpleNamespace(name=names.get, items={i: {'typeName': 'trinket'} for i in names})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1))
        e.state = {'rerolls': 5}
        e.obj_array = lambda p: [1, 2, 3]
        e.shelf_hint = lambda items, d, w, h: ''
        e.build_key = lambda ids, ctx: 0
        shelf = [('d1', 't_mare'), ('d2', 't_paint'), ('d3', 't_die')]
        e.shelf_items = lambda disp: list(shelf)
        calls = []

        def advice(cur, ids, ctx, shelf_ids, seen=()):             # naive: always 'buy the first unbought one'
            calls.append(tuple(shelf_ids))
            return dict(reroll=True, buys=[dict(id=i, build=None) for i in shelf_ids[:2]], hunt=None, hope=[],
                        dice=e.state['rerolls'])
        e.shop_plan = advice

        def title(ids):
            e.voice_of().begin()                                            # a new overlay frame
            out = e.shelf_shapes(1, ids, {}, 1920, 1080)
            return out and [s for s in out if s[0] == 'plaque'][0][3][0][0]
        self.assertFalse(title([]))                                         # arriving: the shelf settles first
        clock[0] += esp.SHOP_SETTLE + 0.1
        self.assertEqual(title([]), 'Buy Red Mare, Ochre Paint, Reroll')
        self.assertEqual(title(['t_mare']), 'Buy Ochre Paint, Reroll')            # bought one: ticked off
        self.assertEqual(title(['t_mare', 't_paint']), '↻ Reroll')           # never 'buy Wooden Die'
        self.assertEqual(len(calls), 1)
        # reroll: the die goes first, then the displays refill one by one. Until the new shelf is planned the last
        # advice stays word for word (in game the plaque vanished and the demon fell back to the build line, which
        # read as 'nothing to do here' just before 'Buy it')
        e.state['rerolls'] = 4
        self.assertEqual(title(['t_mare', 't_paint']), '↻ Reroll')
        shelf[:] = [('d1', 't_x')]
        clock[0] += 0.5
        self.assertEqual(title(['t_mare', 't_paint']), '↻ Reroll')
        shelf[:] = [('d1', 't_x'), ('d2', 't_y'), ('d3', 't_z')]
        clock[0] += 0.5
        self.assertEqual(title(['t_mare', 't_paint']), '↻ Reroll')
        self.assertIn(e.voice_of().pick(clock[0]).bubble, esp.DM.LINES['shop_reroll'])   # the demon holds too
        clock[0] += esp.SHOP_SETTLE + 0.1
        self.assertEqual(title(['t_mare', 't_paint']), 'Buy X, Y, Reroll')        # the new shelf's plan
        self.assertEqual(len(calls), 2)

    def test_a_one_item_shop_is_done_after_one_buy(self):
        """The screenshot: a shop that sells one item per visit (onlyOneChoice). After buying one, the plaque said
        'Buy Wooden Nail' for an item the shop no longer sells you: it says Done, whichever item was bought."""
        clock = self.clock()
        e = make_esp()
        names = {'t_iron': 'Iron Nail', 't_wood': 'Wooden Nail', 't_x': 'X'}
        e.cat = types.SimpleNamespace(name=names.get, items={i: {'typeName': 'trinket'} for i in names})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1, num=lambda *a: 1))
        e.state = {'rerolls': 0}
        e.obj_array = lambda p: [1, 2, 3]
        e.shelf_hint = lambda items, d, w, h: ''
        e.build_key = lambda ids, ctx: 0
        e.shelf_items = lambda disp: [('d1', 't_iron'), ('d2', 't_wood'), ('d3', 't_x')]
        e.shop_plan = lambda cur, ids, ctx, s, seen=(): dict(reroll=False, hunt=None, hope=[], dice=0,
                                                             buys=[dict(id=i, build=None) for i in s[:2]])

        def title(ids):
            e.voice_of().begin()
            out = e.shelf_shapes(1, ids, {}, 1920, 1080)
            return out and [s for s in out if s[0] == 'plaque'][0][3][0][0]
        title([])
        clock[0] += esp.SHOP_SETTLE + 0.1
        self.assertTrue(e.shop_only_one(1))
        self.assertTrue(title([]).startswith('★ Buy'))
        self.assertEqual(title(['t_iron']), '✔ Done')
        self.assertEqual(title(['t_x']), '✔ Done')                       # an item off the plan counts too

    def test_stale_shop_advice_is_not_held_forever(self):
        clock = self.clock()
        e = make_esp()
        e.cat = types.SimpleNamespace(name=str, items={'t_a': {'typeName': 'trinket'}, 't_b': {'typeName': 'trinket'}})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1))
        e.state = {'rerolls': 3}
        e.obj_array = lambda p: [1]
        e.shelf_hint = lambda items, d, w, h: ''
        shelf = [('d1', 't_a')]
        e.shelf_items = lambda disp: list(shelf)
        e.shop_plan = lambda cur, ids, ctx, s, seen=(): dict(reroll=True, buys=[], hunt=None, hope=[],
                                                                      dice=3)
        e.shelf_shapes(1, [], {}, 1920, 1080)
        clock[0] += esp.SHOP_SETTLE + 0.1
        self.assertTrue(e.shelf_shapes(1, [], {}, 1920, 1080))
        for step in range(int(esp.SHOP_HOLD / 0.5) + 2):                  # a shelf that never holds still
            shelf[:] = [('d1', 't_a' if step % 2 else 't_b')]
            clock[0] += 0.5
            out = e.shelf_shapes(1, [], {}, 1920, 1080)
        self.assertEqual(out, [])

    def test_page_seller_verdicts_hold_after_paying_and_acting(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: i[5:].title(), items={'rune_strength': {}, 'rune_onde': {}})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(
            ptr=lambda obj, cls, field: obj if field in ('currentConfig', 'ItemId') else 1,
            learn=lambda p: 'BanPage', mstr=lambda p: p))
        e.obj_array = lambda p: ['rune_strength', 'rune_onde']
        state = {'banned': []}
        e.rune_pool_state = lambda: ([], state['banned'], [])
        # naive: ban the first page not banned yet, leave the rest (would 'ban Onde' right after Strength)
        first = lambda: next(p for p in ['rune_strength', 'rune_onde'] if p not in state['banned'])
        e.rune_verdict = lambda i, ids, ctx: ('✖ Ban ' + i, '#f00') if i == first() else ('Leave ' + i, '#888')
        lines = lambda: [t for t, *_ in e.ban_pages_shapes(7, 'CatacombsDeal_BanPages', [], {}, 1920, 1080)[0][3]]
        self.assertEqual(lines(), ['PAGES', 'Ban Strength', 'Skip Onde'])
        state['banned'] = ['rune_strength']
        self.assertEqual(lines(), ['PAGES', 'Skip Onde'])          # Onde never flips to ban

    def test_a_build_rune_below_an_average_gate_is_still_favored(self):
        """The screenshot: Status build, pages Noise (38) and Onde (33), both 'Skip' because a next-floor gate's best
        rune averages 45. Favoring makes a rune show up more often: worth it for any build rune (wall.favor_min),
        as on the rune wall."""
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: i[5:].title())
        e.rune_pool_state = lambda: ([], [], [])
        values = {'rune_noise': 38.0, 'rune_onde': 33.0, 'rune_strength': -30.0, 'rune_echo': 10.0}
        saved = esp.AD.ban_advice, esp.AD.rune_plan
        self.addCleanup(lambda: (setattr(esp.AD, 'ban_advice', saved[0]), setattr(esp.AD, 'rune_plan', saved[1])))
        esp.AD.ban_advice = lambda cat, ids, ctx, unlocked, banned, candidates: (
            [dict(id=candidates[0], ban_gain=3.0 if values[candidates[0]] < 0 else -2.0)], 45.3)
        esp.AD.rune_plan = lambda cat, ids, ctx, pool: [dict(id=pool[0], value=values[pool[0]])]
        verdict = lambda i: e.rune_verdict(i, [], {})[0]
        self.assertTrue(verdict('rune_noise').startswith(esp.RUNE_ACTION['favor'][0]))
        self.assertTrue(verdict('rune_onde').startswith(esp.RUNE_ACTION['favor'][0]))
        self.assertTrue(verdict('rune_strength').startswith(esp.RUNE_ACTION['ban'][0]))
        self.assertTrue(verdict('rune_echo').startswith(esp.RUNE_ACTION['leave'][0]))   # under favor_min: not worth gold

    def test_gem_handover_keeps_one_gem(self):
        e = make_esp()
        e.shop_object_shapes = lambda cur, ids, ctx, w, h: setattr(e, '_shop_offers_shown', False) or []
        e.shop_debug = lambda cur, ids: None
        e.gem_suggest_shapes = lambda gem, left, w, h: [('text', 0, 0, '%d %s' % (left, gem), '', 22)]
        gems = {'gem_armor': 6, 'gem_regen': 5}
        e.gems_still_needed = lambda cur, ids: (5 - (11 - sum(gems.values())), 0)
        e.cheapest_gem = lambda ids, ctx, left: max(gems, key=gems.get)    # naive: whichever pile is biggest
        seen = []
        for _ in range(5):                                                  # hand over what it says, one by one
            line = e.shop_shapes(1, [], {}, 1920, 1080)[0][3]
            seen.append(line)
            gems[line.split()[1]] -= 1
        self.assertEqual(seen, ['5 gem_armor', '4 gem_armor', '3 gem_armor', '2 gem_armor', '1 gem_armor'])


class Treasure(unittest.TestCase):
    """A treasure you can take: a ring around the spot with the label lifted clear of the game's gem, an edge arrow
    when it is out of view, and the demon pointing at it (above 'leave the shop', below a buy)."""

    def test_ring_around_the_spot_and_label_above(self):
        e = make_esp()
        out = e.treasure_marker((500, 400), 'Treasure: damage gem', 0.0)
        rings = [s for s in out if s[0] == 'circle']
        self.assertTrue(rings and all(s[1:3] == (500, 400) for s in rings))
        (lab,) = [s for s in out if s[0] == 'text']
        self.assertEqual(lab[3], '◆ damage gem')
        self.assertLess(lab[2], 400 - max(s[3] for s in rings))      # above the ring, not on the gem

    def test_out_of_view_arrow_points_the_way(self):
        right = esp.Esp.treasure_edge_arrow((3.0, 0.0, 1.0), 1000, 800)
        left = esp.Esp.treasure_edge_arrow((-3.0, 0.0, -1.0), 1000, 800)
        self.assertGreater(right[0][1][0], 900)
        self.assertLess(left[0][1][0], 100)

    def test_the_demon_points_at_it(self):
        e = make_esp()
        e.voice_of().begin()
        e.treasure_voice([((4.0, 0.0, 3.0), 'Treasure: holy gem'), ((0.0, 0.0, 20.0), 'Treasure: armor gem')])
        (line,) = e.voice_of().lines
        self.assertIn('on the right', line.bubble)                  # the nearer one
        self.assertEqual(line.sub, 'holy gem')
        self.assertGreater(esp.DM.PRIORITY['treasure'], esp.DM.PRIORITY['leave'])
        self.assertLess(esp.DM.PRIORITY['treasure'], esp.DM.PRIORITY['shop'])

    def test_quiet_without_treasure(self):
        e = make_esp()
        e.voice_of().begin()
        e.treasure_voice([])
        self.assertEqual(e.voice_of().lines, [])


class QuietInCombat(unittest.TestCase):
    """In the corridor the demon speaks only for a key rune (a core build rune) or a reroll: no side calls for stat
    gates, no build news (it waits for the catacombs)."""
    GEM = [dict(id='gem_reload', name='Fire rate gem', value=5.0), dict(id='gem_armor', name='Armor gem', value=1.0)]
    CORE = [dict(id='rune_holybash', name='Holy Bash', value=40.0, fit=0.9, archetype='holy', why='stacks your Holy build'),
            dict(id='rune_focus', name='Focus', value=10.0, fit=0.3, archetype=None)]
    FILLER = [dict(id='rune_focus', name='Focus', value=20.0, fit=0.3, archetype=None, why='flexible pick'),
              dict(id='rune_pierce', name='Pierce', value=10.0, fit=0.2, archetype=None)]

    def said(self, rows):
        e = make_esp()
        e.gate_reroll = None
        e.voice_of().begin()
        gate = dict(left=rows[0]['id'], right=rows[1]['id'], pos=(0.0, 0.0, 5.0))
        out = e.gate_shapes(frame(), gate, rows, 1000, 800)
        self.assertTrue(out)                                        # the check mark shows either way
        return [l.source for l in e.voice_of().lines]

    def test_a_stat_gate_gets_no_words(self):
        self.assertEqual(self.said(self.GEM), [])

    def test_a_filler_rune_gets_no_words(self):
        self.assertEqual(self.said(self.FILLER), [])

    def test_a_core_rune_is_named(self):
        e = make_esp()
        e.gate_reroll = None
        e.voice_of().begin()
        e.gate_shapes(frame(), dict(left='rune_holybash', right='rune_focus', pos=(0.0, 0.0, 5.0)), self.CORE, 1000, 800)
        (line,) = e.voice_of().lines
        self.assertIn('Holy Bash', line.bubble)
        self.assertNotIn('eft', line.bubble)                        # no left / right
        self.assertNotIn('ight', line.bubble)

    def test_key_rune_rule(self):
        self.assertTrue(esp.key_rune(self.CORE[0]))
        self.assertFalse(esp.key_rune(self.FILLER[0]))
        self.assertFalse(esp.key_rune(self.GEM[0]))
        self.assertFalse(esp.key_rune(None))
        top = [dict(id='rune_echo', name='Echo', value=120.0, fit=1.2, archetype=None, top=True, pick=True)]
        self.assertTrue(esp.key_rune(top[0]))                       # a top rune: worth a word in a fight


class SpeedBanner(unittest.TestCase):
    def test_auto_slow_is_announced_then_fades(self):
        e = make_esp()
        play = dict(speed=2.0, speed_auto_slow=False, speed_after=None)
        boss = dict(speed=1.0, speed_auto_slow=True, speed_after=2.0)
        self.assertEqual(e.speed_banner(play, 1920, 1080, now=0), [])
        out = e.speed_banner(boss, 1920, 1080, now=1)
        lines = [t for t, *_ in out[0][3]]
        self.assertEqual(lines, ['AUTO-SLOW', 'Boss: 1x', 'Then 2x'])
        self.assertTrue(e.speed_banner(boss, 1920, 1080, now=3))
        self.assertEqual(e.speed_banner(boss, 1920, 1080, now=1 + esp.SPEED_BANNER + 0.1), [])
        back = e.speed_banner(dict(play), 1920, 1080, now=60)
        self.assertEqual(back[0][3][1][0], 'Speed 2x')

    def test_nothing_when_the_speed_does_not_change(self):
        e = make_esp()
        e.speed_banner(dict(speed=1.0, speed_auto_slow=False, speed_after=None), 1920, 1080, now=0)
        self.assertEqual(e.speed_banner(dict(speed=1.0, speed_auto_slow=True, speed_after=1.0), 1920, 1080, now=1), [])
        self.assertEqual(e.speed_banner(dict(speed=1.0, speed_auto_slow=False, speed_after=None), 1920, 1080, now=2), [])


class ShopPlaque(unittest.TestCase):
    def test_one_plaque_names_the_item_and_condenses_the_odds(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: 'Red Mare')
        rr = dict(reroll=True, buy_first=True, hunt='Holy cooldown engine', hope=['Collapse Gem', 'Wooden Die'],
                  p_hunt=0.85, dice=5)
        out = e.shop_advice_line(rr, [('t_mare', '  ↘', None)], 1920, 1080, planned=True)
        self.assertEqual(len(out), 1)
        self.assertEqual([t for t, *_ in out[0][3]], ['Buy Red Mare  ↘, Reroll'])      # just the action, no hope or odds
        skip = e.shop_advice_line(None, [], 1920, 1080)
        self.assertEqual(skip[0][3][0][0], '✖ Skip')

    def test_a_short_purse_says_sell_until_the_item_is_bought(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: 'Bash Gem')
        rr = dict(reroll=False, buys=[dict(id='t_bash', sell=True)])
        out = e.shop_advice_line(rr, [('t_bash', '  ↘', 'Holy')], 1920, 1080, planned=True)
        self.assertEqual([t for t, *_ in out[0][3]], ['★ Buy Bash Gem  ↘', 'Sell teeth and gems first'])
        done = e.shop_advice_line(rr, [], 1920, 1080, planned=True)
        self.assertEqual([t for t, *_ in done[0][3]], ['✔ Done'])


class RerollLine(unittest.TestCase):
    INFO = dict(reroll=True, dice=3, why='both runes work against your build', hope=['Holy Bash', 'Focus'],
                p_better=0.7)

    def gate(self, z):
        return dict(left='a', right='b', pos=(0.0, 0.0, z))

    def test_shown_near_a_gate_worth_rerolling(self):
        e = make_esp()
        e.gate_reroll = self.INFO
        rows = [dict(id='a', name='Hystery', fit=-0.6, value=5, why='off-build')]
        out = e.reroll_shapes(frame(), self.gate(5), 1000, 800, rows)
        self.assertEqual(len(out), 1)                                       # one plaque
        self.assertEqual([t for t, *_ in out[0][3]], [
            '↻ Reroll', 'Else: Hystery'])
        self.assertEqual(e.reroll_shapes(frame(), self.gate(esp.GATE_RANGE + 1), 1000, 800), [])

    def test_gate_reason_steps_aside_for_the_reroll_plaque(self):
        e = make_esp()
        e.gate_reroll = self.INFO
        e.smoothed = lambda name, ident, p: p
        rows = [dict(id='a', name='Hystery', fit=-0.6, value=5, why='off-build')]
        out = e.gate_shapes(frame(), self.gate(5), rows, 1000, 800)
        self.assertEqual([s[0] for s in out], ['badge'])                    # the check mark stays, no text

    def test_nothing_when_taking_a_rune_is_better(self):
        e = make_esp()
        e.gate_reroll = dict(self.INFO, reroll=False)
        self.assertEqual(e.reroll_shapes(frame(), self.gate(5), 1000, 800), [])


class Altars(unittest.TestCase):
    def esp_with_altars(self, *segs):
        e = make_esp()
        e._altars = list(segs)
        return e

    def test_gate_beyond_an_upcoming_altar_is_hidden(self):
        e = self.esp_with_altars(10, 21)
        self.assertTrue(e.altar_between(9, dict(seg=14)))       # altar 10 lies between segment 9 and the gate in 14
        self.assertTrue(e.altar_between(10, dict(seg=14)))      # standing at the altar

    def test_last_gate_before_the_altar_is_shown_even_in_the_altar_segment(self):
        e = self.esp_with_altars(10, 21)
        self.assertFalse(e.altar_between(9, dict(seg=10)))
        self.assertFalse(e.altar_between(10, dict(seg=10)))
        self.assertTrue(e.altar_between(10, dict(seg=11)))      # once that gate is behind you, the next one is hidden

    def test_gate_before_the_altar_and_after_it_is_shown(self):
        e = self.esp_with_altars(10, 21)
        self.assertFalse(e.altar_between(8, dict(seg=9)))       # the gate comes first
        self.assertFalse(e.altar_between(11, dict(seg=14)))     # altar already behind you

    def test_no_altars_known_means_no_hiding(self):
        self.assertFalse(self.esp_with_altars().altar_between(5, dict(seg=14)))


class GemsNeeded(unittest.TestCase):
    """The merchant wants 5 gems when ShopConfig.requireGemsToMakeOffers (a flag) is set; the list must go on until the
    last one is given."""

    def setUp(self):
        import catalog as B
        self.e = make_esp()
        self.e.cat = type('Cat', (), {'items': {}})()
        self._kind, B.item_kind = B.item_kind, lambda cat, i: 'gem' if i.startswith('gem_') else 'trinket'
        self.B = B
        self.total, self.progress = [1], [0]               # the config's gem flag and the game's counter
        self.listed = None                                   # what the game's currentGems list says (None: unreadable)
        self.e.gems_handed_over = lambda cur: self.listed
        outer = self

        self.learned = []

        class G:
            ptr = lambda s_, obj, cls, field: 1                      # noqa: E731
            learn = lambda s_, obj: outer.learned.append(obj)        # noqa: E731
            num = lambda s_, obj, cls, field, kind='i': (            # noqa: E731
                outer.total[0] if field == 'requireGemsToMakeOffers' else outer.progress[0])
        self.e.lv = type('Lv', (), {'g': G()})()

    def tearDown(self):
        self.B.item_kind = self._kind

    def test_counts_down_as_gems_are_handed_over(self):
        gems = ['gem_a'] * 10
        self.assertEqual(self.e.gems_still_needed(1, gems), (5, 0))          # a counter that reads 0 on arrival: all 5
        self.assertEqual(self.e.gems_still_needed(1, gems[:8]), (3, 2))      # gave 2: three to go
        self.assertEqual(self.e.gems_still_needed(1, gems[:5]), (0, 5))      # done

    def test_the_games_counter_is_the_number_given_so_far(self):
        gems = ['gem_a'] * 10
        self.progress[0] = 1                                                # helper started after one was given
        self.assertEqual(self.e.gems_still_needed(1, gems), (4, 1))
        self.progress[0] = 5
        self.assertEqual(self.e.gems_still_needed(1, gems), (0, 5))

    def test_unreadable_config_asks_for_nothing(self):
        # unknown is not 'wants gems': at Mephisto the handover flashed up before the flag could be read
        self.total[0] = None
        self.assertEqual(self.e.gems_still_needed(1, ['gem_a'] * 10), (0, 0))

    def test_the_config_class_is_learned_before_its_flag_is_read(self):
        # the reader knows ShopConfig's fields only once it has seen one: learn it here, not only in the pool read
        self.e.gems_still_needed(1, ['gem_a'] * 10)
        self.assertIn(1, self.learned)

    def test_a_shop_that_wants_no_gems_asks_for_none(self):
        self.total[0] = 0                                                   # Mephisto, marks shops
        self.assertEqual(self.e.gems_still_needed(1, ['gem_a'] * 10), (0, 0))

    def test_no_gem_line_once_the_offers_are_out(self):
        e = self.e
        e.shop_object_shapes = lambda cur, ids, ctx, w, h: setattr(e, '_shop_offers_shown', True) or []
        e.memo = lambda name, key, fn: 'gem_armor'
        e.build_key = lambda ids, ctx: 0
        e.shop_debug = lambda cur, ids: None
        self.assertEqual(e.shop_shapes(1, ['gem_a'] * 10, {}, 1920, 1080), [])

    def test_a_new_shop_starts_fresh(self):
        self.e.gems_still_needed(1, ['gem_a'] * 10)
        self.assertEqual(self.e.gems_still_needed(2, ['gem_a'] * 4), (5, 0))

    def test_a_long_pause_does_not_lose_the_count(self):
        gems = ['gem_a'] * 10
        self.e.gems_still_needed(1, gems)
        self.e.gems_still_needed(1, gems[:8])
        self.assertEqual(self.e.gems_still_needed(1, gems[:8]), (3, 2))

    def test_the_games_own_list_counts_when_the_drop_is_unknown(self):
        self.listed = ['gem_a', 'gem_b']                                    # helper started after two were given
        self.assertEqual(self.e.gems_still_needed(1, ['gem_a'] * 8), (3, 2))

    def test_giving_a_gem_of_another_type_counts_too(self):
        gems = ['gem_a'] * 5 + ['gem_b'] * 5
        self.e.gems_still_needed(1, gems)
        self.assertEqual(self.e.gems_still_needed(1, gems[1:]), (4, 1))
        self.assertEqual(self.e.gems_still_needed(1, gems[2:]), (3, 2))


class GemList(unittest.TestCase):
    def esp_with_names(self):
        e = make_esp()
        e.cat = type('Cat', (), {'name': lambda self, i: i.replace('gem_', '').title() + ' gem'})()
        return e

    def test_one_line_count_and_gem_name(self):
        out = self.esp_with_names().gem_suggest_shapes('gem_armor', 5, 1920, 1017)
        self.assertEqual(plaque_lines(out), ['GIVE', '5 Armor Gem'])
        self.assertEqual(out[0][1], 960.0)                                      # centred

    def test_no_gem_draws_nothing(self):
        self.assertEqual(self.esp_with_names().gem_suggest_shapes(None, 5, 1920, 1017), [])

    def test_cheapest_gem_is_the_biggest_pile_that_covers_the_count(self):
        e = self.esp_with_names()
        e.cat.items = {g: dict(id=g, typeName='gem', bonuses=[]) for g in ('gem_a', 'gem_b')}
        self.assertEqual(e.cheapest_gem(['gem_a'] * 5 + ['gem_b'] * 6, {}, 5), 'gem_b')
        self.assertEqual(e.cheapest_gem(['gem_a'] * 2 + ['gem_b'] * 5, {}, 5), 'gem_b')   # not enough gem_a
        self.assertEqual(e.cheapest_gem(['gem_a'] * 3 + ['gem_b'] * 2, {}, 5), 'gem_a')   # nobody has 5
        self.assertIsNone(e.cheapest_gem([], {}, 5))


class SecretMarkers(unittest.TestCase):
    def esp_with_key(self, have):
        e = make_esp()
        e.has_door_key = lambda door: have
        return e

    def test_no_marker_is_a_ring(self):
        e = self.esp_with_key(False)
        for cls in ('CatacombsDoor', 'CatacombsTreasureSpot', 'CatacombsSecretTrivia'):
            for near in (True, False):
                out = e.secret_marker(cls, None, 'text', (100, 100), '#ff9cf0', near)
                self.assertNotIn('circle', [s[0] for s in out])

    def test_text_only_up_close(self):
        e = self.esp_with_key(False)
        for cls in ('CatacombsTreasureSpot', 'CatacombsDoor'):
            far = e.secret_marker(cls, None, 'locked', (100, 100), '#fff', False)
            near = e.secret_marker(cls, None, 'locked', (100, 100), '#fff', True)
            self.assertFalse([s for s in far if s[0] == 'text'], cls)
            self.assertTrue([s for s in near if s[0] == 'text'], cls)

    def test_a_door_you_can_open_is_green_with_a_note_even_from_afar(self):
        out = self.esp_with_key(True).secret_marker('CatacombsDoor', None, 'locked', (100, 100), '#fff', False)
        self.assertTrue([s for s in out if s[0] == 'text' and 'key' in s[3]])
        self.assertTrue(all(s[5] == esp.GREEN for s in out if s[0] == 'line'))

    def test_a_door_you_cannot_open_is_dim(self):
        out = self.esp_with_key(False).secret_marker('CatacombsDoor', None, 'locked', (100, 100), '#fff', False)
        self.assertTrue(all(s[5] == esp.DIM for s in out if s[0] == 'line'))


class TreasurePickup(unittest.TestCase):
    def test_label_goes_on_the_frame_the_treasure_is_taken(self):
        e = make_esp()
        save = {'spot1': (3, False)}                                       # a regen gem, not taken yet
        reads = []

        def lst(p):
            reads.append(1)
            return ['spot1']
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(
            q=lambda a: 1, static=lambda *a: 1, ptr=lambda *a: 1, list_ptrs=lst, learn=lambda p: 'TreasureSpotData',
            mstr=lambda p: 'spot1',
            num=lambda p, c, f, kind='i': save['spot1'][0] if f == 'treasure' else int(save['spot1'][1]),
            list_str=lambda p: []))
        e.state = {'items': ['gem_regen'] * 3, 'gold': 100}
        clock = [100.0]
        real = esp.time.time
        esp.time.time = lambda: clock[0]
        self.addCleanup(setattr, esp.time, 'time', real)
        self.assertEqual(e.treasure_data()['spot1'], (3, False))
        save['spot1'] = (3, True)                                          # picked up...
        e.state = {'items': ['gem_regen'] * 4, 'gold': 100}                # ...so the run state changed
        clock[0] += 0.1                                                    # well inside the 2 s refresh
        self.assertEqual(e.treasure_data()['spot1'], (3, True))
        self.assertEqual(len(reads), 2)
        clock[0] += 0.1
        e.treasure_data()
        self.assertEqual(len(reads), 2)                                    # nothing changed: still cached


class ShelfPlace(unittest.TestCase):
    def test_the_busts_of_the_screenshot(self):
        # screen positions of four busts: upper left, left-middle, lower middle, lower right (the one to take)
        pts = [(940, 430), (950, 610), (1160, 830), (1425, 760)]
        self.assertEqual(esp.shelf_place(pts, 3), '↘ bottom right')
        self.assertEqual(esp.shelf_place(pts, 0), '↖ top left')

    def test_three_stacked_nails(self):
        pts = [(870, 380), (865, 500), (868, 620)]                  # one vertical board
        self.assertEqual([esp.shelf_place(pts, i) for i in range(3)], ['↑ top', 'middle', '↓ bottom'])

    def test_three_side_by_side_items(self):
        pts = [(300, 600), (900, 600), (1500, 600)]
        self.assertEqual([esp.shelf_place(pts, i) for i in range(3)], ['← left', 'middle', '→ right'])

    def test_two_items(self):
        self.assertEqual(esp.shelf_place([(400, 500), (1400, 520)], 1), '→ right')

    def test_unknown_positions_give_no_word(self):
        self.assertEqual(esp.shelf_place([(0, 1), None], 0), '')
        self.assertEqual(esp.shelf_place([(0, 1)], 0), '')


class NoLaneMark(unittest.TestCase):
    """The floor lane marker was more noise than help: gone, and its Mark imps switch with it (nothing else used it)."""

    def test_no_lane_marker(self):
        self.assertFalse(hasattr(esp.Esp, 'lane_shapes'))
        self.assertFalse(hasattr(esp, 'LANES'))
        self.assertNotIn('markimp', esp.DEFAULT_OPTS)


class Threat(unittest.TestCase):
    def level(self, hp, z=5.0, hp_now=400, armor=0, boss=False):
        return esp.Esp.threat(enemy(hp=hp, z=z, boss=boss), 0.0, hp_now, armor)

    def test_levels(self):
        self.assertEqual(self.level(500), 'deadly')
        self.assertEqual(self.level(320), 'heavy')
        self.assertIsNone(self.level(100))

    def test_armor_and_range_and_boss(self):
        self.assertEqual(self.level(420, armor=50), 'heavy')
        self.assertEqual(self.level(500, z=esp.ONE_SHOT_RANGE + 1), 'heavy')     # lethal but not yet close: heavy
        self.assertIsNone(self.level(500, z=esp.HEAVY_HIT_RANGE + 1))
        self.assertIsNone(self.level(9999, boss=True))
        self.assertIsNone(self.level(500, hp_now=0))


class GateMarkWanted(unittest.TestCase):
    def wanted(self, **kw):
        e = make_esp()
        e._altars = kw.pop('altars', [])
        args = dict(st_=dict(segment=3, state='play'), gate=dict(seg=4, pos=(0, 0, 5)))
        args.update(kw)
        return e.gate_mark_wanted(**args)

    def test_normal_choice_ahead(self):
        self.assertTrue(self.wanted())

    def test_not_at_the_boss_nor_without_a_gate(self):          # Epiphany: markers_wanted hides every marker
        self.assertFalse(self.wanted(st_=dict(segment=3, state='boss')))
        self.assertFalse(self.wanted(gate=None))

    def test_last_real_gate_keeps_its_mark_but_the_placeholder_after_it_does_not(self):
        # recordings: the boss is in view ~40 m before the last gate (segment 32); the gate after it has segment 0
        self.assertTrue(self.wanted(st_=dict(segment=31, state='play'), gate=dict(seg=32, pos=(0, 0, 25))))
        self.assertFalse(self.wanted(st_=dict(segment=32, state='play'), gate=dict(seg=0, pos=(0, 0, 45))))

    def test_not_for_a_gate_beyond_an_altar(self):
        self.assertFalse(self.wanted(altars=[10], st_=dict(segment=9, state='play'), gate=dict(seg=14, pos=(0, 0, 5))))

    def test_respects_the_gates_switch(self):
        e = make_esp(gates=False)
        e._altars = []
        self.assertFalse(e.gate_mark_wanted(dict(segment=3, state='play'), dict(seg=4)))


class Smoothing(unittest.TestCase):
    def track(self, noise, speed, n=60, dt=0.033):
        """(raw, filtered) y positions of a marker moving `speed` px/s with alternating +-noise px of jitter"""
        f, raw, out = esp.OneEuro(), [], []
        for i in range(n):
            y = 300 + speed * i * dt + (noise if i % 2 else -noise)
            raw.append(y)
            out.append(f(y, i * dt))
        return raw, out

    @staticmethod
    def wobble(v):
        return sum(abs(b - a) for a, b in zip(v, v[1:])) / (len(v) - 1)

    def test_jitter_is_damped_on_a_nearly_still_marker(self):
        raw, out = self.track(noise=4, speed=0)
        self.assertLess(self.wobble(out[20:]), self.wobble(raw[20:]) / 3)

    def test_a_fast_marker_is_followed_with_little_lag(self):
        raw, out = self.track(noise=0, speed=400)
        self.assertLess(abs(raw[-1] - out[-1]), 12)             # px behind at 400 px/s

    def test_a_long_gap_or_new_filter_starts_from_the_new_position(self):
        f = esp.OneEuro()
        f(100, 0.0)
        self.assertEqual(f(900, 5.0), 900)

    def test_a_new_gate_gets_a_fresh_filter(self):
        e = make_esp()
        e.smoothed('gate', 'g1', (100, 100))
        self.assertEqual(e.smoothed('gate', 'g2', (500, 400)), (500, 400))


class Helpers(unittest.TestCase):
    def test_memo_recomputes_only_when_the_key_changes(self):
        e, calls = make_esp(), []
        f = lambda: calls.append(1) or len(calls)       # noqa: E731
        self.assertEqual([e.memo('a', 1, f), e.memo('a', 1, f), e.memo('a', 2, f)], [1, 1, 2])

    def test_box_orders_the_corners(self):
        self.assertEqual(esp.Esp.box((5, 9), (1, 2), 'c', 3), ('rect', 1, 2, 5, 9, 'c', 3))

    def test_build_key_changes_with_the_build(self):
        ctx = dict(gold=1, marks=2, stage=3)
        self.assertNotEqual(esp.Esp.build_key(['a'], ctx), esp.Esp.build_key(['a', 'b'], ctx))


if __name__ == '__main__':
    unittest.main()


class PlayerMarker(unittest.TestCase):
    def test_ring_waits_ten_seconds_into_a_level_and_restarts_for_the_next(self):
        e = make_esp()
        st = dict(level=1, stage=0, segment=0)
        self.assertFalse(e.ring_ready(st, now=100.0))
        self.assertFalse(e.ring_ready(dict(st, segment=3), now=109.0))
        self.assertTrue(e.ring_ready(dict(st, segment=4), now=110.5))
        self.assertTrue(e.ring_ready(dict(st, segment=9), now=500.0))          # pausing for long keeps it
        self.assertFalse(e.ring_ready(dict(st, stage=1, segment=0), now=501.0))    # next level: wait again
        e._level_since = None                                                  # left the level (shop, menu)
        self.assertFalse(e.ring_ready(dict(st, stage=1, segment=0), now=700.0))


    def test_colour_runs_from_red_to_green(self):
        self.assertEqual(esp.hp_color(0.0), '#ff3b30')
        self.assertEqual(esp.hp_color(1.0), '#6dff3a')
        self.assertEqual(esp.hp_color(5), '#6dff3a')                   # clamped
        self.assertNotEqual(esp.hp_color(0.5), esp.hp_color(0.9))

    def test_healthy_player_gets_only_the_ring(self):
        shapes = make_esp().player_shapes(frame(), 100, 100, 1000, 800, now=0)
        self.assertTrue(shapes and all(s[0] == 'path' for s in shapes))      # a few polylines, not dozens of lines
        self.assertFalse([s for s in shapes if s[0] == 'text'])

    def test_low_hp_adds_label_and_screen_edge_warning(self):
        e = make_esp()
        low = e.player_shapes(frame(), 20, 100, 1000, 800, now=0)
        texts = [s for s in low if s[0] == 'text']
        self.assertEqual(len(texts), 1)
        self.assertIn('20%', texts[0][3])
        self.assertTrue(any(s[0] == 'line' and s[1] < 20 for s in low))       # corner bracket at the edge
        self.assertGreater(len(low), len(e.player_shapes(frame(), 100, 100, 1000, 800, now=0)))

    def test_no_max_hp_means_no_marker(self):
        self.assertEqual(make_esp().player_shapes(frame(), 50, 0, 1000, 800), [])


class RunePick(unittest.TestCase):
    ROWS = [dict(id='rune_holybash', name='Holy Bash', value=60.0, short='Holy', why='pivot into Holy (core rune). '
                 'Next: more Holy Bash'), dict(id='rune_onde', name='Onde', value=-5.0, why='no build direction')]

    def test_best_rune_is_ringed_and_named(self):
        e = make_esp()
        out = e.rune_pick_marks(self.ROWS, {'rune_holybash': (300, 400), 'rune_onde': (700, 400)}, 1000, 800)
        rings = [s for s in out if s[0] == 'circle']
        self.assertTrue(rings and all(s[1:3] == (300, 400) for s in rings))     # around the best rune only
        self.assertFalse([s for s in out if s[0] == 'plaque'])                 # no plaque mid-screen: the demon says it
        self.assertIn('Holy Bash', [s[3] for s in out if s[0] == 'text'])     # named above the ring
        line = e.voice_of().pick()
        self.assertEqual((line.source, line.head, line.sub), ('pick', 'Take Holy Bash', 'Holy'))
        self.assertIn('Holy Bash', line.bubble)
        self.assertFalse(any('Next:' in str(s) for s in out))

    def test_the_demon_says_it_when_the_position_is_unknown(self):
        e = make_esp()
        out = e.rune_pick_marks(self.ROWS, {}, 1000, 800)
        self.assertFalse(any(s[0] == 'circle' for s in out))
        self.assertEqual(e.voice_of().pick().head, 'Take Holy Bash')

    def test_two_builds_about_as_good_are_both_named(self):
        """After floor 1 nothing is chosen: Holy Bullet and Plague both set a direction, a few points apart (the
        archetypes' evidence, not the run). Both are ringed and the demon names both; the rest get nothing."""
        rows = [dict(id='rune_holybullet', name='Holy Bullet', value=76.0, short='Holy', archetype='holy', why='pivot'),
                dict(id='rune_plague', name='Plague', value=67.0, short='Status', archetype='status', why='pivot'),
                dict(id='rune_fire', name='Fire', value=67.0, short='Status', archetype='status', why='pivot'),
                dict(id='rune_onde', name='Onde', value=0.0, short='No build', why='no build direction')]
        spots = {'rune_holybullet': (300, 400), 'rune_plague': (600, 400), 'rune_fire': (700, 400),
                 'rune_onde': (800, 400)}
        e = make_esp()
        out = e.rune_pick_marks(rows, spots, 1000, 800)
        self.assertEqual({s[1:3] for s in out if s[0] == 'circle'}, {(300, 400), (600, 400)})
        line = e.voice_of().pick()
        self.assertEqual((line.head, line.sub), ('Take Holy Bullet or Plague', 'Holy or Status'))
        self.assertTrue('Holy Bullet' in line.bubble and 'Plague' in line.bubble, line.bubble)

    def test_a_clear_winner_names_one(self):
        rows = [dict(id='rune_holybullet', name='Holy Bullet', value=97.0, short='Holy', archetype='holy', why='core'),
                dict(id='rune_plague', name='Plague', value=16.0, short='Status', archetype='status', why='away')]
        e = make_esp()
        e.rune_pick_marks(rows, {}, 1000, 800)
        self.assertEqual(e.voice_of().pick().head, 'Take Holy Bullet')

    def test_on_by_default(self):
        self.assertTrue(esp.DEFAULT_OPTS['runepick'])


class RuneWall(unittest.TestCase):
    PAGES = [((100, 300), 'rune_echo'), ((300, 300), 'rune_focus'), ((500, 300), 'rune_hystery')]

    def esp(self):
        e = make_esp()
        e.obj_label = lambda p, text, col, size, w, h, dy=0: [('text', p[0], p[1], text, col, size)]
        return e

    def test_every_page_gets_one_action_and_the_summary_says_it(self):
        v = {'rune_echo': ('leave', 'Echo'), 'rune_focus': ('favor', 'Focus'), 'rune_hystery': ('ban', 'Hystery')}
        out = self.esp().banwall_marks(self.PAGES, v, True, 1000, 800)
        chips = {s[1]: s[3] for s in out if s[2] == 300}
        self.assertEqual(chips, {100: 'Leave', 300: '★ Favor', 500: '✖ Ban'})
        self.assertEqual(plaque_lines(out), ['★ Focus  ✖ Hystery'])         # one small line at the top edge
        plaque = [s for s in out if s[0] == 'plaque'][0]
        self.assertLessEqual(plaque[2], 800 * esp.PLAQUE_TOP)
        self.assertLess(plaque[3][0][2], 18)

    def test_no_ban_worth_making_is_said(self):
        v = {'rune_echo': ('leave', 'Echo'), 'rune_focus': ('favor', 'Focus'), 'rune_hystery': ('leave', 'Hystery')}
        summary = plaque_lines(self.esp().banwall_marks(self.PAGES, v, True, 1000, 800))
        self.assertEqual(summary, ['★ Focus'])

    # the wall from the log: value, ban gain
    WALL = {'rune_revenge': (-9, 2.8), 'rune_aura': (36, -7.6), 'rune_onde': (8, 1.1), 'rune_focus': (24, -3.5),
            'rune_bloodshots': (-23, 2.8), 'rune_strength': (-3, 2.8)}

    def wall_esp(self, state):
        e = self.esp()
        names = {i: i[5:].title() for i in self.WALL}
        e.cat = types.SimpleNamespace(name=lambda i: names[i])
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1, learn=lambda p: 'BanPage',
                                                             mstr=lambda p: p))
        e.obj_array = lambda p: list(self.WALL)                 # page objects are the rune ids themselves
        e.rune_pool_state = lambda: ([], state['banned'], state['favored'])
        e.build_key = lambda ids, ctx: 0
        calls = []
        real_ban, real_plan = esp.AD.ban_advice, esp.AD.rune_plan
        def ban_advice(cat, ids, ctx, unlocked, banned, candidates):
            calls.append(tuple(candidates))
            return [dict(id=i, ban_gain=self.WALL[i][1]) for i in candidates], 0
        esp.AD.ban_advice = ban_advice
        esp.AD.rune_plan = lambda cat, ids, ctx, pool: [dict(id=i, name=names[i], value=self.WALL[i][0]) for i in pool]
        self.addCleanup(setattr, esp.AD, 'ban_advice', real_ban)
        self.addCleanup(setattr, esp.AD, 'rune_plan', real_plan)
        g = e.lv.g
        g.ptr = lambda obj, cls, field: obj if field in ('currentConfig', 'ItemId') else 1
        return e, calls

    def chips(self, out):
        return {s[1]: s[3] for s in out if s[0] == 'text' and isinstance(s[1], str)}

    def test_plan_is_made_once_and_does_not_change_as_you_act(self):
        state = {'banned': [], 'favored': []}
        e, calls = self.wall_esp(state)
        e.obj_label = lambda p, text, col, size, w, h, dy=0: [('text', p, 0, text, col, size)]
        first = self.chips(e.banwall_shapes(7, [], {}, 1000, 800))
        self.assertEqual(first['rune_aura'], '★ Favor')
        self.assertEqual(first['rune_focus'], '★ Favor')            # both favors known up front
        self.assertEqual(first['rune_bloodshots'], '✖ Ban')        # tie on ban gain: the weakest rune
        self.assertEqual(first['rune_onde'], 'Leave')               # off-build, weak: never favored
        state['favored'] = ['rune_aura']
        after = self.chips(e.banwall_shapes(7, [], {}, 1000, 800))
        self.assertNotIn('rune_aura', after)                        # acted on: chip gone
        self.assertEqual({k: v for k, v in first.items() if k != 'rune_aura'}, after)   # the rest unchanged
        state['favored'], state['banned'] = ['rune_aura', 'rune_focus'], ['rune_bloodshots']
        done = e.banwall_shapes(7, [], {}, 1000, 800)
        self.assertEqual(plaque_lines(done), ['✔ Done'])
        self.assertEqual(len(calls), 1)                             # planned once for the visit

    def test_nothing_to_do(self):
        v = {'rune_echo': ('leave', 'Echo')}
        out = self.esp().banwall_marks(self.PAGES[:1], v, False, 1000, 800)
        self.assertEqual(plaque_lines(out), ['✔ Done'])


class RunePickerReady(unittest.TestCase):
    def test_waits_for_can_choose_with_a_fallback(self):
        e = make_esp()
        real, clock = esp.time.time, [100.0]
        esp.time.time = lambda: clock[0]
        try:
            self.assertFalse(e.rune_picker_ready({'can_choose': False}))      # runes still animating in
            clock[0] += 1
            self.assertTrue(e.rune_picker_ready({'can_choose': True}))        # the game says they can be picked
            for _ in range(10):                                                  # frames keep coming
                clock[0] += 1
                ready = e.rune_picker_ready({'can_choose': False})
            self.assertTrue(ready)                                               # fallback after the wait
        finally:
            esp.time.time = real


class EpiphanyShowsOnlyThePanel(unittest.TestCase):
    """During the altar's Epiphany the panel and its demon stay; every marker on the game world steps aside (danger
    triangles, hazards, chevrons, the HP ring, gate marks)."""

    def test_panel_stays_markers_go(self):
        e = make_esp()
        self.assertTrue(e.corridor_panel_wanted())
        self.assertTrue(e.markers_wanted(0.0))
        self.assertFalse(e.markers_wanted(12.5))
        self.assertFalse(make_esp(panel=False).corridor_panel_wanted())

    def test_hp_ring_only_when_hp_is_low(self):
        e = make_esp()
        self.assertFalse(e.ring_wanted(70, 100))
        self.assertTrue(e.ring_wanted(50, 100))
        self.assertFalse(e.ring_wanted(50, 0))


class DecisionRecords(unittest.TestCase):
    """The `decide` records (tools/decisions.py) written next to the existing prose log lines: once per encounter."""

    def setUp(self):
        import decisions
        self.dec = decisions
        decisions.reset()
        self.addCleanup(decisions.reset)

    def records(self, cm):
        import json
        return [json.loads(m.split('decide ', 1)[1]) for m in cm.output]

    def patch(self, obj, name, value):
        old = getattr(obj, name)
        setattr(obj, name, value)
        self.addCleanup(setattr, obj, name, old)

    def test_gate_logs_one_record_while_the_player_stays(self):
        e = make_esp()
        e.gate_cache, e.state = {}, {}
        e.cat = types.SimpleNamespace(name=str, items={})
        e.reroll_advice = lambda *a: None
        e.decision_context = lambda ids, ctx: dict(stage=2, build='Holy')
        self.patch(esp.AD, 'gate_choice', lambda cat, ids, ctx, opts: [
            dict(id='rune_a', name='A', value=68.1, why='feeds Holy'), dict(id='rune_b', name='B', value=float('nan'))])
        gate = dict(pos=(0, 0, 5.0), left='rune_a', right='rune_b')
        fr = dict(player=(0, 0, 0.0), gates=[gate])
        ctx = dict(stage=1, permanent=frozenset())
        with self.assertLogs('decide', 'INFO') as cm:
            e.gate_advice(fr, ['x'], ctx, None)
            e.gate_advice(fr, ['x', 'gem_y'], ctx, None)          # picked a gem up while standing at the same gate
        rec = self.records(cm)
        self.assertEqual(len(rec), 1)
        self.assertEqual((rec[0]['kind'], rec[0]['stage'], rec[0]['build']), ('gate', 2, 'Holy'))
        self.assertEqual([o['id'] for o in rec[0]['options']], ['rune_a', 'rune_b'])
        self.assertIsNone(rec[0]['options'][1]['value'])

    def test_shop_shelf_logs_once_when_followed(self):
        clock = [100.0]
        self.patch(esp.time, 'time', lambda: clock[0])
        e = make_esp()
        names = {'t_mare': 'Red Mare', 't_paint': 'Ochre Paint', 't_die': 'Wooden Die'}
        e.cat = types.SimpleNamespace(name=names.get, items={i: {'typeName': 'trinket'} for i in names})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1))
        e.state = {'rerolls': 0}
        e.obj_array = lambda p: [1, 2, 3]
        e.shelf_hint = lambda items, d, w, h: ''
        e.build_key = lambda ids, ctx: 0
        e.decision_context = lambda ids, ctx: {}
        e.shelf_items = lambda disp: [('d1', 't_mare'), ('d2', 't_paint'), ('d3', 't_die')]
        e.shop_plan = lambda cur, ids, ctx, shelf_ids, seen=(): dict(
            reroll=False, buys=[dict(id=i, build=None) for i in shelf_ids[:1]], hunt=None, hope=[], dice=0,
            p_build=0.0, p_hunt=0.0, why='cheap')
        with self.assertLogs('decide', 'INFO') as cm:
            e.shelf_shapes(1, [], {}, 1920, 1080)
            clock[0] += esp.SHOP_SETTLE + 0.1
            e.shelf_shapes(1, [], {}, 1920, 1080)
            e.shelf_shapes(1, ['t_mare'], {}, 1920, 1080)         # bought the starred item
            e.shelf_shapes(1, ['t_mare'], {}, 1920, 1080)
        rec = self.records(cm)
        self.assertEqual(len(rec), 1)
        self.assertEqual((rec[0]['kind'], rec[0]['buys'], rec[0]['why']), ('shop', ['t_mare'], 'cheap'))
        self.assertEqual(rec[0]['shelf'], ['t_mare', 't_paint', 't_die'])

    def test_wall_plan_logs_favor_and_ban_records(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: i[5:].title(), items={})
        e.decision_context = lambda ids, ctx: {}
        self.patch(esp.AD, 'wall_config', lambda: dict(favor_min=20, max_favor=1))
        self.patch(esp.AD, 'ban_advice', lambda cat, ids, ctx, unlocked, banned, candidates: (
            [dict(id='rune_b', ban_gain=3.0), dict(id='rune_a', ban_gain=0.0), dict(id='rune_c', ban_gain=0.0)], 45.0))
        self.patch(esp.AD, 'rune_plan', lambda cat, ids, ctx, pool: [
            dict(id='rune_a', name='A', value=60.0, why='core'), dict(id='rune_b', name='B', value=5.0, why='weak'),
            dict(id='rune_c', name='C', value=10.0, why='meh')])
        with self.assertLogs('decide', 'INFO') as cm:
            e.banwall_verdict([], {}, ['rune_a', 'rune_b', 'rune_c'], [], [])
        rec = self.records(cm)
        self.assertEqual([(r['kind'], r['id']) for r in rec], [('favor', 'rune_a'), ('ban', 'rune_b')])
        self.assertEqual(rec[0]['verdict'], {'A': 'favor', 'B': 'ban', 'C': 'leave'})

    def test_verdict_for_a_page_seller_rune_logs_favor(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: i[5:].title(), items={})
        e.decision_context = lambda ids, ctx: {}
        e.rune_pool_state = lambda: ([], [], [])
        self.patch(esp.AD, 'ban_advice', lambda *a, **k: ([dict(id='rune_a', ban_gain=0.0)], 45.0))
        self.patch(esp.AD, 'rune_plan', lambda *a, **k: [dict(id='rune_a', value=60.0, why='core')])
        with self.assertLogs('decide', 'INFO') as cm:
            e.rune_verdict('rune_a', [], {})
        rec = self.records(cm)
        self.assertEqual((rec[0]['kind'], rec[0]['id'], rec[0]['value']), ('favor', 'rune_a', 60.0))

    def test_rune_pick_logs_once(self):
        e = make_esp()
        e.decision_context = lambda ids, ctx: {}
        rows = RunePick.ROWS
        with self.assertLogs('decide', 'INFO') as cm:
            e.rune_pick_marks(rows, {}, 1000, 800)
            e.rune_pick_marks(rows, {}, 1000, 800)
        rec = self.records(cm)
        self.assertEqual(len(rec), 1)
        self.assertEqual((rec[0]['kind'], rec[0]['advised']), ('rune_pick', 'Holy Bash'))
        self.assertEqual([o['id'] for o in rec[0]['options']], ['rune_holybash', 'rune_onde'])

    def test_no_decisions_for_gems(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=str, items={})
        self.patch(esp.AD, 'gems_to_hand_over', lambda cat, ids, ctx, n: 'gem_armor')
        with self.assertNoLogs('decide', 'INFO'):
            e.cheapest_gem([], {}, 5)

    def test_a_failing_context_still_records_and_never_raises(self):
        e = make_esp()
        def boom(ids, ctx):
            raise KeyError('x')
        e.decision_context = boom
        with self.assertLogs('decide', 'INFO') as cm:
            e.log_decision('gate', 'k', options=[])
        self.assertEqual(len(cm.output), 1)
