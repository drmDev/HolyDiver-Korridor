"""Overlay drawing logic without the game: warnings on dangerous enemies, memo cache, box helper.
python -m unittest discover tests"""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import advice as AD  # noqa: E402
import esp  # noqa: E402
import esp_level  # noqa: E402
import esp_log  # noqa: E402
import esp_panel  # noqa: E402
import esp_secrets  # noqa: E402
import esp_shop  # noqa: E402
import esp_style  # noqa: E402
import heapscan as HS  # noqa: E402
import overlay as O  # noqa: E402
import plans  # noqa: E402
import time  # noqa: E402

RED, GOLD = esp_style.RED, '#ffd84a'
GEM_RED = '#ff4a3a'                          # the old priest chevron colour (damage gem)


def make_esp(**opts):
    e = esp.Esp()
    e.opts = dict(esp.DEFAULT_OPTS, **opts)
    e.level.projector = lambda fr, w, h: (lambda p: (p[0] * 100 + 500, 800 - p[1] * 100 - p[2] * 10))   # fake camera
    return e


def enemy(name='Imp', hp=10, z=5.0, item=None, boss=False):
    return dict(name=name, hp=hp, pos=(0.0, 0.0, z), item=item, boss=boss, size=1)


def frame(*enemies):
    return dict(player=(0.0, 0.0, 0.0), enemies=list(enemies))


def badges(shapes):
    return badges_of(shapes, RED)


def badges_of(shapes, col):
    """warning signs of one colour: the caution triangles (iron face, rim in the colour) as opposed to key-target
    chevrons"""
    import overlay as O
    return [s for s in shapes if s[0] == 'poly' and s[2] == O.IRON_FACE and s[3] == col]


def plaque_lines(shapes):
    """The text lines of every plaque, in order (the shape tuple layout is known here only)."""
    return [line[0] for s in shapes if s[0] == 'plaque' for line in s[3]]


def polys(shapes, col):
    return [s for s in shapes if s[0] == 'poly' and s[2] == col]


class GuideShapes(unittest.TestCase):
    def test_one_shot_enemy_gets_a_red_badge(self):
        out = make_esp().level.guide_shapes(frame(enemy(hp=500)), 1000, 800, hp_now=400, armor=50)
        self.assertEqual(len(badges(out)), 1)

    def test_armor_can_save_you(self):
        out = make_esp().level.guide_shapes(frame(enemy(hp=420)), 1000, 800, hp_now=400, armor=50)
        self.assertEqual(badges(out), [])
        self.assertEqual(len(badges_of(out, esp_level.HEAVY_HIT_COLOR)), 1)          # 370 of 400: still a heavy hit

    def test_heavy_hit_gets_an_orange_warning_not_a_red_one(self):
        out = make_esp().level.guide_shapes(frame(enemy(hp=320)), 1000, 800, hp_now=400)      # 80% of your HP
        self.assertEqual((len(badges(out)), len(badges_of(out, esp_level.HEAVY_HIT_COLOR))), (0, 1))

    def test_no_rings_on_the_floor(self):
        """The triangle says it; a ring at the feet of every deadly enemy buried the screen in a crowd."""
        deadly = make_esp().level.guide_shapes(frame(enemy(hp=500)), 1000, 800, hp_now=400)
        self.assertFalse([s for s in deadly if s[0] == 'path'])

    def test_triangles_are_small(self):
        out = make_esp().level.guide_shapes(frame(enemy(hp=500, z=1.0)), 1000, 800, hp_now=400)   # close: big on screen
        tri = [s[1] for s in out if s[0] == 'poly'][0]
        self.assertLessEqual(max(tri[0::2]) - min(tri[0::2]), 2 * 1.3 * esp_level.DEADLY_SIZE[1] * 1.13)

    def test_only_the_nearest_threats_are_marked(self):
        crowd = [enemy(hp=500, z=z) for z in (6.0, 2.0, 5.0, 3.0, 4.0)]
        out = make_esp().level.guide_shapes(frame(*crowd), 1000, 800, hp_now=400)
        self.assertEqual(len(badges(out)), esp_level.MAX_WARNINGS)
        self.assertEqual(esp_level.MAX_WARNINGS, 3)

    def test_heavy_hits_are_marked_only_when_you_are_hurt(self):
        hurt = make_esp().level.guide_shapes(frame(enemy(hp=320)), 1000, 800, hp_now=400, hp_max=1000)    # 40% HP
        fine = make_esp().level.guide_shapes(frame(enemy(hp=320)), 1000, 800, hp_now=400, hp_max=500)     # 80% HP
        self.assertEqual(len(badges_of(hurt, esp_level.HEAVY_HIT_COLOR)), 1)
        self.assertEqual(fine, [])

    def test_warnings_are_triangles_with_no_pointer(self):
        out = make_esp().level.guide_shapes(frame(enemy(hp=500)), 1000, 800, hp_now=400)
        self.assertEqual([len(s[1]) for s in out if s[0] == 'poly'], [6])      # one 3-point triangle, nothing else
        self.assertTrue([s for s in out if s[0] == 'textp' and s[3] == '!'])     # never plated: plain on the iron

    def test_a_hit_below_the_share_gets_no_warning(self):
        self.assertEqual(make_esp().level.guide_shapes(frame(enemy(hp=280)), 1000, 800, hp_now=400), [])   # 70%

    def test_heavy_warning_range_is_longer_than_the_one_shot_range(self):
        z = (esp_level.ONE_SHOT_RANGE + esp_level.HEAVY_HIT_RANGE) / 2
        lethal = make_esp().level.guide_shapes(frame(enemy(hp=500, z=z)), 1000, 800, hp_now=400)
        self.assertEqual((len(badges(lethal)), len(badges_of(lethal, esp_level.HEAVY_HIT_COLOR))), (0, 1))
        far = make_esp().level.guide_shapes(frame(enemy(hp=320, z=esp_level.HEAVY_HIT_RANGE + 1)), 1000, 800, hp_now=400)
        self.assertEqual(far, [])

    def test_far_enemy_is_not_flagged_yet(self):
        far = enemy(hp=500, z=esp_level.ONE_SHOT_RANGE + 3)
        self.assertEqual(make_esp().level.guide_shapes(frame(far), 1000, 800, hp_now=400), [])

    def test_boss_is_never_flagged(self):
        out = make_esp().level.guide_shapes(frame(enemy(hp=9999, boss=True)), 1000, 800, hp_now=400)
        self.assertEqual(out, [])

    def test_every_feature_is_on_by_default(self):
        self.assertEqual([k for k, v in esp.DEFAULT_OPTS.items() if not v], [])

    def test_priests_and_imps_get_no_mark(self):
        """The game marks them itself; the chevrons were noise. Only a dangerous hit gets a mark."""
        crowd = frame(enemy('Priest', item='gem_damage'), enemy('GoldenImp'), enemy('MarkImp'))
        self.assertEqual(make_esp().level.guide_shapes(crowd, 1000, 800, hp_now=400), [])
        self.assertNotIn('targets', esp.DEFAULT_OPTS)

    def test_a_deadly_priest_gets_the_warning_only(self):
        out = make_esp().level.guide_shapes(frame(enemy('Priest', item='gem_damage', hp=500)), 1000, 800, hp_now=400)
        self.assertEqual((len(polys(out, GEM_RED)), len(badges(out))), (0, 1))

    def test_no_troll_blast_ring(self):
        e = make_esp()
        troll = dict(enemy('Troll', z=6.0), troll=True)
        self.assertEqual(e.level.hazard_shapes(frame(troll, enemy('Priest', item='gem_damage', z=6.5)), 1000, 800), [])

    def test_danger_switch_turns_the_warning_off(self):
        out = make_esp(danger=False).level.guide_shapes(frame(enemy(hp=500)), 1000, 800, hp_now=400)
        self.assertEqual(out, [])


class GateMark(unittest.TestCase):
    ROWS = [dict(id='a', value=5.0), dict(id='b', value=1.0)]

    def gate(self, z):
        return dict(left='a', right='b', pos=(0.0, 0.0, z))

    def test_mark_appears_only_close_to_the_gate(self):
        e = make_esp()
        near = e.level.gate_shapes(frame(), self.gate(esp_level.GATE_RANGE - 1), self.ROWS, 1000, 800)
        far = e.level.gate_shapes(frame(), self.gate(esp_level.GATE_RANGE + 1), self.ROWS, 1000, 800)
        self.assertEqual((len(near), far), (1, []))

    NO_PICK = [dict(id='a', value=None, pick=False, either='neither feeds your build'), dict(id='b', value=None)]

    def test_a_gate_without_a_pick_says_either_is_fine(self):
        """No pick is still advice: a free choice, said at the gate's centre, with no check mark on either half."""
        e = make_esp()
        e.state = {'rerolls': 0}
        out = e.level.gate_shapes(frame(), self.gate(5), self.NO_PICK, 1000, 800)
        self.assertEqual(len(out), 1)                                      # one small plaque in the house style
        kind, cx, top, lines = out[0]
        self.assertEqual((kind, cx, [(t, serif) for t, _, _, serif in lines]), ('plaque', 500, [('Either', True)]))
        self.assertLess(lines[0][2], O.PLATE_MIN_SIZE)                 # small: one word, not a banner

    def test_gate_word_is_small_plain_text_beside_the_mark(self):
        """No plaque: the word sits right of the badge, small enough to stay unframed, both lifted over the gate."""
        e = make_esp()
        e.level.smoothed = lambda name, ident, p: p
        badge, word = e.level.gate_shapes(frame(), self.gate(5), [dict(self.ROWS[0], short='Holy'), self.ROWS[1]], 1000, 800)
        mark = e.level.projector(frame(), 1000, 800)((1.75 if self.ROWS[0]['id'] == 'b' else -1.75, esp_level.GATE_HEIGHT, 5))
        self.assertAlmostEqual(badge[2], mark[1] - esp_level.GATE_TEXT_LIFT, places=3)
        self.assertEqual((word[0], word[2], word[3]), ('textl', badge[2], 'Holy'))
        self.assertGreater(word[1], badge[1])
        self.assertLess(word[5], O.PLATE_MIN_SIZE)

    def test_with_dice_it_says_no_need_to_reroll(self):
        e = make_esp()
        e.state = {'rerolls': 2}
        out = e.level.gate_shapes(frame(), self.gate(5), self.NO_PICK, 1000, 800)
        self.assertEqual(out[0][3][0][0], 'Either')                        # dice or not: just 'Either'

    def test_a_pick_shows_its_short_label_not_the_reason(self):
        rows = [dict(self.ROWS[0], short='+40% holy', why='+40% holy: Bash, Laser'), self.ROWS[1]]
        out = make_esp().level.gate_shapes(frame(), self.gate(5), rows, 1000, 800)
        self.assertEqual(out[1][3], '+40% holy')

    def test_a_fallback_pick_is_gold_not_green(self):
        """Nothing for Holy but the fallback has a pick: its half gets a gold mark and its words, never the green
        check of Holy advice; the reroll plaque names it as the else."""
        rows = [dict(self.NO_PICK[0], fallback=dict(id='b', name='B', why='More shot damage')), self.NO_PICK[1]]
        e = make_esp()
        e.state = {'rerolls': 0}
        badge, word = e.level.gate_shapes(frame(), self.gate(5), rows, 1000, 800)
        self.assertEqual((badge[0], badge[4], word[3], word[4]), ('badge', esp_style.P_GOLD, 'More shot damage', esp_style.P_GOLD))
        e.state = {'rerolls': 2}
        e.level.gate_reroll = dict(reroll=True, why='Nothing for Bash', hope=[], dice=2)
        self.assertEqual(plaque_lines(e.level.reroll_shapes(frame(), self.gate(5), 1000, 800, rows))[-1], 'Else: B')

    def test_when_a_reroll_is_advised_the_plaque_speaks_alone(self):
        e = make_esp()
        e.state = {'rerolls': 2}
        e.level.gate_reroll = dict(reroll=True, why='both runes work against your build', hope=['Holy Bash'], dice=2)
        self.assertEqual(e.level.gate_shapes(frame(), self.gate(5), self.NO_PICK, 1000, 800), [])
        lines = plaque_lines(e.level.reroll_shapes(frame(), self.gate(5), 1000, 800, self.NO_PICK))
        self.assertEqual(lines[0], '↻ Reroll')
        self.assertEqual(lines[-1], 'Else: either')

    def test_far_gate_says_nothing_yet(self):
        e = make_esp()
        e.state = {'rerolls': 0}
        self.assertEqual(e.level.gate_shapes(frame(), self.gate(esp_level.GATE_RANGE + 1), self.NO_PICK, 1000, 800), [])

    def test_mark_sits_on_the_recommended_half(self):
        e = make_esp()
        left = e.level.gate_shapes(frame(), self.gate(5), self.ROWS, 1000, 800)[0]
        right = e.level.gate_shapes(frame(), self.gate(5), self.ROWS[::-1], 1000, 800)[0]
        self.assertLess(left[1], right[1])


def panel_esp(build, mod=None):
    e = make_esp()
    e.mod_info = (lambda: mod) if mod is not None else None
    e.plans.memo = lambda key, bk, fn: build if key == 'panel_build' else None
    e.plans.build_key = lambda ids, ctx: 0
    return e


