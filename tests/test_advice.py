"""Decisions from build value (tools/advice.py): gates, rune rerolls, bans, the shop, gems. No game data needed."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advice as AD  # noqa: E402
import archetypes as A  # noqa: E402
from test_archetypes import RUNES, Cat, ctx  # noqa: E402

HOLY = ['rune_holybash']                      # a permanent Holy Bash: the Holy build is committed
GEAR = ['trinket_hppermark', 'trinket_hppermarksmall', 'trinket_holycdmaxhp', 'trinket_holycdweight']   # Holy trinkets


def holy():
    return ctx(2, permanent=HOLY)


class Shop(Cat):
    """The archetype test catalog plus shop items: (price, currency) per id."""
    PRICES = {'trinket_hppermark': 1750, 'trinket_hppermarksmall': 1000, 'trinket_holycdmaxhp': 2250,
              'trinket_holycdweight': 2500, 't_femurs': 1750, 't_scepter': 2250, 't_die': 2000,
              'rune_holycollapse': 1500}

    def __init__(self, fillers=0):
        super().__init__()
        for i in list(self.PRICES) + ['t_filler%d' % n for n in range(fillers)]:
            it = self.items.setdefault(i, dict(id=i, typeName='trinket', bonuses=[], unlockable=False, rare=False,
                                               requirementName=None))
            it.update(price=self.PRICES.get(i, 2000), currencyName='gold')
        self.items['trinket_holycdmaxhp']['bonuses'] = [dict(type='holyCooldown', amount=60.0),       # True Nail
                                                        dict(type='healthMultiplier', amount=-30.0)]


def plan(shelf, pool, dice, gold=7560, cat=None, ids=HOLY, k=3, marks=0):
    return AD.shop_plan(cat or Shop(), ids, dict(holy(), gold=gold, marks=marks), shelf, pool, k, dice)


class Gates(unittest.TestCase):
    def setUp(self):
        self.cat = Cat()
        for g in ('gem_regen',):
            self.cat.items[g] = dict(id=g, typeName='gem', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)

    def test_build_gem_wins_the_gate(self):
        rows = AD.gate_choice(self.cat, HOLY, holy(), ['gem_regen', 'gem_holy'])
        self.assertEqual(rows[0]['id'], 'gem_holy')
        self.assertEqual(rows[0]['why'], 'feeds your Holy build')

    def test_damage_beats_regen_in_a_holy_build(self):
        """Screenshot: a Holy run was told to take Regen over Damage. Damage is wanted by every build."""
        rows = AD.gate_choice(self.cat, HOLY, holy(), ['gem_regen', 'gem_damage'])
        self.assertEqual(rows[0]['id'], 'gem_damage')
        self.assertIsNotNone(rows[0]['value'])

    def test_without_a_build_gems_get_no_advice(self):
        self.assertIsNone(AD.gate_choice(self.cat, [], ctx(0), ['gem_regen', 'gem_holy'])[0]['value'])

    def test_rune_gate_takes_the_core_rune(self):
        rows = AD.gate_choice(self.cat, HOLY, holy(), ['rune_strength', 'rune_holycollapse'])
        self.assertEqual(rows[0]['id'], 'rune_holycollapse')
        self.assertEqual(rows[0]['archetype'], 'holy')

    def test_a_tie_gets_no_pick(self):
        """Two runes worth the same to the build (both off-build, or no build yet): a check mark would be a coin flip."""
        open_ = AD.gate_choice(self.cat, [], ctx(0), ['rune_burst', 'rune_onde'])[0]
        self.assertEqual((open_['pick'], open_['either']), (False, 'neither shapes your build yet'))
        off = AD.gate_choice(self.cat, HOLY, holy(), ['rune_burst', 'rune_onde'])[0]
        self.assertEqual((off['pick'], off['either']), (False, 'both work against your build'))

    def test_lesser_evil_is_still_a_pick(self):
        self.cat.items['rune_hystery'] = dict(id='rune_hystery', typeName='rune', bonuses=[], unlockable=False,
                                              rare=False, requirementName=None)
        rows = AD.gate_choice(self.cat, HOLY, holy(), ['rune_hystery', 'rune_strength'])
        self.assertEqual((rows[0]['id'], rows[0]['pick']), ('rune_strength', True))

    def test_a_neutral_item_beats_a_rune_against_the_build(self):
        """Hystery (against any build) next to a gem the build does not use: the gem is the pick, to avoid Hystery."""
        self.cat.items['rune_hystery'] = dict(id='rune_hystery', typeName='rune', bonuses=[], unlockable=False,
                                              rare=False, requirementName=None)
        rows = AD.gate_choice(self.cat, HOLY, holy(), ['rune_hystery', 'gem_regen'])
        self.assertEqual((rows[0]['id'], rows[0]['pick']), ('gem_regen', True))
        self.assertTrue(rows[0]['why'].startswith('avoid Hystery: cuts max HP'), rows[0]['why'])
        self.assertEqual(rows[0]['short'], 'Avoid Hystery')

    def test_two_support_runes_are_ranked_by_the_support_list(self):
        """In game (0.9005): Lightning vs Holy Bullet for a Holy build said 'Either is fine' (both 40). Holy Bullet
        only works in a Holy build and comes first in its support list, so it is the pick."""
        rows = AD.gate_choice(self.cat, HOLY, holy(), ['rune_lightning', 'rune_holybullet'])
        self.assertEqual((rows[0]['id'], rows[0]['pick'], rows[0]['short']), ('rune_holybullet', True, 'Core'))

    def test_a_clear_winner_is_a_pick(self):
        self.assertTrue(AD.gate_choice(self.cat, HOLY, holy(), ['gem_regen', 'gem_holy'])[0]['pick'])

    def test_unknown_id_on_a_gate_has_no_value(self):
        rows = AD.gate_choice(self.cat, HOLY, holy(), ['gem_from_an_update', 'gem_regen'])
        self.assertEqual([r['value'] for r in rows], [None, None])


class GateReroll(unittest.TestCase):
    """A reroll draws a fresh pair from the rune pool; advised when that beats the better rune here."""
    def setUp(self):
        self.cat = Cat()

    def test_two_off_build_runes_with_dice_say_reroll(self):
        info = AD.gate_reroll(self.cat, HOLY, holy(), ['rune_burst', 'rune_onde'], 3)
        self.assertTrue(info['reroll'])
        self.assertEqual(info['why'], 'both runes work against your build')
        self.assertEqual(info['hope'][:2], ['Holybash', 'Holycollapse'])   # a fresh gate: the build's core runes first

    def test_a_core_rune_on_the_gate_is_taken(self):
        self.assertFalse(AD.gate_reroll(self.cat, HOLY, holy(), ['rune_holycollapse', 'rune_onde'], 3)['reroll'])

    def test_goliath_on_the_gate_is_taken_not_rerolled(self):
        self.cat.items['rune_giant'] = dict(id='rune_giant', typeName='rune', bonuses=[], unlockable=False,
                                            rare=False, requirementName=None)
        for ids, c in ((HOLY, holy()), ([], ctx(0))):
            for dice in (1, 2, 3):
                info = AD.gate_reroll(self.cat, ids, c, ['rune_giant', 'rune_onde'], dice)
                self.assertFalse(info['reroll'], (ids, dice))
                self.assertEqual(info['best']['id'], 'rune_giant')

    def test_fewer_dice_need_a_bigger_gain(self):
        three = AD.gate_reroll(self.cat, HOLY, holy(), ['rune_burst', 'rune_onde'], 3)
        one = AD.gate_reroll(self.cat, HOLY, holy(), ['rune_burst', 'rune_onde'], 1)
        self.assertEqual((one['margin'], three['margin']), (35, 12))

    def test_hope_names_only_runes_that_help(self):
        """Off-build runes all tie at the same negative value: none of them is something to hope for."""
        for r in list(self.cat.items):
            if r.startswith('rune_') and r not in ('rune_holycollapse', 'rune_burst', 'rune_onde', 'rune_destroyer'):
                del self.cat.items[r]
        info = AD.gate_reroll(self.cat, HOLY, holy(), ['rune_burst', 'rune_onde'], 3)
        self.assertEqual(info['hope'], ['Holycollapse'])

    def test_no_dice_or_no_rune_gate_gives_nothing(self):
        self.assertIsNone(AD.gate_reroll(self.cat, [], ctx(0), ['rune_burst', 'rune_onde'], 0))
        self.assertIsNone(AD.gate_reroll(self.cat, [], ctx(0), ['rune_strength', 'gem_armor'], 3))


class RunePool(unittest.TestCase):
    def test_a_holy_extra_without_a_holy_effect_does_not_open_holy_runes(self):
        """Player.HasHoly() needs a holy effect (catalog.HOLY_ON); holy cooldown alone does nothing."""
        cat = Cat()
        cat.items['rune_holyfervor']['requirementName'] = 'holy'
        cat.items['trinket_cd'] = dict(id='trinket_cd', typeName='trinket', bonuses=[dict(type='holyCooldown', amount=20)])
        cat.items['trinket_bash'] = dict(id='trinket_bash', typeName='trinket', bonuses=[dict(type='holyBashAmount', amount=1)])
        self.assertNotIn('rune_holyfervor', AD.rune_pool(cat, ['trinket_cd']))
        self.assertIn('rune_holyfervor', AD.rune_pool(cat, ['trinket_bash']))


class Bans(unittest.TestCase):
    def test_ban_targets_a_diluting_rune(self):
        adv, _ = AD.ban_advice(Cat(), HOLY, ctx(1, permanent=HOLY), candidates=['rune_holybash', 'rune_strength'])
        gain = {r['id']: r['ban_gain'] for r in adv}
        self.assertGreater(gain['rune_strength'], gain['rune_holybash'])
        self.assertLessEqual(gain['rune_holybash'], 0)        # banning your own core never helps

    def test_rune_plan_ranks_the_whole_pool(self):
        rows = AD.rune_plan(Cat(), HOLY, ctx(1, permanent=HOLY), pool=RUNES)
        self.assertIn(rows[0]['id'], ('rune_holybash', 'rune_holycollapse'))     # a committed build: its core runes lead
        self.assertIn('stacks your Holy build', rows[0]['why'])
        ids = [r['id'] for r in rows]
        self.assertLess(ids.index('rune_echo'), ids.index('rune_pierce'))        # then the top runes, over the rest


class ShopPlan(unittest.TestCase):
    """Buy the build gear on the shelf; with dice, reroll to hunt the gear still in the shop's pool."""
    POOL = ['t_femurs', 't_scepter', 't_die', 'trinket_hppermark', 'trinket_holycdmaxhp', 'trinket_holycdweight']

    def test_buys_only_build_gear(self):
        r = plan(['t_femurs', 'trinket_hppermark'], [], 0)
        self.assertEqual([b['id'] for b in r['buys']], ['trinket_hppermark'])
        self.assertEqual(r['buys'][0]['build'], 'Holy')
        self.assertFalse(r['reroll'])

    def test_no_gear_and_no_dice_buys_nothing(self):
        r = plan(['t_femurs', 't_die'], self.POOL, 0)
        self.assertEqual((r['buys'], r['reroll']), ([], False))

    def test_hunts_gear_with_dice(self):
        r = plan(['t_femurs', 't_scepter', 't_die'], self.POOL, 2)
        self.assertTrue(r['reroll'])
        self.assertEqual(r['hunt'], 'Holy')
        self.assertGreaterEqual(r['p_hunt'], 0.35)
        self.assertEqual(len(r['hope']), 2)

    def test_buys_gear_then_rerolls_for_more(self):
        r = plan(['trinket_hppermark', 't_femurs'], self.POOL, 2, gold=6000)
        self.assertEqual([b['id'] for b in r['buys']], ['trinket_hppermark'])
        self.assertTrue(r['reroll'])

    def test_no_reroll_when_the_gear_is_unaffordable_after_buying(self):
        r = plan(['trinket_hppermark', 't_femurs'], self.POOL, 2, gold=2000)
        self.assertEqual([b['id'] for b in r['buys']], ['trinket_hppermark'])
        self.assertFalse(r['reroll'])

    def test_low_odds_keep_the_die(self):
        pool = ['t_filler%d' % n for n in range(20)] + ['trinket_hppermarksmall']
        r = plan(['t_femurs'], pool, 1, cat=Shop(fillers=20), gold=1500)
        self.assertFalse(r['reroll'])
        self.assertLess(r['p_hunt'], 0.35)

    def test_a_rich_purse_rolls_whatever_the_odds(self):
        """The screenshot: 7860 gold, 'Leave.' With 2000 gold or more banked and two dice, roll."""
        pool = ['t_filler%d' % n for n in range(20)] + ['trinket_hppermarksmall']
        r = plan(['t_femurs'], pool, 2, cat=Shop(fillers=20), gold=7860)
        self.assertLess(r['p_hunt'], 0.35)
        self.assertTrue(r['reroll'])
        self.assertIn('7860 gold banked', r['why'])

    def test_one_die_is_not_rolled_on_gold_alone(self):
        """One die is the last roll: with 7860 gold it rolls only on the odds (build_chance), not whatever they are."""
        pool = ['t_filler%d' % n for n in range(20)] + ['trinket_holycdmaxhp']
        r = plan(['t_femurs'], pool, 1, cat=Shop(fillers=20), gold=7860)
        self.assertLess(r['p_hunt'], 0.35)
        self.assertFalse(r['reroll'])

    def test_rich_counts_the_gold_left_after_buying(self):
        pool = ['t_filler%d' % n for n in range(20)] + ['trinket_hppermarksmall']
        r = plan(['trinket_hppermark'], pool, 1, cat=Shop(fillers=20), gold=3000)     # 1750 spent: 1250 left
        self.assertFalse(r['reroll'])

    def test_rich_with_an_unread_pool_rolls_blind(self):
        r = plan(['t_femurs'], [], 2, gold=5000)
        self.assertTrue(r['reroll'])
        self.assertFalse(plan(['t_femurs'], [], 0, gold=5000)['reroll'])          # no die, no roll
        self.assertFalse(plan(['t_femurs'], [], 1, gold=5000)['reroll'])          # one die: not blind

    def test_rich_but_no_build_gear_in_the_pool_keeps_the_die(self):
        r = plan(['t_femurs'], ['t_scepter', 't_die', 't_filler0'], 1, cat=Shop(fillers=1), gold=9000)
        self.assertFalse(r['reroll'])

    def test_open_build_with_a_rich_purse_rolls_even_when_the_pool_holds_no_gear(self):
        """The screenshot: Open, 5719 gold, 3 dice, 'No build gear.' With no build chosen, gear has no build value,
        so the rich rule rolls (the pool check only holds once a build is chosen)."""
        pool = ['t_filler%d' % n for n in range(20)]
        r = AD.shop_plan(Shop(fillers=20), [], dict(ctx(1), gold=5719, marks=0), ['t_femurs'], pool, 3, 3)
        self.assertTrue(r['reroll'])
        self.assertIn('no build chosen yet', r['why'])
        self.assertNotIn('%d', r['why'])

    def test_open_build_without_much_gold_keeps_the_dice(self):
        pool = ['t_filler%d' % n for n in range(20)]
        r = AD.shop_plan(Shop(fillers=20), [], dict(ctx(1), gold=1500, marks=0), ['t_femurs'], pool, 3, 3)
        self.assertFalse(r['reroll'])

    def test_unaffordable_gear_is_not_bought(self):
        self.assertEqual(plan(['trinket_holycdweight'], [], 0, gold=1000)['buys'], [])

    def test_a_core_rune_on_the_shelf_is_bought(self):
        r = plan(['rune_holycollapse', 't_die'], [], 0)
        self.assertEqual([b['id'] for b in r['buys']], ['rune_holycollapse'])

    def test_best_value_first_while_the_purse_pays(self):
        r = plan(['trinket_hppermark', 'rune_holycollapse'], [], 0, gold=2000)
        self.assertEqual([b['id'] for b in r['buys']], ['rune_holycollapse'])     # 97 beats gear 50; 1500 of 2000

    def test_owned_gear_in_the_pool_is_not_hunted(self):
        ids = HOLY + ['trinket_holycdmaxhp', 'trinket_holycdweight', 'trinket_hppermark']
        r = plan(['t_femurs', 't_scepter', 't_die'], self.POOL, 2, ids=ids)
        self.assertFalse(r['reroll'])

    def test_an_unknown_shelf_item_is_left_alone(self):
        r = plan(['trinket_from_an_update', 'trinket_hppermark'], [], 0)
        self.assertEqual([b['id'] for b in r['buys']], ['trinket_hppermark'])

    def test_no_build_buys_nothing(self):
        r = plan(['trinket_hppermark', 't_die'], self.POOL, 2, ids=[])
        self.assertEqual(r['buys'], [])                                       # gear has no value with no build
        self.assertTrue(r['reroll'])                                          # rich (7560 gold): roll for a build's gear
        self.assertFalse(plan(['trinket_hppermark', 't_die'], self.POOL, 2, ids=[], gold=1500)['reroll'])

    def test_the_harp_is_holy_gear_to_buy_before_any_roll(self):
        """The screenshot: a Holy build, 4730 gold, one die, the Harp (+200% regen during holy) on the shelf for 2750.
        The Harp is Holy gear, so it is bought, and with a shelf item to buy the blind roll waits."""
        cat = Shop()
        cat.items['trinket_holyregen'] = dict(id='trinket_holyregen', typeName='trinket', bonuses=[], unlockable=False,
                                              rare=False, requirementName=None, price=2750, currencyName='gold')
        r = plan(['trinket_holyregen'], [], 1, cat=cat, gold=4730)
        self.assertEqual([b['id'] for b in r['buys']], ['trinket_holyregen'])
        self.assertFalse(r['reroll'])

    def test_venetian_scales_is_bought_before_a_one_die_roll(self):
        """The screenshot: Venetian Scales (3300 gold, +10 armor per 1000 gold) on a Holy shelf, 11082 gold, one die."""
        cat = Shop()
        cat.items['trinket_goldtoarmor'] = dict(id='trinket_goldtoarmor', typeName='trinket',
                                                bonuses=[{'type': 'goldToArmor', 'amount': 10.0}], unlockable=False,
                                                rare=False, requirementName=None, price=3300, currencyName='gold')
        r = plan(['trinket_goldtoarmor'], ['t_filler0'], 1, cat=cat, gold=11082)
        self.assertEqual([b['id'] for b in r['buys']], ['trinket_goldtoarmor'])
        self.assertFalse(r['reroll'])

    def test_a_one_item_shop_plans_one_buy(self):
        """The screenshot: a shop that sells one item per visit (onlyOneChoice) planned Iron Nail and Wooden Nail;
        after the Iron Nail the plaque still said 'Buy Wooden Nail'. Only the best buy is planned there."""
        cat = Shop()
        for i, b in (('trinket_ironnail', 'armorMultiplier'), ('trinket_woodennail', 'regenMultiplier')):
            cat.items[i] = dict(id=i, typeName='trinket', bonuses=[{'type': b, 'amount': 20.0}], unlockable=False,
                                rare=False, requirementName=None, price=1000, currencyName='gold')
        shelf = ['trinket_ironnail', 'trinket_woodennail']
        self.assertEqual(len(plan(shelf, [], 0, cat=cat, gold=7130)['buys']), 2)
        r = AD.shop_plan(cat, HOLY, dict(holy(), gold=7130, marks=0), shelf, [], 3, 0, only_one=True)
        self.assertEqual(len(r['buys']), 1)


