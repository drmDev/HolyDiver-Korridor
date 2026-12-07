"""Overlay drawing logic without the game: markers for key targets / one-shot enemies, memo cache, box helper.
python -m unittest discover tests"""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import esp  # noqa: E402

RED, GOLD = esp.RED, '#ffd84a'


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

    def test_deadly_gets_a_ring_at_its_feet_but_a_heavy_hit_does_not(self):
        deadly = make_esp().guide_shapes(frame(enemy(hp=500)), 1000, 800, hp_now=400)
        heavy = make_esp().guide_shapes(frame(enemy(hp=320)), 1000, 800, hp_now=400)
        self.assertTrue([s for s in deadly if s[0] == 'path'])
        self.assertFalse([s for s in heavy if s[0] == 'path'])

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

    def test_key_targets_are_on_by_default_and_can_be_turned_off(self):
        priest = enemy(name='Priest', item='gem_damage')
        self.assertEqual(len(polys(make_esp().guide_shapes(frame(priest), 1000, 800), GOLD)), 1)
        self.assertEqual(make_esp(targets=False).guide_shapes(frame(priest), 1000, 800), [])

    def test_every_feature_is_on_by_default(self):
        self.assertEqual([k for k, v in esp.DEFAULT_OPTS.items() if not v], [])

    def test_key_target_gets_gold_chevron_when_enabled_but_not_at_the_boss(self):
        priest = enemy(name='Priest', item='gem_damage')
        self.assertEqual(len(polys(make_esp(targets=True).guide_shapes(frame(priest), 1000, 800), GOLD)), 1)
        self.assertEqual(make_esp(targets=True).guide_shapes(frame(priest), 1000, 800, boss_fight=True), [])

    def test_key_target_that_is_also_deadly_gets_both_marks(self):
        priest = enemy(name='Priest', item='gem_damage', hp=500)
        out = make_esp(targets=True).guide_shapes(frame(priest), 1000, 800, hp_now=400)
        self.assertEqual((len(polys(out, GOLD)), len(badges(out))), (1, 1))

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

    def test_mark_sits_on_the_recommended_half(self):
        e = make_esp()
        left = e.gate_shapes(frame(), self.gate(5), self.ROWS, 1000, 800)[0]
        right = e.gate_shapes(frame(), self.gate(5), self.ROWS[::-1], 1000, 800)[0]
        self.assertLess(left[1], right[1])


class InfoPanel(unittest.TestCase):
    def test_camera_shake_does_not_move_the_panel(self):
        e = make_esp()
        e.mod_info = None
        e.memo = lambda key, bk, fn: (dict(state='open', name='Open build', strength=0,
                                           rows=[('Until', 'Focus · Pierce', False)]) if key == 'panel_build' else None)
        e.build_key = lambda ids, ctx: 0
        still = e.info_panel_shapes(frame(), [], {}, 1920, 1080)
        e.projector = lambda fr, w, h: (lambda p: (p[0] * 100 + 537, 790 - p[2] * 12))     # the camera shook
        self.assertEqual(e.info_panel_shapes(frame(), [], {}, 1920, 1080), still)
        self.assertTrue(still)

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


class ShopPool(unittest.TestCase):
    def test_pool_from_game_files_when_the_live_read_is_empty(self):
        e = make_esp()
        e.cat = types.SimpleNamespace(items={'a': {}, 'b': {}, 'c': {}, 'x': {}}, shop_slots={'rome': 3, 'lyon': 2},
                                      shops={'rome': ['a', 'b', 'c'], 'lyon': ['x', 'a']})
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1, learn=lambda p: None,
                                                             list_ptrs=lambda p: [], num=lambda *a: 3))
        self.assertEqual(e.shop_pool(7, ['b', 'c']), (['a', 'b', 'c'], 3))      # the shelf matches rome


class ShelfSettle(unittest.TestCase):
    def test_no_advice_until_the_rerolled_shelf_holds_still(self):
        e = make_esp()
        e.lv = types.SimpleNamespace(g=types.SimpleNamespace(ptr=lambda *a: 1))
        e.obj_array = lambda p: [1, 2, 3]
        e.state = {'rerolls': 2}
        clock = [100.0]
        real = esp.time.time
        esp.time.time = lambda: clock[0]
        self.addCleanup(setattr, esp.time, 'time', real)
        old = ['a', 'b', 'c']
        self.assertFalse(e.shelf_settled(1, old))
        clock[0] += 2
        self.assertTrue(e.shelf_settled(1, old))                 # a still shelf: advice
        e.state['rerolls'] = 1                                   # reroll: the die goes first...
        self.assertFalse(e.shelf_settled(1, old))
        clock[0] += 0.5
        self.assertFalse(e.shelf_settled(1, ['x']))              # ...then the displays fill one by one
        clock[0] += 0.5
        self.assertFalse(e.shelf_settled(1, ['x', 'y', 'z']))
        clock[0] += esp.SHOP_SETTLE + 0.1
        self.assertTrue(e.shelf_settled(1, ['x', 'y', 'z']))