HOLY = dict(state='holy', name='Holy', words=['Bash', 'Laser'], total=10.0)      # holy.describe
NONE = dict(state='none', name='No Holy', words=[], total=0.0)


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
        e = panel_esp(NONE)
        still = e.panel.info_panel_shapes(frame(), [], {}, 1920, 1080)
        e.level.projector = lambda fr, w, h: (lambda p: (p[0] * 100 + 537, 790 - p[2] * 12))     # the camera shook
        self.assertEqual(e.panel.info_panel_shapes(frame(), [], {}, 1920, 1080), still)
        self.assertTrue(still)

    def test_the_build_name_is_the_heading_and_open_says_open(self):
        for b, word in ((HOLY, 'Holy'), (NONE, 'No Holy')):
            texts = [s[3] for s in panel_esp(b).panel.info_panel_shapes(None, [], {}, 1920, 1080) if s[0] == 'textp']
            self.assertEqual(texts[0], word)

    def test_no_stat_row_under_the_heading(self):
        """The panel is the build name, the Rosaries with the F1 key and the speed: no stat words, weight word,
        direction triangles or rune names."""
        for weight in (None,):
            out = serif_esp(HOLY).panel.info_panel_shapes(None, [], {}, 1920, 1080)
            texts = [s[3] for s in out if s[0] == 'textp']
            for word in ('Fire Rate', 'Bash', 'Laser', 'Weight', '−Weight', 'Fire', 'Plague', 'Aura', 'Spread'):
                self.assertNotIn(word, texts, weight)
            self.assertFalse([s for s in out if s[0] == 'poly' and s[2] in (esp_style.P_GREEN, esp_style.P_RED)], weight)

    EVAL = dict(title='Holy Bullet', holy=90.4, shots=325.0, parts=[('Bullet', 80.0), ('Fire', 10.4)], note=None,
                held=[dict(id='rune_holybullet', name='Holy Bullet', now=1.0, run=1.0),
                      dict(id='rune_hystery', name='Hystery', now=-0.12, run=-0.1),
                      dict(id='rune_burst', name='Burst', now=0.07, run=None)],
                wants=[dict(id='rune_echo', name='Echo', now=0.07, run=0.99, helps=True),
                       dict(id='rune_x', name='Scar', now=0.0, run=0.0, helps=False)])

    def panel_with(self, ev):
        e = panel_esp(HOLY)
        e.plans.memo = lambda key, bk, fn: HOLY if key == 'panel_build' else ev if key == 'evaluate' else None
        return e

    def test_the_evaluator_inside_the_panel(self):
        """The panel is the developer's evaluator view (advice.evaluate): taller, its heading the plan's title, and
        under the top row: holy vs shots per second (never 'gun'), holy split by part, each held rune's share of the
        holy damage now and over the run (a floor rune has no run: '-'; one that hurts in red), then what the
        advisor wants next with its gain now and over the run. The version sits under the speed slot. The old
        one-row panel with the option off."""
        e = self.panel_with(self.EVAL)
        out = e.panel.info_panel_shapes(None, [], {}, 1920, 1080)
        bare = panel_esp(HOLY).panel.info_panel_shapes(None, [], {}, 1920, 1080)
        p, p0 = plate_of(out), plate_of(bare)
        self.assertFalse([s for s in out if s[0] == 'plaque'])
        self.assertGreater(p[4] - p[2], p0[4] - p0[2] + 100)                         # taller
        self.assertEqual(p[1], p0[1])                                                # same left edge
        heading = next(s for s in out if s[0] == 'textp' and s[6] == 'display')
        self.assertEqual(heading[3], 'Holy Bullet')
        texts = [s[3] for s in out if s[0] == 'textp' and p0[4] < s[2] < p[4] and not s[3].startswith('v0.')]
        self.assertEqual(texts, ['Holy 90/s', ' · ', 'Shots 325/s', 'Bullet 80 · Fire 10',
                                 'Held', 'now', 'run', 'Holy Bullet', '100', '100', 'Hystery', '-12', '-10',
                                 'Burst', '7', '-',
                                 'Wants', 'now', 'run', 'Echo', '+7', '+99', 'Scar', '0', '0'])
        self.assertFalse([s for s in out if s[0] == 'textp' and 'Gun' in str(s[3])])
        cells = {s[3]: s for s in out if s[0] == 'textp'}
        self.assertEqual((cells['+99'][7], cells['+7'][7]), ('e', 'e'))             # right-aligned columns
        self.assertGreater(cells['+99'][1], cells['+7'][1])
        self.assertEqual(cells['Scar'][4], esp_style.P_DIM)
        self.assertEqual(cells['-12'][4], esp_style.P_RED)
        self.assertEqual((cells['Holy 90/s'][4], cells['Shots 325/s'][4]), (esp_style.P_HOLY, esp_style.P_GUN))
        self.assertTrue(all(p[1] < s[1] <= p[3] for s in out if s[0] == 'textp' and p0[4] < s[2] < p[4]))
        ver = next(s for s in out if s[0] == 'textp' and s[3].startswith('v0.'))
        self.assertTrue(p[6][0] < ver[1] < p[6][2] and p[6][3] < ver[2] < p0[4] + 20)  # under the speed slot
        rows = [s for s in out if s[0] == 'textp' and p0[4] < s[2] < p[4]]
        self.assertGreaterEqual(p[4] - max(s[2] for s in rows), 20)                  # room under the last line
        e.opts['plan'] = False
        self.assertEqual(plate_of(e.panel.info_panel_shapes(None, [], {}, 1920, 1080)), p0)

    def test_text_is_measured_at_whole_sizes(self):
        """Tk fonts take whole sizes: 13 x k (9.75 at 720p) failed in game and the rows fell back to the estimate."""
        sizes = []

        def measure(text, size, style):
            if size != int(size):
                raise ValueError('expected integer but got "%s"' % size)
            sizes.append(size)
            return len(text) * size * 0.6
        e = self.panel_with(self.EVAL)
        e.ov = types.SimpleNamespace(measure=measure)
        logged = []
        real = esp_log.log_once
        self.addCleanup(setattr, sys.modules['esp_panel'], 'log_once', real)
        sys.modules['esp_panel'].log_once = logged.append
        e.panel.info_panel_shapes(None, [], {}, 1280, 720)
        self.assertTrue(sizes)
        self.assertNotIn('info panel: text measure', logged)

    def test_without_a_plan_the_heading_stays_and_a_plan_note_shows(self):
        """No plan (Bash): the heading stays the build's; Holy Fervor's note goes under the holy split."""
        out = self.panel_with(dict(self.EVAL, title=None)).panel.info_panel_shapes(None, [], {}, 1920, 1080)
        heading = next(s for s in out if s[0] == 'textp' and s[6] == 'display')
        self.assertEqual(heading[3], 'Holy')
        ev = dict(self.EVAL, title='Holy Fervor', note='Fervor 21% · 20 vs 5 shots/s')
        texts = [s[3] for s in self.panel_with(ev).panel.info_panel_shapes(None, [], {}, 1920, 1080) if s[0] == 'textp']
        i = texts.index('Bullet 80 · Fire 10')
        self.assertEqual(texts[i + 1], 'Fervor 21% · 20 vs 5 shots/s')

    def test_the_plate_is_one_row_tall_and_the_heading_is_centred(self):
        out = panel_esp(HOLY).panel.info_panel_shapes(None, [], {}, 1920, 1080)
        p = plate_of(out)
        self.assertLessEqual(p[4] - p[2], 76)
        name = next(s for s in out if s[0] == 'textp' and s[3] == 'Holy')
        self.assertAlmostEqual(name[2], (p[2] + p[4]) / 2, delta=1)

    def test_the_plate_keeps_one_width_whatever_the_content(self):
        """The screenshot: the panel jumped wider and narrower as the build changed. Its width is the window's, not
        the text's: Open, one rune and a full build all draw the same plate."""
        builds = [NONE,
                  dict(HOLY, words=['Bash'])]
        widths = {plate_of(panel_esp(b).panel.info_panel_shapes(None, [], {}, 1920, 1080))[3]
                  - plate_of(panel_esp(b).panel.info_panel_shapes(None, [], {}, 1920, 1080))[1] for b in builds}
        self.assertEqual(len(widths), 1, widths)

    def test_speed_has_its_own_slot_big_and_lit_when_not_1x(self):
        for sp, col in ((1.0, esp_style.P_PARCH), (2.0, esp_style.P_FASTER), (0.5, esp_style.P_SLOW)):
            out = panel_esp(HOLY, dict(speed=sp)).panel.info_panel_shapes(None, [], {}, 1920, 1080)
            slot = plate_of(out)[6]
            num = next(s for s in out if s[0] == 'textp' and s[3] == '%gx' % sp)
            self.assertEqual(num[4], col)
            self.assertTrue(slot[0] < num[1] < slot[2] and slot[1] < num[2] < slot[3])
            name = next(s for s in out if s[0] == 'textp' and s[3] == 'Holy')
            self.assertGreaterEqual(num[5], name[5])                        # as big as the heading, or bigger

    def test_the_slot_lights_while_a_speed_change_is_announced(self):
        """The compartment's edge takes the speed colour when the speed changes and fades back to bronze."""
        e = panel_esp(HOLY, dict(speed=2.0))
        lit = lambda out: [s[3] for s in out if s[0] == 'poly' and s[2] == '' and s[3] != esp_style.P_RED]   # not the 0-Rosary rim
        self.assertFalse(lit(e.panel.info_panel_shapes(None, [], {}, 1920, 1080, now=100.0)))
        e.panel._speed_pop = (100.0, 2.0)
        start = lit(e.panel.info_panel_shapes(None, [], {}, 1920, 1080, now=100.0))
        late = lit(e.panel.info_panel_shapes(None, [], {}, 1920, 1080, now=100 + esp_panel.SPEED_POPUP * 0.9))
        self.assertEqual(start, [esp_style.P_FASTER])
        self.assertEqual(len(late), 1)
        self.assertNotEqual(late, start)                                # faded toward the bronze
        self.assertFalse(lit(e.panel.info_panel_shapes(None, [], {}, 1920, 1080, now=100 + esp_panel.SPEED_POPUP + 1)))

    def test_boss_auto_slow_shows_the_speed_that_comes_back(self):
        out = panel_esp(HOLY, dict(speed=1.0, speed_auto_slow=True, speed_after=3)).panel.info_panel_shapes(
            None, [], {}, 1920, 1080)
        texts = [s[3] for s in out if s[0] == 'textp']
        self.assertIn('1x', texts)
        self.assertIn('→3x', texts)

    def test_the_version_sits_under_the_panel(self):          # to see that an F5 reload took
        out = panel_esp(HOLY).panel.info_panel_shapes(None, [], {}, 1920, 1080)
        plate = next(s for s in out if s[0] == 'plate')
        v = [s for s in out if s[0] == 'textp' and s[3] == 'v' + esp_panel.VERSION]
        self.assertEqual(len(v), 1)
        self.assertGreater(v[0][2], plate[4])                 # below the plate's bottom edge

    def test_numbers_are_set_in_the_numeral_face(self):
        out = panel_esp(HOLY, dict(speed=1.0)).panel.info_panel_shapes(None, ['trinket_revive'] * 3, {}, 1920, 1080)
        for text in ('3', '1x'):
            s = next(s for s in out if s[0] == 'textp' and s[3] == text)
            self.assertEqual(s[6], 'numeral', text)

    def test_the_plate_height_does_not_depend_on_the_stat_row(self):
        none = NONE
        a, b = (plate_of(panel_esp(x).panel.info_panel_shapes(None, [], {}, 1920, 1080)) for x in (none, HOLY))
        self.assertEqual((a[2], a[4]), (b[2], b[4]))

    def test_nothing_runs_past_the_plate(self):
        wide = lambda text, size, style=True: len(text) * size * 0.72
        b = dict(HOLY, name='Supercalifragilistic')
        for w, h in ((1920, 1080), (1280, 720), (2560, 1440), (1280, 1024)):
            e = panel_esp(b, dict(speed=1.25))
            e.ov = types.SimpleNamespace(measure=wide)
            out = e.panel.info_panel_shapes(None, [], {}, w, h)
            p = plate_of(out)
            self.assertLessEqual(p[3], w * esp_panel.PANEL_MAX_RIGHT + 1, (w, h))
            for s in out:
                if s[0] == 'textp' and s[5] == int(15 * esp_style.scale(h)):
                    self.assertLessEqual(s[1] + wide(s[3], s[5]), p[6][0], (w, s[3]))   # left of the slot

    def test_the_panel_is_small(self):
        out = panel_esp(HOLY, dict(speed=1.0)).panel.info_panel_shapes(None, ['trinket_revive'] * 3, {}, 1920, 1080)
        p = plate_of(out)
        self.assertLessEqual(p[4] - p[2], 120)
        self.assertLessEqual(p[3] - p[1], 360)

    def test_panel_sits_high_enough(self):
        self.assertLessEqual(esp_panel.PANEL_TOP, 0.37)

    def test_rosaries_always_show_as_a_number_and_an_icon(self):
        e = panel_esp(HOLY)
        for fr in (frame(), None):
            for n, col in ((3, esp_style.P_GREEN), (1, esp_style.P_AMBER)):
                e.panel.info_panel_shapes(fr, ['trinket_revive'] * n, {}, 1920, 1080)
                out = e.panel.info_panel_shapes(fr, ['trinket_revive'] * n, {}, 1920, 1080, now=1e9)
                num = [s for s in out if s[0] == 'textp' and s[3] == str(n)]
                icon = [s for s in out if s[0] == 'image' and s[3] == 'icon_rosary']
                self.assertEqual((len(num), len(icon), num[0][4]), (1, 1, col), (fr, n))
                self.assertGreater(icon[0][1], num[0][1])                 # the number, then the icon

    def test_no_rosaries_says_the_key(self):
        out = panel_esp(HOLY, dict(speed=1.0)).panel.info_panel_shapes(None, [], {}, 1920, 1080)
        texts = {s[3]: s for s in out if s[0] == 'textp'}
        self.assertEqual((texts['0'][4], texts['F1'][4]), (esp_style.P_RED, esp_style.P_RED))
        out = panel_esp(HOLY).panel.info_panel_shapes(None, [], {}, 1920, 1080)        # no mod: the key does nothing
        self.assertNotIn('F1', [s[3] for s in out if s[0] == 'textp'])

    def test_no_rosaries_left_turns_the_panel_red(self):
        """0 Rosaries: dying ends the run. The plate gets a red rim and the Rosary icon a red strike; with one left,
        neither."""
        def red(n):
            out = panel_esp(HOLY, dict(speed=1.0)).panel.info_panel_shapes(None, ['trinket_revive'] * n, {}, 1920, 1080)
            p = plate_of(out)
            rim = [s for s in out if s[0] == 'poly' and s[3] == esp_style.P_RED and min(s[1][0::2]) <= p[1] + 5]
            icon = next(s for s in out if s[0] == 'image' and s[3] == 'icon_rosary')
            strike = [s for s in out if s[0] == 'line' and s[5] == esp_style.P_RED and icon[1] <= s[1] <= icon[1] + icon[4]]
            return bool(rim), bool(strike)
        self.assertEqual(red(0), (True, True))
        self.assertEqual(red(1), (False, False))

    def test_the_keys_are_hinted_small(self):
        """F1 (adds Rosaries) by the Rosary count and + - (game speed) in the speed slot: small, in the label colour, there
        whenever the mod runs. Without the mod neither key does anything: no hints."""
        out = panel_esp(HOLY, dict(speed=1.0)).panel.info_panel_shapes(None, ['trinket_revive'] * 3, {}, 1920, 1080)
        texts = {s[3]: s for s in out if s[0] == 'textp'}
        icon = next(s for s in out if s[0] == 'image' and s[3] == 'icon_rosary')
        self.assertEqual(texts['F1'][4], esp_style.P_LABEL)
        self.assertGreater(texts['F1'][1], icon[1])                          # after the rosary icon
        self.assertLess(texts['F1'][5], texts['3'][5])                       # smaller than the count
        slot = plate_of(out)[6]
        keys = texts['+  −']
        self.assertTrue(slot[0] < keys[1] < slot[2] and slot[1] < keys[2] < slot[3])   # inside the speed slot
        self.assertGreater(keys[2], texts['1x'][2])                          # under the speed
        self.assertEqual(keys[4], esp_style.P_LABEL)
        bare = [s[3] for s in panel_esp(HOLY).panel.info_panel_shapes(None, ['trinket_revive'] * 3, {}, 1920, 1080)
                if s[0] == 'textp']
        self.assertNotIn('F1', bare)
        self.assertNotIn('+  −', bare)

    def test_the_rosary_icon_is_drawn(self):
        import panel_art
        self.assertIn('icon_rosary', panel_art.GENERATORS)
        self.assertEqual(panel_art.GENERATORS['icon_rosary'](24).size, (24, 24))

    def test_the_rosary_hangs_diagonally(self):
        """Turned 45 degrees: the loop of beads at the top left, the cross (upright) at the bottom right."""
        import panel_art
        a = panel_art.GENERATORS['icon_rosary'](48).getchannel('A')
        ink = lambda box: sum(a.crop(box).tobytes())
        tl, tr, bl, br = ink((0, 0, 24, 24)), ink((24, 0, 48, 24)), ink((0, 24, 24, 48)), ink((24, 24, 48, 48))
        self.assertGreater(tl, tr * 1.2)
        self.assertGreater(br, bl * 1.2)

    def test_no_panel_in_the_shop(self):
        """The shop shows only what to do: its advice, not the Holy heading and the Rosaries."""
        e = make_esp()
        e.state = {}
        e.lv = types.SimpleNamespace(singleton=lambda name: 1,
                                     g=types.SimpleNamespace(ptr=lambda *a: 2,
                                                             learn=lambda p: 'CatacombsInteractionManager_Shop'))
        e.shop.shop_shapes = lambda cur, ids, ctx, w, h: [('text', 960, 180, '★ Candelabra', '#6dff3a', 22)]
        e.panel.info_panel_shapes = lambda fr, ids, ctx, w, h: [('rule', 1, 2, 3, '#8c6a36')]
        e.secrets.secret_shapes = lambda w, h: []
        e.declutter = lambda out: out
        out = e.catacombs_shapes([], {}, 1920, 1080)
        self.assertNotIn(('rule', 1, 2, 3, '#8c6a36'), out)
        self.assertIn('★ Candelabra', [s[3] for s in out if s[0] == 'text'])

    def catacombs(self, room, **state):
        e = make_esp()
        e.state = dict(state)
        e.lv = types.SimpleNamespace(singleton=lambda name: 1,
                                     g=types.SimpleNamespace(ptr=lambda *a: 2, learn=lambda p: room))
        e.panel.info_panel_shapes = lambda fr, ids, ctx, w, h: [('rule', 1, 2, 3, '#8c6a36')]
        e.secrets.secret_shapes = lambda w, h: []
        e.shop.banwall_shapes = lambda cur, ids, ctx, w, h: []
        e.declutter = lambda out: out
        return e

    def test_no_panel_in_any_catacomb_room(self):
        """Every catacomb room shows only its own advice and notes; the panel is for the rune pick."""
        for room in (None, 'CatacombsInteractionManager_Something', 'CatacombsInteractionManager_BanWall'):
            e = self.catacombs(room)
            e.secrets.treasure_count = lambda: 0
            self.assertNotIn(('rule', 1, 2, 3, '#8c6a36'), e.catacombs_shapes([], {}, 1920, 1080), room)

    def test_room_advice_is_one_compact_plaque_on_the_left(self):
        """The shop's top plaque and the gem plaque under it become one plaque on the far left, small lines in
        order; the middle of the screen stays clear (treasure can be anywhere there)."""
        h = 1080
        out = [('plaque', 960, h * esp_style.PLAQUE_TOP, [('Shelf: reroll', '#fff', 24, True), ('Treasure', '#fff', 15, True)]),
               ('plaque', 960, h * esp_style.PLAQUE_SECOND, [('Gems: keep Holy', '#fff', 20, True)]),
               ('text', 500, 500, '★', '#fff', 16)]
        res = esp.Esp.room_plaque(out, 1920, h)
        plaques = [s for s in res if s[0] == 'plaque']
        self.assertEqual(len(plaques), 1)
        p = plaques[0]
        self.assertEqual((p[1], p[2], p[4]), (1920 * esp.ROOM_LEFT, h * esp.ROOM_TOP, 'left'))
        self.assertEqual([l[0] for l in p[3]], ['Shelf: reroll', 'Treasure', 'Gems: keep Holy', esp.HIDE_HINT + '  v' + esp.VERSION])
        self.assertTrue(all(l[2] <= esp.ROOM_BIG for l in p[3]))
        self.assertIn(('text', 500, 500, '★', '#fff', 16), res)

    def test_treasure_on_the_room_plaque(self):
        e = self.catacombs('CatacombsInteractionManager_Something')
        e.secrets.treasure_count = lambda: 2
        hint = esp.HIDE_HINT + '  ' + esp.TREASURE_HINT + '  v' + esp.VERSION   # the key that rings the treasure too
        self.assertEqual(plaque_lines(e.catacombs_shapes([], {}, 1920, 1080)), ['Treasure x2', hint])
        e = self.catacombs('CatacombsInteractionManager_BanWall')         # under the wall's own line
        e.secrets.treasure_count = lambda: 1
        e.shop.banwall_shapes = lambda cur, ids, ctx, w, h: [('plaque', 960, 1080 * esp_style.PLAQUE_TOP, [('✔ Done', '', 18, True)])]
        out = e.catacombs_shapes([], {}, 1920, 1080)
        self.assertEqual(plaque_lines(out), ['✔ Done', 'Treasure', hint])
        self.assertEqual(len([s for s in out if s[0] == 'plaque']), 1)
        e.secrets.treasure_count = lambda: 0                                      # no treasure: only the hide key
        e.shop.banwall_shapes = lambda cur, ids, ctx, w, h: [('plaque', 960, 1080 * esp_style.PLAQUE_TOP, [('✔ Done', '', 18, True)])]
        self.assertEqual(plaque_lines(e.catacombs_shapes([], {}, 1920, 1080)), ['✔ Done', esp.HIDE_HINT + '  v' + esp.VERSION])

    def test_treasure_rings_only_while_x_has_them_on(self):
        e = self.catacombs('CatacombsInteractionManager_Something')
        e.secrets.treasure_count = lambda: 1
        ring = ('circle', 500, 500, 40, '#ffc95a', 2)
        e.secrets.treasure_rings = lambda w, h: [ring]
        self.assertFalse(e.secrets.show_treasure)                                  # off at start
        self.assertNotIn(ring, e.catacombs_shapes([], {}, 1920, 1080))
        e.secrets.show_treasure = True
        self.assertIn(ring, e.catacombs_shapes([], {}, 1920, 1080))

    def test_treasure_rings_go_off_in_a_new_room(self):
        """X is for the room you press it in: the next room starts without rings (find it yourself first)."""
        e = self.catacombs('CatacombsInteractionManager_Something')
        e.secrets.treasure_count = lambda: 1
        ring = ('circle', 500, 500, 40, '#ffc95a', 2)
        e.secrets.treasure_rings = lambda w, h: [ring]
        e.catacombs_shapes([], {}, 1920, 1080)                           # in room 2
        e.secrets.show_treasure = True
        self.assertIn(ring, e.catacombs_shapes([], {}, 1920, 1080))     # same room: still on
        e.lv.g.ptr = lambda *a: 3                                        # walked into room 3
        self.assertNotIn(ring, e.catacombs_shapes([], {}, 1920, 1080))
        self.assertFalse(e.secrets.show_treasure)

    def test_panel_shows_at_the_permanent_rune_pick(self):
        e = self.catacombs(None, state='choosePermanentRune')
        e.shop.rune_pick_status = lambda why, rc: None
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
        self.assertIsNone(self.esp_with_trivia(['A1', 'S3']).secrets.secret_label('CatacombsSecretTrivia', 0x10))

    def test_a_trivia_page_still_to_find_is_labelled(self):
        self.assertEqual(self.esp_with_trivia(['A1']).secrets.secret_label('CatacombsSecretTrivia', 0x10),
                         'Trivia S3: click')

    def test_an_opened_door_is_not_labelled(self):
        """The screenshot: 'Locked: needs fire' still over a door opened with the fire. CatacombsDoor.locked stays
        set; the game's Locked() also asks whether the required object is in saveFile.usedUniqueObjects."""
        e = make_esp()
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(
            num=lambda obj, cls, field, *a: {'locked': 1, 'requiredObject': 4}[field]))
        used = set()
        e.save.ints = lambda field: used if field == 'usedUniqueObjects' else set()
        self.assertTrue(e.secrets.secret_label('CatacombsDoor', 0x10).startswith('Locked: needs'))
        used.add(4)                                                       # clicked with the fire: the door opened
        self.assertIsNone(e.secrets.secret_label('CatacombsDoor', 0x10))


