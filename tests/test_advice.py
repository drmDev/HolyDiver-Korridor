"""Decisions from holy.gain (tools/advice.py): gates, rune gate rerolls, the permanent pick, the rune wall, the shop,
the cups, the gem handover and the Turks deal. No game data needed (tests/holy_cat.py)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advice as AD  # noqa: E402
import holy  # noqa: E402
from holy_cat import HolyCat, ctx  # noqa: E402

BASH = ['rune_holybash']


class Gates(unittest.TestCase):
    def setUp(self):
        self.cat = HolyCat()

    def test_gate_takes_the_bigger_gain(self):
        rows = AD.gate_choice(self.cat, BASH, ctx(), ['rune_holycollapse', 'rune_holybash'])
        self.assertEqual((rows[0]['id'], rows[0]['pick']), ('rune_holybash', True))

    def test_gate_with_nothing_for_holy_is_no_pick(self):
        rows = AD.gate_choice(self.cat, BASH, ctx(), ['rune_burst', 'rune_giant'])
        self.assertEqual((rows[0]['pick'], rows[0]['either']), (False, 'No Holy option'))

    def test_gate_unknown_option_sorts_last(self):
        rows = AD.gate_choice(self.cat, BASH, ctx(), ['no_such_item', 'rune_holybash'])
        self.assertEqual([r['id'] for r in rows], ['rune_holybash', 'no_such_item'])

    def test_reroll_when_nothing_helps(self):
        info = AD.gate_reroll(self.cat, BASH, ctx(), ['rune_burst', 'rune_giant'], 2)
        self.assertEqual((info['reroll'], info['why'], info['dice']), (True, 'Nothing for Bash', 2))

    def test_holding_holy_a_die_needs_a_fresh_pair_worth_it(self):
        """Run 2: the last die went for a duplicate Bash at +1%. With Holy held, a useless pair keeps the dice when
        a fresh pair is not expected to add REROLL_WORTH of the holy damage."""
        from unittest import mock
        offered = ['rune_burst', 'rune_giant']
        with mock.patch.object(AD, 'REROLL_WORTH', 0.0):
            self.assertTrue(AD.gate_reroll(self.cat, BASH, ctx(), offered, 2)['reroll'])
        with mock.patch.object(AD, 'REROLL_WORTH', 10.0):
            info = AD.gate_reroll(self.cat, BASH, ctx(), offered, 2)
        self.assertFalse(info['reroll'])
        self.assertIn('keep the dice', info['why'])
        self.assertIsNotNone(info['expected'])

    def test_before_holy_the_worth_test_does_not_apply(self):
        from unittest import mock
        with mock.patch.object(AD, 'REROLL_WORTH', 10.0):
            self.assertTrue(AD.gate_reroll(self.cat, [], ctx(), ['rune_giant', 'rune_sidecannons'], 2)['reroll'])

    def test_on_the_last_stage_a_die_is_always_spent(self):
        """Dice have no use after the last stage: a pair that does not help is rerolled whatever a new pair adds."""
        from unittest import mock
        with mock.patch.object(AD, 'REROLL_WORTH', 10.0):
            info = AD.gate_reroll(self.cat, BASH, ctx(stage=5), ['rune_burst', 'rune_giant'], 2)
        self.assertTrue(info['reroll'])

    def test_with_plenty_of_dice_a_die_is_spent(self):
        """Stage 3 with 5 dice and a useless pair said 'keep the dice': with REROLL_PLENTY (3) or more a pair that does
        not help is rerolled whatever a new pair adds; below that the worth test still keeps them."""
        from unittest import mock
        offered = ['rune_burst', 'rune_giant']
        with mock.patch.object(AD, 'REROLL_WORTH', 10.0):
            for dice in (3, 5):
                info = AD.gate_reroll(self.cat, BASH, ctx(stage=2), offered, dice)
                self.assertTrue(info['reroll'], dice)
                self.assertEqual(info['why'], 'Nothing for Bash')
            self.assertFalse(AD.gate_reroll(self.cat, BASH, ctx(stage=2), offered, 2)['reroll'])

    def test_plenty_of_dice_never_rerolls_a_pair_that_helps(self):
        info = AD.gate_reroll(self.cat, BASH, ctx(), ['rune_burst', 'rune_holybash'], 5)
        self.assertFalse(info['reroll'])

    def test_take_when_something_helps(self):
        info = AD.gate_reroll(self.cat, BASH, ctx(), ['rune_burst', 'rune_holybash'], 2)
        self.assertEqual((info['reroll'], info['best']['id']), (False, 'rune_holybash'))

    def test_before_holy_a_rune_for_many_holy_builds_keeps_the_dice(self):    # Echo: +50% for every holy rune
        info = AD.gate_reroll(self.cat, [], ctx(), ['rune_giant', 'rune_echo'], 2)
        self.assertEqual((info['reroll'], info['best']['id']), (False, 'rune_echo'))
        self.assertEqual(info['why'][:4], 'For ')

    def test_before_holy_a_rune_for_one_build_still_rerolls(self):    # Giant: Collapse only; Spread: the gun only
        info = AD.gate_reroll(self.cat, [], ctx(), ['rune_giant', 'rune_sidecannons'], 2)
        self.assertTrue(info['reroll'])

    def test_before_holy_the_gate_picks_the_rune_for_many_builds(self):
        top = AD.gate_choice(self.cat, [], ctx(), ['rune_giant', 'rune_echo'])[0]
        self.assertEqual((top['id'], top['pick'], top['short']), ('rune_echo', True, 'For any Holy'))

    def test_holy_builds_count_fervor_once(self):             # Laser and Fervor both work in fervor: one build
        words = [w for w, _ in AD.holy_builds(self.cat)]
        self.assertEqual(words.count('Fervor'), 2)
        self.assertEqual(len(set(words)), 5)
        self.assertEqual(AD.keeper(self.cat, [], ctx(), 'rune_giant'), None)       # Collapse only
        self.assertEqual(AD.keeper(self.cat, [], ctx(), 'rune_holybash'), None)    # a holy rune is not a keeper

    def test_fervor_counts_only_when_it_helps_laser_too(self):
        """Pierce: its +6 damage grows Holy Fervor's gun, its weight slows Holy Laser's strikes. 'Fervor' is one
        build of two runes, so a keeper must help both (run 3, 2026-12-08: Pierce was kept 'For Bullet, Fervor', then
        cost the laser)."""
        cx = ctx(single=False)
        self.assertGreater(AD.gain(self.cat, ['rune_holyfervor'], cx, 'rune_pierce')['value'], 0)
        self.assertLess(AD.gain(self.cat, ['rune_holylaser'], cx, 'rune_pierce')['value'], 0)
        self.assertGreater(AD.gain(self.cat, ['rune_holybullet'], cx, 'rune_pierce')['value'], 0)
        self.assertIsNone(AD.keeper(self.cat, [], cx, 'rune_pierce'))            # Bullet alone: one build
        self.assertIn('Fervor', AD.keeper(self.cat, [], cx, 'rune_echo')['builds'])   # helps both: still Fervor

    def test_no_reroll_advice_without_dice(self):
        self.assertIsNone(AD.gate_reroll(self.cat, BASH, ctx(), ['rune_burst', 'rune_giant'], 0))

    def test_no_reroll_advice_for_a_gem_gate(self):
        self.assertIsNone(AD.gate_reroll(self.cat, BASH, ctx(), ['gem_armor', 'gem_regen'], 2))

    def test_permanent_pick_judges_what_persists(self):
        rows = AD.rank_runes(self.cat, ['rune_holycollapse'], ctx(), ['rune_giant', 'rune_holybash'])
        self.assertEqual(rows[0]['id'], 'rune_holybash')        # Collapse is a floor rune: Giant feeds nothing next floor


class BuildPlan(unittest.TestCase):
    def setUp(self):
        self.cat = HolyCat()

    def test_holy_bullet_plan_shows_what_the_evaluator_sees(self):
        """The evaluator's view: holy vs gun damage per second, the hit against enemy HP, enemies per bullet, the
        cast interval; then each rune's gain now (a gate) and over the run (the wall), best over the run first."""
        ids = ['rune_holybullet']
        c = ctx(permanent=frozenset(ids), single=False)
        plan = AD.build_plan(self.cat, ids, c)
        dps = holy.holy_dps(self.cat, ids, c)
        self.assertEqual(plan['title'], 'Holy Bullet')
        self.assertAlmostEqual(plan['holy'], dps['total'])
        self.assertAlmostEqual(plan['gun'], dps['gun'])
        self.assertEqual(plan['hit'], 800)                                  # 800 x damage multiplier 1, no holy damage
        self.assertEqual(plan['hp'], holy.CROWD[0]['hp'])
        self.assertAlmostEqual(plan['interval'], dps['cooldown'])
        self.assertEqual(plan['hits'], min(1 + 3 + 2, holy.CROWD[0]['lane30']))   # pierce 0 + 3 + the rune's 2
        ids_ = [lv['id'] for lv in plan['levers']]
        self.assertEqual(sorted(ids_), ['rune_burst', 'rune_echo', 'rune_lightning', 'rune_shadow'])  # no Pierce here
        echo = next(lv for lv in plan['levers'] if lv['id'] == 'rune_echo')
        self.assertAlmostEqual(echo['now'], AD.gain(self.cat, ids, c, 'rune_echo')['pct'])
        self.assertAlmostEqual(echo['run'], AD.run_gain(self.cat, ids, c, 'rune_echo')['pct'])
        runs = [lv['run'] for lv in plan['levers']]
        self.assertEqual(runs, sorted(runs, reverse=True))

    def test_no_plan_without_a_permanent_holy_bullet(self):
        self.assertIsNone(AD.build_plan(self.cat, ['rune_holybullet'], ctx(single=False)))   # a floor rune
        self.assertIsNone(AD.build_plan(self.cat, ['rune_holybash'], ctx(permanent=frozenset(['rune_holybash']))))

    def test_holy_fervor_plan_shows_the_fervor_numbers(self):
        """Holy Fervor: holy vs gun damage per second, the share of the time fervor is on, the gun's shots per second
        in fervor and out of it; its runes are the gun runes that grow the fervor's bullets."""
        ids = ['rune_holyfervor']
        c = ctx(permanent=frozenset(ids), single=False)
        plan = AD.build_plan(self.cat, ids, c)
        dps = holy.holy_dps(self.cat, ids, c)
        self.assertEqual(plan['title'], 'Holy Fervor')
        self.assertAlmostEqual(plan['holy'], dps['total'])
        self.assertAlmostEqual(plan['gun'], dps['gun'])
        self.assertAlmostEqual(plan['uptime'], 3 / 14)                       # fervor 3 s of every 14
        self.assertAlmostEqual(plan['shots_off'], 5.0)                       # 1 / 0.2 s reload
        self.assertAlmostEqual(plan['shots_on'], 20.0)                       # +300% reload speed in fervor
        self.assertEqual(plan['note'], 'Fervor 21% · 20 vs 5 shots/s')
        ids_ = {lv['id'] for lv in plan['levers']}
        self.assertTrue({'rune_fire', 'rune_plague', 'rune_burst', 'rune_focus', 'rune_pierce'} <= ids_)
        self.assertNotIn('rune_holybullet', ids_)
        runs = [lv['run'] for lv in plan['levers']]
        self.assertEqual(runs, sorted(runs, reverse=True))

    def test_with_both_the_bigger_part_names_the_plan(self):
        ids = ['rune_holyfervor', 'rune_holybullet']
        c = ctx(permanent=frozenset(ids), single=False)
        parts = holy.holy_dps(self.cat, ids, c)['parts']
        want = 'Holy Bullet' if parts['bullet'] >= parts['fervor'] else 'Holy Fervor'
        self.assertEqual(AD.build_plan(self.cat, ids, c)['title'], want)


