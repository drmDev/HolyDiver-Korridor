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

    def test_take_when_something_helps(self):
        info = AD.gate_reroll(self.cat, BASH, ctx(), ['rune_burst', 'rune_holybash'], 2)
        self.assertEqual((info['reroll'], info['best']['id']), (False, 'rune_holybash'))

    def test_no_reroll_advice_without_dice(self):
        self.assertIsNone(AD.gate_reroll(self.cat, BASH, ctx(), ['rune_burst', 'rune_giant'], 0))

    def test_no_reroll_advice_for_a_gem_gate(self):
        self.assertIsNone(AD.gate_reroll(self.cat, BASH, ctx(), ['gem_armor', 'gem_regen'], 2))

    def test_permanent_pick_judges_what_persists(self):
        rows = AD.rank_runes(self.cat, ['rune_holycollapse'], ctx(), ['rune_giant', 'rune_holybash'])
        self.assertEqual(rows[0]['id'], 'rune_holybash')        # Collapse is a floor rune: Giant feeds nothing next floor


class Wall(unittest.TestCase):
    def test_wall_bans_favors_and_leaves(self):
        marks = AD.wall_marks(HolyCat(), BASH, ctx(permanent=BASH), ['rune_holybash', 'rune_holycollapse', 'rune_burst'])
        self.assertEqual({i: m['mark'] for i, m in marks.items()},
                         {'rune_holybash': 'favor', 'rune_holycollapse': 'favor', 'rune_burst': 'ban'})

    def test_wall_favors_only_a_real_share(self):              # favor from +10% holy; a new holy rune counts too
        ham = ['rune_holyhammer']
        marks = AD.wall_marks(HolyCat(), ham, ctx(permanent=ham),
                              ['rune_echo', 'rune_holybullet', 'rune_holylaser', 'rune_holycollapse', 'rune_burst'])
        self.assertEqual({i: m['mark'] for i, m in marks.items()},
                         {'rune_echo': 'favor', 'rune_holybullet': 'favor', 'rune_holylaser': 'leave',
                          'rune_holycollapse': 'leave', 'rune_burst': 'ban'})

    def test_wall_before_any_holy_rune(self):
        marks = AD.wall_marks(HolyCat(), [], ctx(), ['rune_holybash', 'rune_holylaser', 'rune_echo', 'rune_burst'])
        self.assertEqual({i: m['mark'] for i, m in marks.items()},
                         {'rune_holybash': 'leave', 'rune_holylaser': 'leave', 'rune_echo': 'leave', 'rune_burst': 'ban'})

    def test_wall_never_bans_what_helps_a_holy_build(self):    # a ban lasts the run: Echo and Giant feed holy runes
        marks = AD.wall_marks(HolyCat(), BASH, ctx(), ['rune_echo', 'rune_shadow', 'rune_giant', 'rune_burst'])
        self.assertEqual({i: m['mark'] for i, m in marks.items()},
                         {'rune_echo': 'leave', 'rune_shadow': 'leave', 'rune_giant': 'leave', 'rune_burst': 'ban'})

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

    def test_cups_without_a_helping_gem(self):
        self.assertIsNone(AD.pick_gem(self.cat, BASH, ctx(), ['gem_regen', 'gem_reload']))

    def test_hand_over_the_cheapest_gem(self):
        ids = BASH + ['gem_armor'] * 3 + ['gem_regen'] * 3
        self.assertEqual(AD.gems_to_hand_over(self.cat, ids, ctx(), 3), 'gem_regen')

    def test_hand_over_a_pile_big_enough(self):
        ids = BASH + ['gem_armor'] * 3 + ['gem_regen'] * 1
        self.assertEqual(AD.gems_to_hand_over(self.cat, ids, ctx(), 3), 'gem_armor')

    def test_no_gems_to_hand_over(self):
        self.assertIsNone(AD.gems_to_hand_over(self.cat, BASH, ctx(), 3))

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