class ShelfPlan(unittest.TestCase):
    def test_an_item_the_catalog_does_not_know_does_not_break_the_plan(self):
        """A game update can put a new item on the shelf before the data is rebuilt: the rest still gets advice."""
        e = make_esp()
        e.cat = types.SimpleNamespace(items={'trinket_known': {'typeName': 'trinket'}})
        e.shop.shop_plan = lambda cur, ids, ctx, shelf, seen=(): dict(buys=[], reroll=False)
        rr, buys, runes = e.shop.shelf_plan(1, [], {}, [('d1', 'trinket_new'), ('d2', 'trinket_known')], ['trinket_new'])
        self.assertEqual((buys, runes), ([], {}))


class ShopPlanGuard(unittest.TestCase):
    def test_a_failing_plan_is_logged_and_means_no_advice(self):
        """An error in the shop advice drops the advice, not the whole shop frame (cups, gems, the panel)."""
        e = make_esp()
        e.state = {'rerolls': 0}
        e.cat = types.SimpleNamespace(items={})
        real = AD.shop_plan
        AD.shop_plan = lambda *a, **kw: 1 / 0
        self.addCleanup(setattr, AD, 'shop_plan', real)
        info = e.shop.shop_plan(1, [], {}, ['t_a'])
        self.assertEqual((info['buys'], info['reroll']), ([], False))


class RosaryPlaque(unittest.TestCase):
    """F1 is answered at once with a plaque, even while the game's own counter lags."""

    def test_a_new_event_shows_a_plaque_that_then_fades(self):
        e = make_esp()
        self.assertEqual(e.panel.rosary_popup({'rosary_event': (0, '', '')}, 1920, 1080, now=100.0), [])   # first look
        out = e.panel.rosary_popup({'rosary_event': (1, '+3', 'added')}, 1920, 1080, now=101.0)
        self.assertEqual(out[0][0], 'plaque')
        self.assertIn('+3', [t[0] for t in out[0][3]])
        again = e.panel.rosary_popup({'rosary_event': (1, '+3', 'added')}, 1920, 1080, now=101.5)
        self.assertTrue(again)                                                       # still up
        self.assertEqual(e.panel.rosary_popup({'rosary_event': (1, '+3', 'x')}, 1920, 1080, now=101.0 + esp_panel.ROSARY_POPUP + 1), [])

    def test_no_mod_no_plaque(self):
        self.assertEqual(make_esp().panel.rosary_popup(None, 1920, 1080, now=1.0), [])


