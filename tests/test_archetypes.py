"""Build advice by archetype (tools/archetypes.py, config/archetypes.json): rune fit and build value. No game data
needed."""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import archetypes as A  # noqa: E402

RUNES = ['rune_holybash', 'rune_destroyer', 'rune_strength', 'rune_portals', 'rune_shadow', 'rune_plague',
         'rune_pierce', 'rune_focus', 'rune_holycollapse', 'rune_aura', 'rune_lightning', 'rune_sidecannons',
         'rune_holylaser', 'rune_echo', 'rune_onde', 'rune_silverbullet', 'rune_holyfervor', 'rune_holybullet',
         'rune_burst']                     # Burst: in no build, the stock off-build rune


class NoDamagePush:
    """The base balance mechanics (survival against damage, gear value, the gauge) are tested without the damage-first
    rule that starts at level 2 (config damage.late_stage): it is switched off for the class and put back after."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._late_stage = A.config()['damage']['late_stage']
        A.config()['damage']['late_stage'] = 99

    @classmethod
    def tearDownClass(cls):
        A.config()['damage']['late_stage'] = cls._late_stage
        super().tearDownClass()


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
        self.assertIn('Liver of Saint Claire', rows[1]['why'])

    def test_destroyer_with_a_weight_artifact_is_a_real_pivot(self):
        rows = self.rank(['trinket_weightdamage'], ctx(0), {'rune_holybash': 40, 'rune_destroyer': 150})
        self.assertEqual(rows[0]['id'], 'rune_destroyer')
        self.assertIn('Heavy weapons', rows[0]['why'])

    def test_the_bust_alone_does_not_unlock_destroyer(self):
        """Bust of Saint Antonio: weight no longer slows movement (it barely did: x0.085), fire rate still divided.
        Only the Liver (+1 damage per 10 weight) pays Destroyer's +160 weight back."""
        self.cat.items['trinket_weightdoesntaffectmovement'] = dict(
            id='trinket_weightdoesntaffectmovement', typeName='trinket', bonuses=[], unlockable=False, rare=False,
            requirementName=None)
        rows = self.rank(['trinket_weightdoesntaffectmovement'], ctx(0), {'rune_holybash': 40, 'rune_destroyer': 150})
        self.assertEqual(rows[0]['id'], 'rune_holybash')
        self.assertIn('Liver of Saint Claire', rows[1]['why'])

    def test_committed_build_stacks_its_core(self):
        build = ['rune_holybash', 'gem_armor']
        rows = self.rank(build, ctx(2, permanent=['rune_holybash']), {'rune_holybash': 30, 'rune_burst': 110})
        self.assertEqual(rows[0]['id'], 'rune_holybash')
        self.assertIn('stacks your Holy build', rows[0]['why'])
        self.assertIn('off-build', rows[1]['why'])

    def test_holy_bash_leads_the_holy_core_runes(self):
        """In game (0.9009): a committed Holy build offered Holy Collapse and Holy Bash at the permanent pick was told
        Holy Collapse: a tie at 97, settled by the game's offer order. Holy Bash comes first (boss damage too)."""
        build = ['rune_holycollapse', 'gem_armor']
        for c, nf in ((ctx(2, permanent=['rune_holycollapse']), True), (ctx(0), False)):
            rows = self.rank(build, c, {'rune_holycollapse': 1, 'rune_holybullet': 1, 'rune_holybash': 1}, next_floor=nf)
            self.assertEqual([r['id'] for r in rows],
                             ['rune_holybash', 'rune_holycollapse', 'rune_holybullet'], nf)

    def test_holy_cooldown_engine_takes_holy_runes_over_a_flexible_pick(self):
        # in game (0.9001): a committed Holy cooldown engine was told Silver Bullet over Holy Fervor (+300% fire rate
        # while fervor is up, which the engine keeps up) because Holy Fervor counted as off-build
        build = ['rune_holycollapse', 'gem_armor']
        c = ctx(4, permanent=['rune_holycollapse'])
        for holy, why in (('rune_holyfervor', 'supports your Holy build'), ('rune_holybullet', 'stacks your Holy build')):
            rows = self.rank(build, c, {'rune_silverbullet': 4, holy: 22})
            self.assertEqual(rows[0]['id'], holy)
            self.assertIn(why, rows[0]['why'])          # Holy Bullet is a Holy core rune (Holy Shot)

    def test_extension_of_an_owned_rune_is_build_gear_whatever_leads(self):
        # in game (0.9001): Holy cooldown engine leading, Holy Bash owned (permanent): the Bash Gem (Holy Bash
        # extension) was not build gear, so the shop hunted other gear and skipped it
        self.cat.items['trinket_extensionholybash'] = dict(id='trinket_extensionholybash', typeName='trinket',
                                                           bonuses=[], associatedRune='rune_holybash')
        self.cat.items['trinket_extensionplague'] = dict(id='trinket_extensionplague', typeName='trinket',
                                                         bonuses=[], associatedRune='rune_plague')
        build = ['rune_holycollapse', 'rune_holycollapse', 'rune_holybash']
        self.assertEqual(A.Build(self.cat, build, ctx(4, permanent=build)).strategy.key, 'holy')
        got = A.build_items(self.cat, build, ctx(4, permanent=build),
                            ['trinket_extensionholybash', 'trinket_extensionplague'])
        self.assertIn('trinket_extensionholybash', got)
        self.assertNotIn('trinket_extensionplague', got)                 # no Plague rune: not build gear

    def test_an_item_that_multiplies_the_builds_gem_is_build_gear(self):
        """Eye of Saint Foy (priests drop 2 Holy gems) with Holy Bash stacking: Holy gems are the build's gems, so
        the shop must not skip it for a reroll (seen in game: 'Reroll the shop' with the Eye on the shelf). A paint is
        not (in game 0.9009: 'Buy Grisaille Paint' to Holy): its gem buff is a pickup effect (Gray gems: a moment of
        movement speed; Holy gems: 50 gold), never more of the gem's stat."""
        for iid, btype in (('trinket_priestsgive2gemsholy', 'priestsGive2Gems_Holy'),
                           ('trinket_priestsgive2gemsdamage', 'priestsGive2Gems_Damage'),
                           ('trinket_holygembuff', 'holyGemBuff')):
            self.cat.items[iid] = dict(id=iid, typeName='trinket', unlockable=False, rare=False, requirementName=None,
                                       bonuses=[dict(type=btype, amount=1.0)], associatedRune=None)
        build = ['rune_holybash-permanent'.split('-')[0]]
        got = A.build_items(self.cat, build, ctx(1, permanent=build),
                            ['trinket_priestsgive2gemsholy', 'trinket_priestsgive2gemsdamage', 'trinket_holygembuff'])
        self.assertEqual(A.Build(self.cat, build, ctx(1, permanent=build)).strategy.key, 'holy')
        self.assertIn('trinket_priestsgive2gemsholy', got)
        self.assertNotIn('trinket_holygembuff', got)                     # a paint: pickup effect only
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
        self.assertEqual(A.Build(self.cat, ['rune_holycollapse'],
                                     ctx(1, permanent=['rune_holycollapse'])).strategy.key, 'holy')

    def test_holy_collapse_without_boss_damage_is_flagged(self):
        rows = self.rank([], ctx(0), {'rune_holycollapse': 30})
        self.assertIn('barely hurts bosses', rows[0]['why'])

    def test_wave_heavy_build_is_pushed_toward_boss_damage(self):
        build = ['rune_plague', 'rune_sidecannons', 'rune_lightning']
        f, why, _ = A.rune_fit('rune_focus', A.Build(self.cat, build, ctx(1)))[:3]
        self.assertIn('boss damage the build lacks', why)

    def test_floor_runes_do_not_count_for_the_next_floor(self):
        build = ['rune_holybash']                              # a gate rune: lost after the boss
        rows = self.rank(build, ctx(1), {'rune_holybash': 30, 'rune_strength': 30}, next_floor=True)
        self.assertNotIn('stacks your', rows[0]['why'])
        self.assertEqual(A.Build(self.cat, A.persistent(self.cat, build, ctx(1)), ctx(1)).lead, None)

    def test_onde_is_unassigned(self):
        f, why, key = A.rune_fit('rune_onde', A.Build(self.cat, [], ctx(0)))[:3]
        self.assertEqual((f, key), (0.0, None))
        self.assertEqual(why, 'no build direction')

    def test_unproven_archetypes_are_left_out(self):
        names = {a['name'] for a in A.config()['archetypes'].values()}
        self.assertNotIn('Revenge stacking', names)
        self.assertFalse(any('Endgame' in n for n in names))

    def test_panel_text_follows_the_run(self):
        d = A.describe(self.cat, [], ctx(0))                                   # open: pivots that make sense now
        self.assertEqual((d['state'], d['name']), ('open', 'Open build'))
        pivot = dict((l, t) for l, t, _ in d['rows'])['Pivot']                 # builds, not their runes
        self.assertIn('Holy', pivot.split(' · '))
        self.assertNotIn('Holybash', pivot)
        self.assertEqual(len(pivot.split(' · ')), len(set(pivot.split(' · '))))
        self.assertEqual((d['seek'], d['stats']), ([], []))                    # open: the panel says just 'Open'
        self.assertNotIn('Portal', pivot)                                      # too early on the first floor
        lean = A.describe(self.cat, ['rune_plague'], ctx(1))                   # one floor rune: leaning
        self.assertEqual(lean['state'], 'leaning')
        self.assertEqual(lean['rows'][0], ('Commit', 'Fire · Plague · Aura', False))
        d = A.describe(self.cat, ['rune_holybash'], ctx(1, permanent=['rune_holybash']))
        self.assertEqual((d['state'], d['name'], d['strength']), ('committed', 'Holy', 1))
        self.assertEqual(d['rows'], [('Seek', 'Holy runes · Holy CDR · Armor', False),    # one Holy build
                                     ('Risk', 'Off-build runes', True)])
        lean = A.describe(self.cat, ['rune_holycollapse'], ctx(1))
        self.assertEqual((lean['name'], lean['rows'][0]), ('Holy', ('Commit', 'Holy runes', False)))
        self.assertEqual(A.describe(self.cat, ['rune_plague'], ctx(1))['name'], 'Status')   # the short name

class RiskyRunes(unittest.TestCase):
    """Hystery and Passion cut max HP by 30%: they always count against the build."""
    def setUp(self):
        self.cat = Cat()
        for r in ('rune_hystery', 'rune_passion'):
            self.cat.items[r] = dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)

    def test_risky_rune_always_counts_against(self):
        for rune in ('rune_hystery', 'rune_passion'):
            f, why, _ = A.rune_fit(rune, A.Build(self.cat, ['gem_armor'] * 9, ctx(1)))[:3]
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
        f, why, key = A.rune_fit('rune_holycollapse', A.Build(self.cat, self.HOLY, ctx(1, permanent=self.HOLY)))[:3]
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

    def test_open_build_gear_is_none(self):
        self.assertIsNone(self.value([], 'trinket_hppermark', stage=0)['value'])
        self.assertIsNone(self.value([], 'gem_holy', stage=0)['value'])

    def test_unknown_item_is_none(self):
        row = self.value(self.HOLY, 'trinket_from_a_game_update')
        self.assertIsNone(row['value'])
        self.assertEqual(row['name'], 'trinket_from_a_game_update')