class Gems(unittest.TestCase):
    """Gems handed to a vendor: never the build's own while others cover it, then the biggest pile."""
    def setUp(self):
        self.cat = Cat()
        for g in ('gem_regen', 'gem_reload'):
            self.cat.items[g] = dict(id=g, typeName='gem', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)

    def test_holy_build_keeps_its_holy_gems(self):
        ids = HOLY + ['gem_holy'] * 20 + ['gem_regen'] * 6 + ['gem_reload'] * 5
        self.assertEqual(AD.gems_to_hand_over(self.cat, ids, holy(), 5), 'gem_regen')

    def test_biggest_pile_that_covers_the_count(self):
        ids = HOLY + ['gem_regen'] * 4 + ['gem_reload'] * 5
        self.assertEqual(AD.gems_to_hand_over(self.cat, ids, holy(), 5), 'gem_reload')

    def test_a_build_gem_that_covers_the_count_beats_a_spare_that_does_not(self):
        """20 Holy and 3 Regen, the vendor wants 5: 'Hand over 5 Regen' cannot be paid (the plan is frozen per shop)."""
        ids = HOLY + ['gem_holy'] * 20 + ['gem_regen'] * 3
        self.assertEqual(AD.gems_to_hand_over(self.cat, ids, holy(), 5), 'gem_holy')

    def test_only_build_gems_left_gives_the_last_in_the_list(self):
        ids = HOLY + ['gem_holy'] * 9 + ['gem_armor'] * 6
        self.assertEqual(AD.gems_to_hand_over(self.cat, ids, holy(), 5), 'gem_armor')

    def test_armor_goes_before_a_bigger_pile_of_other_spares(self):
        ids = ['gem_armor'] * 5 + ['gem_damage'] * 12 + ['gem_holy'] * 9      # no build runes: Holy keeps Armor, this does not
        self.assertEqual(AD.gems_to_hand_over(self.cat, ids, ctx(0), 5), 'gem_armor')

    def test_no_gems_no_advice(self):
        self.assertIsNone(AD.gems_to_hand_over(self.cat, HOLY, holy(), 5))

    def test_without_a_build_any_gem_goes(self):
        self.assertEqual(AD.gems_to_hand_over(self.cat, ['gem_holy'] * 13 + ['gem_regen'] * 6, ctx(0), 5),
                         'gem_holy')

    def test_cups_star_only_a_build_gem(self):
        self.assertEqual(AD.pick_gem(self.cat, HOLY, holy(), ['gem_regen', 'gem_armor', 'gem_holy']), 'gem_holy')
        self.assertEqual(AD.pick_gem(self.cat, HOLY, holy(), ['gem_regen', 'gem_reload']), 'gem_reload')   # damage: every build