class PlaqueSlots(unittest.TestCase):
    """Centre plaques share two heights: the top slot (one per scene: boss auto-slow, rune gate reroll,
    shop, rune wall) and the slot under the shop plaque (gem handover, Turks deal). The auto-slow banner sat at 20%
    of the height, over the corridor."""
    def tops(self, out):
        return [s[2] for s in out if s[0] == 'plaque']

    def test_top_slot(self):
        e = make_esp()
        h = 1080
        e.panel.speed_banner(dict(speed_auto_slow=False, speed=2.0), 1920, h, now=0)
        banner = e.panel.speed_banner(dict(speed_auto_slow=True, speed=1.0, speed_after=2.0), 1920, h, now=1)
        e.cat = types.SimpleNamespace(name=lambda i: 'Red Mare')
        shop = e.shop.shop_advice_line(None, [], 1920, h)
        wall = e.shop.banwall_marks([], {'rune_a': ('echo', 'A')}, True, 1920, h)        # nothing to act on: 'Done'
        for out in (banner, shop, wall):
            self.assertEqual(self.tops(out), [h * esp_style.PLAQUE_TOP])

    def test_second_slot_under_the_shop_plaque(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: 'Armor gem')
        self.assertEqual(self.tops(e.shop.gem_suggest_shapes([('gem_armor', 5)], 1920, 1080)), [1080 * esp_style.PLAQUE_SECOND])
        self.assertLess(esp_style.PLAQUE_TOP, esp_style.PLAQUE_SECOND)


class ShopPool(unittest.TestCase):
    def test_pool_from_game_files_when_the_live_read_is_empty(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(items={'a': {}, 'b': {}, 'c': {}, 'x': {}}, shop_slots={'rome': 3, 'lyon': 2},
                                      shops={'rome': ['a', 'b', 'c'], 'lyon': ['x', 'a']})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1, learn=lambda p: None,
                                                             list_ptrs=lambda p: [], num=lambda *a: 3))
        self.assertEqual(e.shop.shop_pool(7, ['b', 'c']), (['a', 'b', 'c'], 3))      # the shelf matches rome


class EncounterHoldsTheLastAdvice(unittest.TestCase):
    """While a plan is being remade (a reroll refills the shelf) the last advice stays, for `ttl` seconds from when
    the plan was lost, then goes; it is never held for another place."""

    def test_held_until_the_ttl_then_gone(self):
        enc = plans.Encounter('t', settle=1.0)
        enc.get('a', lambda: 'plan', now=0.0)
        enc.get('a', lambda: 'plan', now=1.0)
        enc.say('shop', ('advice', [], True))
        enc.get('b', lambda: 'plan2', now=2.0)                   # the key changed: not ready, settling
        self.assertEqual(enc.held('shop', 6.0, now=2.0), ('advice', [], True))
        self.assertEqual(enc.held('shop', 6.0, now=7.9), ('advice', [], True))
        self.assertIsNone(enc.held('shop', 6.0, now=8.1))        # counted from when it was lost (2.0), not refreshed
        self.assertIsNone(enc.held('other shop', 6.0, now=2.0))

    def test_a_new_plan_resets_the_hold(self):
        enc = plans.Encounter('t', settle=1.0)
        enc.say('shop', 'x')
        enc.get('b', lambda: 1, now=0.0)
        enc.held('shop', 6.0, now=0.5)
        enc.get('b', lambda: 1, now=1.5)                         # planned
        self.assertTrue(enc.ready)
        enc.get('c', lambda: 2, now=2.0)
        self.assertEqual(enc.held('shop', 6.0, now=7.0), 'x')    # a fresh 6 s from the new loss at 7.0


class EncounterRule(unittest.TestCase):
    """plans.Encounter: advice for an encounter is planned once per key and kept while the player acts on it."""

    def test_plans_once_per_key(self):
        enc, calls = plans.Encounter('t'), []
        plan = lambda: calls.append(1) or len(calls)
        self.assertEqual(enc.get('shelf A', plan, now=0), 1)
        self.assertEqual(enc.get('shelf A', plan, now=5), 1)          # the player acting changes nothing
        self.assertEqual(enc.get('shelf B', plan, now=6), 2)          # a new encounter: a new plan
        self.assertEqual(len(calls), 2)

    def test_waits_until_the_key_holds_still(self):
        enc = plans.Encounter('t', settle=1.0)
        self.assertIsNone(enc.get('half', lambda: 'plan half', now=0))
        self.assertFalse(enc.ready)
        enc.get('full', lambda: 'plan full', now=0.6)                 # still changing: the clock starts over
        self.assertFalse(enc.ready)
        self.assertIsNone(enc.get('full', lambda: 'plan full', now=1.2))
        self.assertEqual(enc.get('full', lambda: 'plan full', now=1.7), 'plan full')
        self.assertTrue(enc.ready)


class FollowTheAdvice(unittest.TestCase):
    """Doing exactly what the overlay says must never make it change its mind (the bug class plans.Encounter exists
    for). Each test plays an encounter step by step with an evaluator that WOULD pick something else as the state
    changes, and checks the advice only ever ticks items off the first plan."""

    def clock(self):
        clock = [100.0]
        real = time.time
        time.time = lambda: clock[0]
        self.addCleanup(setattr, time, 'time', real)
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
        e.shop.shelf_hint = lambda items, d, w, h: ''
        e.plans.build_key = lambda ids, ctx: 0
        shelf = [('d1', 't_mare'), ('d2', 't_paint'), ('d3', 't_die')]
        e.shop.shelf_items = lambda disp: list(shelf)
        calls = []

        def advice(cur, ids, ctx, shelf_ids, seen=()):             # naive: always 'buy the first unbought one'
            calls.append(tuple(shelf_ids))
            return dict(reroll=True, buys=[dict(id=i, build=None) for i in shelf_ids[:2]], hunt=None, hope=[],
                        dice=e.state['rerolls'])
        e.shop.shop_plan = advice

        def title(ids):
            out = e.shop.shelf_shapes(1, ids, {}, 1920, 1080)
            return out and ', '.join(l[0] for l in [s for s in out if s[0] == 'plaque'][0][3]).replace(', then ', ', ')
        self.assertFalse(title([]))                                         # arriving: the shelf settles first
        clock[0] += esp_shop.SHOP_SETTLE + 0.1
        self.assertEqual(title([]), 'Shelf: buy Red Mare, Ochre Paint, reroll')
        self.assertEqual(title(['t_mare']), 'Shelf: buy Ochre Paint, reroll')            # bought one: ticked off
        self.assertEqual(title(['t_mare', 't_paint']), 'Shelf: reroll')           # never 'buy Wooden Die'
        self.assertEqual(len(calls), 1)
        # reroll: the die goes first, then the displays refill one by one. Until the new shelf is planned the last
        # advice stays word for word (in game the plaque vanished, which read as 'nothing to do
        # here' just before 'Buy it')
        e.state['rerolls'] = 4
        self.assertEqual(title(['t_mare', 't_paint']), 'Shelf: reroll')
        shelf[:] = [('d1', 't_x')]
        clock[0] += 0.5
        self.assertEqual(title(['t_mare', 't_paint']), 'Shelf: reroll')
        shelf[:] = [('d1', 't_x'), ('d2', 't_y'), ('d3', 't_z')]
        clock[0] += 0.5
        self.assertEqual(title(['t_mare', 't_paint']), 'Shelf: reroll')
        clock[0] += esp_shop.SHOP_SETTLE + 0.1
        self.assertEqual(title(['t_mare', 't_paint']), 'Shelf: buy X, Y, reroll')        # the new shelf's plan
        self.assertEqual(len(calls), 2)

    def test_buying_a_die_is_no_reroll(self):
        """The screenshot: a Wooden Die adds a die. With the dice count in the shelf's key, buying it re-planned the
        shelf (the bought display keeps its item) and rang the bought die again: 'Buy Wooden Die' stuck."""
        clock = self.clock()
        e = make_esp()
        names = {'t_die': 'Wooden Die', 't_x': 'X'}
        e.cat = types.SimpleNamespace(name=names.get, items={i: {'typeName': 'trinket'} for i in names})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1))
        e.state = {'rerolls': 1}
        e.obj_array = lambda p: [1, 2]
        e.shop.shelf_hint = lambda items, d, w, h: ''
        e.shop.shop_only_one = lambda cur: False
        e.plans.build_key = lambda ids, ctx: 0
        e.shop.shelf_items = lambda disp: [('d1', 't_die'), ('d2', 't_x')]
        calls = []

        def advice(cur, ids, ctx, shelf_ids, seen=()):             # naive: the die while it is on the shelf
            calls.append(tuple(shelf_ids))
            return dict(reroll=False, buys=[dict(id='t_die', build=None)], hunt=None, hope=[], dice=e.state['rerolls'])
        e.shop.shop_plan = advice

        def title(ids):
            out = e.shop.shelf_shapes(1, ids, {}, 1920, 1080)
            return out and ', '.join(l[0] for l in [s for s in out if s[0] == 'plaque'][0][3])
        self.assertFalse(title([]))
        clock[0] += esp_shop.SHOP_SETTLE + 0.1
        self.assertEqual(title([]), 'Shelf: buy Wooden Die')
        e.state['rerolls'] = 2                                          # bought: one more die
        self.assertEqual(title(['t_die']), 'Shelf: done')
        clock[0] += esp_shop.SHOP_SETTLE + 0.1
        self.assertEqual(title(['t_die']), 'Shelf: done')
        self.assertEqual(len(calls), 1)

    def test_two_of_one_item_get_two_rings_and_a_buy_plaque(self):
        """The screenshot: two Ale and two Mutton on the shelf, the plan 'Ale, Ale, Mutton'. Both Ale rings sat on one
        display ('Buy 2' over 'Buy 1'), buying one Ale would have hidden both, and the rings sat at the tables' foot.
        Each buy gets its own display, a ring lifted SHELF_LIFT, and a plaque under the tables names the numbers;
        buying ticks off one at a time, and an Ale held before the shop does not count as bought."""
        clock = self.clock()
        e = make_esp()
        names = {'t_ale': 'Ale', 't_mutton': 'Mutton', 't_bread': 'Bread Loaf'}
        e.cat = types.SimpleNamespace(name=names.get, items={i: {'typeName': 'trinket'} for i in names})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1, num=lambda *a: 0))
        e.state = {'rerolls': 0}
        e.obj_array = lambda p: [1, 2, 3, 4, 5, 6]
        e.shop.shelf_hint = lambda items, d, w, h: ''
        e.plans.build_key = lambda ids, ctx: 0
        e.shop.shop_only_one = lambda cur: False
        shelf = [('m1', 't_mutton'), ('m2', 't_mutton'), ('b1', 't_bread'), ('b2', 't_bread'), ('a1', 't_ale'),
                 ('a2', 't_ale')]
        at = {d: (100.0 * n, 700.0) for n, (d, _) in enumerate(shelf)}
        e.shop.shelf_items = lambda disp: list(shelf)
        e.shop.shelf_spot = lambda d, w, h: (at[d], 'itemDisplay')
        # naive: the shelf's Ale first, then one Mutton (would pick again from what is left)
        e.shop.shop_plan = lambda cur, ids, ctx, s, seen=(): dict(
            reroll=False, hunt=None, hope=[], dice=0,
            buys=[dict(id=i, build=None) for i in [x for x in s if x == 't_ale'] + ['t_mutton']])

        def look(ids):
            out = e.shop.shelf_shapes(1, ids, {}, 1920, 1080)
            rings = sorted((s[1], s[2], [t for t in out if t[0] == 'text' and t[1] == s[1]][0][3])
                           for s in out if s[0] == 'circle' and s[4] == esp_style.P_GOLD)
            bottom = [s[3][0][0] for s in out if s[0] == 'plaque' and s[2] == 1080 * esp_shop.SHELF_BOTTOM]
            return rings, bottom
        held = ['t_ale']                                   # one Ale held before the shop
        look(held)
        clock[0] += esp_shop.SHOP_SETTLE + 0.1
        rings, bottom = look(held)
        lift = 700.0 - esp_shop.SHELF_LIFT * 1080
        self.assertEqual(rings, [(0.0, lift, 'Buy 3'), (400.0, lift, 'Buy 1'), (500.0, lift, 'Buy 2')])
        self.assertEqual(bottom, ['Buy 1 Ale · 2 Ale · 3 Mutton'])
        rings, bottom = look(held + ['t_ale'])             # bought one Ale: the other is still to buy
        self.assertEqual([r[2] for r in rings], ['Buy 2', 'Buy 1'])
        self.assertEqual(bottom, ['Buy 1 Ale · 2 Mutton'])
        rings, bottom = look(held + ['t_ale', 't_ale'])
        self.assertEqual(bottom, ['Buy Mutton'])
        rings, bottom = look(held + ['t_ale', 't_ale', 't_mutton'])
        self.assertEqual((rings, bottom), ([], []))

    def test_cups_label_goes_once_the_won_gem_is_taken(self):
        """The screenshot: after winning the cups game and taking the Damage gem, '★ Damage' stayed over the cup.
        Once a gem pile grows during the cups encounter the label is gone for good, even while gems are handed over
        to the merchant (piles shrink first) and whatever the evaluator would pick next."""
        import esp_shop
        e = make_esp()
        e.cat = None
        e.gem_ids = lambda ids: [i for i in ids if i.startswith('gem_')]
        gid = {11: 0, 12: 1, 13: 4}                                   # cup -> Damage, Fire Rate, Holy
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1, learn=lambda p: 'CatacombsCup',
                                                             num=lambda cup, *a: gid[cup]))
        e.obj_array = lambda p: [11, 12, 13]
        e.obj_label = lambda obj, text, col, size, w, h, dy=0: [('label', obj, text)]
        real = AD.pick_gem
        self.addCleanup(setattr, AD, 'pick_gem', real)
        # naive: the gem you hold fewest of (it changes its mind as soon as one is taken)
        AD.pick_gem = lambda cat, ids, ctx, gems: min(gems, key=lambda g: (ids.count(g), g))

        def label(ids, deal=7):
            out = e.shop.cups_shapes(deal, 'CatacombsDeal_Cups', ids, {}, 1920, 1080)
            return [s[2] for s in out]
        held = ['gem_regen', 'gem_regen', 'gem_holy']
        self.assertEqual(label(held), ['★ Damage'])
        self.assertEqual(label(held[1:]), ['★ Damage'])               # a gem handed over: still shown
        self.assertEqual(label(held[1:] + ['gem_damage']), [])        # won and taken: gone
        self.assertEqual(label(held[2:] + ['gem_damage']), [])        # and stays gone
        self.assertEqual(label(held, deal=8), ['★ Damage'])           # another cups game: shown again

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
        e.shop.shelf_hint = lambda items, d, w, h: ''
        e.plans.build_key = lambda ids, ctx: 0
        e.shop.shelf_items = lambda disp: [('d1', 't_iron'), ('d2', 't_wood'), ('d3', 't_x')]
        e.shop.shop_plan = lambda cur, ids, ctx, s, seen=(): dict(reroll=False, hunt=None, hope=[], dice=0,
                                                             buys=[dict(id=i, build=None) for i in s[:2]])

        def title(ids):
            out = e.shop.shelf_shapes(1, ids, {}, 1920, 1080)
            return out and ', '.join(l[0] for l in [s for s in out if s[0] == 'plaque'][0][3]).replace(', then ', ', ')
        title([])
        clock[0] += esp_shop.SHOP_SETTLE + 0.1
        self.assertTrue(e.shop.shop_only_one(1))
        self.assertTrue(title([]).startswith('Shelf: buy'))
        self.assertEqual(title(['t_iron']), 'Shelf: done')
        self.assertEqual(title(['t_x']), 'Shelf: done')                       # an item off the plan counts too

    def test_stale_shop_advice_is_not_held_forever(self):
        clock = self.clock()
        e = make_esp()
        e.cat = types.SimpleNamespace(name=str, items={'t_a': {'typeName': 'trinket'}, 't_b': {'typeName': 'trinket'}})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1))
        e.state = {'rerolls': 3}
        e.obj_array = lambda p: [1]
        e.shop.shelf_hint = lambda items, d, w, h: ''
        shelf = [('d1', 't_a')]
        e.shop.shelf_items = lambda disp: list(shelf)
        e.shop.shop_plan = lambda cur, ids, ctx, s, seen=(): dict(reroll=True, buys=[], hunt=None, hope=[],
                                                                      dice=3)
        e.shop.shelf_shapes(1, [], {}, 1920, 1080)
        clock[0] += esp_shop.SHOP_SETTLE + 0.1
        self.assertTrue(e.shop.shelf_shapes(1, [], {}, 1920, 1080))
        for step in range(int(esp_shop.SHOP_HOLD / 0.5) + 2):                  # a shelf that never holds still
            shelf[:] = [('d1', 't_a' if step % 2 else 't_b')]
            clock[0] += 0.5
            out = e.shop.shelf_shapes(1, [], {}, 1920, 1080)
        self.assertEqual(out, [])

    def test_page_seller_verdicts_hold_after_paying_and_acting(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: i[5:].title(), items={'rune_strength': {}, 'rune_onde': {}})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(
            ptr=lambda obj, cls, field: obj if field in ('currentConfig', 'ItemId') else 1,
            learn=lambda p: 'BanPage', mstr=lambda p: p))
        e.obj_array = lambda p: ['rune_strength', 'rune_onde']
        state = {'banned': []}
        e.save.rune_pool_state = lambda: ([], state['banned'], [])
        # naive: ban the first page not banned yet, leave the rest (would 'ban Onde' right after Strength)
        first = lambda: next(p for p in ['rune_strength', 'rune_onde'] if p not in state['banned'])
        e.shop.rune_verdict = lambda i, ids, ctx: ('✖ Ban ' + i, '#f00') if i == first() else ('Leave ' + i, '#888')
        note = lambda: e.shop.ban_pages_note(7, 'CatacombsDeal_BanPages', [], {})
        self.assertEqual(note(), ('Pages ✖ Strength · skip Onde', True))
        state['banned'] = ['rune_strength']
        self.assertEqual(note(), ('Pages skip Onde', False))       # Onde never flips to ban

    def test_page_seller_note_is_short(self):
        """'Pages ✔ Collapse, Bash': the favor check of the wall's chips and the names without 'Holy'."""
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: {'rune_holycollapse': 'Holy Collapse', 'rune_holybash': 'Holy Bash'}[i],
                                      items={'rune_holycollapse': {}, 'rune_holybash': {}})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(
            ptr=lambda obj, cls, field: obj if field in ('currentConfig', 'ItemId') else 1,
            learn=lambda p: 'BanPage', mstr=lambda p: p))
        e.obj_array = lambda p: ['rune_holycollapse', 'rune_holybash']
        e.save.rune_pool_state = lambda: ([], [], [])
        e.shop.rune_verdict = lambda i, ids, ctx: ('✔ Favor', '#0f0')
        self.assertEqual(e.shop.ban_pages_note(7, 'CatacombsDeal_BanPages', [], {}), ('Pages ✔ Collapse, Bash', True))

    def test_page_verdicts_come_from_the_wall_marks(self):
        """A page seller page gets the rune wall's mark (advice.wall_marks) and its few words of why."""
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: i[5:].title())
        e.decision_context = lambda ids, ctx: {}
        marks = {'rune_noise': ('favor', '+20% holy'), 'rune_onde': ('leave', '+5% holy'),
                 'rune_strength': ('ban', 'Nothing for Bash')}
        real = AD.wall_marks
        self.addCleanup(setattr, AD, 'wall_marks', real)
        AD.wall_marks = lambda cat, ids, ctx, pool: {i: dict(mark=marks[i][0], row=dict(
            id=i, name=i[5:].title(), value=1.0, short=marks[i][1], why=marks[i][1])) for i in pool}
        for iid, (mark, short) in marks.items():
            text, col, why = e.shop.rune_verdict(iid, [], {})
            self.assertTrue(text.startswith(esp_shop.RUNE_ACTION[mark][0]), iid)
            self.assertEqual(why, short)

    def test_gem_handover_keeps_its_plan_and_ticks_it_off(self):
        e = make_esp()
        e.shop.shop_object_shapes = lambda cur, ids, ctx, w, h: setattr(e.shop, '_shop_offers_shown', False) or []
        e.shop.shop_debug = lambda cur, ids: None
        e.shop.gem_suggest_shapes = lambda todo, w, h: [('text', 0, 0, ','.join('%d %s' % (n, g) for g, n in todo if n), '', 22)]
        gems = {'gem_armor': 6, 'gem_regen': 5}
        e.shop.gems_still_needed = lambda cur, ids: (5 - (11 - sum(gems.values())), 0)
        e.gem_ids = lambda ids: [g for g, n in gems.items() for _ in range(n)]
        e.shop.gems_to_give = lambda ids, ctx, left: [(max(gems, key=gems.get), 3), (min(gems, key=gems.get), 2)]   # biggest piles
        seen = []
        for g in ['gem_armor'] * 3 + ['gem_regen'] * 2:                     # give what it says, one by one
            seen.append(e.shop.shop_shapes(1, [], {}, 1920, 1080)[0][3])
            gems[g] -= 1                                                    # (the evaluator would now flip piles)
        self.assertEqual(seen, ['3 gem_armor,2 gem_regen', '2 gem_armor,2 gem_regen', '1 gem_armor,2 gem_regen',
                                '2 gem_regen', '1 gem_regen'])