class Evaluate(unittest.TestCase):
    """The panel's evaluator view (advice.evaluate): holy and shots per second, holy split by part, each held rune's
    share of the holy damage now and over the run, and what the advisor wants next."""
    def setUp(self):
        self.cat = HolyCat()

    def test_held_runes_with_their_share_now_and_over_the_run(self):
        ids = ['rune_holyfervor', 'rune_fire', 'rune_echo']
        c = ctx(permanent=frozenset(['rune_holyfervor']), single=False)
        ev = AD.evaluate(self.cat, ids, c)
        dps = holy.holy_dps(self.cat, ids, c)
        self.assertAlmostEqual(ev['holy'], dps['total'])
        self.assertAlmostEqual(ev['shots'], dps['gun'])
        held = {h['id']: h for h in ev['held']}
        self.assertEqual(set(held), set(ids))
        without = holy.holy_dps(self.cat, ['rune_holyfervor', 'rune_echo'], c)['total']
        self.assertAlmostEqual(held['rune_fire']['now'], 1 - without / dps['total'])
        self.assertIsNone(held['rune_fire']['run'])                         # a floor rune: gone after the boss
        self.assertAlmostEqual(held['rune_holyfervor']['now'], 1.0)         # all the holy there is
        self.assertAlmostEqual(held['rune_holyfervor']['run'], 1.0)
        keys = [(h['run'] if h['run'] is not None else -1, h['now']) for h in ev['held']]
        self.assertEqual(keys, sorted(keys, reverse=True))

    def test_holy_split_by_part_biggest_first(self):
        ids = ['rune_holyfervor', 'rune_fire']
        ev = AD.evaluate(self.cat, ids, ctx(permanent=frozenset(['rune_holyfervor']), single=False))
        words = [w for w, _ in ev['parts']]
        self.assertEqual(set(words), {'Fervor', 'Fire'})
        vals = [v for _, v in ev['parts']]
        self.assertEqual(vals, sorted(vals, reverse=True))
        self.assertTrue(all(v > 0 for v in vals))

    def test_wants_without_a_plan_are_the_best_runes_over_the_run(self):
        ids = ['rune_holybash']
        c = ctx(permanent=frozenset(ids), single=False)                    # Bash has no plan
        ev = AD.evaluate(self.cat, ids, c)
        self.assertIsNone(ev['title'])
        self.assertTrue(0 < len(ev['wants']) <= AD.WANTS)
        self.assertFalse({w['id'] for w in ev['wants']} & set(ids))
        for w in ev['wants']:
            self.assertAlmostEqual(w['run'], AD.run_gain(self.cat, ids, c, w['id'])['pct'])
            self.assertGreater(w['run'], 0)
        runs = [w['run'] for w in ev['wants']]
        self.assertEqual(runs, sorted(runs, reverse=True))

    def test_wants_with_a_plan_are_its_runes(self):
        ids = ['rune_holyfervor']
        c = ctx(permanent=frozenset(ids), single=False)
        ev = AD.evaluate(self.cat, ids, c)
        plan = AD.build_plan(self.cat, ids, c)
        self.assertEqual(ev['title'], 'Holy Fervor')
        self.assertEqual(ev['note'], plan['note'])
        self.assertEqual([w['id'] for w in ev['wants']], [lv['id'] for lv in plan['levers'] if lv['helps']])
        held = AD.evaluate(self.cat, ids + ['rune_fire'], c)
        self.assertNotIn('rune_fire', [w['id'] for w in held['wants']])     # held: not wanted again

    def test_nothing_without_holy(self):
        self.assertIsNone(AD.evaluate(self.cat, ['rune_fire'], ctx(single=False)))