class ShortLabel(unittest.TestCase):
    """The gate shows a few words, not the reason sentence: row['short'] (the long 'why' stays for the log)."""
    HOLY = ['rune_holybash']

    def setUp(self):
        self.cat = Cat()
        self.cat.items['rune_hystery'] = dict(id='rune_hystery', typeName='rune', bonuses=[], unlockable=False,
                                              rare=False, requirementName=None)

    def short(self, ids, iid, stage=1):
        return A.build_value(self.cat, ids, ctx(stage, permanent=ids), iid)['short']

    def test_the_label_says_why_not_which_build(self):
        self.assertEqual(self.short([], 'rune_holybash', stage=0), 'Direction')   # the first core rune of a run
        self.assertEqual(self.short(self.HOLY, 'rune_holycollapse'), 'Core')      # stacking the build
        self.assertEqual(self.short(self.HOLY, 'gem_holy'), 'Synergy')            # gear that feeds it
        self.assertEqual(self.short(self.HOLY, 'trinket_hppermark'), 'Synergy')

    def test_a_core_rune_of_another_build_is_a_pivot(self):
        self.assertEqual(self.short(self.HOLY, 'rune_plague'), 'Pivot')

    def test_gems_are_labelled_by_what_they_add(self):
        for gem, bonus, word in (('gem_damage', 'baseDamage', 'Damage'), ('gem_reload', 'fireRate', 'DPS'),
                                 ('gem_regen', 'regen', 'Survival'), ('gem_armor', 'armor', 'Survival'),
                                 ('gem_holy', 'holyCooldown', 'Synergy')):
            self.cat.items[gem] = dict(id=gem, typeName='gem', bonuses=[dict(type=bonus, amount=1.0)],
                                       unlockable=False, rare=False, requirementName=None)
            self.assertEqual(A.gem_label(self.cat, gem), word, gem)

    def test_long_build_names_use_their_short_name(self):
        cfg = A.config()
        for key, a in cfg['archetypes'].items():
            self.assertTrue(a.get('short') and ' ' not in a['short'], key)
        self.assertEqual(cfg['archetypes']['elemental']['short'], 'Elemental')

    def test_other_labels(self):
        self.assertEqual(self.short(self.HOLY, 'rune_burst'), 'Off-build')
        self.assertEqual(self.short(self.HOLY, 'rune_hystery'), 'Trap')
        self.assertEqual(self.short([], 'rune_onde', stage=0), 'No build')
        self.assertEqual(self.short(self.HOLY, 'gem_damage'), 'Damage')

    def test_every_rune_label_is_short(self):
        for iid, it in self.cat.items.items():
            if it['typeName'] == 'rune':
                for ids in ([], self.HOLY):
                    self.assertLessEqual(len(self.short(ids, iid)), 12, iid)


class StatusBuild(unittest.TestCase):
    """One Status build (Fire and Plague, like one Holy build): both are damage over time that wants many hits on many
    enemies. Game code: Lightning's hits add fire and plague and chain on; side cannons fire real bullets, which carry
    fire. So Spread and Lightning lead its support, then Noise and Radius (player guidance). Weight divides fire rate,
    so Pierce (+80 weight, pierce Aura already gives) is not its own and minus-weight items are its gear."""

    def setUp(self):
        self.cat = Cat()
        for r in ('rune_fire', 'rune_noise', 'rune_radius', 'rune_reload'):
            self.cat.items[r] = dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)
        self.cat.items['gem_reload'] = dict(id='gem_reload', typeName='gem', bonuses=[], unlockable=False, rare=False,
                                            requirementName=None)
        self.cat.items['trinket_firerate'] = dict(id='trinket_firerate', typeName='trinket', unlockable=False,
                                                  rare=False, requirementName=None,
                                                  bonuses=[{'type': 'fireRate', 'amount': 35.0}])
        for r, w in (('rune_pierce', 80.0), ('rune_strength', 20.0), ('rune_holybash', 80.0)):
            self.cat.items.setdefault(r, dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                              requirementName=None))
            self.cat.items[r] = dict(self.cat.items[r], bonuses=[{'type': 'weight', 'amount': w}])
        self.cat.items['trinket_minusweight'] = dict(id='trinket_minusweight', typeName='trinket', unlockable=False,
                                                     rare=False, requirementName=None,
                                                     bonuses=[{'type': 'weight', 'amount': -20.0}])
        self.cat.items['trinket_heavy'] = dict(id='trinket_heavy', typeName='trinket', unlockable=False, rare=False,
                                               requirementName=None, bonuses=[{'type': 'weight', 'amount': 50.0}])
        self.FIRE = ['rune_fire']

    def value(self, iid):
        return A.build_value(self.cat, self.FIRE, ctx(1, permanent=self.FIRE), iid)

    def test_fire_or_plague_commits_one_status_build(self):
        for rune in ('rune_fire', 'rune_plague'):
            d = A.describe(self.cat, [rune], ctx(1, permanent=[rune]))
            self.assertEqual((d['state'], d['name']), ('committed', 'Status'), rune)

    def test_with_fire_plague_and_aura_are_core_and_spread_leads_the_support(self):
        rows = {r: self.value(r) for r in ('rune_plague', 'rune_aura', 'rune_sidecannons', 'rune_lightning',
                                           'rune_noise', 'rune_pierce', 'rune_strength')}
        self.assertTrue(all(rows[r]['short'] == 'Core' for r in ('rune_plague', 'rune_aura')))
        self.assertTrue(all(rows[r]['short'] == 'Synergy' for r in ('rune_sidecannons', 'rune_lightning', 'rune_noise')))
        self.assertGreater(rows['rune_plague']['value'], rows['rune_sidecannons']['value'])
        self.assertGreater(rows['rune_aura']['value'], rows['rune_sidecannons']['value'])
        self.assertGreater(rows['rune_sidecannons']['value'], rows['rune_lightning']['value'])
        self.assertGreater(rows['rune_lightning']['value'], rows['rune_noise']['value'])
        self.assertGreater(rows['rune_noise']['value'], rows['rune_pierce']['value'])

    def test_weight_divides_fire_rate_so_a_heavy_rune_off_the_list_costs(self):
        """Pierce: +80 weight, fire rate /1.8, for pierce Aura already gives. Worth less to Status than to an open
        build, and the reason says why."""
        status = self.value('rune_pierce')
        open_ = A.build_value(self.cat, [], ctx(1), 'rune_pierce')
        self.assertNotEqual(status['short'], 'Status')
        self.assertIn('of your fire rate', status['why'])
        self.assertNotIn('weight', open_['why'])
        general = A.config()['general']['rune_pierce']['value'] * A.config()['value']['committed_general']
        loss = 1 - 100.0 / 180.0                                         # +80 weight on none: 44% of the fire rate
        self.assertAlmostEqual(status['value'], (general - A.config()['value']['weight_loss'] * loss) * 100)

    def test_the_build_s_own_heavy_runes_are_not_charged(self):
        """Aura, Spread and Lightning carry weight too; it is the price of the build (their place on the list)."""
        self.cat.items['rune_sidecannons'] = dict(self.cat.items.get('rune_sidecannons') or dict(
            id='rune_sidecannons', typeName='rune', unlockable=False, rare=False, requirementName=None),
            bonuses=[{'type': 'weight', 'amount': 25.0}])
        self.assertNotIn('weight', self.value('rune_sidecannons')['why'])

    def test_minus_weight_is_status_gear_and_plus_weight_is_not(self):
        self.assertEqual(self.value('trinket_minusweight')['short'], 'Synergy')
        self.assertIsNone(self.value('trinket_heavy')['value'])

    def test_minus_weight_that_costs_max_hp_is_not_gear(self):
        """Glass Nail: -50 weight for -20% max HP, a trade like Hystery, not gear."""
        self.cat.items['trinket_glass'] = dict(id='trinket_glass', typeName='trinket', unlockable=False, rare=False,
                                               requirementName=None,
                                               bonuses=[{'type': 'weight', 'amount': -50.0},
                                                        {'type': 'healthMultiplier', 'amount': -20.0}])
        self.assertIsNone(self.value('trinket_glass')['value'])

    def test_a_nail_is_not_gear_unless_the_build_lists_it(self):
        """In game (0.9009): the shop said 'Buy Wooden Nail' to a Holy build: +100% regen multiplier is survival
        gear, but it costs 10% max HP. A nail is gear only when the build names it in its trinkets (True Nail)."""
        nail = dict(typeName='trinket', unlockable=False, rare=False, requirementName=None)
        self.cat.items['trinket_wooden'] = dict(nail, id='trinket_wooden', bonuses=[
            dict(type='regenMultiplier', amount=100), dict(type='healthMultiplier', amount=-10)])
        self.cat.items['trinket_holycdmaxhp'] = dict(nail, id='trinket_holycdmaxhp', bonuses=[
            dict(type='holyCooldown', amount=60), dict(type='healthMultiplier', amount=-30)])
        self.cat.items['trinket_bile'] = dict(nail, id='trinket_bile', associatedRune='rune_onde', bonuses=[
            dict(type='healthMultiplier', amount=-20)])
        holy = (['rune_holybash', 'rune_onde'], ctx(2, permanent=['rune_holybash']))
        self.assertIsNone(A.build_value(self.cat, *holy, 'trinket_wooden')['value'])
        self.assertIsNone(A.build_value(self.cat, *holy, 'trinket_bile')['value'])        # owned rune's extension
        row = A.build_value(self.cat, *holy, 'trinket_holycdmaxhp')                  # the True Nail too: no nails at all
        self.assertIsNone(row['value'])
        self.assertIn('max HP', row['why'])

    def test_a_holy_build_pays_nothing_for_weight(self):
        holy = ['rune_holybash']
        row = A.build_value(self.cat, holy, ctx(1, permanent=holy), 'rune_pierce')
        self.assertNotIn('weight', row['why'])
        self.assertIsNone(A.build_value(self.cat, holy, ctx(1, permanent=holy), 'trinket_minusweight')['value'])

    def test_the_panel_icons_of_status(self):
        d = A.describe(self.cat, self.FIRE, ctx(1, permanent=self.FIRE))
        self.assertEqual(d['seek'][:3], [self.cat.name(r) for r in ('rune_fire', 'rune_plague', 'rune_aura')])
        self.assertEqual(d['stats'], [A.panel_word(self.cat, 'gem_reload')])
        self.assertEqual(d['weight'], 'light')                         # cuts weight: the kettlebell says keep it low

    def test_weight_stance_per_build(self):
        self.assertEqual({k: s.weight_stance() for k, s in A.strategies().items() if k in ('holy', 'heavy', 'status')},
                         dict(holy=None, heavy='heavy', status='light'))     # Holy does not mind weight
        self.assertIsNone(A.describe(self.cat, [], ctx(0))['weight'])      # open: no mark

    def test_panel_words(self):
        cat = types.SimpleNamespace(name=lambda i: {'rune_holybash': 'Holy Bash', 'gem_reload': 'Fire rate gem',
                                                    'rune_fire': 'Fire'}[i],
                                    items={'gem_reload': dict(typeName='gem'), 'rune_holybash': dict(typeName='rune'),
                                           'rune_fire': dict(typeName='rune')})
        self.assertEqual([A.panel_word(cat, i, 'Holy') for i in ('rune_holybash', 'gem_reload', 'rune_fire')],
                         ['Bash', 'Fire Rate', 'Fire'])
        self.assertEqual(A.panel_word(cat, 'rune_holybash'), 'Holy Bash')        # an open build: the full name

    def test_fire_rate_gear_and_gem(self):
        self.assertEqual(self.value('gem_reload')['short'], 'DPS')
        self.assertEqual(self.value('trinket_firerate')['short'], 'Synergy')

    def test_an_open_build_can_pivot_into_status(self):
        row = A.build_value(self.cat, [], ctx(1), 'rune_fire')
        self.assertEqual((row['short'], row['archetype']), ('Direction', 'status'))
        self.assertGreater(row['value'], 0)


