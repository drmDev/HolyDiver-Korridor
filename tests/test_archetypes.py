"""Build advice by archetype (tools/archetypes.py, config/archetypes.json): rune fit and build value. No game data
needed."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import archetypes as A  # noqa: E402
import builder as B  # noqa: E402

RUNES = ['rune_holybash', 'rune_destroyer', 'rune_strength', 'rune_portals', 'rune_shadow', 'rune_plague',
         'rune_pierce', 'rune_focus', 'rune_holycollapse', 'rune_aura', 'rune_lightning', 'rune_sidecannons',
         'rune_holylaser', 'rune_echo', 'rune_onde', 'rune_silverbullet', 'rune_holyfervor', 'rune_holybullet']


class Cat:
    def __init__(self):
        self.items = {r: dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False, requirementName=None)
                      for r in RUNES}
        for t in ('trinket_weightdamage', 'trinket_hppermark'):
            self.items[t] = dict(id=t, typeName='trinket', bonuses=[], unlockable=False, rare=False,
                                 requirementName=None)
        for g in ('gem_armor', 'gem_holy', 'gem_damage'):
            self.items[g] = dict(id=g, typeName='gem', bonuses=[], unlockable=False, rare=False, requirementName=None)

    def name(self, iid):
        return iid.replace('rune_', '').title()


def stats(deltas):
    return {i: dict(id=i, name=i, delta=d) for i, d in deltas.items()}


def ctx(stage=0, permanent=()):
    return dict(stage=stage, gold=0, marks=0, permanent=frozenset(permanent))


class Ranking(unittest.TestCase):
    def setUp(self):
        self.cat = Cat()

    def rank(self, ids, c, options, next_floor=False):
        return A.rank_runes(self.cat, ids, c, list(options), next_floor=next_floor)

    def test_early_holy_bash_is_a_pivot_and_beats_a_bare_destroyer(self):
        rows = self.rank([], ctx(0), {'rune_holybash': 40, 'rune_destroyer': 150})
        self.assertEqual(rows[0]['id'], 'rune_holybash')
        self.assertIn('pivot into Holy', rows[0]['why'])
        self.assertIn('weight artifact', rows[1]['why'])

    def test_destroyer_with_a_weight_artifact_is_a_real_pivot(self):
        rows = self.rank(['trinket_weightdamage'], ctx(0), {'rune_holybash': 40, 'rune_destroyer': 150})
        self.assertEqual(rows[0]['id'], 'rune_destroyer')
        self.assertIn('Heavy weapons', rows[0]['why'])

    def test_committed_build_stacks_its_core(self):
        build = ['rune_holybash', 'gem_armor']
        rows = self.rank(build, ctx(2, permanent=['rune_holybash']), {'rune_holybash': 30, 'rune_strength': 110})
        self.assertEqual(rows[0]['id'], 'rune_holybash')
        self.assertIn('stacks your Holy build', rows[0]['why'])
        self.assertIn('off-build', rows[1]['why'])

    def test_holy_cooldown_engine_takes_holy_runes_over_a_flexible_pick(self):
        # in game (0.9001): a committed Holy cooldown engine was told Silver Bullet over Holy Fervor (+300% fire rate
        # while fervor is up, which the engine keeps up) because Holy Fervor counted as off-build
        build = ['rune_holycollapse', 'gem_armor']
        c = ctx(4, permanent=['rune_holycollapse'])
        for holy in ('rune_holyfervor', 'rune_holybullet'):
            rows = self.rank(build, c, {'rune_silverbullet': 4, holy: 22})
            self.assertEqual(rows[0]['id'], holy)
            self.assertIn('supports your Holy build', rows[0]['why'])

    def test_extension_of_an_owned_rune_is_build_gear_whatever_leads(self):
        # in game (0.9001): Holy cooldown engine leading, Holy Bash owned (permanent): the Bash Gem (Holy Bash
        # extension) was not build gear, so the shop hunted other gear and skipped it
        self.cat.items['trinket_extensionholybash'] = dict(id='trinket_extensionholybash', typeName='trinket',
                                                           bonuses=[], associatedRune='rune_holybash')
        self.cat.items['trinket_extensionplague'] = dict(id='trinket_extensionplague', typeName='trinket',
                                                         bonuses=[], associatedRune='rune_plague')
        build = ['rune_holycollapse', 'rune_holycollapse', 'rune_holybash']
        self.assertEqual(A.build_archetype(self.cat, build, ctx(4, permanent=build), A.config()), 'holy')
        got = A.build_items(self.cat, build, ctx(4, permanent=build),
                            ['trinket_extensionholybash', 'trinket_extensionplague'])
        self.assertIn('trinket_extensionholybash', got)
        self.assertNotIn('trinket_extensionplague', got)                 # no Plague rune: not build gear

    def test_an_item_that_multiplies_the_builds_gem_is_build_gear(self):
        """Eye of Saint Foy (priests drop 2 Holy gems) with Holy Bash stacking: Holy gems are the build's gems, so
        the shop must not skip it for a reroll (seen in game: 'Reroll the shop' with the Eye on the shelf)."""
        for iid, btype in (('trinket_priestsgive2gemsholy', 'priestsGive2Gems_Holy'),
                           ('trinket_priestsgive2gemsdamage', 'priestsGive2Gems_Damage'),
                           ('trinket_holygembuff', 'holyGemBuff')):
            self.cat.items[iid] = dict(id=iid, typeName='trinket', unlockable=False, rare=False, requirementName=None,
                                       bonuses=[dict(type=btype, amount=1.0)], associatedRune=None)
        build = ['rune_holybash-permanent'.split('-')[0]]
        got = A.build_items(self.cat, build, ctx(1, permanent=build),
                            ['trinket_priestsgive2gemsholy', 'trinket_priestsgive2gemsdamage', 'trinket_holygembuff'])
        self.assertEqual(A.build_archetype(self.cat, build, ctx(1, permanent=build), A.config()), 'holy')
        self.assertIn('trinket_priestsgive2gemsholy', got)
        self.assertIn('trinket_holygembuff', got)
        self.assertNotIn('trinket_priestsgive2gemsdamage', got)          # damage gems are not this build's gems

    def test_portal_is_penalised_on_the_first_floor_only(self):
        early = self.rank([], ctx(0), {'rune_portals': 80, 'rune_focus': 30})
        self.assertEqual(early[0]['id'], 'rune_focus')
        self.assertIn('too early for Portal', early[1]['why'])
        later = self.rank([], ctx(2), {'rune_portals': 80, 'rune_focus': 30})
        self.assertEqual(later[0]['id'], 'rune_portals')

    def test_one_holy_build_takes_every_holy_core_rune(self):
        """Holy Bash stacking and the Holy cooldown engine are one Holy build: with a permanent Holy Bash, Holy
        Collapse stacks the build (core), above support and filler (seen in game: the wall favored Pierce and
        Lightning and left Holy Collapse)."""
        build = ['rune_holybash']
        rows = self.rank(build, ctx(1, permanent=build),
                         {'rune_pierce': 42, 'rune_lightning': 16, 'rune_holycollapse': 19, 'rune_holyfervor': 10})
        self.assertEqual(rows[0]['id'], 'rune_holycollapse')
        self.assertIn('stacks your Holy build (core)', rows[0]['why'])
        self.assertEqual(A.build_archetype(self.cat, ['rune_holycollapse'], ctx(1, permanent=['rune_holycollapse']),
                                           A.config()), 'holy')

    def test_shadow_alone_is_weak_and_strong_with_portal(self):
        alone = self.rank([], ctx(2), {'rune_shadow': 30, 'rune_pierce': 30})
        self.assertEqual(alone[0]['id'], 'rune_pierce')
        self.assertIn('weak without Portal', alone[1]['why'])
        with_portal = self.rank(['rune_portals'], ctx(2, permanent=['rune_portals']),
                                {'rune_shadow': 30, 'rune_pierce': 30})
        self.assertEqual(with_portal[0]['id'], 'rune_shadow')

    def test_holy_collapse_without_boss_damage_is_flagged(self):
        rows = self.rank([], ctx(0), {'rune_holycollapse': 30})
        self.assertIn('barely hurts bosses', rows[0]['why'])

    def test_wave_heavy_build_is_pushed_toward_boss_damage(self):
        build = ['rune_plague', 'rune_sidecannons', 'rune_lightning']
        f, why, _ = A.fit(self.cat, build, ctx(1), 'rune_focus')
        self.assertIn('boss damage the build lacks', why)

    def test_floor_runes_do_not_count_for_the_next_floor(self):
        build = ['rune_holybash']                              # a gate rune: lost after the boss
        rows = self.rank(build, ctx(1), {'rune_holybash': 30, 'rune_strength': 30}, next_floor=True)
        self.assertNotIn('stacks your', rows[0]['why'])
        self.assertEqual(A.commitment(self.cat, A.persistent(self.cat, build, ctx(1)), ctx(1))[1], None)

    def test_onde_is_unassigned(self):
        f, why, key = A.fit(self.cat, [], ctx(0), 'rune_onde')
        self.assertEqual((f, key), (0.0, None))
        self.assertEqual(why, 'no build direction')

    def test_unproven_archetypes_are_left_out(self):
        names = {a['name'] for a in A.config()['archetypes'].values()}
        self.assertNotIn('Revenge stacking', names)
        self.assertFalse(any('Endgame' in n for n in names))

    def test_panel_text_follows_the_run(self):
        d = A.describe(self.cat, [], ctx(0))                                   # open: pivots that make sense now
        self.assertEqual((d['state'], d['name']), ('open', 'Open build'))
        pivot = dict((l, t) for l, t, _ in d['rows'])['Pivot']
        self.assertIn('Holybash', pivot)
        self.assertNotIn('Portals', pivot)                                     # too early on the first floor
        lean = A.describe(self.cat, ['rune_plague'], ctx(1))                   # one floor rune: leaning
        self.assertEqual(lean['state'], 'leaning')
        self.assertEqual(lean['rows'][0], ('Commit', 'Plague', False))
        d = A.describe(self.cat, ['rune_holybash'], ctx(1, permanent=['rune_holybash']))
        self.assertEqual((d['state'], d['name'], d['strength']), ('committed', 'Holy', 1))
        self.assertEqual(d['rows'], [('Seek', 'Holy Bash · Holy Collapse · Holy CDR · Armor', False),
                                     ('Risk', 'Off-build runes; Holy Collapse alone is weak on bosses', True)])

class GateReroll(unittest.TestCase):
    """B.gate_reroll: a reroll draws a fresh pair from the rune pool; advised when that beats the better rune here."""
    def setUp(self):
        self.cat = Cat()
        self.real = B.choose
        B.choose = lambda c, ids, cx, options: [dict(id=o, name=o, delta=20.0) for o in options]
        self.addCleanup(setattr, B, 'choose', self.real)
        self.real_pool = B.rune_pool
        B.rune_pool = lambda cat, ids, unlocked=(), banned=(): {r: 1.0 for r in RUNES if r not in banned}
        self.addCleanup(setattr, B, 'rune_pool', self.real_pool)

    def test_two_off_build_runes_with_dice_say_reroll(self):
        build = ['rune_holybash', 'gem_armor']
        info = B.gate_reroll(self.cat, build, ctx(2, permanent=['rune_holybash']), ['rune_strength', 'rune_onde'], 3)
        self.assertTrue(info['reroll'])
        self.assertEqual(info['why'], 'both runes work against your build')
        self.assertIn('Holybash', info['hope'])

    def test_a_core_rune_on_the_gate_is_taken(self):
        build = ['rune_holybash', 'gem_armor']
        info = B.gate_reroll(self.cat, build, ctx(2, permanent=['rune_holybash']), ['rune_holybash', 'rune_onde'], 3)
        self.assertFalse(info['reroll'])

    def test_fewer_dice_need_a_bigger_gain(self):
        build = ['rune_holybash', 'gem_armor']
        c = ctx(2, permanent=['rune_holybash'])
        three = B.gate_reroll(self.cat, build, c, ['rune_strength', 'rune_onde'], 3)
        one = B.gate_reroll(self.cat, build, c, ['rune_strength', 'rune_onde'], 1)
        self.assertGreater(one['margin'], three['margin'])

    def test_no_dice_or_no_rune_gate_gives_nothing(self):
        self.assertIsNone(B.gate_reroll(self.cat, [], ctx(0), ['rune_strength', 'rune_onde'], 0))
        self.assertIsNone(B.gate_reroll(self.cat, [], ctx(0), ['rune_strength', 'gem_armor'], 3))


class VendorGems(unittest.TestCase):
    """Gems handed to a vendor: the build's own gems last (archetype "gems"), near ties from the bigger pile."""
    def setUp(self):
        self.cat = Cat()
        for g in ('gem_holy', 'gem_regen', 'gem_reload'):
            self.cat.items[g] = dict(id=g, typeName='gem', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)
        worth = {'gem_holy': 1.0, 'gem_regen': 3.0, 'gem_reload': 3.1}     # score lost per gem given away
        real = (B.score, B.stat_change)
        B.score = lambda cat, ids, cx: (sum(worth.get(i, 0) for i in ids), None)
        B.stat_change = lambda *a, **k: ''
        self.addCleanup(lambda: (setattr(B, 'score', real[0]), setattr(B, 'stat_change', real[1])))

    def test_holy_bash_build_keeps_its_holy_gems(self):
        ids = ['rune_holybash'] + ['gem_holy'] * 13 + ['gem_regen'] * 14 + ['gem_reload'] * 5
        c = ctx(2, permanent=['rune_holybash'])
        self.assertEqual(A.build_gems(self.cat, ids, c), {'gem_holy', 'gem_armor'})
        rows = B.gem_to_give(self.cat, ids, c, amount=5)
        self.assertEqual(rows[-1]['id'], 'gem_holy')
        self.assertTrue(rows[-1]['protected'])

    def test_near_tie_gives_from_the_bigger_pile(self):
        ids = ['rune_holybash'] + ['gem_holy'] * 13 + ['gem_regen'] * 14 + ['gem_reload'] * 5
        rows = B.gem_to_give(self.cat, ids, ctx(2, permanent=['rune_holybash']), amount=5)
        self.assertEqual(rows[0]['id'], 'gem_regen')                  # 3.0 vs 3.1: tie, 14 held vs 5

    def test_without_a_build_holy_gems_are_not_protected(self):
        ids = ['gem_holy'] * 13 + ['gem_regen'] * 14
        self.assertEqual(B.gem_to_give(self.cat, ids, ctx(0), amount=5)[0]['id'], 'gem_holy')