class Fallback(unittest.TestCase):
    """When Holy gives no answer: heal when hurt, Lightning with a holy effect, more gun, armor, regen; never Aura or
    Portals."""
    def setUp(self):
        self.cat = HolyCat()

    def fb(self, options, ids=BASH, **kw):
        return AD.fallback(self.cat, ids, ctx(**kw), options)

    def test_gate_without_holy_gets_a_fallback(self):
        rows = AD.gate_choice(self.cat, ['rune_holyhammer'], ctx(), ['gem_damage', 'gem_armor'])
        self.assertEqual((rows[0]['pick'], rows[0]['fallback']['id']), (False, 'gem_damage'))

    def test_damage_beats_fire_rate(self):            # +1 of base 6 damage beats +5% fire rate
        self.assertEqual(self.fb(['gem_reload', 'gem_damage'], ids=[])['id'], 'gem_damage')
        self.assertEqual(self.fb(['gem_reload', 'gem_damage'], ids=[])['why'], 'More shot damage')

    def test_armor_before_regen_when_healthy(self):
        self.assertEqual(self.fb(['gem_regen', 'gem_armor'], ids=[], hp=600)['id'], 'gem_armor')

    def test_regen_gem_when_hurt(self):               # it heals 5 x Regen() at once
        f = self.fb(['gem_armor', 'gem_regen'], ids=[], hp=200)
        self.assertEqual((f['id'], f['why']), ('gem_regen', 'Heal'))

    def test_no_heal_first_above_40_percent(self):    # 270 of 600 HP (45%): armor before regen still
        self.assertEqual(self.fb(['gem_armor', 'gem_regen'], ids=[], hp=270)['id'], 'gem_armor')
        self.assertEqual(self.fb(['gem_armor', 'gem_regen'], ids=[], hp=230)['id'], 'gem_regen')  # 38%

    def test_regen_gem_heal(self):                    # 5 x (12 + 6), x2 with the gem buff, capped at what is missing
        self.assertEqual(AD.pickup_heal(self.cat, [], ctx(hp=100), 'gem_regen'), 90)
        self.assertEqual(AD.pickup_heal(self.cat, ['t_regenbuff'], ctx(hp=100), 'gem_regen'), 180)
        self.assertEqual(AD.pickup_heal(self.cat, [], ctx(hp=590), 'gem_regen'), 10)
        self.assertEqual(AD.pickup_heal(self.cat, [], ctx(hp=100), 'gem_armor'), 0)

    def test_lightning_with_a_holy_effect(self):
        f = self.fb(['rune_giant', 'rune_lightning'])
        self.assertEqual((f['id'], f['why']), ('rune_lightning', 'Chains holy hits'))

    def test_no_lightning_without_holy(self):         # its weight costs gun damage
        f = self.fb(['rune_giant', 'rune_lightning'], ids=[])
        self.assertEqual((f['id'], f['why']), ('rune_giant', 'Other slows your shots'))

    def test_never_portals_or_aura(self):
        self.assertEqual(self.fb(['rune_portals', 'rune_giant'])['why'], 'Skip Rune_portals')   # C.title of the test name
        self.assertEqual(self.fb(['rune_aura', 'rune_giant'])['id'], 'rune_giant')
        self.assertIsNone(self.fb(['rune_aura', 'rune_portals']))

    def test_a_real_tie_stays_free(self):
        self.assertIsNone(self.fb(['rune_giant', 'rune_shadow'], ids=[]))