class GateCheckMark(unittest.TestCase):
    """In the corridor a gate within range gets its check mark whatever the rune is: the panel and the markers on the
    game world are all there is, no spoken advice."""
    GEM = [dict(id='gem_reload', name='Fire rate gem', value=5.0), dict(id='gem_armor', name='Armor gem', value=1.0)]
    CORE = [dict(id='rune_holybash', name='Holy Bash', value=40.0, why='+40% holy: Bash'),
            dict(id='rune_focus', name='Focus', value=0.0, why='Nothing for Bash')]

    def test_the_check_mark_shows_for_a_gem_gate_and_a_core_rune_gate(self):
        for rows in (self.GEM, self.CORE):
            e = make_esp()
            e.level.gate_reroll = None
            gate = dict(left=rows[0]['id'], right=rows[1]['id'], pos=(0.0, 0.0, 5.0))
            out = e.level.gate_shapes(frame(), gate, rows, 1000, 800)
            self.assertTrue([s for s in out if s[0] == 'badge'], rows[0]['id'])


class SpeedBanner(unittest.TestCase):
    def test_auto_slow_is_announced_then_fades(self):
        e = make_esp()
        play = dict(speed=2.0, speed_auto_slow=False, speed_after=None)
        boss = dict(speed=1.0, speed_auto_slow=True, speed_after=2.0)
        self.assertEqual(e.panel.speed_banner(play, 1920, 1080, now=0), [])
        out = e.panel.speed_banner(boss, 1920, 1080, now=1)
        lines = [t for t, *_ in out[0][3]]
        self.assertEqual(lines, ['AUTO-SLOW', 'Boss: 1x', 'Then 2x'])
        self.assertTrue(e.panel.speed_banner(boss, 1920, 1080, now=3))
        self.assertEqual(e.panel.speed_banner(boss, 1920, 1080, now=1 + esp_panel.SPEED_BANNER + 0.1), [])
        back = e.panel.speed_banner(dict(play), 1920, 1080, now=60)
        self.assertEqual(back[0][3][1][0], 'Speed 2x')

    def test_nothing_when_the_speed_does_not_change(self):
        e = make_esp()
        e.panel.speed_banner(dict(speed=1.0, speed_auto_slow=False, speed_after=None), 1920, 1080, now=0)
        self.assertEqual(e.panel.speed_banner(dict(speed=1.0, speed_auto_slow=True, speed_after=1.0), 1920, 1080, now=1), [])
        self.assertEqual(e.panel.speed_banner(dict(speed=1.0, speed_auto_slow=False, speed_after=None), 1920, 1080, now=2), [])


class ShopPlaque(unittest.TestCase):
    def test_one_plaque_names_the_item_and_condenses_the_odds(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: 'Red Mare')
        rr = dict(reroll=True, hope=['Collapse Gem', 'Wooden Die'], dice=5,
                  why='Looking for Holy gear: Collapse Gem, Wooden Die')
        out = e.shop.shop_advice_line(rr, [('t_mare', '  ↘', None)], 1920, 1080, planned=True)
        self.assertEqual(len(out), 1)
        self.assertEqual([t for t, *_ in out[0][3]], ['Shelf: buy Red Mare  ↘', 'then reroll'])   # the why goes to the log
        skip = e.shop.shop_advice_line(None, [], 1920, 1080)
        self.assertEqual(skip[0][3][0][0], 'Shelf: nothing for Holy')

    def test_ringed_items_leave_the_shelf_line(self):
        """An item to buy with its ring on the shelf ('Buy 1') needs no name on the plaque: only the reroll after it
        is said, and with nothing else to say the shelf has no line at all; an item without a ring is still named."""
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: {'t_a': 'Red Mare', 't_b': 'Harp'}[i])
        rr = dict(reroll=True, hope=[], dice=2, why='')
        out = e.shop.shop_advice_line(rr, [('t_a', '', True), ('t_b', '  ↘', False)], 1920, 1080, planned=True)
        self.assertEqual([t for t, *_ in out[0][3]], ['Shelf: buy Harp  ↘', 'then reroll'])
        out = e.shop.shop_advice_line(rr, [('t_a', '', True)], 1920, 1080, planned=True)
        self.assertEqual([t for t, *_ in out[0][3]], ['Buy, then reroll'])
        e.shop._shop_notes = [('Treasure', False)]
        out = e.shop.shop_advice_line(dict(rr, reroll=False), [('t_a', '', True)], 1920, 1080, planned=True)
        self.assertEqual([t for t, *_ in out[0][3]], ['Treasure'])
        e.shop._shop_notes = []
        self.assertEqual(e.shop.shop_advice_line(dict(rr, reroll=False), [('t_a', '', True)], 1920, 1080, planned=True), [])

    def test_the_room_notes_are_under_the_action(self):
        """Treasure and the page seller are short notes on the one top plaque, not plaques of their own."""
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: 'Bash Gem')
        e.shop._shop_notes = [('Treasure', False), ('Pages: skip Focus, Burst', False)]
        rr = dict(reroll=False, buys=[dict(id='t_bash')], why='Holy gear here')
        out = e.shop.shop_advice_line(rr, [('t_bash', '  ↘', None)], 1920, 1080, planned=True)
        self.assertEqual([t for t, *_ in out[0][3]], ['Shelf: buy Bash Gem  ↘', 'Treasure · Pages: skip Focus, Burst'])
        e.shop._shop_notes = [('Treasure', False), ('Pages: favor Focus, Burst', True)]   # a page to pay for: its own line
        out = e.shop.shop_advice_line(None, [], 1920, 1080)
        self.assertEqual([t for t, *_ in out[0][3]], ['Shelf: nothing for Holy', 'Pages: favor Focus, Burst', 'Treasure'])
        e.shop._shop_notes = []
        done = e.shop.shop_advice_line(rr, [], 1920, 1080, planned=True)
        self.assertEqual([t for t, *_ in done[0][3]], ['Shelf: done'])