class RiskyRunes(unittest.TestCase):
    """Hystery and Passion cut max HP by 30%: they always count against the build."""
    def setUp(self):
        self.cat = Cat()
        for r in ('rune_hystery', 'rune_passion'):
            self.cat.items[r] = dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)

    def test_risky_rune_always_counts_against(self):
        for rune in ('rune_hystery', 'rune_passion'):
            f, why, _ = A.fit(self.cat, ['gem_armor'] * 9, ctx(1), rune)
            self.assertLess(f, 0)
            self.assertIn('cuts max HP by 30%', why)
        rows = A.rank_runes(self.cat, [], ctx(1), ['rune_hystery', 'rune_focus'])
        self.assertEqual(rows[0]['id'], 'rune_focus')


class BuildValue(unittest.TestCase):
    """One measure for every decision: what an item is worth to the build, 0-100, or None (say nothing)."""
    HOLY = ['rune_holybash']

    def setUp(self):
        self.cat = Cat()

    def value(self, ids, iid, stage=1):
        return A.build_value(self.cat, ids, ctx(stage, permanent=ids), iid)

    def test_rune_value_is_fit_times_100(self):
        row = self.value(self.HOLY, 'rune_holycollapse')
        f, why, key = A.fit(self.cat, self.HOLY, ctx(1, permanent=self.HOLY), 'rune_holycollapse')
        self.assertAlmostEqual(row['value'], f * 100)
        self.assertEqual((row['why'], row['archetype'], row['id']), (why, 'holy', 'rune_holycollapse'))

    def test_build_trinket_has_gear_value(self):
        row = self.value(self.HOLY, 'trinket_hppermark')
        self.assertEqual(row['value'], A.config()['gear'])
        self.assertEqual(row['archetype'], 'holy')
        self.assertIn('Holy', row['why'])

    def test_build_gem_value_follows_gems_order(self):
        gear = A.config()['gear']
        self.assertEqual(self.value(self.HOLY, 'gem_holy')['value'], gear)          # first in the Holy gems list
        self.assertEqual(self.value(self.HOLY, 'gem_armor')['value'], gear - 1)

    def test_non_gear_item_is_none(self):
        self.assertIsNone(self.value(self.HOLY, 'trinket_weightdamage')['value'])
        self.assertIsNone(self.value(self.HOLY, 'gem_damage')['value'])

    def test_open_build_gear_is_none(self):
        self.assertIsNone(self.value([], 'trinket_hppermark', stage=0)['value'])
        self.assertIsNone(self.value([], 'gem_holy', stage=0)['value'])

    def test_unknown_item_is_none(self):
        row = self.value(self.HOLY, 'trinket_from_a_game_update')
        self.assertIsNone(row['value'])
        self.assertEqual(row['name'], 'trinket_from_a_game_update')