class HpPrice(unittest.TestCase):
    """An option that costs max HP helps only when its holy gain share beats the HP share it takes (HP_PRICE 1)."""
    def setUp(self):
        self.cat = HolyCat()

    def test_passion_on_cleanse_is_not_worth_its_hp(self):         # +20% holy for -30% HP
        r = AD.gain(self.cat, ['rune_holyhammer'], ctx(), 'rune_passion')
        self.assertEqual((r['value'], r['short'], r['why']), (0.0, 'Not worth -30% HP', 'Not worth -30% HP (+20% holy)'))
        self.assertGreater(r['raw_value'], 0)

    def test_hystery_with_holy_fervor_pays_for_itself(self):       # the fervor part x1.5: +50% holy for -30% HP
        r = AD.gain(self.cat, ['rune_holyfervor'], ctx(), 'rune_hystery')
        self.assertGreater(r['value'], 0)
        self.assertEqual(r['short'], '+50% holy, -30% HP')

    def test_hystery_without_fire_rate_holy_does_nothing(self):
        self.assertEqual(AD.gain(self.cat, ['rune_holyhammer'], ctx(), 'rune_hystery')['value'], 0.0)

    def test_a_gate_with_a_costly_option_falls_back_to_the_other(self):
        rows = AD.gate_choice(self.cat, ['rune_holyhammer'], ctx(), ['rune_passion', 'gem_armor'])
        self.assertEqual((rows[0]['pick'], rows[0]['fallback']['id']), (False, 'gem_armor'))

    def test_the_wall_leaves_it_for_later(self):                    # a ban lasts the run; Passion may pay later
        m = AD.wall_marks(self.cat, ['rune_holyhammer'], ctx(permanent=['rune_holyhammer']), ['rune_passion'])['rune_passion']
        self.assertEqual((m['mark'], m['row']['short']), ('leave', 'Not worth -30% HP'))

    def test_the_wall_bans_one_that_adds_nothing(self):             # Hystery: fire rate, nothing for Cleanse's hits
        m = AD.wall_marks(self.cat, ['rune_holyhammer'], ctx(permanent=['rune_holyhammer']), ['rune_hystery'])['rune_hystery']
        self.assertEqual((m['mark'], m['row']['short']), ('ban', 'Nothing for Cleanse'))