class Goliath(unittest.TestCase):
    """Goliath (+600 max HP per level) is a big survival boost: it beats a flexible pick, a support rune and, once the
    run is under way, a pivot into a build you do not have. A core rune of the build you have or lean toward beats it,
    and so does any core rune early in an open run (OpenRunPicksADirection)."""

    def setUp(self):
        self.cat = Cat()
        for r in ('rune_giant', 'rune_fire'):
            self.cat.items[r] = dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)

    def best(self, ids, c, options):
        return A.rank_runes(self.cat, ids, c, list(options))[0]

    def test_beats_flexible_picks_and_a_new_build(self):
        for other in ('rune_focus', 'rune_pierce', 'rune_silverbullet'):
            self.assertEqual(self.best([], ctx(0), ['rune_giant', other])['id'], 'rune_giant', other)
        for other in ('rune_holybash', 'rune_fire'):                # late: a new build no longer beats survival
            self.assertEqual(self.best([], ctx(4), ['rune_giant', other])['id'], 'rune_giant', other)

    def test_survival_is_its_one_word(self):
        row = A.build_value(self.cat, [], ctx(0), 'rune_giant')
        self.assertEqual(row['short'], 'Survival')
        self.assertIn('max HP', row['why'])

    def test_a_committed_build_keeps_valuing_it(self):
        build = ['rune_holybash']
        c = ctx(2, permanent=build)
        self.assertGreaterEqual(A.build_value(self.cat, build, c, 'rune_giant')['value'], 55)
        for other in ('rune_holyfervor', 'rune_pierce', 'rune_focus'):   # Holy Bullet is core: it wins
            self.assertEqual(self.best(build, c, ['rune_giant', other])['id'], 'rune_giant', other)

    def test_a_holy_core_rune_beats_it_with_holy_runes(self):
        committed = (['rune_holybash'], ctx(2, permanent=['rune_holybash']))
        leaning = (['rune_holybash'], ctx(2))                       # a gate rune only: leaning, not committed
        for ids, c in (committed, leaning):
            self.assertEqual(self.best(ids, c, ['rune_giant', 'rune_holycollapse'])['id'], 'rune_holycollapse')

    def test_an_essential_status_rune_beats_it(self):
        committed = (['rune_fire'], ctx(2, permanent=['rune_fire']))
        leaning = (['rune_fire'], ctx(2))
        for ids, c in (committed, leaning):
            for core in ('rune_plague', 'rune_aura'):
                self.assertEqual(self.best(ids, c, ['rune_giant', core])['id'], core)


class OpenRunPicksADirection(unittest.TestCase):
    """The screenshot: the permanent pick after floor 1, nothing chosen yet: Goliath, Holy Bash, Plague, Aura, Scar.
    It said 'Take Goliath'. Early in an open run a core rune is worth more than survival: it is the run's direction
    (value open_core, fading to nothing by open_core_stages). The build's gems held tip it (lean_per_gem per gem)."""

    def setUp(self):
        self.cat = Cat()
        for r in ('rune_giant', 'rune_fire', 'rune_scar', 'gem_reload'):
            self.cat.items[r] = dict(id=r, typeName='gem' if r.startswith('gem') else 'rune', bonuses=[],
                                     unlockable=False, rare=False, requirementName=None)
        self.offer = ['rune_giant', 'rune_holybash', 'rune_plague', 'rune_aura', 'rune_scar']

    def ranked(self, ids, c):
        return [r['id'] for r in A.rank_runes(self.cat, ids, c, self.offer, next_floor=True)]

    def test_after_floor_one_a_core_rune_beats_goliath(self):
        order = self.ranked([], ctx(0))
        self.assertEqual(order[0], 'rune_holybash')
        for core in ('rune_holybash', 'rune_plague', 'rune_aura'):
            self.assertLess(order.index(core), order.index('rune_giant'), core)

    def test_the_bonus_fades_as_the_run_goes_on(self):
        self.assertEqual(self.ranked([], ctx(4))[0], 'rune_giant')

    def test_held_gems_tip_the_direction(self):
        self.assertEqual(self.ranked(['gem_reload'] * 20, ctx(0))[0], 'rune_plague')
        self.assertEqual(self.ranked(['gem_holy'] * 10 + ['gem_armor'] * 10, ctx(0))[0], 'rune_holybash')

    def test_the_reason_says_it_sets_the_direction(self):
        row = A.build_value(self.cat, [], ctx(0), 'rune_plague', next_floor=True)
        self.assertIn('direction', row['why'])


class EchoAnyBuild(unittest.TestCase):
    """Echo repeats 50% of every damage you deal (echoDamage 50, 'deals a fraction of every damage you deal again'):
    x1.5 on any build. A top rune (general, top): taken whenever a gate offers it, over any core rune, Goliath and
    any support, open or committed."""

    def setUp(self):
        self.cat = Cat()
        for r in ('rune_echo', 'rune_giant', 'rune_radius', 'rune_fire'):
            self.cat.items[r] = dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)

    def best(self, ids, c, options):
        return A.rank_runes(self.cat, ids, c, list(options))[0]['id']

    def test_open_build_takes_echo_over_anything(self):
        for other in ('rune_focus', 'rune_pierce', 'rune_radius', 'rune_giant', 'rune_holybash', 'rune_destroyer',
                      'rune_fire'):
            self.assertEqual(self.best([], ctx(0), ['rune_echo', other]), 'rune_echo', other)

    def test_committed_builds_take_their_core_over_echo_but_echo_over_the_rest(self):
        builds = {'holy': ['rune_holybash', 'rune_holycollapse'], 'status': ['rune_fire', 'rune_plague']}
        for key, build in builds.items():
            c = ctx(3, permanent=build)
            for core in A.config()['archetypes'][key]['core']:
                if core in self.cat.items:
                    self.assertEqual(self.best(build, c, ['rune_echo', core]), core, (key, core))
            for other in ('rune_focus', 'rune_lightning'):
                if other in self.cat.items:
                    self.assertEqual(self.best(build, c, ['rune_echo', other]), 'rune_echo', (key, other))

    def test_a_second_echo_is_worth_half(self):
        build = ['rune_holybash', 'rune_echo']
        c = ctx(3, permanent=build)
        first = A.build_value(self.cat, ['rune_holybash'], ctx(3, permanent=['rune_holybash']), 'rune_echo')['value']
        second = A.build_value(self.cat, build, c, 'rune_echo')['value']
        self.assertLess(second, first)
        self.assertIn('copy 2', A.build_value(self.cat, build, c, 'rune_echo')['why'])

    def test_balance_bonus_does_not_lift_a_core_rune_over_echo(self):
        build = ['rune_fire', 'rune_plague', 'rune_aura']           # all wave clear: boss damage gets the bonus
        c = ctx(3, permanent=build)
        self.assertEqual(self.best(build, c, ['rune_echo', 'rune_holybash']), 'rune_echo')
        self.assertEqual(self.best(build, c, ['rune_echo', 'rune_focus']), 'rune_echo')

    def test_echo_row_is_a_top_pick(self):
        row = A.build_value(self.cat, [], ctx(0), 'rune_echo')
        self.assertTrue(row['top'])
        self.assertEqual(row['short'], 'Overpowered')
        self.assertFalse(A.build_value(self.cat, [], ctx(0), 'rune_focus')['top'])


class ShadowAnyBuild(unittest.TestCase):
    """Shadow: a mirror image shoots a copy of every bullet (shadowDamageMultiplier 33). A top rune like Echo, with
    or without Portal; Echo still wins a gate offering both."""

    def setUp(self):
        self.cat = Cat()
        for r in ('rune_giant', 'rune_fire'):
            self.cat.items[r] = dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                     requirementName=None)

    def best(self, ids, c, options):
        return A.rank_runes(self.cat, ids, c, list(options))[0]['id']

    def test_shadow_over_core_runes_in_an_open_run_only(self):
        for other in ('rune_holybash', 'rune_destroyer', 'rune_plague', 'rune_giant', 'rune_portals'):
            self.assertEqual(self.best([], ctx(3), ['rune_shadow', other]), 'rune_shadow', other)

    def test_a_committed_build_takes_its_own_runes_over_shadow(self):
        build = ['rune_holybash', 'rune_holycollapse']
        c = ctx(3, permanent=build)
        self.assertEqual(self.best(build, c, ['rune_shadow', 'rune_holybash']), 'rune_holybash')
        self.assertEqual(self.best(build, c, ['rune_shadow', 'rune_pierce']), 'rune_shadow')   # still over the rest

    def test_shadow_needs_no_portal(self):
        row = A.build_value(self.cat, [], ctx(0), 'rune_shadow')
        self.assertTrue(row['top'])
        self.assertGreater(row['value'], 100)

    def test_echo_beats_shadow(self):
        self.assertEqual(self.best([], ctx(0), ['rune_shadow', 'rune_echo']), 'rune_echo')

    def test_shadow_does_not_commit_to_portal(self):
        """Taken in any build, Shadow says nothing about the build: a permanent Shadow does not commit the run to
        Portal, and a Holy run that took it keeps valuing Holy Bash as its own."""
        self.assertIsNone(A.Build(self.cat, ['rune_shadow'], ctx(2, permanent=['rune_shadow'])).lead)
        build = ['rune_shadow', 'rune_holybash']
        c = ctx(2, permanent=build)
        self.assertEqual(A.Build(self.cat, build, c).lead, 'holy')
        self.assertIn('stacks your Holy build', A.build_value(self.cat, build, c, 'rune_holycollapse')['why'])


if __name__ == '__main__':
    unittest.main()


class ContestedRun(unittest.TestCase):
    """A run split between two builds commits to neither: the lead needs commit.margin over the runner-up."""
    cat = Cat()

    def lead(self, ids):
        return A.Build(self.cat, ids, ctx(2, permanent=ids)).lead

    def test_one_clear_build_leads(self):
        self.assertEqual(self.lead(['rune_bloodlust', 'rune_bloodshots']), 'blood')

    def test_two_builds_level_commit_to_none(self):
        self.assertIsNone(self.lead(['rune_bloodlust', 'rune_fire']))


class SecondCopy(unittest.TestCase):
    """The second Goliath is worth less than the first, so a Blood build prefers Fire (its support rune: burn scales
    with the hits Bloodlust gives) over it; the first Goliath still beats Fire."""
    PERM = ['rune_bloodshots', 'rune_echo']

    def setUp(self):
        self.cat = Cat()
        for r in ('rune_giant', 'rune_fire', 'rune_bloodshots', 'rune_echo'):
            self.cat.items.setdefault(r, dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                              requirementName=None))

    def rank(self, ids):
        rows = A.rank_runes(self.cat, ids, ctx(3, permanent=self.PERM), ['rune_giant', 'rune_fire'])
        return [r['id'] for r in rows]

    def test_the_first_goliath_beats_fire(self):
        self.assertEqual(self.rank(self.PERM)[0], 'rune_giant')

    def test_the_second_goliath_loses_to_fire(self):
        self.assertEqual(self.rank(self.PERM + ['rune_giant'])[0], 'rune_fire')

    def test_a_third_is_worth_less_still(self):
        v = lambda ids: {r['id']: r['value'] for r in A.rank_runes(
            self.cat, ids, ctx(3, permanent=self.PERM), ['rune_giant'])}['rune_giant']
        one, two = v(self.PERM + ['rune_giant']), v(self.PERM + ['rune_giant'] * 2)
        self.assertLess(two, one)