class Turks(unittest.TestCase):
    """The Turks deal: build gear for gems you can spare."""
    def setUp(self):
        self.cat = Shop()
        self.cat.items['gem_regen'] = dict(id='gem_regen', typeName='gem', bonuses=[], unlockable=False, rare=False,
                                           requirementName=None)

    def test_gear_for_spare_gems_is_a_deal(self):
        d = AD.turks_deal(self.cat, HOLY + ['gem_regen'] * 5, holy(), ['t_die', 'trinket_hppermark'], 'gem_regen', 5)
        self.assertEqual((d['pick']['id'], d['ok']), ('trinket_hppermark', True))

    def test_build_gems_are_not_worth_paying(self):
        d = AD.turks_deal(self.cat, HOLY + ['gem_holy'] * 5, holy(), ['trinket_hppermark'], 'gem_holy', 5)
        self.assertFalse(d['ok'])

    def test_a_rune_against_the_build_is_never_starred(self):
        self.cat.items['rune_hystery'] = dict(id='rune_hystery', typeName='rune', bonuses=[], unlockable=False,
                                              rare=False, requirementName=None)
        self.assertIsNone(AD.turks_deal(self.cat, HOLY + ['gem_regen'] * 5, holy(), ['rune_hystery', 't_die'],
                                        'gem_regen', 5))
        self.assertIsNone(AD.turks_deal(self.cat, ['gem_regen'] * 5, ctx(0), ['rune_burst'], 'gem_regen', 5))

    def test_no_gear_or_too_few_gems_says_nothing(self):
        self.assertIsNone(AD.turks_deal(self.cat, HOLY + ['gem_regen'] * 5, holy(), ['t_die'], 'gem_regen', 5))
        self.assertIsNone(AD.turks_deal(self.cat, HOLY + ['gem_regen'] * 2, holy(), ['trinket_hppermark'],
                                        'gem_regen', 5))