class Wall(unittest.TestCase):
    def test_wall_keeps_fire_and_plague_for_the_holy_hits(self):
        cx = ctx(single=False, permanent=['rune_holylaser'])
        laser = ['rune_holyfervor', 'rune_holylaser']
        marks = AD.wall_marks(HolyCat(), laser, cx, ['rune_fire', 'rune_plague'])
        self.assertEqual({k: m['mark'] for k, m in marks.items()}, {'rune_fire': 'favor', 'rune_plague': 'favor'})
        m = AD.wall_marks(HolyCat(), [], ctx(single=False), ['rune_fire'])['rune_fire']    # nothing held yet
        self.assertEqual((m['mark'], m['row']['short']), ('leave', 'For holy hits'))

    def test_wall_still_bans_gun_runes_without_laser(self):    # laser strikes leave stacks, but you hold no laser
        m = AD.wall_marks(HolyCat(), BASH, ctx(single=False, permanent=BASH), ['rune_hystery'])['rune_hystery']
        self.assertEqual(m['mark'], 'ban')

    def test_wall_never_bans_lightning(self):
        m = AD.wall_marks(HolyCat(), BASH, ctx(), ['rune_lightning'])['rune_lightning']
        self.assertEqual((m['mark'], m['row']['short']), ('leave', 'Chains holy hits'))

    def test_wall_leaves_burst_for_holy_bullet(self):   # every bullet of the flagged shot carries Holy Bullet
        self.assertEqual(AD.wall_marks(HolyCat(), BASH, ctx(), ['rune_burst'])['rune_burst']['mark'], 'leave')

    def test_wall_bans_favors_and_leaves(self):
        marks = AD.wall_marks(HolyCat(), BASH, ctx(permanent=BASH), ['rune_holybash', 'rune_holycollapse', 'rune_aura'])
        self.assertEqual({i: m['mark'] for i, m in marks.items()},
                         {'rune_holybash': 'favor', 'rune_holycollapse': 'favor', 'rune_aura': 'ban'})

    def test_wall_favors_only_a_real_share(self):              # favor from +10% holy; a new holy rune counts too
        ham = ['rune_holyhammer']
        marks = AD.wall_marks(HolyCat(), ham, ctx(permanent=ham),
                              ['rune_echo', 'rune_holybullet', 'rune_holylaser', 'rune_holycollapse', 'rune_aura'])
        self.assertEqual({i: m['mark'] for i, m in marks.items()},
                         {'rune_echo': 'favor', 'rune_holybullet': 'favor', 'rune_holylaser': 'leave',
                          'rune_holycollapse': 'leave', 'rune_aura': 'ban'})

    def test_wall_before_any_holy_rune(self):
        marks = AD.wall_marks(HolyCat(), [], ctx(), ['rune_holybash', 'rune_holylaser', 'rune_echo', 'rune_aura'])
        self.assertEqual({i: m['mark'] for i, m in marks.items()},
                         {'rune_holybash': 'leave', 'rune_holylaser': 'leave', 'rune_echo': 'leave', 'rune_aura': 'ban'})

    def test_wall_never_bans_what_helps_a_holy_build(self):    # a ban lasts the run: Echo and Giant feed holy runes
        marks = AD.wall_marks(HolyCat(), BASH, ctx(), ['rune_echo', 'rune_shadow', 'rune_giant', 'rune_aura'])
        self.assertEqual({i: m['mark'] for i, m in marks.items()},
                         {'rune_echo': 'leave', 'rune_shadow': 'leave', 'rune_giant': 'leave', 'rune_aura': 'ban'})

    def test_wall_leaves_a_rune_the_catalog_does_not_know(self):
        self.assertEqual(AD.wall_marks(HolyCat(), BASH, ctx(), ['no_such_rune'])['no_such_rune']['mark'], 'leave')