class RerollLine(unittest.TestCase):
    INFO = dict(reroll=True, dice=3, why='both runes work against your build', hope=['Holy Bash', 'Focus'],
                p_better=0.7)

    def gate(self, z):
        return dict(left='a', right='b', pos=(0.0, 0.0, z))

    def test_shown_near_a_gate_worth_rerolling(self):
        e = make_esp()
        e.gate_reroll = self.INFO
        out = e.reroll_shapes(frame(), self.gate(5), 1000, 800)
        self.assertIn('Reroll this gate (3 dice left)', out[0][3])
        self.assertIn('likely offers better, e.g. Holy Bash or Focus', out[1][3])
        self.assertEqual(e.reroll_shapes(frame(), self.gate(esp.GATE_RANGE + 1), 1000, 800), [])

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
    """The merchant wants N gems (ShopConfig.requireGemsToMakeOffers); the list must go on until the last one is given."""

    def setUp(self):
        import builder as B
        self.e = make_esp()
        self.e.cat = type('Cat', (), {'items': {}})()
        self._kind, B.item_kind = B.item_kind, lambda cat, i: 'gem' if i.startswith('gem_') else 'trinket'
        self.B = B
        self.total, self.progress = [5], [0]               # the config's requirement and the game's counter
        self.listed = None                                   # what the game's currentGems list says (None: unreadable)
        self.e.gems_handed_over = lambda cur: self.listed
        outer = self

        class G:
            ptr = lambda s_, obj, cls, field: 1                      # noqa: E731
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

    def test_unreadable_config_assumes_five(self):
        self.total[0] = 0
        self.assertEqual(self.e.gems_still_needed(1, ['gem_a'] * 10), (5, 0))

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
        self.assertEqual([s[3] for s in out], ['Gems Suggested: 5 Armor gem'])
        self.assertEqual(out[0][1], 960.0)                                      # centred

    def test_no_gem_draws_nothing(self):
        self.assertEqual(self.esp_with_names().gem_suggest_shapes(None, 5, 1920, 1017), [])

    def test_cheapest_gem_held_in_full_else_cheapest_held(self):
        import builder
        loss = {'gem_a': 1.0, 'gem_b': 2.0}

        def fake(cat, ids, ctx, amount=1, candidates=None):
            have = {g: ids.count(g) for g in set(ids)}
            return sorted((dict(id=g, loss=loss[g]) for g, n in have.items() if n >= amount), key=lambda r: r['loss'])
        e, real = self.esp_with_names(), builder.gem_to_give
        builder.gem_to_give = fake
        try:
            self.assertEqual(e.cheapest_gem(['gem_a'] * 5 + ['gem_b'] * 5, {}, 5), 'gem_a')
            self.assertEqual(e.cheapest_gem(['gem_a'] * 2 + ['gem_b'] * 5, {}, 5), 'gem_b')   # not enough gem_a
            self.assertEqual(e.cheapest_gem(['gem_a'] * 2 + ['gem_b'] * 3, {}, 5), 'gem_a')   # nobody has 5
            self.assertIsNone(e.cheapest_gem([], {}, 5))
        finally:
            builder.gem_to_give = real


class GemsToGive(unittest.TestCase):
    def test_mixes_types_and_never_gives_more_than_held(self):
        import builder
        loss = {'gem_a': 1.0, 'gem_b': 2.0}

        def fake(cat, ids, ctx, amount=1, candidates=None):
            held = [g for g in loss if g in ids]
            return sorted(({'id': g, 'loss': loss[g] * (1 + ids.count(g) * -0.1)} for g in held), key=lambda r: r['loss'])
        real, builder.gem_to_give = builder.gem_to_give, fake
        try:
            got = builder.gems_to_give(None, ['gem_a'] * 2 + ['gem_b'] * 3, {}, 4)
            self.assertEqual(sum(n for _, n in got), 4)
            self.assertLessEqual(dict(got).get('gem_a', 0), 2)
            self.assertEqual(sum(n for _, n in builder.gems_to_give(None, ['gem_a'], {}, 5)), 1)
        finally:
            builder.gem_to_give = real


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