class DamageOrFireRate(NoDamagePush, unittest.TestCase):
    """One more Damage gem adds 1/(base damage) to damage per second, one more Fire Rate gem 5/(100 + fire rate
    pool), x the build's hit_weight: the better one is taken, the other falls up to offense.swing points."""
    PERM = ['rune_bloodshots', 'rune_echo']

    def setUp(self):
        self.cat = Cat()
        for r in ('rune_bloodshots', 'rune_echo'):
            self.cat.items.setdefault(r, dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                              requirementName=None))
        for g, t, a in (('gem_damage', 'baseDamage', 1.0), ('gem_reload', 'fireRate', 5.0), ('gem_regen', 'regen', 6.0)):
            self.cat.items[g] = dict(id=g, typeName='gem', bonuses=[dict(type=t, amount=a)], unlockable=False,
                                     rare=False, requirementName=None)

    def rows(self, damage_gems=0, rate_gems=0):
        ids = self.PERM + ['gem_damage'] * damage_gems + ['gem_reload'] * rate_gems
        return {r['id']: r for r in A.rank_runes(self.cat, ids, ctx(2, permanent=self.PERM),
                                                 ['gem_damage', 'gem_reload', 'gem_regen'])}

    def test_the_gains_are_each_gems_share_of_what_you_have(self):
        d, r = A.C.offense_gains(self.cat, ['gem_damage'] * 3 + ['gem_reload'] * 6)
        self.assertAlmostEqual(d, 1 / 9)                  # base 6 + 3
        self.assertAlmostEqual(r, 5 / 130)                # pool 100 + 6 x 5

    def test_early_a_damage_gem_beats_a_fire_rate_gem(self):
        rows = self.rows(damage_gems=3, rate_gems=6)
        self.assertGreater(rows['gem_damage']['value'], rows['gem_reload']['value'])
        self.assertIn('damage per second', rows['gem_damage']['why'])

    def test_a_big_damage_stack_swings_back_to_fire_rate(self):
        rows = self.rows(damage_gems=40, rate_gems=0)
        self.assertGreater(rows['gem_reload']['value'], rows['gem_damage']['value'])

    def test_the_swing_is_capped(self):
        rows = self.rows(damage_gems=0, rate_gems=0)
        self.assertGreaterEqual(rows['gem_reload']['value'], rows['gem_damage']['value'] - 12.0 - 1e-9)
        self.assertGreaterEqual(rows['gem_damage']['value'] - rows['gem_reload']['value'], 0)

    def test_the_survival_gem_stays_first(self):
        for dmg in (0, 3, 40):
            rows = self.rows(damage_gems=dmg)
            self.assertEqual(max(rows, key=lambda g: rows[g]['value']), 'gem_regen', dmg)

    def boss_rows(self, damage_gems, rate_gems):
        perm = ['rune_strength', 'rune_focus']
        for r in perm:
            self.cat.items.setdefault(r, dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                              requirementName=None))
        ids = perm + ['gem_damage'] * damage_gems + ['gem_reload'] * rate_gems
        return {r['id']: r for r in A.rank_runes(self.cat, ids, ctx(2, permanent=perm), ['gem_damage', 'gem_reload'])}

    def test_a_build_whose_gem_is_damage_balances_fire_rate_against_it(self):
        early = self.boss_rows(0, 0)
        self.assertEqual(early['gem_damage']['value'], 50)             # its own gem, first
        self.assertGreater(early['gem_reload']['value'], 0)            # fire rate is no longer "nothing"
        late = self.boss_rows(40, 0)
        self.assertGreater(late['gem_reload']['value'], late['gem_damage']['value'])

    def test_a_build_with_both_gems_listed_is_left_alone(self):
        b = A.Build(self.cat, self.PERM, ctx(3, permanent=self.PERM))
        b.strategy.gems[:] = ['gem_damage', 'gem_reload']
        try:
            self.assertIsNone(A.offense_split(b))
        finally:
            b.strategy.gems[:] = ['gem_regen', 'gem_reload']

    def test_no_build_no_split(self):
        self.assertIsNone(A.offense_split(A.Build(self.cat, ['gem_damage'], ctx(3))))


class WeightCostsFireRate(unittest.TestCase):
    """Weight divides fire rate, so a heavy rune off the list costs any build whose gear is fire rate (Blood), not
    only the ones that cut weight (Status): the screenshot favoured Pierce (+80 weight) in a Blood run."""
    PERM = ['rune_bloodshots', 'rune_echo']

    def setUp(self):
        self.cat = Cat()
        for r, w in (('rune_bloodshots', 20.0), ('rune_echo', 0.0), ('rune_pierce', 80.0)):
            self.cat.items[r] = dict(id=r, typeName='rune', bonuses=[{'type': 'weight', 'amount': w}],
                                     unlockable=False, rare=False, requirementName=None)

    def value(self, rune, ids=None):
        rows = A.rank_runes(self.cat, ids or self.PERM, ctx(3, permanent=self.PERM), [rune])
        return rows[0]

    def test_a_heavy_rune_costs_a_blood_build(self):
        row = self.value('rune_pierce')
        self.assertIn('+80 weight', row['why'])
        self.assertLess(row['value'], A.config()['wall']['favor_min'])

    def test_the_builds_own_heavy_rune_is_free(self):
        self.assertNotIn('weight', self.value('rune_bloodshots')['why'])

    def test_a_heavy_weapons_build_does_not_pay_for_weight(self):
        s = A.strategies()['heavy']
        self.assertIsNone(s.weight_cost(self.cat, 'rune_pierce'))


class BloodGear(NoDamagePush, unittest.TestCase):
    """Blood gear is not all worth the same: the build's own mechanic (bloodlust duration) beats plain stats, and
    once you regenerate a lot of your max HP a survival-only item is worth less (the screenshot: Historia Orientalis
    against the Heart of Saint Hildegarde with 52 regen gems)."""
    PERM = ['rune_bloodlust', 'rune_echo']

    def setUp(self):
        self.cat = Cat()
        self.cat.settings = dict(baseHP=600, baseHPPerMark=10)
        for r in self.PERM:
            self.cat.items.setdefault(r, dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                              requirementName=None))
        self.cat.items['gem_regen'] = dict(id='gem_regen', typeName='gem', bonuses=[dict(type='regen', amount=6.0)],
                                           unlockable=False, rare=False, requirementName=None)
        for t, bonuses in (('t_duration', [('bloodlustDuration', 15.0), ('armor', 60.0)]),
                           ('t_regenmult', [('regenMultiplier', 50.0)])):
            self.cat.items[t] = dict(id=t, typeName='trinket', unlockable=False, rare=False, requirementName=None,
                                     bonuses=[dict(type=k, amount=a) for k, a in bonuses])

    def value(self, item, regen_gems):
        ids = self.PERM + ['gem_regen'] * regen_gems
        return A.build_value(self.cat, ids, ctx(2, permanent=self.PERM), item)

    def test_the_mechanic_beats_plain_stats_even_with_little_regen(self):
        self.assertGreater(self.value('t_duration', 5)['value'], self.value('t_regenmult', 5)['value'])

    def test_a_survival_only_item_loses_value_when_regen_is_already_high(self):
        low, high = self.value('t_regenmult', 5), self.value('t_regenmult', 60)
        self.assertEqual(low['value'], A.config()['gear'])
        self.assertLess(high['value'], low['value'])
        self.assertIn('regenerate', high['why'])

    def test_the_mechanic_item_is_not_cut_by_the_survival_rule(self):
        self.assertEqual(self.value('t_duration', 5)['value'], self.value('t_duration', 60)['value'])


class BloodMechanicOverTopRunes(unittest.TestCase):
    """The screenshot: a Blood run with Bloodlust, Echo and Shadow offered Shadow again over Bloodbile (slows enemies
    next to you, +3 pool duration): the build's own mechanic comes before the runes that are good everywhere."""
    def setUp(self):
        self.cat = Cat()
        for r in ('rune_bloodlust', 'rune_bloodbile', 'rune_echo', 'rune_shadow'):
            self.cat.items.setdefault(r, dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                              requirementName=None))

    def best(self, perm, options):
        return A.rank_runes(self.cat, perm, ctx(4, permanent=perm), options)[0]['id']

    def test_bloodbile_beats_a_first_shadow(self):
        self.assertEqual(self.best(['rune_bloodlust'], ['rune_shadow', 'rune_bloodbile']), 'rune_bloodbile')

    def test_bloodbile_beats_a_second_shadow_by_a_lot(self):
        perm = ['rune_bloodlust', 'rune_echo', 'rune_shadow']
        rows = {r['id']: r['value'] for r in A.rank_runes(self.cat, perm, ctx(4, permanent=perm),
                                                          ['rune_shadow', 'rune_bloodbile'])}
        self.assertGreater(rows['rune_bloodbile'] - rows['rune_shadow'], 20)

    def test_shadow_still_beats_a_plain_support_rune(self):
        self.assertEqual(self.best(['rune_bloodlust'], ['rune_shadow', 'rune_sidecannons']), 'rune_shadow')

    def test_the_mechanic_rune_is_blood_only(self):
        self.assertIn('rune_bloodbile', A.config()['archetypes']['blood']['focus'])


class ArmorOrRegen(NoDamagePush, unittest.TestCase):
    """One more Armor gem against one more Regen gem: each side's need is how far you are below enough of it (regen
    as a share of max HP, armor against a typical enemy's HP on this stage); a build's own gem leans a little."""
    PERM = ['rune_bloodlust', 'rune_echo']

    def setUp(self):
        self.cat = Cat()
        self.cat.settings = dict(baseHP=600, baseHPPerMark=10)
        self.cat.enemies = {'imp': [100, 400, 900, 1800, 2000, 2500], 'grunt': [400, 900, 1800, 3000, 4000, 5000]}
        for r in self.PERM:
            self.cat.items.setdefault(r, dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                              requirementName=None))
        for g, t, a in (('gem_regen', 'regen', 6.0), ('gem_armor', 'armor', 10.0), ('gem_reload', 'fireRate', 5.0)):
            self.cat.items[g] = dict(id=g, typeName='gem', bonuses=[dict(type=t, amount=a)], unlockable=False,
                                     rare=False, requirementName=None)

    def rows(self, regen, armor, stage=2):
        ids = self.PERM + ['gem_regen'] * regen + ['gem_armor'] * armor
        return {r['id']: r for r in A.rank_runes(self.cat, ids, ctx(stage, permanent=self.PERM),
                                                 ['gem_regen', 'gem_armor'])}

    def test_a_typical_enemy_is_the_middle_one_on_the_stage(self):
        self.assertEqual(A.C.typical_enemy_hp(self.cat, 3), 3000)

    def test_with_nothing_the_builds_own_gem_is_not_behind(self):
        rows = self.rows(0, 0)
        self.assertGreaterEqual(rows['gem_regen']['value'], rows['gem_armor']['value'])

    def test_lots_of_regen_and_no_armor_swings_to_armor(self):
        rows = self.rows(60, 0)
        self.assertGreater(rows['gem_armor']['value'], rows['gem_regen']['value'])

    def test_lots_of_armor_and_no_regen_goes_back_to_regen(self):
        rows = self.rows(0, 60)
        self.assertGreater(rows['gem_regen']['value'], rows['gem_armor']['value'])

    def test_the_other_gem_is_never_worth_nothing(self):
        for regen, armor in ((0, 0), (60, 0), (0, 60)):
            rows = self.rows(regen, armor)
            self.assertGreater(min(r['value'] for r in rows.values()), 30)

    def test_the_swing_is_capped(self):
        rows = self.rows(0, 400)
        self.assertLessEqual(rows['gem_regen']['value'] - rows['gem_armor']['value'], 12.0 + 1e-9)