class RerollLine(unittest.TestCase):
    INFO = dict(reroll=True, dice=3, why='Nothing for Bash', best=dict(id='a', name='Hystery', value=0.0))

    def gate(self, z):
        return dict(left='a', right='b', pos=(0.0, 0.0, z))

    def test_shown_near_a_gate_worth_rerolling(self):
        e = make_esp()
        e.level.gate_reroll = self.INFO
        rows = [dict(id='a', name='Hystery', value=0.0, why='Nothing for Bash')]
        out = e.level.reroll_shapes(frame(), self.gate(5), 1000, 800, rows)
        self.assertEqual(len(out), 1)                                       # one plaque
        self.assertEqual([t for t, *_ in out[0][3]], [
            '↻ Reroll', 'Nothing for Bash', 'Else: Hystery'])
        self.assertEqual(e.level.reroll_shapes(frame(), self.gate(esp_level.GATE_RANGE + 1), 1000, 800), [])

    def test_gate_reason_steps_aside_for_the_reroll_plaque(self):
        e = make_esp()
        e.level.gate_reroll = self.INFO
        e.level.smoothed = lambda name, ident, p: p
        rows = [dict(id='a', name='Hystery', value=0.0, why='Nothing for Bash')]
        out = e.level.gate_shapes(frame(), self.gate(5), rows, 1000, 800)
        self.assertEqual([s[0] for s in out], ['badge'])                    # the check mark stays, no text

    def test_nothing_when_taking_a_rune_is_better(self):
        e = make_esp()
        e.level.gate_reroll = dict(self.INFO, reroll=False)
        self.assertEqual(e.level.reroll_shapes(frame(), self.gate(5), 1000, 800), [])


class Altars(unittest.TestCase):
    def esp_with_altars(self, *segs):
        e = make_esp()
        e.level._altars = list(segs)
        return e

    def test_gate_beyond_an_upcoming_altar_is_hidden(self):
        e = self.esp_with_altars(10, 21)
        self.assertTrue(e.level.altar_between(9, dict(seg=14)))       # altar 10 lies between segment 9 and the gate in 14
        self.assertTrue(e.level.altar_between(10, dict(seg=14)))      # standing at the altar

    def test_last_gate_before_the_altar_is_shown_even_in_the_altar_segment(self):
        e = self.esp_with_altars(10, 21)
        self.assertFalse(e.level.altar_between(9, dict(seg=10)))
        self.assertFalse(e.level.altar_between(10, dict(seg=10)))
        self.assertTrue(e.level.altar_between(10, dict(seg=11)))      # once that gate is behind you, the next one is hidden

    def test_gate_before_the_altar_and_after_it_is_shown(self):
        e = self.esp_with_altars(10, 21)
        self.assertFalse(e.level.altar_between(8, dict(seg=9)))       # the gate comes first
        self.assertFalse(e.level.altar_between(11, dict(seg=14)))     # altar already behind you

    def test_no_altars_known_means_no_hiding(self):
        self.assertFalse(self.esp_with_altars().level.altar_between(5, dict(seg=14)))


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
        self.e.shop.gems_handed_over = lambda cur: self.listed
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
        self.assertEqual(self.e.shop.gems_still_needed(1, gems), (5, 0))          # a counter that reads 0 on arrival: all 5
        self.assertEqual(self.e.shop.gems_still_needed(1, gems[:8]), (3, 2))      # gave 2: three to go
        self.assertEqual(self.e.shop.gems_still_needed(1, gems[:5]), (0, 5))      # done

    def test_the_games_counter_is_the_number_given_so_far(self):
        gems = ['gem_a'] * 10
        self.progress[0] = 1                                                # helper started after one was given
        self.assertEqual(self.e.shop.gems_still_needed(1, gems), (4, 1))
        self.progress[0] = 5
        self.assertEqual(self.e.shop.gems_still_needed(1, gems), (0, 5))

    def test_unreadable_config_asks_for_nothing(self):
        # unknown is not 'wants gems': at Mephisto the handover flashed up before the flag could be read
        self.total[0] = None
        self.assertEqual(self.e.shop.gems_still_needed(1, ['gem_a'] * 10), (0, 0))

    def test_the_config_class_is_learned_before_its_flag_is_read(self):
        # the reader knows ShopConfig's fields only once it has seen one: learn it here, not only in the pool read
        self.e.shop.gems_still_needed(1, ['gem_a'] * 10)
        self.assertIn(1, self.learned)

    def test_a_shop_that_wants_no_gems_asks_for_none(self):
        self.total[0] = 0                                                   # Mephisto, marks shops
        self.assertEqual(self.e.shop.gems_still_needed(1, ['gem_a'] * 10), (0, 0))

    def test_no_gem_line_once_the_offers_are_out(self):
        e = self.e
        e.shop.shop_object_shapes = lambda cur, ids, ctx, w, h: setattr(e.shop, '_shop_offers_shown', True) or []
        e.plans.memo = lambda name, key, fn: 'gem_armor'
        e.plans.build_key = lambda ids, ctx: 0
        e.shop.shop_debug = lambda cur, ids: None
        self.assertEqual(e.shop.shop_shapes(1, ['gem_a'] * 10, {}, 1920, 1080), [])

    def test_a_new_shop_starts_fresh(self):
        self.e.shop.gems_still_needed(1, ['gem_a'] * 10)
        self.assertEqual(self.e.shop.gems_still_needed(2, ['gem_a'] * 4), (5, 0))

    def test_a_long_pause_does_not_lose_the_count(self):
        gems = ['gem_a'] * 10
        self.e.shop.gems_still_needed(1, gems)
        self.e.shop.gems_still_needed(1, gems[:8])
        self.assertEqual(self.e.shop.gems_still_needed(1, gems[:8]), (3, 2))

    def test_the_games_own_list_counts_when_the_drop_is_unknown(self):
        self.listed = ['gem_a', 'gem_b']                                    # helper started after two were given
        self.assertEqual(self.e.shop.gems_still_needed(1, ['gem_a'] * 8), (3, 2))

    def test_giving_a_gem_of_another_type_counts_too(self):
        gems = ['gem_a'] * 5 + ['gem_b'] * 5
        self.e.shop.gems_still_needed(1, gems)
        self.assertEqual(self.e.shop.gems_still_needed(1, gems[1:]), (4, 1))
        self.assertEqual(self.e.shop.gems_still_needed(1, gems[2:]), (3, 2))


class GemList(unittest.TestCase):
    def esp_with_names(self):
        e = make_esp()
        e.cat = type('Cat', (), {'name': lambda self, i: i.replace('gem_', '').title() + ' gem'})()
        return e

    def test_give_names_the_counts(self):
        out = self.esp_with_names().shop.gem_suggest_shapes([('gem_regen', 3), ('gem_reload', 1), ('gem_damage', 1)], 1920, 1017)
        self.assertEqual(plaque_lines(out), ['Gems: give 3 Regen, 1 Reload, 1 Damage'])
        self.assertEqual(out[0][1], 960.0)                                      # centred

    def test_nothing_once_all_is_given(self):
        self.assertEqual(self.esp_with_names().shop.gem_suggest_shapes([('gem_regen', 0)], 1920, 1017), [])

    def test_no_gems_draws_nothing(self):
        self.assertEqual(self.esp_with_names().shop.gem_suggest_shapes(None, 1920, 1017), [])


class TreasurePointer(unittest.TestCase):
    """Run 1 of 2026-12-09: the Rome shop's treasure projected to x=1941 on a 1920 screen, so X drew nothing. A
    treasure off screen gets a pointer at the screen edge, toward it, inside the screen."""

    def inside(self, shapes, w, h):
        pts = [c for s in shapes if s[0] == 'poly' for c in zip(s[1][0::2], s[1][1::2])]
        pts += [(s[1], s[2]) for s in shapes if s[0] == 'text']
        self.assertTrue(pts)
        for x, y in pts:
            self.assertTrue(0 <= x <= w and 0 <= y <= h, (x, y))

    def test_just_off_the_right_edge(self):
        out = esp_secrets.Secrets.edge_pointer((1941, 657), 1920, 1080, 1.0)
        self.inside(out, 1920, 1080)
        tip = max(x for s in out if s[0] == 'poly' for x in s[1][0::2])
        self.assertGreater(tip, 1850)                                   # at the right edge, pointing right

    def test_far_off_above_and_left(self):
        out = esp_secrets.Secrets.edge_pointer((-3000, -900), 1920, 1080, 1.0)
        self.inside(out, 1920, 1080)
        self.assertIn('Treasure', [s[3] for s in out if s[0] == 'text'])


class SecretMarkers(unittest.TestCase):
    def esp_with_key(self, have):
        e = make_esp()
        e.secrets.has_door_key = lambda door: have
        return e

    def test_no_marker_is_a_ring(self):
        e = self.esp_with_key(False)
        for cls in ('CatacombsDoor', 'CatacombsSecretTrivia'):
            for near in (True, False):
                out = e.secrets.secret_marker(cls, None, 'text', (100, 100), '#ff9cf0', near)
                self.assertNotIn('circle', [s[0] for s in out])

    def test_text_only_up_close(self):
        e = self.esp_with_key(False)
        for cls in ('CatacombsSecretTrivia', 'CatacombsDoor'):
            far = e.secrets.secret_marker(cls, None, 'locked', (100, 100), '#fff', False)
            near = e.secrets.secret_marker(cls, None, 'locked', (100, 100), '#fff', True)
            self.assertFalse([s for s in far if s[0] == 'text'], cls)
            self.assertTrue([s for s in near if s[0] == 'text'], cls)

    def test_a_door_you_can_open_is_green_with_a_note_even_from_afar(self):
        out = self.esp_with_key(True).secrets.secret_marker('CatacombsDoor', None, 'locked', (100, 100), '#fff', False)
        self.assertTrue([s for s in out if s[0] == 'text' and 'key' in s[3]])
        self.assertTrue(all(s[5] == esp_style.GREEN for s in out if s[0] == 'line'))

    def test_a_door_you_cannot_open_is_dim(self):
        out = self.esp_with_key(False).secrets.secret_marker('CatacombsDoor', None, 'locked', (100, 100), '#fff', False)
        self.assertTrue(all(s[5] == esp_style.DIM for s in out if s[0] == 'line'))


class ShelfPlace(unittest.TestCase):
    def test_the_busts_of_the_screenshot(self):
        # screen positions of four busts: upper left, left-middle, lower middle, lower right (the one to take)
        pts = [(940, 430), (950, 610), (1160, 830), (1425, 760)]
        self.assertEqual(esp_shop.shelf_place(pts, 3), '↘ bottom right')
        self.assertEqual(esp_shop.shelf_place(pts, 0), '↖ top left')

    def test_three_stacked_nails(self):
        pts = [(870, 380), (865, 500), (868, 620)]                  # one vertical board
        self.assertEqual([esp_shop.shelf_place(pts, i) for i in range(3)], ['↑ top', 'middle', '↓ bottom'])

    def test_three_side_by_side_items(self):
        pts = [(300, 600), (900, 600), (1500, 600)]
        self.assertEqual([esp_shop.shelf_place(pts, i) for i in range(3)], ['← left', 'middle', '→ right'])

    def test_two_items(self):
        self.assertEqual(esp_shop.shelf_place([(400, 500), (1400, 520)], 1), '→ right')

    def test_unknown_positions_give_no_word(self):
        self.assertEqual(esp_shop.shelf_place([(0, 1), None], 0), '')
        self.assertEqual(esp_shop.shelf_place([(0, 1)], 0), '')


class NoLaneMark(unittest.TestCase):
    """The floor lane marker was more noise than help: gone, and its Mark imps switch with it (nothing else used it)."""

    def test_no_lane_marker(self):
        self.assertFalse(hasattr(esp.Esp, 'lane_shapes'))
        self.assertFalse(hasattr(esp, 'LANES'))
        self.assertNotIn('markimp', esp.DEFAULT_OPTS)


class Threat(unittest.TestCase):
    def level(self, hp, z=5.0, hp_now=400, armor=0, boss=False):
        return esp_level.Level.threat(enemy(hp=hp, z=z, boss=boss), 0.0, hp_now, armor)

    def test_levels(self):
        self.assertEqual(self.level(500), 'deadly')
        self.assertEqual(self.level(320), 'heavy')
        self.assertIsNone(self.level(100))

    def test_armor_and_range_and_boss(self):
        self.assertEqual(self.level(420, armor=50), 'heavy')
        self.assertEqual(self.level(500, z=esp_level.ONE_SHOT_RANGE + 1), 'heavy')     # lethal but not yet close: heavy
        self.assertIsNone(self.level(500, z=esp_level.HEAVY_HIT_RANGE + 1))
        self.assertIsNone(self.level(9999, boss=True))
        self.assertIsNone(self.level(500, hp_now=0))