class Shop(unittest.TestCase):
    def setUp(self):
        self.cat = HolyCat()

    def plan(self, shelf, pool=(), dice=0, gold=2500, only_one=False):
        return AD.shop_plan(self.cat, BASH, ctx(gold=gold), shelf, list(pool), dice, only_one=only_one)

    def test_shop_buys_what_helps_best_first(self):
        p = self.plan(['gem_regen', 'gem_armor', 't_cd60'])
        self.assertEqual([r['id'] for r in p['buys']], ['t_cd60', 'gem_armor'])
        self.assertEqual(p['why'], 'Holy gear here')

    def test_shop_buys_while_the_purse_pays(self):
        self.assertEqual([r['id'] for r in self.plan(['gem_armor', 't_cd60'], gold=1500)['buys']], ['t_cd60'])

    def test_a_tight_purse_buys_the_most_gain_per_coin(self):
        """Stage 6: Bust 3000 for +1636/s, Collapse Gem 2500 for +1405/s, 5451 gold: both do not fit, so the gem
        (0.56 per gold against 0.55) is the buy and 500 more gold is left for the reroll."""
        rows = [dict(id='bust', value=1636.0, price=3000, currency='gold', name='Bust'),
                dict(id='gem', value=1405.0, price=2500, currency='gold', name='Gem')]
        real = AD.offer_rows
        AD.offer_rows = lambda *a, **kw: [dict(r) for r in rows]
        self.addCleanup(setattr, AD, 'offer_rows', real)
        buys = lambda gold: [r['id'] for r in AD.shop_plan(self.cat, BASH, ctx(gold=gold), ['bust', 'gem'], [], 0)['buys']]
        self.assertEqual(buys(5451), ['gem'])
        self.assertEqual(buys(5500), ['bust', 'gem'])          # both fit: best first, as before

    def test_shop_skips_without_holy_gear(self):
        p = self.plan(['gem_regen'])
        self.assertEqual((p['buys'], p['reroll'], p['why']), ([], False, 'No Holy gear here'))

    def test_shop_rerolls_for_gear_in_the_pool(self):
        p = self.plan(['gem_regen'], pool=['gem_regen', 't_cd60'], dice=1)
        name = holy.gain(self.cat, BASH, ctx(), 't_cd60')['name']
        self.assertEqual((p['reroll'], p['hope']), (True, [name]))
        self.assertEqual(p['why'], 'Looking for Holy gear: ' + name)

    def test_shop_keeps_the_dice_when_the_pool_holds_nothing(self):
        self.assertFalse(self.plan(['gem_regen'], pool=['gem_regen', 'rune_burst'], dice=1)['reroll'])

    def test_shop_only_one(self):
        self.assertEqual(len(self.plan(['gem_armor', 't_cd60'], only_one=True)['buys']), 1)

    def test_offer_rows_carry_price_and_currency(self):
        row = AD.offer_rows(self.cat, BASH, ctx(), ['t_cd60'])[0]
        self.assertEqual((row['price'], row['currency']), (1000, 'gold'))