class SurvivalIsNotUrgentEarly(NoDamagePush, unittest.TestCase):
    """Screenshots: on stage 1 a Blood run was told to take survival over rate of fire. Survival gems count in full only
    once the stage makes survival pressing."""
    PERM = ['rune_bloodlust', 'rune_echo']

    def setUp(self):
        t = ArmorOrRegen('test_a_typical_enemy_is_the_middle_one_on_the_stage')
        t.setUp()
        self.cat = t.cat

    def best(self, stage):
        rows = {r['id']: r for r in A.rank_runes(self.cat, self.PERM, ctx(stage, permanent=self.PERM),
                                                 ['gem_regen', 'gem_armor', 'gem_reload'])}
        return max(rows, key=lambda g: rows[g]['value'])

    def test_stage_one_takes_fire_rate_over_survival(self):
        self.assertEqual(self.best(0), 'gem_reload')

    def test_the_survival_gem_recovers_as_the_stages_go_on(self):
        def regen(stage):
            rows = A.rank_runes(self.cat, self.PERM, ctx(stage, permanent=self.PERM), ['gem_regen'])
            return rows[0]['value']
        self.assertGreater(regen(2), regen(0) + 3)


class ConfigIsChecked(unittest.TestCase):
    def test_the_shipped_config_has_every_required_key(self):
        A._check(A.config())

    def test_a_missing_key_is_named(self):
        bad = dict(A.config(), shop={'worth_min': 30}, pick=None)
        with self.assertRaises(ValueError) as cm:
            A._check(bad)
        self.assertIn('shop.build_chance', str(cm.exception))
        self.assertIn('pick.alt_margin', str(cm.exception))


class HolyIsAnotherWeapon(NoDamagePush, unittest.TestCase):
    """Adding any holy spell adds a whole damage source (Holy Laser strikes beside the gun on every shot): never
    off-build, worth more the lower your damage is for the stage; the damage gems get a boost then too."""
    PERM = ['rune_bloodlust', 'rune_echo']

    def setUp(self):
        t = ArmorOrRegen('test_a_typical_enemy_is_the_middle_one_on_the_stage')
        t.setUp()
        self.cat = t.cat
        for r in ('rune_holylaser', 'rune_holybash'):
            self.cat.items[r] = dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False, requirementName=None)
        self.cat.items['gem_damage'] = dict(id='gem_damage', typeName='gem', bonuses=[dict(type='baseDamage', amount=1.0)],
                                            unlockable=False, rare=False, requirementName=None)

    def row(self, item, stage, extra=()):
        ids = self.PERM + list(extra)
        return A.build_value(self.cat, ids, ctx(stage, permanent=self.PERM), item)

    def test_a_holy_spell_is_never_off_build(self):
        r = self.row('rune_holylaser', 1)
        self.assertEqual(r['short'], 'Damage')
        self.assertGreaterEqual(r['value'], 40)
        self.assertIn('whole new damage source', r['why'])

    def test_it_is_worth_more_when_damage_is_low(self):
        weak = self.row('rune_holylaser', 2)
        strong = self.row('rune_holylaser', 2, ['gem_damage'] * 3000)
        self.assertGreater(weak['value'], strong['value'] + 20)
        self.assertEqual(strong['value'], 40)

    def test_each_holy_spell_counts_as_a_weapon(self):
        g = A.Build(self.cat, self.PERM + ['rune_holybash'], ctx(2)).damage()
        self.assertEqual(g['weapons'], 2)

    def test_low_damage_boosts_the_damage_gem(self):
        weak = self.row('gem_damage', 2)
        strong = self.row('gem_damage', 2, ['gem_damage'] * 3000)
        self.assertGreater(weak['value'], strong['value'])


class HolyOwnRunesBeatShadow(unittest.TestCase):
    """Screenshot: a Holy Bash run was offered Shadow, Holy Cleanse and Damocles and favoured Shadow. Damocles (scales
    with armor like Holy Bash) and Holy Cleanse are the Holy build's own mechanic runes: above Echo and Shadow."""

    def test_damocles_and_cleanse_outrank_shadow_and_echo(self):
        cat = Cat()
        for r in ('rune_holybash', 'rune_damocles', 'rune_holyhammer', 'rune_shadow', 'rune_echo'):
            cat.items.setdefault(r, dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                         requirementName=None))
        perm = ['rune_holybash']
        rows = {r['id']: r['value'] for r in A.rank_runes(cat, perm, ctx(1, permanent=perm),
                                                          ['rune_shadow', 'rune_echo', 'rune_damocles', 'rune_holyhammer'])}
        self.assertGreater(rows['rune_damocles'], max(rows['rune_shadow'], rows['rune_echo']))
        self.assertGreater(rows['rune_holyhammer'], max(rows['rune_shadow'], rows['rune_echo']))


class HolyTakesBurstDamage(unittest.TestCase):
    """A Holy run offered Avenge, Silver Bullet and Pierce: Pierce and Silver Bullet are burst damage the Holy build
    wants (it does not mind their weight); Avenge is a regen multiplier, not a holy weapon."""

    def test_pierce_then_silver_bullet_over_avenge(self):
        cat = Cat()
        cat.items['rune_avenge'] = dict(id='rune_avenge', typeName='rune', bonuses=[dict(type='regenMultiplier', amount=40.0),
                                        dict(type='revenge', amount=40.0)], unlockable=False, rare=False, requirementName=None)
        for r, b in (('rune_pierce', [dict(type='pierce', amount=2.0), dict(type='weight', amount=80.0)]),
                     ('rune_silverbullet', [dict(type='silverBullet', amount=40.0), dict(type='weight', amount=40.0)]),
                     ('rune_holybash', [])):
            cat.items[r] = dict(id=r, typeName='rune', bonuses=b, unlockable=False, rare=False, requirementName=None)
        perm = ['rune_holybash']
        rows = A.rank_runes(cat, perm, ctx(2, permanent=perm), ['rune_avenge', 'rune_silverbullet', 'rune_pierce'])
        self.assertEqual([r['id'] for r in rows], ['rune_pierce', 'rune_silverbullet', 'rune_avenge'])
        self.assertLess(rows[-1]['value'], 0)

    def test_holy_shows_no_weight_stance(self):
        self.assertIsNone(A.strategies()['holy'].weight_stance())


class HolyGemValue(unittest.TestCase):
    """The Holy gem (+3% holy cooldown) is worth its place (50) plus or minus up to 12: one more gem fires the holy
    effects cooldown/after - 1 more often (HolyCooldown = 14 / (1 + T/100), never below the fervor duration), times
    holy_gem.weight, against the better damage gem, on the damage / fire rate scale (a 4x ratio is the whole swing)."""
    PERM = ['rune_holybash']

    def setUp(self):
        t = ArmorOrRegen('test_a_typical_enemy_is_the_middle_one_on_the_stage')
        t.setUp()
        self.cat = t.cat
        self.cat.settings.update(baseDamage=6, baseHolyCooldown=14.0, baseHolyDuration=3.0)
        for g, ty, a in (('gem_holy', 'holyCooldown', 3.0), ('gem_damage', 'baseDamage', 1.0),
                         ('gem_reload', 'fireRate', 5.0)):
            self.cat.items[g] = dict(id=g, typeName='gem', bonuses=[dict(type=ty, amount=a)], unlockable=False,
                                     rare=False, requirementName=None)
        self.cat.items['rune_holybash'] = dict(id='rune_holybash', typeName='rune', unlockable=False, rare=False,
                                               requirementName=None, bonuses=[dict(type='holyBashAmount', amount=1.0)])
        self.cat.items['trinket_fervor'] = dict(id='trinket_fervor', typeName='trinket', unlockable=False, rare=False,
                                                requirementName=None, bonuses=[dict(type='holyDamage', amount=30.0)])

    def holy(self, extra=(), stage=1):
        ids = self.PERM + list(extra)
        return A.build_value(self.cat, ids, ctx(stage, permanent=self.PERM), 'gem_holy')

    def test_the_gain_is_the_cooldown_over_the_new_cooldown(self):
        g = A.C.holy_cooldown_gain(self.cat, self.PERM + ['gem_holy'] * 13)         # T = 39
        self.assertAlmostEqual(g['cooldown'], 14 / 1.39)
        self.assertAlmostEqual(g['after'], 14 / 1.42)
        self.assertAlmostEqual(g['gain'], 1.42 / 1.39 - 1)

    def test_at_the_fervor_floor_one_more_gem_adds_nothing(self):
        ids = self.PERM + ['trinket_fervor'] + ['gem_holy'] * 200          # 600%: 2.0 s, below the 3.0 s window
        g = A.C.holy_cooldown_gain(self.cat, ids)
        self.assertEqual((g['cooldown'], g['gain']), (3.0, 0.0))

    def test_no_floor_without_a_holy_fervor(self):
        g = A.C.holy_cooldown_gain(self.cat, self.PERM + ['gem_holy'] * 200)
        self.assertEqual(g['floor'], 0.0)

    SPELLS = ['rune_holybash', 'rune_holycollapse', 'rune_holybullet']      # three holy spells: 75% of your damage

    def spells(self, extra=(), item='gem_holy', stage=1):
        ids = self.SPELLS + list(extra)
        return A.build_value(self.cat, ids, ctx(stage, permanent=self.SPELLS), item)

    def test_the_value_falls_as_the_cooldown_is_already_cut(self):
        base = ['gem_damage'] * 40
        self.assertGreater(self.spells(base)['value'], self.spells(base + ['gem_holy'] * 80)['value'])

    def test_a_big_damage_stack_makes_the_holy_gem_the_better_one(self):
        r = self.spells(['gem_damage'] * 400 + ['gem_reload'] * 400)
        self.assertGreater(r['value'], 50)
        self.assertIn('one more gem fires the holy effects', r['why'])

    def test_the_swing_is_capped(self):
        swing = A.config()['holy_gem']['swing']
        for extra in ([], ['gem_holy'] * 300, ['gem_damage'] * 5000):
            self.assertLessEqual(abs(self.holy(extra)['value'] - 50), swing + 1e-9)

    def test_a_damage_gem_is_credited_only_for_the_damage_it_raises(self):
        """Holy Bash (armor x 3), Collapse (max HP) and Bullet do not scale with base damage; the gun and Holy Laser do."""
        S = A.config()['damage']['source_runes']
        sc = A.config()['holy_gem']['scaling_runes']
        self.assertEqual(A.C.base_damage_share([], S, sc), 1.0)
        self.assertEqual(A.C.base_damage_share(['rune_holylaser'], S, sc), 1.0)        # gun + laser: all of it
        self.assertEqual(A.C.base_damage_share(self.SPELLS, S, sc), 0.25)
        self.assertEqual(A.C.base_damage_share(self.SPELLS + ['rune_holylaser'], S, sc), 0.4)

    def test_the_holy_share_grows_with_every_holy_spell(self):
        S = A.config()['damage']['source_runes']
        self.assertEqual([A.C.holy_share(self.SPELLS[:n], S) for n in range(4)], [0.0, 0.5, 2 / 3.0, 0.75])