class GateGems(unittest.TestCase):
    """Gate gems follow the same build rule as the shop and the vendor: the build's own gems get the build bonus."""
    def setUp(self):
        self.cat = Cat()
        self.cat.rules = {'gemFutureWeight': 0.6}
        for g in ('gem_holy', 'gem_regen'):
            self.cat.items[g] = dict(id=g, typeName='gem', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)
        real = B.choose
        B.choose = lambda c, ids, cx, options: [dict(id=o, name=o, delta={'gem_holy': 3.0, 'gem_regen': 8.0}[o])
                                                for o in options]
        self.addCleanup(setattr, B, 'choose', real)

    def test_holy_bash_build_takes_the_holy_gem_over_more_regen(self):
        rows = B.gate_choice(self.cat, ['rune_holybash'], ctx(1, permanent=['rune_holybash']),
                             ['gem_regen', 'gem_holy'])
        self.assertEqual(rows[0]['id'], 'gem_holy')
        self.assertEqual(rows[0]['why'], 'feeds your Holy build')

    def test_without_a_build_stats_decide(self):
        rows = B.gate_choice(self.cat, [], ctx(0), ['gem_regen', 'gem_holy'])
        self.assertEqual(rows[0]['id'], 'gem_regen')


class ShopReroll(unittest.TestCase):
    """B.shop_reroll: hunt for a build item with your dice, or reroll when a fresh shop is clearly better."""
    TABLE = {'t_femurs': (28, 1750, None), 't_scepter': (22, 2250, None), 't_die': (16, 2000, None),
             't_candle': (48, 1750, 'Holy'), 't_foot': (51, 2250, 'Holy'),
             't_eye': (10, 3200, None)}                     # Eye of Saint Lazarus: 2 Regen gems per priest, 3200g
    POOL = ['t_femurs', 't_scepter', 't_die', 't_candle', 't_foot', 't_eye'] + ['t_filler%d' % i for i in range(5)]

    def setUp(self):
        self.cat = Cat()
        for i in self.POOL:
            self.cat.items[i] = dict(id=i, typeName='trinket', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)
        table = dict(self.TABLE, **{'t_filler%d' % i: (20, 2000, None) for i in range(5)})
        table.update({'t_weak%d' % i: (6, 2000, None) for i in range(1, 4)})       # +6 for 2000: 3 per 1000
        table['t_bashgem'] = (73, 2500, None)
        self.cat.items['t_bashgem'] = dict(id='t_bashgem', typeName='trinket', bonuses=[], unlockable=False,
                                           rare=False, requirementName=None)
        for i in range(1, 4):
            self.cat.items['t_weak%d' % i] = dict(id='t_weak%d' % i, typeName='trinket', bonuses=[],
                                                  unlockable=False, rare=False, requirementName=None)
        real = B.shop_rows
        def rows(cat, ids, cx, offers):
            out = [dict(id=o, name=o, value=table[o][0], price=table[o][1], currency='gold',
                        affordable=table[o][1] <= cx['gold'], build=table[o][2],
                        vper1000=table[o][0] * 1000.0 / table[o][1]) for o in offers]
            for r in out:
                r['worth'] = B.worth_buying(r, gold=cx['gold'])
            return out
        B.shop_rows = rows
        self.addCleanup(setattr, B, 'shop_rows', real)

    def run_(self, shelf, dice, gold=7560):
        return B.shop_reroll(self.cat, [], dict(ctx(2), gold=gold), shelf, self.POOL, 3, dice)

    def test_hunts_build_gear_with_two_dice_after_buying_the_star(self):
        r = self.run_(['t_femurs', 't_scepter', 't_die'], 2)
        self.assertTrue(r['reroll'])
        self.assertTrue(r['buy_first'])                                   # 7560 - 1750 still pays for the gear
        self.assertIn('Looking for Holy gear', r['why'])

    def test_short_on_gold_rerolls_without_buying(self):
        r = self.run_(['t_femurs', 't_scepter', 't_die'], 2, gold=3000)
        self.assertTrue(r['reroll'])
        self.assertFalse(r['buy_first'])

    def test_build_item_on_the_shelf_is_bought(self):
        r = self.run_(['t_femurs', 't_candle', 't_die'], 2)
        self.assertFalse(r['reroll'])
        self.assertEqual(r['best']['id'], 't_candle')

    def test_rolls_again_after_buying_the_build_item_when_rich(self):
        # in game (0.9001): 4 dice, 8000 gold, the shelf's build item bought -> 'Done here'. The reroll was judged
        # against the item the plan buys; after buying it the shelf holds nothing worth a die and the gold is there
        r = self.run_(['t_candle', 't_eye'], 4, gold=8000)
        self.assertTrue(r['reroll'])
        self.assertTrue(r['buy_first'])
        self.assertEqual([b['id'] for b in r['buys']], ['t_candle'])

    def test_no_second_roll_when_the_buys_spend_the_gold(self):
        r = self.run_(['t_femurs', 't_candle', 't_die'], 2)             # 7560 - 5750: a fresh shop is unaffordable
        self.assertFalse(r['reroll'])

    def test_rich_buys_modest_items_and_rolls_for_more(self):
        # in game (0.9001): 4 dice, 8023 gold, shelf bought out, the fresh-shop items gave +6 for ~2000 gold (3 per
        # 1000, under the bar) -> 'Nothing worth buying: skip'. With the purse able to pay 3x over, a modest gain
        # is worth the gold, so a die is worth rolling
        r = B.shop_reroll(self.cat, [], dict(ctx(2), gold=8023), [], ['t_eye', 't_weak1', 't_weak2', 't_weak3'], 3, 4)
        self.assertTrue(r['reroll'])
        self.assertGreater(r['expected'], 0)

    def test_a_sure_strong_item_beats_hunting_for_build_gear(self):
        # in game (0.9001): Bash Gem worth 73 for 2500 of 3103 gold, 2 dice: the plan kept the gold for a 40% shot
        # at a build item and said 'Reroll the shop' without buying it
        r = self.run_(['t_bashgem', 't_eye'], 2, gold=3103)
        self.assertFalse(r['reroll'])
        self.assertEqual([b['id'] for b in r['buys']], ['t_bashgem'])

    def test_no_dice_no_advice(self):
        self.assertIsNone(self.run_(['t_femurs', 't_scepter', 't_die'], 0))

    def test_rich_with_nothing_worth_buying_rerolls(self):
        # empty shelf (all bought), 8961 gold at a 2250 median price: roll even when a fresh shop is only a bit
        # better (no build items in this pool to hunt)
        r = B.shop_reroll(self.cat, [], dict(ctx(2), gold=8961), [], ['t_femurs', 't_scepter', 't_die', 't_eye'],
                          3, 1)
        self.assertTrue(r['reroll'])
        self.assertIn('your gold buys 3+ items', r['why'])

    def test_weak_expensive_item_is_never_bought_over_a_reroll(self):
        # the last item on the shelf gives 10 for 3200 gold (3 per 1000): a free die beats it, nothing to buy first
        r = self.run_(['t_eye'], 2, gold=8961)
        self.assertTrue(r['reroll'])
        self.assertIsNone(r['best'])
        self.assertFalse(r['buy_first'])
        self.assertFalse(B.worth_buying(dict(affordable=True, value=10, build=None, currency='gold', vper1000=3.1)))
        self.assertTrue(B.worth_buying(dict(affordable=True, value=10, build='X', currency='gold', vper1000=3.1)))

    def test_a_nail_is_only_taken_as_build_gear(self):
        # in game (0.9002): the nail shop starred a Lead Nail (+20% execute, -20% max HP) for a Holy build. A nail
        # costs 10-30% max HP: only worth it as gear of the build (the True Nail's holy cooldown for Holy)
        nail = dict(affordable=True, value=17, currency='marks', vper1000=None, hp_cost=20)
        self.assertFalse(B.worth_buying(dict(nail, build=None), gold=8307))
        self.assertTrue(B.worth_buying(dict(nail, build='Holy', value=72, hp_cost=30), gold=8307))


class Bans(unittest.TestCase):
    def test_ban_targets_a_diluting_rune(self):
        cat = Cat()
        deltas = {r: 60.0 for r in RUNES}
        real = B.choose
        B.choose = lambda c, ids, cx, options: [dict(id=o, name=o, delta=deltas[o]) for o in options]
        try:
            adv, _ = B.ban_advice(cat, ['rune_holybash'], ctx(1, permanent=['rune_holybash']),
                                  candidates=['rune_holybash', 'rune_strength'])
        finally:
            B.choose = real
        gain = {r['id']: r['ban_gain'] for r in adv}
        self.assertGreater(gain['rune_strength'], gain['rune_holybash'])
        self.assertLessEqual(gain['rune_holybash'], 0)        # banning your own core never helps


if __name__ == '__main__':
    unittest.main()