class GateMarkWanted(unittest.TestCase):
    def wanted(self, **kw):
        e = make_esp()
        e.level._altars = kw.pop('altars', [])
        args = dict(st_=dict(segment=3, state='play'), gate=dict(seg=4, pos=(0, 0, 5)))
        args.update(kw)
        return e.level.gate_mark_wanted(**args)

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
        e.level._altars = []
        self.assertFalse(e.level.gate_mark_wanted(dict(segment=3, state='play'), dict(seg=4)))


class Smoothing(unittest.TestCase):
    def track(self, noise, speed, n=60, dt=0.033):
        """(raw, filtered) y positions of a marker moving `speed` px/s with alternating +-noise px of jitter"""
        f, raw, out = esp_level.OneEuro(), [], []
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
        f = esp_level.OneEuro()
        f(100, 0.0)
        self.assertEqual(f(900, 5.0), 900)

    def test_a_new_gate_gets_a_fresh_filter(self):
        e = make_esp()
        e.level.smoothed('gate', 'g1', (100, 100))
        self.assertEqual(e.level.smoothed('gate', 'g2', (500, 400)), (500, 400))


class Helpers(unittest.TestCase):
    def test_memo_recomputes_only_when_the_key_changes(self):
        e, calls = make_esp(), []
        f = lambda: calls.append(1) or len(calls)       # noqa: E731
        self.assertEqual([e.plans.memo('a', 1, f), e.plans.memo('a', 1, f), e.plans.memo('a', 2, f)], [1, 1, 2])

    def test_box_orders_the_corners(self):
        self.assertEqual(esp_level.Level.box((5, 9), (1, 2), 'c', 3), ('rect', 1, 2, 5, 9, 'c', 3))

    def test_build_key_changes_with_the_build(self):
        ctx = dict(gold=1, marks=2, stage=3)
        self.assertNotEqual(plans.Planner.build_key(['a'], ctx), plans.Planner.build_key(['a', 'b'], ctx))


if __name__ == '__main__':
    unittest.main()


class PlayerMarker(unittest.TestCase):
    def test_ring_waits_ten_seconds_into_a_level_and_restarts_for_the_next(self):
        e = make_esp()
        st = dict(level=1, stage=0, segment=0)
        self.assertFalse(e.level.ring_ready(st, now=100.0))
        self.assertFalse(e.level.ring_ready(dict(st, segment=3), now=109.0))
        self.assertTrue(e.level.ring_ready(dict(st, segment=4), now=110.5))
        self.assertTrue(e.level.ring_ready(dict(st, segment=9), now=500.0))          # pausing for long keeps it
        self.assertFalse(e.level.ring_ready(dict(st, stage=1, segment=0), now=501.0))    # next level: wait again
        e.level._level_since = None                                                  # left the level (shop, menu)
        self.assertFalse(e.level.ring_ready(dict(st, stage=1, segment=0), now=700.0))


    def test_colour_runs_from_red_to_green(self):
        self.assertEqual(esp_style.hp_color(0.0), '#ff3b30')
        self.assertEqual(esp_style.hp_color(1.0), '#6dff3a')
        self.assertEqual(esp_style.hp_color(5), '#6dff3a')                   # clamped
        self.assertNotEqual(esp_style.hp_color(0.5), esp_style.hp_color(0.9))

    def test_healthy_player_gets_only_the_ring(self):
        shapes = make_esp().level.player_shapes(frame(), 100, 100, 1000, 800, now=0)
        self.assertTrue(shapes and all(s[0] == 'path' for s in shapes))      # a few polylines, not dozens of lines
        self.assertFalse([s for s in shapes if s[0] == 'text'])

    def test_low_hp_adds_label_and_screen_edge_warning(self):
        e = make_esp()
        low = e.level.player_shapes(frame(), 20, 100, 1000, 800, now=0)
        texts = [s for s in low if s[0] == 'text']
        self.assertEqual(len(texts), 1)
        self.assertIn('20%', texts[0][3])
        self.assertTrue(any(s[0] == 'line' and s[1] < 20 for s in low))       # corner bracket at the edge
        self.assertGreater(len(low), len(e.level.player_shapes(frame(), 100, 100, 1000, 800, now=0)))

    def test_no_max_hp_means_no_marker(self):
        self.assertEqual(make_esp().level.player_shapes(frame(), 50, 0, 1000, 800), [])


class RunePick(unittest.TestCase):
    ROWS = [dict(id='rune_holybash', name='Holy Bash', value=60.0, short='+80% holy', why='+80% holy: Bash'),
            dict(id='rune_onde', name='Onde', value=0.0, short='Nothing for Bash', why='Nothing for Bash')]

    def test_best_rune_is_ringed_and_named(self):
        e = make_esp()
        out = e.shop.rune_pick_marks(self.ROWS, {'rune_holybash': (300, 400), 'rune_onde': (700, 400)}, 1000, 800)
        rings = [s for s in out if s[0] == 'circle']
        self.assertTrue(rings and all(s[1:3] == (300, 400) for s in rings))     # around the best rune only
        self.assertFalse([s for s in out if s[0] == 'plaque'])                 # no plaque mid-screen
        texts = [s for s in out if s[0] == 'text']
        self.assertEqual([s[3] for s in texts], ['+80% holy'])               # one label: why (the game shows the name)
        k = esp_style.scale(800)
        self.assertGreaterEqual(texts[0][2], 400 + esp_shop.RUNE_PICK_RING * k + 40 * k)  # below the ring: the name is above

    def test_nothing_ringed_when_no_rune_helps(self):
        e = make_esp()
        rows = [dict(self.ROWS[1]), dict(self.ROWS[1], id='rune_x', name='X')]
        self.assertEqual(e.shop.rune_pick_marks(rows, {'rune_onde': (300, 400)}, 1000, 800), [])

    def test_a_clear_winner_is_the_only_ring(self):
        rows = [dict(id='rune_holybullet', name='Holy Bullet', value=97.0, short='+50% holy', why='+50% holy: Bullet'),
                dict(id='rune_plague', name='Plague', value=16.0, short='+5% holy', why='+5% holy: Bullet')]
        e = make_esp()
        out = e.shop.rune_pick_marks(rows, {'rune_holybullet': (300, 400), 'rune_plague': (600, 400)}, 1000, 800)
        self.assertEqual({s[1:3] for s in out if s[0] == 'circle'}, {(300, 400)})

    def test_on_by_default(self):
        self.assertTrue(esp.DEFAULT_OPTS['runepick'])


class RuneWall(unittest.TestCase):
    PAGES = [((100, 300), 'rune_echo'), ((300, 300), 'rune_focus'), ((500, 300), 'rune_hystery')]

    def esp(self):
        e = make_esp()
        e.obj_chip = lambda p, text, col, size, why, w, h, dy=0: [('chip', p[0], p[1], text, col, size, why, dy)]
        return e

    def test_every_page_gets_one_small_chip_with_its_why_above_and_no_summary(self):
        """The screenshot: a summary plaque repeated the chips and ran into one; the why sat on the page's printed
        name. Now each page gets one compact chip (green Favor, red Ban, dim Leave) with its why above it, a little
        higher than before, and no summary line."""
        v = {'rune_echo': ('leave', 'Echo', '+5% holy'), 'rune_focus': ('favor', 'Focus', '+30% holy'),
             'rune_hystery': ('ban', 'Hystery', 'Nothing for Bash')}
        out = self.esp().shop.banwall_marks(self.PAGES, v, True, 1000, 800)
        chips = {s[1]: (s[3], s[4], s[6]) for s in out if s[0] == 'chip'}
        self.assertEqual(chips, {100: ('Leave', esp_style.DIM, '+5% holy'), 300: ('✔ Favor', esp_style.GREEN, '+30% holy'),
                                 500: ('✖ Ban', esp_style.RED, 'Nothing for Bash')})
        self.assertEqual({s[7] for s in out if s[0] == 'chip'}, {esp_shop.WALL_CHIP_DY})
        self.assertGreater(esp_shop.WALL_CHIP_DY, 1.0)                          # up a little from the old 1.0
        self.assertEqual(plaque_lines(out), [])                             # the chips say it all

    WALL = {'rune_revenge': 'ban', 'rune_aura': 'favor', 'rune_onde': 'leave', 'rune_focus': 'favor',
            'rune_bloodshots': 'ban', 'rune_strength': 'ban'}

    def wall_esp(self, state):
        e = self.esp()
        names = {i: i[5:].title() for i in self.WALL}
        e.cat = types.SimpleNamespace(name=lambda i: names[i])
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1, learn=lambda p: 'BanPage',
                                                             mstr=lambda p: p))
        e.obj_array = lambda p: list(self.WALL)                 # page objects are the rune ids themselves
        e.save.rune_pool_state = lambda: ([], state['banned'], state['favored'])
        e.plans.build_key = lambda ids, ctx: 0
        e.decision_context = lambda ids, ctx: {}
        calls = []

        def wall_marks(cat, ids, ctx, pool):
            calls.append(tuple(pool))
            return {i: dict(mark=self.WALL[i], row=dict(id=i, name=names[i], value=1.0, short='w', why='w'))
                    for i in pool}
        real = AD.wall_marks
        AD.wall_marks = wall_marks
        self.addCleanup(setattr, AD, 'wall_marks', real)
        g = e.lv.g
        g.ptr = lambda obj, cls, field: obj if field in ('currentConfig', 'ItemId') else 1
        return e, calls

    def chips(self, out):
        return {s[1]: s[3] for s in out if s[0] == 'chip'}

    def test_plan_is_made_once_and_does_not_change_as_you_act(self):
        state = {'banned': [], 'favored': []}
        e, calls = self.wall_esp(state)
        e.obj_chip = lambda p, text, col, size, why, w, h, dy=0: [('chip', p, 0, text, col, size, why, dy)]
        first = self.chips(e.shop.banwall_shapes(7, [], {}, 1000, 800))
        self.assertEqual(first, {'rune_revenge': '✖ Ban', 'rune_aura': '✔ Favor', 'rune_onde': 'Leave',
                                 'rune_focus': '✔ Favor', 'rune_bloodshots': '✖ Ban', 'rune_strength': '✖ Ban'})
        state['favored'] = ['rune_aura']
        after = self.chips(e.shop.banwall_shapes(7, [], {}, 1000, 800))
        self.assertNotIn('rune_aura', after)                        # acted on: chip gone
        self.assertEqual({k: v for k, v in first.items() if k != 'rune_aura'}, after)   # the rest unchanged
        state['favored'] = ['rune_aura', 'rune_focus']
        state['banned'] = ['rune_bloodshots', 'rune_revenge', 'rune_strength']
        done = e.shop.banwall_shapes(7, [], {}, 1000, 800)
        self.assertEqual(plaque_lines(done), ['✔ Done'])
        self.assertEqual(len(calls), 1)                             # planned once for the visit

    def test_nothing_to_do(self):
        v = {'rune_echo': ('leave', 'Echo', '')}
        out = self.esp().shop.banwall_marks(self.PAGES[:1], v, False, 1000, 800)
        self.assertEqual(plaque_lines(out), ['✔ Done'])


class RunePickerReady(unittest.TestCase):
    def test_waits_for_can_choose_with_a_fallback(self):
        e = make_esp()
        real, clock = time.time, [100.0]
        time.time = lambda: clock[0]
        try:
            self.assertFalse(e.shop.rune_picker_ready({'can_choose': False}))      # runes still animating in
            clock[0] += 1
            self.assertTrue(e.shop.rune_picker_ready({'can_choose': True}))        # the game says they can be picked
            for _ in range(10):                                                  # frames keep coming
                clock[0] += 1
                ready = e.shop.rune_picker_ready({'can_choose': False})
            self.assertTrue(ready)                                               # fallback after the wait
        finally:
            time.time = real