class HolyCooldownTrinket(unittest.TestCase):
    """A holy cooldown trinket against damage (+5% of a damage item). +100% cooldown reduction is worth a lot while it
    buys firing rate (14 s down to 7 s doubles the holy damage) and little at the fervor floor, where it buys none."""
    SPELLS = HolyGemValue.SPELLS

    def setUp(self):
        t = HolyGemValue('test_the_swing_is_capped')
        t.setUp()
        self.cat = t.cat
        self.cat.items['trinket_holycd'] = dict(id='trinket_holycd', typeName='trinket', unlockable=False, rare=False,
                                                requirementName=None, bonuses=[dict(type='holyCooldown', amount=100.0)])
        self.cat.items['trinket_fervor'] = dict(id='trinket_fervor', typeName='trinket', unlockable=False, rare=False,
                                                requirementName=None, bonuses=[dict(type='holyDamage', amount=30.0)])
        self.swing = A.config()['holy_gem']['swing']

    def value(self, extra=(), spells=None):
        spells = self.SPELLS if spells is None else spells
        ids = spells + list(extra)
        return A.build_value(self.cat, ids, ctx(1, permanent=spells), 'trinket_holycd')

    def test_cooldown_leads_while_it_buys_a_lot(self):
        r = self.value()
        self.assertAlmostEqual(r['value'], A.config()['gear'] + self.swing)
        self.assertIn('fires the holy effects 100% more often', r['why'])
        self.assertIn('75% of your damage is holy', r['why'])

    def test_damage_leads_at_the_floor_where_it_buys_nothing(self):
        r = self.value(['trinket_fervor'] + ['gem_holy'] * 200)             # 600%: below the 3 s fervor window
        self.assertAlmostEqual(r['value'], A.config()['gear'] - self.swing)
        self.assertIn('at its 3.0s floor', r['why'])

    def test_it_falls_as_the_cooldown_is_cut(self):
        vals = [self.value(['trinket_fervor'] + ['gem_holy'] * n)['value'] for n in (0, 40, 80, 120, 160)]
        self.assertEqual(vals, sorted(vals, reverse=True))
        self.assertGreater(vals[0], vals[-1])

    def test_it_is_worth_more_the_more_of_your_damage_is_holy(self):
        one, three = self.value(spells=self.SPELLS[:1]), self.value()
        self.assertGreaterEqual(three['value'], one['value'])
        self.assertIn('50% of your damage is holy', one['why'])

    def test_no_holy_effect_no_adjustment(self):
        ids = ['gem_holy'] * 3
        row = A.build_value(self.cat, ids, ctx(1), 'trinket_holycd')
        self.assertNotIn('holy cooldown', row['why'])

    def test_the_boss_fight_halving_is_not_counted(self):
        g = A.C.holy_cooldown_gain(self.cat, self.SPELLS, amount=100.0)
        self.assertAlmostEqual(g['cooldown'], 14.0)                     # not 7.0


class DamageFromLevelTwo(unittest.TestCase):
    """From level 2 (stage index 1 up) runs are won on damage: a survival gem (armor, regen) is never taken over a damage
    gem there, whatever the survival need, a holy spell is worth a lot and any item that adds damage is gear."""
    PERM = ['rune_bloodlust', 'rune_echo']

    def setUp(self):
        t = ArmorOrRegen('test_a_typical_enemy_is_the_middle_one_on_the_stage')
        t.setUp()
        self.cat = t.cat
        for g, ty, a in (('gem_damage', 'baseDamage', 1.0), ('gem_reload', 'fireRate', 5.0)):
            self.cat.items[g] = dict(id=g, typeName='gem', bonuses=[dict(type=ty, amount=a)], unlockable=False,
                                     rare=False, requirementName=None)
        self.cat.items['rune_holylaser'] = dict(id='rune_holylaser', typeName='rune', bonuses=[], unlockable=False,
                                                rare=False, requirementName=None)

    def rows(self, stage, extra=()):
        ids = self.PERM + list(extra)
        return {r['id']: r for r in A.rank_runes(self.cat, ids, ctx(stage, permanent=self.PERM),
                                                 ['gem_damage', 'gem_reload', 'gem_regen', 'gem_armor'])}

    def test_level_two_on_never_pick_survival_over_damage(self):
        for stage in (1, 2, 3, 4, 5):
            for extra in ((), ['gem_damage'] * 3000, ['gem_damage'] * 60 + ['gem_reload'] * 60):
                rows = self.rows(stage, extra)
                best = max(rows, key=lambda g: rows[g]['value'])
                self.assertIn(best, ('gem_damage', 'gem_reload'), (stage, len(extra)))
                self.assertGreater(min(rows['gem_damage']['value'], rows['gem_reload']['value']) + 5,
                                   max(rows['gem_regen']['value'], rows['gem_armor']['value']))

    def test_strength_beats_goliath_from_level_two(self):
        """Screenshot, level 6 (and now level 2 on): Strength or Goliath, and Goliath was advised."""
        self.cat.items['rune_strength'] = dict(id='rune_strength', typeName='rune', unlockable=False, rare=False,
                                               requirementName=None, bonuses=[dict(type='baseDamage', amount=16.0),
                                                                              dict(type='weight', amount=20.0)])
        self.cat.items['rune_giant'] = dict(id='rune_giant', typeName='rune', unlockable=False, rare=False,
                                            requirementName=None, bonuses=[dict(type='maxHPPerLevel', amount=600.0)])
        for stage in (1, 2, 3, 4, 5):
            rows = {r['id']: r for r in A.rank_runes(self.cat, self.PERM, ctx(stage, permanent=self.PERM),
                                                     ['rune_strength', 'rune_giant'])}
            self.assertGreater(rows['rune_strength']['value'], rows['rune_giant']['value'] + 20, stage)
        early = {r['id']: r for r in A.rank_runes(self.cat, self.PERM, ctx(0, permanent=self.PERM),
                                                  ['rune_strength', 'rune_giant'])}
        self.assertGreater(early['rune_giant']['value'], early['rune_strength']['value'])    # level 1: unchanged

    def test_level_one_is_open_and_level_two_is_not(self):
        self.assertFalse(A.Build(self.cat, self.PERM, ctx(0, permanent=self.PERM)).late())
        self.assertTrue(A.Build(self.cat, self.PERM, ctx(1, permanent=self.PERM)).late())

    def test_any_item_that_adds_damage_is_gear_whatever_the_build(self):
        """Screenshot, level 2, Holy Laser (the Laser build): the Hand of Saint Maurice (armor 30, damage +5%) for 1750
        was not on the plan: no build lists damage gear. A survival-only item is not gear, a max HP trade is not."""
        for iid, bonuses in (('t_hand', [('armor', 30.0), ('damageMultiplier', 5.0)]), ('t_armor', [('armor', 30.0)]),
                             ('t_nail', [('baseDamage', 9.0), ('healthMultiplier', -20.0)])):
            self.cat.items[iid] = dict(id=iid, typeName='trinket', unlockable=False, rare=False, requirementName=None,
                                       bonuses=[dict(type=t, amount=a) for t, a in bonuses])
        for have in (['rune_holylaser'], ['rune_plague']):              # Holy, and a build that lists no damage gear
            for stage in (1, 3):
                r = A.build_value(self.cat, have, ctx(stage), 't_hand')
                self.assertGreater(r['value'], A.config()['gear'], (have, stage))
                self.assertIn('damage', r['why'], (have, stage))
                self.assertIsNone(A.build_value(self.cat, have, ctx(stage), 't_armor')['value']
                                  if have == ['rune_plague'] else None)
                self.assertIsNone(A.build_value(self.cat, have, ctx(stage), 't_nail')['value']
                                  if have == ['rune_plague'] else None)
        self.assertIsNone(A.build_value(self.cat, ['rune_plague'], ctx(0), 't_hand')['value'])      # level 1: open

    def test_a_holy_spell_is_worth_a_lot_late_whatever_your_damage(self):
        r = A.build_value(self.cat, self.PERM + ['gem_damage'] * 3000, ctx(4, permanent=self.PERM), 'rune_holylaser')
        self.assertGreaterEqual(r['value'], 70)


class StatusRunesWithHighFireRate(unittest.TestCase):
    """Burn and plague scale with hits, so a high fire rate is what powers Status: in a Blood run with a big fire rate
    pool Fire and Plague are real picks, not a pivot away (the screenshot banned Plague)."""
    PERM = ['rune_bloodlust', 'rune_echo']

    def setUp(self):
        self.cat = Cat()
        for r in ('rune_bloodlust', 'rune_plague', 'rune_fire', 'rune_echo'):
            self.cat.items.setdefault(r, dict(id=r, typeName='rune', bonuses=[], unlockable=False, rare=False,
                                              requirementName=None))
        self.cat.items['gem_reload'] = dict(id='gem_reload', typeName='gem', bonuses=[dict(type='fireRate', amount=5.0)],
                                            unlockable=False, rare=False, requirementName=None)

    def value(self, rune, fire_gems):
        ids = self.PERM + ['gem_reload'] * fire_gems
        return A.build_value(self.cat, ids, ctx(4, permanent=self.PERM), rune)

    def test_plague_is_a_real_pick_with_a_big_fire_rate(self):
        row = self.value('rune_plague', 60)
        self.assertGreaterEqual(row['value'], A.config()['wall']['favor_min'])
        self.assertIn('fire rate powers Status', row['why'])
        self.assertNotIn('away from', row['why'])

    def test_with_little_fire_rate_it_is_still_a_pivot_away(self):
        row = self.value('rune_plague', 3)
        self.assertIn('away from your Blood build', row['why'])
        self.assertLess(row['value'], A.config()['wall']['favor_min'])

    def test_more_fire_rate_is_worth_more_up_to_a_cap(self):
        v = [self.value('rune_plague', n)['value'] for n in (21, 40, 60, 200)]
        self.assertLess(v[0], v[1])
        self.assertLessEqual(v[2], v[3] + 1e-9)
        self.assertAlmostEqual(v[3], A.config()['value']['synergy_max'] * 100)

    def test_the_builds_own_runes_are_not_touched(self):
        row = A.build_value(self.cat, self.PERM, ctx(4, permanent=self.PERM), 'rune_bloodlust')
        self.assertNotIn('powers', row['why'])


class WeightScalesWithFireRateLost(unittest.TestCase):
    """The cost of a heavy rune is the share of your fire rate it takes, from the weight you carry now."""
    PERM = ['rune_bloodshots', 'rune_echo']

    def setUp(self):
        self.cat = Cat()
        for r, w in (('rune_bloodshots', 20.0), ('rune_echo', 0.0), ('rune_pierce', 80.0), ('rune_destroyer', 160.0)):
            self.cat.items[r] = dict(id=r, typeName='rune', bonuses=[dict(type='weight', amount=w)], unlockable=False,
                                     rare=False, requirementName=None)

    def cost(self, rune, ids):
        s = A.strategies()['blood']
        return s.weight_cost(self.cat, rune, ids)[0]

    def test_destroyer_costs_more_than_pierce(self):
        self.assertGreater(self.cost('rune_destroyer', self.PERM), self.cost('rune_pierce', self.PERM))

    def test_the_same_rune_costs_less_on_top_of_a_lot_of_weight(self):
        heavy = self.PERM + ['rune_destroyer']
        self.assertLess(self.cost('rune_pierce', heavy), self.cost('rune_pierce', self.PERM))

    def test_the_reason_names_the_share_of_fire_rate(self):
        self.assertIn('57% of your fire rate', A.strategies()['blood'].weight_cost(self.cat, 'rune_destroyer', self.PERM)[1])