class Gems(unittest.TestCase):
    def setUp(self):
        self.cat = HolyCat()

    def test_cups_pick_the_best_gem(self):
        self.assertEqual(AD.pick_gem(self.cat, BASH, ctx(), ['gem_regen', 'gem_armor', 'gem_holy']), 'gem_armor')

    def test_cups_without_a_helping_gem_take_the_fallback(self):   # fire rate: more gun than regen
        self.assertEqual(AD.pick_gem(self.cat, BASH, ctx(), ['gem_regen', 'gem_reload']), 'gem_reload')

    def test_give_the_cheapest_at_most_three_of_a_type(self):   # Bash: regen and fire rate add nothing to it
        ids = BASH + ['gem_armor'] * 5 + ['gem_holy'] * 5 + ['gem_regen'] * 9 + ['gem_reload'] * 5
        self.assertEqual(AD.gems_to_give(self.cat, ids, ctx(), 5), [('gem_regen', 3), ('gem_reload', 2)])

    def test_spread_reaches_what_costs_holy_last(self):
        ids = BASH + ['gem_armor'] * 9 + ['gem_holy'] * 9 + ['gem_regen'] * 2
        plan = dict(AD.gems_to_give(self.cat, ids, ctx(), 5))
        self.assertEqual(plan['gem_regen'], 2)                    # free first
        self.assertEqual(sum(plan.values()), 5)
        self.assertTrue(all(n <= AD.GEM_CAP for n in plan.values()))

    def test_cap_gives_way_when_one_type_is_all_you_have(self):
        self.assertEqual(AD.gems_to_give(self.cat, BASH + ['gem_regen'] * 6, ctx(), 5), [('gem_regen', 5)])

    def test_fewer_gems_than_wanted(self):
        self.assertEqual(AD.gems_to_give(self.cat, BASH + ['gem_regen'] * 2, ctx(), 5), [('gem_regen', 2)])

    def test_no_gems_held(self):
        self.assertIsNone(AD.gems_to_give(self.cat, BASH, ctx(), 3))

    def test_turks_ok_when_the_offer_beats_the_gems(self):
        deal = AD.turks_deal(self.cat, BASH + ['gem_regen'] * 3, ctx(), ['t_cd60'], 'gem_regen', 3)
        self.assertEqual((deal['pick']['id'], deal['ok']), ('t_cd60', True))

    def test_turks_weighs_the_gems_it_costs(self):
        ids = BASH + ['gem_armor'] * 3
        self.assertIsNone(AD.turks_deal(self.cat, ids, ctx(), ['t_dur15'], 'gem_armor', 3))
        deal = AD.turks_deal(self.cat, ids, ctx(), ['t_cd60'], 'gem_armor', 3)
        self.assertEqual(deal['ok'], deal['pick']['value'] > AD.gem_loss(self.cat, ids, ctx(), 'gem_armor', 3))

    def test_turks_needs_enough_gems(self):
        self.assertIsNone(AD.turks_deal(self.cat, BASH + ['gem_regen'], ctx(), ['t_cd60'], 'gem_regen', 3))