class PickAlternative(unittest.TestCase):
    """The permanent pick names a second build's core rune when it is about as good as the best."""

    def setUp(self):
        self.cat = Cat()

    def test_open_run_after_floor_one_names_holy_and_status(self):
        rows = A.rank_runes(self.cat, [], ctx(0), ['rune_holybullet', 'rune_plague', 'rune_onde'], next_floor=True)
        alt = AD.pick_alternative(rows)
        self.assertEqual((rows[0]['id'], alt and alt['id']), ('rune_holybullet', 'rune_plague'))

    def test_a_committed_build_names_one(self):
        rows = A.rank_runes(self.cat, HOLY, ctx(1, permanent=HOLY), ['rune_holybullet', 'rune_plague'],
                            next_floor=True)
        self.assertIsNone(AD.pick_alternative(rows))

    def test_same_build_is_not_an_alternative(self):
        rows = A.rank_runes(self.cat, [], ctx(0), ['rune_holybullet', 'rune_holybash', 'rune_onde'], next_floor=True)
        self.assertIsNone(AD.pick_alternative(rows))

class ShortPurse(unittest.TestCase):
    """In game (0.9009), Holy, 2322 gold and one die: the shelf held the Harp (2750) and the Bash Gem (2500) and the
    shop said 'Reroll'. Real build gear up to 1000 gold short (shop.sell_reach) is suggested anyway with a note that
    the player can sell teeth and gems: the Bash Gem (it upgrades the Holy Bash you own) before the Harp, and with
    2000 gold or less there is never a reroll."""

    def setUp(self):
        self.cat = Shop()
        harp = dict(id='t_harp', typeName='trinket', bonuses=[], unlockable=False, rare=False, requirementName=None,
                    price=2750, currencyName='gold')
        self.cat.items['t_harp'] = harp
        self.cat.items['trinket_extensionholybash'] = dict(harp, id='trinket_extensionholybash', price=2500,
                                                           associatedRune='rune_holybash')
        A.strategies()['holy'].trinkets.append('t_harp')
        self.addCleanup(A.strategies()['holy'].trinkets.remove, 't_harp')

    def plan(self, gold, dice=1, shelf=('t_harp', 'trinket_extensionholybash')):
        return AD.shop_plan(self.cat, HOLY, dict(holy(), gold=gold, marks=0), list(shelf), [], 4, dice)

    def test_build_gear_a_little_out_of_reach_is_suggested_with_a_sell_note(self):
        p = self.plan(2322)
        self.assertEqual([(r['id'], r['sell']) for r in p['buys']], [('trinket_extensionholybash', True)])
        self.assertFalse(p['reroll'])
        self.assertIn('sell teeth and gems', p['why'])

    def test_at_most_1000_gold_short(self):
        self.assertEqual([r['id'] for r in self.plan(1500)['buys']], ['trinket_extensionholybash'])   # 1000 short
        self.assertEqual(self.plan(1499)['buys'], [])                                                 # 1001 short

    def test_affordable_gear_needs_no_selling(self):
        p = self.plan(6000)
        self.assertEqual([(r['id'], r['sell']) for r in p['buys']],
                         [('trinket_extensionholybash', False), ('t_harp', False)])
        self.assertNotIn('sell', p['why'])

    def test_only_real_build_gear_is_worth_selling_for(self):
        shop = A.config().setdefault('shop', {})
        old = shop.get('sell_min')
        shop['sell_min'] = 70                     # above the Bash Gem's 60: nothing is worth selling for
        self.addCleanup(lambda: shop.update(sell_min=old) if old is not None else shop.pop('sell_min'))
        self.assertEqual(self.plan(2322)['buys'], [])

    def test_no_reroll_at_2000_gold_or_less(self):
        for gold in (122, 2000):
            p = self.plan(gold, dice=3, shelf=('t_filler',))
            self.assertFalse(p['reroll'], gold)
            self.assertIn('no reroll', p['why'])