class MarkImpMarker(unittest.TestCase):
    def test_mark_imp_gets_only_a_green_chevron_even_with_key_targets_off(self):
        out = make_esp(targets=False, danger=False).guide_shapes(frame(enemy('MarkImp', hp=5)), 1000, 800, hp_now=400)
        self.assertEqual(len(polys(out, esp.GREEN)), 1)
        self.assertEqual([s[0] for s in out], ['poly'])                         # no ring at its feet

    def test_option_off_other_imps_and_boss_fights_get_nothing(self):
        self.assertEqual(make_esp(markimp=False, targets=False, danger=False).guide_shapes(
            frame(enemy('MarkImp', hp=5)), 1000, 800, hp_now=400), [])
        self.assertEqual(make_esp(targets=False, danger=False).guide_shapes(
            frame(enemy('Imp', hp=5)), 1000, 800, hp_now=400), [])
        self.assertEqual(make_esp(targets=False, danger=False).guide_shapes(
            frame(enemy('MarkImp', hp=5)), 1000, 800, hp_now=400, boss_fight=True), [])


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
        args = dict(st_=dict(segment=3, state='play'), epi_left=0.0, gate=dict(seg=4, pos=(0, 0, 5)))
        args.update(kw)
        return e.gate_mark_wanted(**args)

    def test_normal_choice_ahead(self):
        self.assertTrue(self.wanted())

    def test_not_at_the_boss_nor_during_epiphany_nor_without_a_gate(self):
        self.assertFalse(self.wanted(st_=dict(segment=3, state='boss')))
        self.assertFalse(self.wanted(epi_left=3.0))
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
        self.assertFalse(e.gate_mark_wanted(dict(segment=3, state='play'), 0.0, dict(seg=4)))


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
    ROWS = [dict(id='rune_holybash', name='Holy Bash', value=60.0, why='pivot into Holy Bash stacking (core rune). '
                 'Next: more Holy Bash'), dict(id='rune_onde', name='Onde', value=-5.0, why='no build direction')]

    def test_best_rune_is_ringed_and_named(self):
        out = make_esp().rune_pick_marks(self.ROWS, {'rune_holybash': (300, 400), 'rune_onde': (700, 400)}, 1000, 800)
        rings = [s for s in out if s[0] == 'circle']
        self.assertTrue(rings and all(s[1:3] == (300, 400) for s in rings))     # around the best rune only
        lines = [t for t, *_ in out[0][3]] if out[0][0] == 'plaque' else []
        self.assertEqual(lines[1], 'Take Holy Bash')                           # the big line: which rune
        self.assertIn('Pivot into Holy Bash stacking (core rune)', lines)      # why, smaller
        self.assertIn('Holy Bash', [s[3] for s in out if s[0] == 'text'])     # named above the ring
        self.assertFalse(any('Next:' in str(s) for s in out))

    def test_take_line_stays_when_the_position_is_unknown(self):
        out = make_esp().rune_pick_marks(self.ROWS, {}, 1000, 800)
        self.assertEqual(out[0][0], 'plaque')
        self.assertEqual(out[0][3][1][0], 'Take Holy Bash')
        self.assertFalse(any(s[0] == 'circle' for s in out))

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
        summary = [s[3] for s in out if s[2] != 300]
        self.assertEqual(summary, ['★ Favor Focus', '✖ Ban Hystery', 'Leave the other one as it is'])

    def test_no_ban_worth_making_is_said(self):
        v = {'rune_echo': ('leave', 'Echo'), 'rune_focus': ('favor', 'Focus'), 'rune_hystery': ('leave', 'Hystery')}
        summary = [s[3] for s in self.esp().banwall_marks(self.PAGES, v, True, 1000, 800) if s[2] != 300]
        self.assertIn('No ban worth making', summary)
        self.assertIn('Leave the other 2 as they are', summary)

    def test_nothing_to_do(self):
        v = {'rune_echo': ('leave', 'Echo')}
        out = self.esp().banwall_marks(self.PAGES[:1], v, False, 1000, 800)
        self.assertEqual([s[3] for s in out], ['✔ All set: leave the rest, you can go'])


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