class PanelWordsOnce(unittest.TestCase):
    def test_a_word_is_shown_once_even_from_two_ids(self):
        """The screenshot: 'Holy Bash · Aura · Aura'. Elemental and Status both open through rune_aura; the panel
        lists each name once."""
        cat = Cat()
        ids = ['rune_aura', 'rune_holybash']
        self.assertEqual(A.panel_words(cat, ids + ['rune_aura']), ['Aura', 'Holybash'])


class HolyArmor(unittest.TestCase):
    """The screenshot: a Holy build offered to ban Damocles. Holy Bash grants armor and armor multiplier, and so does
    Damocles, so armor is Holy's: Damocles is a Holy support rune and positive armor items are Holy gear."""

    def setUp(self):
        self.cat = Cat()
        self.cat.items['rune_damocles'] = dict(id='rune_damocles', typeName='rune', bonuses=[], unlockable=False,
                                               rare=False, requirementName=None)
        self.cat.items['trinket_heavyarmor'] = dict(id='trinket_heavyarmor', typeName='trinket',
                                                    bonuses=[{'type': 'armor', 'amount': 80.0}], unlockable=False,
                                                    rare=False, requirementName=None)

    def test_damocles_is_holy_support(self):
        self.assertIn('rune_damocles', A.config()['archetypes']['holy']['support'])
        row = A.build_value(self.cat, ['rune_holybash'], ctx(2, permanent=['rune_holybash']), 'rune_damocles')
        self.assertEqual(row['archetype'], 'holy')
        self.assertGreater(row['value'], 0)

    def test_a_positive_armor_item_is_holy_gear(self):
        out = A.build_items(self.cat, ['rune_holybash'], ctx(2, permanent=['rune_holybash']), ['trinket_heavyarmor'])
        self.assertEqual(out, {'trinket_heavyarmor': 'Holy'})

    def test_venetian_scales_is_holy_gear(self):
        """The screenshot: Venetian Scales (+10 armor per 1000 gold) on the shelf of a Holy build."""
        self.cat.items['trinket_goldtoarmor'] = dict(id='trinket_goldtoarmor', typeName='trinket',
                                                     bonuses=[{'type': 'goldToArmor', 'amount': 10.0}],
                                                     unlockable=False, rare=False, requirementName=None)
        out = A.build_items(self.cat, ['rune_holybash'], ctx(2, permanent=['rune_holybash']), ['trinket_goldtoarmor'])
        self.assertEqual(out, {'trinket_goldtoarmor': 'Holy'})

    def test_a_holy_weapon_beats_lightning_for_a_holy_build(self):
        """The screenshot: a Holy build with 2 Holy Collapse and 139.5% holy cooldown reduction, the gate offering
        Holy Laser and Lightning: Holy Laser is the holy weapon, so it is the Holy build's support and wins."""
        self.cat.items['rune_holylaser'] = dict(id='rune_holylaser', typeName='rune',
                                                bonuses=[{'type': 'holyLaser', 'amount': 1.0}], unlockable=False,
                                                rare=False, requirementName=None)
        self.cat.items['rune_lightning'] = dict(id='rune_lightning', typeName='rune',
                                                bonuses=[{'type': 'lightning', 'amount': 1.0},
                                                         {'type': 'weight', 'amount': 25.0}],
                                                unlockable=False, rare=False, requirementName=None)
        c = ctx(2, permanent=['rune_holybash'])
        laser = A.build_value(self.cat, ['rune_holybash'], c, 'rune_holylaser')
        lightning = A.build_value(self.cat, ['rune_holybash'], c, 'rune_lightning')
        self.assertEqual(laser['archetype'], 'holy')
        self.assertGreater(laser['value'], lightning['value'])

    def test_holy_cooldown_stacking_makes_holy_runes_worth_more(self):
        """The screenshot: 139.5% holy cooldown reduction, two Holy Collapse. The more holy cooldown you have, the more
        the holy weapon is worth, up to the cap; with no holy effect in the build, cooldown alone does nothing."""
        self.cat.items['rune_holybash'] = dict(id='rune_holybash', typeName='rune',
                                               bonuses=[{'type': 'holyBashAmount', 'amount': 1.0}], unlockable=False,
                                               rare=False, requirementName=None)
        self.cat.items['rune_holyfervor'] = dict(id='rune_holyfervor', typeName='rune',
                                                 bonuses=[{'type': 'holyFervorDuration', 'amount': 1.0}], unlockable=False,
                                                 rare=False, requirementName=None)
        self.cat.items['trinket_holycd'] = dict(id='trinket_holycd', typeName='trinket',
                                                bonuses=[{'type': 'holyCooldown', 'amount': 139.5}], unlockable=False,
                                                rare=False, requirementName=None)
        c = ctx(2, permanent=['rune_holybash'])
        plain = A.build_value(self.cat, ['rune_holybash'], c, 'rune_holyfervor')['value']
        stacked = A.build_value(self.cat, ['rune_holybash', 'trinket_holycd'], c, 'rune_holyfervor')['value']
        self.assertGreater(stacked, plain)
        self.assertAlmostEqual(A.strategies()['holy'].stack_bonus(self.cat, ['rune_holybash', 'trinket_holycd']),
                               0.14, places=2)
        self.assertEqual(A.strategies()['holy'].stack_bonus(self.cat, ['trinket_holycd']), 0.0)  # no holy effect

    def test_survival_is_one_family_for_regen_and_armor(self):
        """Survival groups what keeps you alive; a Holy build wants all of it, not one effect at a time."""
        wanted = A.strategies()['holy'].wanted
        self.assertTrue({'armor', 'regen', 'regenMultiplier', 'maxHPPerLevel', 'holyRegen', 'holyDamage'} <= wanted)
        self.assertFalse('fireRate' in wanted)
        self.cat.items['trinket_armorregen'] = dict(id='trinket_armorregen', typeName='trinket',
                                                    bonuses=[{'type': 'armor', 'amount': 30.0},
                                                             {'type': 'regenMultiplier', 'amount': 15.0}],
                                                    unlockable=False, rare=False, requirementName=None)
        out = A.build_items(self.cat, ['rune_holybash'], ctx(2, permanent=['rune_holybash']), ['trinket_armorregen'])
        self.assertEqual(out, {'trinket_armorregen': 'Holy'})

    def test_l33_manuscript_is_holy_gear(self):
        """The screenshot: L.33 Manuscript (30 armor converts to 1 damage) on a Holy shelf, 2750 gold."""
        self.cat.items['trinket_damageperarmor'] = dict(id='trinket_damageperarmor', typeName='trinket',
                                                        bonuses=[{'type': 'baseDamagePerArmor', 'amount': 30.0}],
                                                        unlockable=False, rare=False, requirementName=None)
        out = A.build_items(self.cat, ['rune_holybash'], ctx(2, permanent=['rune_holybash']), ['trinket_damageperarmor'])
        self.assertEqual(out, {'trinket_damageperarmor': 'Holy'})



    def test_manuscript_beats_a_plain_damage_trinket_for_holy_at_level_4(self):
        """The screenshot (level 4, Holy Bash, 5463 gold, both 2750): the shelf said Hand of Saint Ladislas and
        reroll, the L.33 Manuscript only 'survival only'. 30 armor is 1 base damage and Holy stacks armor (Bash
        gives armor and armor %), so the Manuscript is the damage item for Holy and comes first."""
        self.cat.items['trinket_damageperarmor'] = dict(id='trinket_damageperarmor', typeName='trinket',
                                                        bonuses=[{'type': 'baseDamagePerArmor', 'amount': 30.0}],
                                                        unlockable=False, rare=False, requirementName=None)
        self.cat.items['trinket_damagemultiplier'] = dict(id='trinket_damagemultiplier', typeName='trinket',
                                                          bonuses=[{'type': 'damageMultiplier', 'amount': 25.0}],
                                                          unlockable=False, rare=False, requirementName=None)
        c = ctx(3, permanent=['rune_holybash'])
        val = lambda i: A.build_value(self.cat, ['rune_holybash'], c, i)
        man, hand = val('trinket_damageperarmor'), val('trinket_damagemultiplier')
        self.assertGreater(man['value'], hand['value'])
        self.assertNotIn('survival only', man['why'])
        self.assertIn('armor', man['why'])


class HolyTakesEveryHolyRune(unittest.TestCase):
    """The log (level 4, Holy Bash and Holy Laser owned): Strength 70 (the damage floor) against Holy Fervor 57 said
    Strength. Going Holy, every holy rune adds to it: Holy Fervor wins."""

    def test_holy_fervor_beats_strength_at_level_4(self):
        cat = Cat()
        cat.items['rune_holyfervor'] = dict(cat.items['rune_holyfervor'],
                                            bonuses=[{'type': 'holyFervorDuration', 'amount': 20.0}])
        cat.items['rune_holybash'] = dict(cat.items['rune_holybash'], bonuses=[{'type': 'holyBashAmount', 'amount': 10.0}])
        cat.items['rune_strength'] = dict(cat.items['rune_strength'], bonuses=[{'type': 'baseDamage', 'amount': 10.0}])
        perm = ['rune_holybash', 'rune_holylaser']
        b = A.Build(cat, perm, ctx(3, permanent=perm))
        fervor = A.rune_fit('rune_holyfervor', b)
        strength = A.rune_fit('rune_strength', b)
        self.assertGreater(fervor[0], strength[0])
        self.assertEqual(fervor[3], 'Holy')


class StrictWall(unittest.TestCase):
    """The screenshot (level 5, a firm Holy build): the wall favored Noise and Haste at 70 because any rune that adds
    damage is floored there. Favors judge what persists and, once committed, need committed_min."""

    def setUp(self):
        import advice as AD
        self.AD = AD
        self.cat = Cat()
        for r in ('rune_noise', 'rune_haste'):
            self.cat.items[r] = dict(id=r, typeName='rune', unlockable=False, rare=False, requirementName=None,
                                     bonuses=[{'type': 'fireRate', 'amount': 20.0}])
        self.cat.items['rune_holybash'] = dict(self.cat.items['rune_holybash'],
                                               bonuses=[{'type': 'holyBashAmount', 'amount': 10.0}])
        self.cat.items['rune_holyfervor'] = dict(self.cat.items['rune_holyfervor'],
                                                 bonuses=[{'type': 'holyFervorDuration', 'amount': 20.0}])
        self.perm = ['rune_holybash', 'rune_holycollapse', 'rune_holylaser']
        self.ids, self.c = list(self.perm), ctx(4, permanent=self.perm)

    def value(self, rune):
        return self.AD.rune_plan(self.cat, self.ids, self.c, pool=[rune])[0]['value']

    def test_the_bar_rises_once_committed(self):
        self.assertEqual(self.AD.favor_min(self.cat, self.ids, self.c), 55)
        self.assertEqual(self.AD.favor_min(self.cat, [], ctx(0)), 20)

    def test_noise_and_haste_are_below_it_and_holy_fervor_is_above(self):
        bar = self.AD.favor_min(self.cat, self.ids, self.c)
        self.assertLess(self.value('rune_noise'), bar)
        self.assertLess(self.value('rune_haste'), bar)
        self.assertGreaterEqual(self.value('rune_holyfervor'), bar)