class TreasureNote(unittest.TestCase):
    """The panel tells you a catacomb room still holds treasure (no marker, no pointer: finding it is the player's job)."""

    def panel(self, count, frame_=None, **opts):
        e = serif_esp(HOLY)
        e.opts = dict(esp.DEFAULT_OPTS, **opts)
        e.secrets.treasure_count = lambda: count
        e.ov = types.SimpleNamespace(measure=lambda t, size, style=True: len(t) * size * 0.5)     # a real font's width
        return e.panel.info_panel_shapes(frame_, [], {}, 1920, 1080)

    def words(self, shapes):
        return [s[3] for s in shapes if s[0] == 'textp']

    def stars(self, shapes):
        return [s for s in shapes if s[0] == 'poly' and s[2] == esp_style.P_GOLD]

    def test_a_room_with_treasure_shows_a_star_not_a_word(self):
        one, two = self.panel(1), self.panel(2)
        self.assertEqual((len(self.stars(one)), len(self.stars(two))), (1, 1))
        self.assertFalse([w for w in self.words(one) + self.words(two) if 'Treasure' in w])
        self.assertNotIn('x1', self.words(one))
        self.assertIn('x2', self.words(two))                             # the count only when there is more than one

    def test_nothing_when_there_is_none_or_it_is_not_known_yet(self):
        for count in (0, None):
            self.assertFalse(self.stars(self.panel(count)))

    def test_not_in_the_corridor_and_it_can_be_turned_off(self):
        self.assertFalse(self.stars(self.panel(2, frame())))
        self.assertFalse(self.stars(self.panel(2, treasure=False)))
        self.assertTrue(esp.DEFAULT_OPTS['treasure'])

    def test_a_gold_star_sits_between_the_build_and_the_rosaries(self):
        """On the heading row, not a row of its own: the plate keeps its size."""
        out = self.panel(2)
        star = self.stars(out)[0]
        name = next(s for s in out if s[0] == 'textp' and s[3] == 'Holy')
        count = next(s for s in out if s[0] == 'textp' and s[3] == 'x2')
        rosary = next(s for s in out if s[0] == 'image' and s[3] == 'icon_rosary')
        self.assertLess(name[1], star[1][0])
        self.assertLess(star[1][0], count[1])
        self.assertLess(count[1], rosary[1])
        self.assertEqual(count[2], name[2])                              # the same row
        self.assertEqual(plate_of(out)[1:5], plate_of(self.panel(0))[1:5])

    def test_no_wide_gap_between_the_heading_and_the_rosaries(self):
        """The screenshot: a wide empty stretch after 'Holy'. The plate is only as wide as its widest content
        ('No Holy', or 'Holy' with the treasure star and its count), still one width for every state."""
        out = self.panel(0)
        e_measure = lambda t, size: len(t) * size * 0.5
        name = next(s for s in out if s[0] == 'textp' and s[3] == 'Holy')
        rosary_x = min(s[1] for s in out if s[0] == 'textp' and s[3] not in ('Holy',) and s[1] > name[1])
        self.assertLessEqual(rosary_x - (name[1] + e_measure('Holy', name[5])), 80)
        e = serif_esp(NONE)
        e.opts = dict(esp.DEFAULT_OPTS)
        e.secrets.treasure_count = lambda: 0
        e.ov = types.SimpleNamespace(measure=lambda t, size, style=True: len(t) * size * 0.5)
        self.assertEqual(plate_of(e.panel.info_panel_shapes(None, [], {}, 1920, 1080))[1:5], plate_of(out)[1:5])

    def test_a_failing_count_is_logged_not_raised(self):
        e = serif_esp(HOLY)
        e.opts = dict(esp.DEFAULT_OPTS)
        def boom():
            raise OSError('read failed')
        e.secrets.treasure_count = boom
        self.assertTrue(e.panel.info_panel_shapes(None, [], {}, 1920, 1080))

    def test_go_name_reads_the_gameobject_name(self):
        mem = {0x1000 + 0x10: 0x2000, 0x2000 + 0x20: 0x3000, 0x3000 + 0x50: 0x4000}
        g = types.SimpleNamespace(q=lambda a: mem.get(a, 0), cstr=lambda a, n=80: 'Spot_7' if a == 0x4000 else None)
        self.assertEqual(HS.go_name(g, 0x1000), 'Spot_7')
        self.assertIsNone(HS.go_name(g, 0x9000))

    def spot(self, name, data, items=()):
        """An Esp whose treasure spot `name` is read through fakes: treasure_open(obj, data)."""
        e = make_esp()
        e.state = dict(items=list(items))
        e.cat = types.SimpleNamespace(items={})
        e.lv = types.SimpleNamespace(g=object())
        real = HS.go_name
        HS.go_name = lambda g, obj: name
        self.addCleanup(setattr, HS, 'go_name', real)
        return e.secrets.treasure_open(1, data)

    def test_taken_empty_and_unlisted_spots(self):
        self.assertFalse(self.spot('a', {'a': (1, True)}))             # taken
        self.assertFalse(self.spot('a', {'a': (0, False)}))            # nothing inside
        self.assertTrue(self.spot('a', {'a': (1, False)}))
        self.assertTrue(self.spot('a', {}))                            # not in the save yet: counts as open

    def test_a_holy_treasure_needs_a_holy_effect(self):
        self.assertFalse(self.spot('a', {'a': (esp_secrets.TREASURE_HOLY, False)}))


class EpiphanyShowsOnlyThePanel(unittest.TestCase):
    """During the altar's Epiphany the panel stays; every marker on the game world steps aside (danger
    triangles, hazards, chevrons, the HP ring, gate marks)."""

    def test_panel_stays_markers_go(self):
        e = make_esp()
        self.assertTrue(e.level.corridor_panel_wanted())
        self.assertTrue(e.level.markers_wanted(0.0))
        self.assertFalse(e.level.markers_wanted(12.5))
        self.assertFalse(make_esp(panel=False).level.corridor_panel_wanted())

    def test_hp_ring_only_when_hp_is_low(self):
        e = make_esp()
        self.assertFalse(e.level.ring_wanted(70, 100))
        self.assertTrue(e.level.ring_wanted(50, 100))
        self.assertFalse(e.level.ring_wanted(50, 0))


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
        e.state = {}
        e.cat = types.SimpleNamespace(name=str, items={})
        e.level.reroll_advice = lambda *a: None
        e.decision_context = lambda ids, ctx: dict(stage=2, build='Holy')
        self.patch(AD, 'gate_choice', lambda cat, ids, ctx, opts: [
            dict(id='rune_a', name='A', value=68.1, why='feeds Holy', before=10.0, after=78.1),
            dict(id='rune_b', name='B', value=float('nan'))])
        gate = dict(pos=(0, 0, 5.0), left='rune_a', right='rune_b')
        fr = dict(player=(0, 0, 0.0), gates=[gate])
        ctx = dict(stage=1, permanent=frozenset())
        with self.assertLogs('decide', 'INFO') as cm:
            e.level.gate_advice(fr, ['x'], ctx, None)
            e.level.gate_advice(fr, ['x', 'gem_y'], ctx, None)          # picked a gem up while standing at the same gate
        rec = self.records(cm)
        self.assertEqual(len(rec), 1)
        self.assertEqual((rec[0]['kind'], rec[0]['stage'], rec[0]['build']), ('gate', 2, 'Holy'))
        self.assertEqual([o['id'] for o in rec[0]['options']], ['rune_a', 'rune_b'])
        self.assertIsNone(rec[0]['options'][1]['value'])
        self.assertEqual((rec[0]['options'][0]['before'], rec[0]['options'][0]['after']), (10.0, 78.1))

    def test_decision_context_carries_the_holy_breakdown(self):
        sys.path.insert(0, os.path.join(ROOT, 'tests'))
        from holy_cat import HolyCat, ctx
        e = make_esp()
        e.cat = HolyCat()
        e.state = {}
        d = e.decision_context(['rune_holybash'], ctx())
        self.assertAlmostEqual(d['holy_parts']['bash'], 117 / 14, places=1)
        self.assertEqual((d['holy_cooldown'], d['holy_uptime']), (14.0, 0.0))

    def test_shop_shelf_logs_once_when_followed(self):
        clock = [100.0]
        self.patch(time, 'time', lambda: clock[0])
        e = make_esp()
        names = {'t_mare': 'Red Mare', 't_paint': 'Ochre Paint', 't_die': 'Wooden Die'}
        e.cat = types.SimpleNamespace(name=names.get, items={i: {'typeName': 'trinket'} for i in names})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1))
        e.state = {'rerolls': 0}
        e.obj_array = lambda p: [1, 2, 3]
        e.shop.shelf_hint = lambda items, d, w, h: ''
        e.plans.build_key = lambda ids, ctx: 0
        e.decision_context = lambda ids, ctx: {}
        self.patch(AD, 'offer_rows', lambda cat, ids, ctx, shelf: [
            dict(id=i, name=names[i], value=55.0 if i == 't_mare' else None, why='', price=100, currency='gold')
            for i in shelf])
        e.shop.shelf_items = lambda disp: [('d1', 't_mare'), ('d2', 't_paint'), ('d3', 't_die')]
        e.shop.shop_plan = lambda cur, ids, ctx, shelf_ids, seen=(): dict(
            reroll=False, buys=[dict(id=i) for i in shelf_ids[:1]], hope=[], dice=0, why='cheap')
        with self.assertLogs('decide', 'INFO') as cm:
            e.shop.shelf_shapes(1, [], {}, 1920, 1080)
            clock[0] += esp_shop.SHOP_SETTLE + 0.1
            e.shop.shelf_shapes(1, [], {}, 1920, 1080)
            e.shop.shelf_shapes(1, ['t_mare'], {}, 1920, 1080)         # bought the starred item
            e.shop.shelf_shapes(1, ['t_mare'], {}, 1920, 1080)
        rec = self.records(cm)
        self.assertEqual(len(rec), 1)
        self.assertEqual((rec[0]['kind'], rec[0]['buys'], rec[0]['why']), ('shop', ['t_mare'], 'cheap'))
        self.assertEqual([(o['id'], o['value'], o['buy']) for o in rec[0]['options']],
                         [('t_mare', 55.0, True), ('t_paint', None, False), ('t_die', None, False)])

    def test_wall_plan_logs_favor_and_ban_records(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: i[5:].title(), items={})
        e.decision_context = lambda ids, ctx: {}
        marks = {'rune_a': 'favor', 'rune_b': 'ban', 'rune_c': 'leave'}
        self.patch(AD, 'wall_marks', lambda cat, ids, ctx, pool: {i: dict(mark=marks[i], row=dict(
            id=i, name=i[5:].upper(), value=1.0, short='s', why='w')) for i in pool})
        with self.assertLogs('decide', 'INFO') as cm:
            v = e.shop.banwall_verdict([], {}, ['rune_a', 'rune_b', 'rune_c'])
        rec = self.records(cm)
        self.assertEqual([(r['kind'], r['id'], r['mark']) for r in rec], [('favor', 'rune_a', 'favor'),
                                                                          ('ban', 'rune_b', 'ban')])
        self.assertEqual(rec[0]['verdict'], {'A': 'favor', 'B': 'ban', 'C': 'leave'})
        self.assertEqual(v['rune_c'], ('leave', 'C', 's'))

    def test_verdict_for_a_page_seller_rune_logs_favor(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=lambda i: i[5:].title(), items={})
        e.decision_context = lambda ids, ctx: {}
        self.patch(AD, 'wall_marks', lambda cat, ids, ctx, pool: {'rune_a': dict(mark='favor', row=dict(
            id='rune_a', name='A', value=60.0, short='+40% holy', why='+40% holy: Bash'))})
        with self.assertLogs('decide', 'INFO') as cm:
            e.shop.rune_verdict('rune_a', [], {})
        rec = self.records(cm)
        self.assertEqual((rec[0]['kind'], rec[0]['id'], rec[0]['value']), ('favor', 'rune_a', 60.0))

    def test_rune_pick_logs_once(self):
        e = make_esp()
        e.decision_context = lambda ids, ctx: {}
        rows = RunePick.ROWS
        with self.assertLogs('decide', 'INFO') as cm:
            e.shop.rune_pick_marks(rows, {}, 1000, 800)
            e.shop.rune_pick_marks(rows, {}, 1000, 800)
        rec = self.records(cm)
        self.assertEqual(len(rec), 1)
        self.assertEqual((rec[0]['kind'], rec[0]['advised']), ('rune_pick', 'Holy Bash'))
        self.assertEqual([o['id'] for o in rec[0]['options']], ['rune_holybash', 'rune_onde'])

    def test_no_decisions_for_gems(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(name=str, items={})
        self.patch(AD, 'gems_to_give', lambda cat, ids, ctx, n: [('gem_armor', 5)])
        with self.assertNoLogs('decide', 'INFO'):
            e.shop.gems_to_give([], {}, 5)

    def test_a_failing_context_still_records_and_never_raises(self):
        e = make_esp()
        def boom(ids, ctx):
            raise KeyError('x')
        e.decision_context = boom
        with self.assertLogs('decide', 'INFO') as cm:
            e.log_decision('gate', 'k', options=[])
        self.assertEqual(len(cm.output), 1)


class IronStyle(unittest.TestCase):
    """Every overlay graphic is the panel's blackened iron: cut corners, the plate scale clamped."""

    def test_octagon_has_cut_corners(self):
        import overlay as O
        self.assertEqual(O.octagon(0, 0, 100, 40, 8), [8, 0, 92, 0, 100, 8, 100, 32, 92, 40, 8, 40, 0, 32, 0, 8])

    def test_plate_k_is_clamped(self):
        import overlay as O
        self.assertEqual((O.plate_k(10), O.plate_k(48), O.plate_k(500)), (0.5, 1.0, 1.5))

    def test_label_box_has_no_point_room(self):
        """No pointed ends any more: a plated label's box is its text plus the iron's padding on each side."""
        import overlay as O
        ov = O.Overlay.__new__(O.Overlay)
        ov.measure = lambda text, size, serif=True: 100
        ov.font = lambda size, serif=False: types.SimpleNamespace(metrics=lambda what: 20)
        x0, y0, x1, y1, plated = ov.label_box(500, 100, 'Hello', 20)
        self.assertTrue(plated)
        self.assertEqual(x1 - x0, 100 + 2 * (12 + 0.4 * 20))


class CrowdClock(unittest.TestCase):
    """The crowd sampler counts game seconds (the flow per second is compared with the model's damage per game
    second): wall time x the game speed the mod set."""

    def test_the_clock_runs_at_the_game_speed(self):
        e = make_esp()
        e.mod_info = lambda: dict(speed=2.0)
        t0 = e.game_clock(100.0)
        self.assertAlmostEqual(e.game_clock(101.5) - t0, 3.0)

    def test_without_the_mod_or_on_a_speed_error_it_runs_at_x1(self):
        e = make_esp()
        t0 = e.game_clock(100.0)
        self.assertAlmostEqual(e.game_clock(101.0) - t0, 1.0)
        e.mod_info = lambda: dict(speed=3.0, speed_error='no timeScale')
        self.assertAlmostEqual(e.game_clock(102.0) - t0, 2.0)