class Nails(unittest.TestCase):
    """No nails unless vital to the build: an item that costs max HP is gear only when its bonus names the build
    (the True Nail's holy cooldown for Holy, the Bloody Nail's bloodlust stacks for Blood), never by armor alone."""

    def setUp(self):
        self.cat = Shop()
        nail = lambda i, t, a, hp: dict(id=i, typeName='trinket', unlockable=False, rare=False,  # noqa: E731
                                        requirementName=None, bonuses=[dict(type=t, amount=a),
                                                                       dict(type='healthMultiplier', amount=hp)])
        self.cat.items['t_iron'] = nail('t_iron', 'armorMultiplier', 50.0, -20.0)
        self.cat.items['t_bloody'] = nail('t_bloody', 'bloodlustMaxStacks', 1.0, -10.0)

    def test_the_nail_that_names_the_build(self):
        S = A.strategies()
        self.assertTrue(S['holy'].is_gear(self.cat, 'trinket_holycdmaxhp'))
        self.assertTrue(S['blood'].is_gear(self.cat, 't_bloody'))
        self.assertFalse(S['holy'].is_gear(self.cat, 't_iron'))
        self.assertFalse(S['holy'].is_gear(self.cat, 't_bloody'))


class DamageShopFromLevelTwo(unittest.TestCase):
    """Screenshot, level 2, Holy Laser (the Laser build), 4491 gold, 2 dice: the Hand of Saint Maurice (armor 30, damage
    +5%) for 1750 was not on the plan. Damage leads from level 2: buy it, then roll with what is left."""

    def setUp(self):
        self.cat = Shop(fillers=6)
        self.cat.items['t_hand'] = dict(id='t_hand', typeName='trinket', unlockable=False, rare=False,
                                        requirementName=None, price=1750, currencyName='gold',
                                        bonuses=[dict(type='armor', amount=30.0), dict(type='damageMultiplier', amount=5.0)])
        self.cat.items['t_dmg'] = dict(self.cat.items['t_filler0'], id='t_dmg', price=2000,
                                       bonuses=[dict(type='baseDamage', amount=9.0)])

    def plan(self, pool, dice=2, gold=4491):
        return AD.shop_plan(self.cat, ['rune_holylaser'], dict(ctx(1), gold=gold), ['t_hand'], pool, 3, dice)

    def test_it_buys_the_damage_item_then_rolls(self):
        r = self.plan(['t_dmg'] + ['t_filler%d' % n for n in range(6)])
        self.assertEqual([b['id'] for b in r['buys']], ['t_hand'])
        self.assertTrue(r['reroll'])
        self.assertIn('Damage', r['why'])                                  # 2741 gold is still rich, with two dice

    def test_a_poor_purse_buys_and_keeps_the_dice(self):
        r = self.plan(["t_dmg"] + ["t_filler%d" % n for n in range(6)], gold=2600)       # 850 left after the Hand
        self.assertEqual([b['id'] for b in r['buys']], ['t_hand'])
        self.assertFalse(r['reroll'])

    def test_level_one_says_nothing_about_it(self):
        r = AD.shop_plan(self.cat, ['rune_plague'], dict(ctx(0), gold=4491), ['t_dmg'], [], 3, 2)
        self.assertEqual(r['buys'], [])