class HolyArmorGem(unittest.TestCase):
    """The screenshot (level 4, Holy Bash and Holy Laser, 403 armor): a gate of +1 damage or +10 armor said Damage.
    Holy Bash hits for armor x 3 and Damocles scales with armor, so until you have a lot of armor the Armor gem is the
    Holy build's damage gem."""

    def setUp(self):
        self.cat = Cat()
        self.cat.settings = dict(baseHP=600, baseHPPerMark=10, baseDamage=6)
        self.cat.enemies = {}
        self.cat.items['gem_armor'] = dict(self.cat.items['gem_armor'], bonuses=[{'type': 'armor', 'amount': 10.0}])
        self.cat.items['gem_damage'] = dict(self.cat.items['gem_damage'], bonuses=[{'type': 'baseDamage', 'amount': 1.0}])
        self.cat.items['gem_reload'] = dict(id='gem_reload', typeName='gem', unlockable=False, rare=False,
                                            requirementName=None, bonuses=[{'type': 'fireRate', 'amount': 5.0}])
        self.cat.items['trinket_armor'] = dict(id='trinket_armor', typeName='trinket', unlockable=False, rare=False,
                                               requirementName=None, bonuses=[{'type': 'armor', 'amount': 400.0}])
        self.cat.items['trinket_dmg'] = dict(id='trinket_dmg', typeName='trinket', unlockable=False, rare=False,
                                             requirementName=None, bonuses=[{'type': 'baseDamage', 'amount': 25.0}])
        self.c = ctx(3, permanent=['rune_holybash', 'rune_holylaser'])

    def vals(self, ids):
        v = lambda i: A.build_value(self.cat, ids, self.c, i)
        return v('gem_armor'), v('gem_damage')

    def test_armor_leads_until_you_have_a_lot(self):
        armor, dmg = self.vals(['rune_holybash', 'rune_holylaser', 'trinket_armor', 'trinket_dmg'])
        self.assertGreater(armor['value'], dmg['value'])
        self.assertIn('armor is damage', armor['why'])

    def test_damage_leads_again_with_a_lot_of_armor(self):
        self.cat.items['trinket_armor']['bonuses'] = [{'type': 'armor', 'amount': 5000.0}]
        armor, dmg = self.vals(['rune_holybash', 'rune_holylaser', 'trinket_armor', 'trinket_dmg'])
        self.assertLess(armor['value'], dmg['value'])


class HurtTakesRegen(unittest.TestCase):
    """Below half HP the Regen gem is a health potion (the game: GainHP(5 x Regen()) on pickup, docs/FORMULAS.md): it
    leads the other survival gem."""

    def setUp(self):
        HolyArmorGem.setUp(self)                                      # the same Holy build (not its tests)
        self.cat.items['gem_regen'] = dict(id='gem_regen', typeName='gem', unlockable=False, rare=False,
                                           requirementName=None, bonuses=[{'type': 'regen', 'amount': 6.0}])
        self.ids = ['rune_holybash', 'rune_holylaser', 'trinket_armor', 'trinket_dmg']

    def vals(self, hp):
        c = dict(self.c, hp=hp)
        v = lambda i: A.build_value(self.cat, self.ids, c, i)
        return v('gem_regen'), v('gem_armor')

    def test_regen_leads_armor_when_hurt_and_not_when_healthy(self):
        top = A.C.vitals(self.cat, self.ids, self.c)['hp']
        regen, armor = self.vals(top * 0.3)
        self.assertGreater(regen['value'], armor['value'])
        self.assertIn('heals about', regen['why'])
        regen, armor = self.vals(top * 0.9)
        self.assertLess(regen['value'], armor['value'])
        regen, armor = self.vals(0)                                    # HP unknown: no change
        self.assertLess(regen['value'], armor['value'])

    def test_the_heal_is_five_times_regen_capped_at_the_missing_hp(self):
        b = A.Build(self.cat, self.ids, dict(self.c, hp=100))
        share, heal = A.hurt_heal(b)
        self.assertAlmostEqual(heal, 5 * (12 + 6))
        top = A.C.vitals(self.cat, self.ids, self.c)['hp']
        b = A.Build(self.cat, self.ids, dict(self.c, hp=top * 0.49))
        self.assertAlmostEqual(A.hurt_heal(b)[1], 5 * 18)
        self.assertIsNone(A.hurt_heal(A.Build(self.cat, self.ids, dict(self.c, hp=top * 0.5))))


class HolyAffinityAnyBuild(unittest.TestCase):
    """In game (0.9016): with Holy Laser (then its own Laser build) or Holy Hammer (then no build) a Holy cooldown trinket and the
    Holy gem were never recommended, because an item was gear only for the build in focus and only that build's own
    config named holy gear. The game's own rule (Player.HasHoly: some owned item has a holy effect) decides instead:
    with a holy effect in your items, holy items feed it whatever the build is called."""

    def setUp(self):
        self.cat = Cat()
        for rune, kind in (('rune_holylaser', 'holyLaser'), ('rune_holybash', 'holyBashAmount'),
                           ('rune_holyfervor', 'holyFervorDuration')):
            self.cat.items[rune] = dict(self.cat.items[rune], bonuses=[{'type': kind, 'amount': 10.0}])
        self.cat.items['rune_holyhammer'] = dict(id='rune_holyhammer', typeName='rune', unlockable=False, rare=False,
                                                 requirementName=None, bonuses=[{'type': 'holyHammer', 'amount': 1.0}])
        self.cat.items['trinket_holycdms'] = dict(id='trinket_holycdms', typeName='trinket', unlockable=False,
                                                 rare=False, requirementName=None,
                                                 bonuses=[{'type': 'holyCooldown', 'amount': 50.0}])
        self.cat.items['trinket_holycdmaxhp'] = dict(
            id='trinket_holycdmaxhp', typeName='trinket', unlockable=False, rare=False, requirementName=None,
            bonuses=[{'type': 'holyCooldown', 'amount': 100.0}, {'type': 'healthMultiplier', 'amount': -20.0}])
        self.cat.items['trinket_fireonly'] = dict(id='trinket_fireonly', typeName='trinket', unlockable=False,
                                                 rare=False, requirementName=None,
                                                 bonuses=[{'type': 'weight', 'amount': 5.0}])

    def value(self, ids, iid, stage=0):
        return A.build_value(self.cat, ids, ctx(stage), iid)

    def test_holy_laser_build_is_told_to_buy_holy_cooldown(self):
        r = self.value(['rune_holylaser'], 'trinket_holycdms')
        self.assertEqual(A.Build(self.cat, ['rune_holylaser'], ctx(0)).focus, 'holy')      # one Holy build
        self.assertIsNotNone(r['value'])
        self.assertGreaterEqual(r['value'], A.config()['gear'])
        self.assertIn('Holy', r['why'])

    def test_holy_hammer_with_no_build_is_told_to_buy_holy_cooldown(self):
        self.assertEqual(A.Build(self.cat, ['rune_holyhammer'], ctx(0)).focus, 'holy')
        r = self.value(['rune_holyhammer'], 'trinket_holycdms')
        self.assertGreaterEqual(r['value'] or 0, A.config()['gear'])

    def test_the_holy_gem_counts_too(self):
        self.cat.items['gem_holy'] = dict(self.cat.items['gem_holy'], bonuses=[{'type': 'holyCooldown', 'amount': 3.0}])
        r = self.value(['rune_holylaser'], 'gem_holy')
        self.assertIsNotNone(r['value'])
        self.assertIn('Holy', r['why'])

    def test_no_holy_effect_no_holy_gear(self):
        """Holy cooldown does nothing without a holy effect to cool down: nothing to say."""
        self.assertIsNone(self.value(['rune_plague'], 'trinket_holycdms')['value'])
        self.assertIsNone(self.value([], 'trinket_holycdms')['value'])

    def test_an_item_with_no_holy_effect_is_still_nothing(self):
        self.assertIsNone(self.value(['rune_holylaser'], 'trinket_fireonly')['value'])

    def test_the_max_hp_cost_is_never_worth_it(self):
        """No nail is ever bought, the True Nail (holy cooldown) included: the max HP is too big a price."""
        self.assertIsNone(self.value(['rune_holylaser'], 'trinket_holycdmaxhp')['value'])

    def test_a_holy_support_rune_is_valued_beside_a_holy_weapon(self):
        """Holy Fervor lists in no build but the Holy one: with Holy Laser it adds to the holy effect you have."""
        r = self.value(['rune_holylaser'], 'rune_holyfervor')
        self.assertGreater(r['value'], 0)
        self.assertIn('Holy', r['why'])

    def test_gate_words_name_it(self):
        out = A.build_items(self.cat, ['rune_holylaser'], ctx(0), ['trinket_holycdms'])
        self.assertEqual(list(out), ['trinket_holycdms'])


class AnotherHolyRune(unittest.TestCase):
    """In game (0.9016), level 3: Holy Laser and Plague (permanent), a gate of Fire and Holy Bash advised Fire (67 against
    47). Holy Bash's armor is its damage (armor x 3), so the survival cut did not apply, and with a holy effect in your
    items any holy spell is wanted: holy runes are one build and share the holy cooldown and gear."""
    PERM = ['rune_holylaser', 'rune_plague']

    def setUp(self):
        self.cat = Cat()
        for rune, bonuses in (('rune_holylaser', [('holyLaser', 1.0)]),
                              ('rune_holybash', [('holyBashAmount', 1.0), ('armor', 30.0), ('armorMultiplier', 30.0)]),
                              ('rune_holycollapse', [('holyCollapseDamageMultiplier', 1.0)])):
            self.cat.items[rune] = dict(self.cat.items[rune], bonuses=[dict(type=t, amount=a) for t, a in bonuses])
        self.cat.items['rune_fire'] = dict(id='rune_fire', typeName='rune', bonuses=[], unlockable=False, rare=False,
                                           requirementName=None)

    def rows(self, stage=2, have=None):
        have = self.PERM if have is None else have
        return {r['id']: r for r in A.rank_runes(self.cat, have, ctx(stage, permanent=have),
                                                 ['rune_fire', 'rune_holybash', 'rune_holycollapse'])}

    def test_holy_bash_beats_a_status_core_rune_when_you_hold_a_holy_rune(self):
        for stage in (1, 2, 3, 5):
            rows = self.rows(stage)
            self.assertGreater(rows['rune_holybash']['value'], rows['rune_fire']['value'], stage)
            self.assertGreater(rows['rune_holycollapse']['value'], rows['rune_fire']['value'], stage)
            self.assertIn('another holy spell', rows['rune_holybash']['why'])

    def test_armor_on_a_holy_spell_is_not_a_survival_cut(self):
        self.assertGreaterEqual(self.rows(3)['rune_holybash']['value'], A.config()['damage']['holy_more'] * 100)

    def test_without_a_holy_effect_nothing_changes(self):
        rows = self.rows(2, have=['rune_plague'])
        self.assertNotIn('another holy spell', rows['rune_holybash']['why'])