if __name__ == '__main__':
    unittest.main()


class OverTheRun(unittest.TestCase):
    """A pick kept for the rest of the run (the permanent rune, a wall page) is judged over the stages ahead."""

    def test_stages_ahead(self):
        self.assertEqual(AD.stages_ahead(ctx(stage=1)), [2, 3, 4, 5])
        self.assertEqual(AD.stages_ahead(ctx(stage=5)), [5])

    def test_run_gain_is_the_mean_over_the_stages_ahead(self):
        cat, ids = HolyCat(), BASH + ['gem_armor'] * 30
        c = ctx(stage=1, single=False, permanent=BASH)                    # judged on what you keep: Bash stays
        r = AD.run_gain(cat, ids, c, 'rune_echo')
        per = [AD.gain(cat, ids, dict(c, stage=s), 'rune_echo')['value'] for s in (2, 3, 4, 5)]
        self.assertAlmostEqual(r['value'], sum(per) / 4, places=6)
        self.assertEqual(r['stages'], [2, 3, 4, 5])
        # Bash overkills the stage just finished; Echo pays on the tougher ones ahead
        self.assertGreater(r['value'], AD.gain(cat, ids, c, 'rune_echo')['value'])

    def test_the_level_is_known_only_for_the_stage_you_are_on(self):
        c = ctx(stage=2, single=False)
        c['level'] = 4
        self.assertEqual(AD.at_stage(c, 2)['level'], 4)
        self.assertNotIn('level', AD.at_stage(c, 3))

    def test_run_gain_drops_floor_runes(self):
        """A floor rune goes at the boss: what you keep is judged without it."""
        cat = HolyCat()
        c = ctx(stage=1, single=False, permanent=['rune_holybash'])
        floor = AD.run_gain(cat, ['rune_holybash', 'rune_echo'], c, 'rune_shadow')
        self.assertAlmostEqual(floor['value'], AD.run_gain(cat, ['rune_holybash'], c, 'rune_shadow')['value'])

    def test_loss_is_the_other_side_of_gain(self):
        cat, ids = HolyCat(), BASH + ['gem_armor'] * 5
        c = ctx(single=False)
        self.assertAlmostEqual(AD.loss(cat, ids + ['rune_echo'], c, ['rune_echo']),
                               AD.gain(cat, ids, c, 'rune_echo')['value'])
        self.assertAlmostEqual(AD.share_of(cat, ids + ['rune_echo'], c, 'rune_echo'),
                               AD.loss(cat, ids + ['rune_echo'], c, ['rune_echo'])
                               / holy.holy_dps(cat, ids + ['rune_echo'], c)['total'])

    def test_the_permanent_pick_uses_it(self):
        cat, ids = HolyCat(), BASH + ['gem_armor'] * 30
        c = ctx(stage=1, single=False, permanent=BASH)
        rows = AD.rank_runes(cat, ids, c, ['rune_echo'])
        self.assertEqual(rows[0]['stages'], [2, 3, 4, 5])
