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
        self.assertEqual(A.build_strategy(self.cat, build, ctx(4, permanent=build)).key, 'holy')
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
        self.assertEqual(A.build_strategy(self.cat, build, ctx(1, permanent=build)).key, 'holy')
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
        self.assertEqual(A.build_strategy(self.cat, ['rune_holycollapse'],
                                          ctx(1, permanent=['rune_holycollapse'])).key, 'holy')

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


class ShortLabel(unittest.TestCase):
    """The gate shows a few words, not the reason sentence: row['short'] (the long 'why' stays for the log)."""
    HOLY = ['rune_holybash']

    def setUp(self):
        self.cat = Cat()
        self.cat.items['rune_hystery'] = dict(id='rune_hystery', typeName='rune', bonuses=[], unlockable=False,
                                              rare=False, requirementName=None)

    def short(self, ids, iid, stage=1):
        return A.build_value(self.cat, ids, ctx(stage, permanent=ids), iid)['short']

    def test_a_build_item_is_labelled_with_the_build_alone(self):
        self.assertEqual(self.short([], 'rune_holybash', stage=0), 'Holy')        # a pivot
        self.assertEqual(self.short(self.HOLY, 'rune_holycollapse'), 'Holy')      # stacking the build
        self.assertEqual(self.short(self.HOLY, 'gem_holy'), 'Holy')               # gear
        self.assertEqual(self.short(self.HOLY, 'trinket_hppermark'), 'Holy')

    def test_long_build_names_use_their_short_name(self):
        cfg = A.config()
        for key, a in cfg['archetypes'].items():
            self.assertTrue(a.get('short') and ' ' not in a['short'], key)
        self.assertEqual(cfg['archetypes']['elemental']['short'], 'Elemental')

    def test_other_labels(self):
        self.assertEqual(self.short(self.HOLY, 'rune_burst'), 'Off-build')
        self.assertEqual(self.short(self.HOLY, 'rune_hystery'), 'Trap')
        self.assertEqual(self.short([], 'rune_onde', stage=0), 'No build')
        self.assertEqual(self.short(self.HOLY, 'gem_damage'), '')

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
        self.assertTrue(all(rows[r]['short'] == 'Status' for r in rows if r not in ('rune_strength', 'rune_pierce')))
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
        self.assertIn('fire rate ÷1.8', status['why'])
        self.assertNotIn('weight', open_['why'])
        general = A.config()['general']['rune_pierce']['value'] * A.config()['value']['committed_general']
        self.assertAlmostEqual(status['value'], (general - A.config()['value']['weight_cost'] * 0.8) * 100)

    def test_the_build_s_own_heavy_runes_are_not_charged(self):
        """Aura, Spread and Lightning carry weight too; it is the price of the build (their place on the list)."""
        self.cat.items['rune_sidecannons'] = dict(self.cat.items.get('rune_sidecannons') or dict(
            id='rune_sidecannons', typeName='rune', unlockable=False, rare=False, requirementName=None),
            bonuses=[{'type': 'weight', 'amount': 25.0}])
        self.assertNotIn('weight', self.value('rune_sidecannons')['why'])

    def test_minus_weight_is_status_gear_and_plus_weight_is_not(self):
        self.assertEqual(self.value('trinket_minusweight')['short'], 'Status')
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
        self.assertEqual(A.build_value(self.cat, *holy, 'trinket_holycdmaxhp')['value'], A.config()['gear'])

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
                         dict(holy='light', heavy='heavy', status='light'))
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
        self.assertEqual(self.value('gem_reload')['short'], 'Status')
        self.assertEqual(self.value('trinket_firerate')['short'], 'Status')

    def test_an_open_build_can_pivot_into_status(self):
        row = A.build_value(self.cat, [], ctx(1), 'rune_fire')
        self.assertEqual((row['short'], row['archetype']), ('Status', 'status'))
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

    def test_committed_builds_take_echo_over_their_core(self):
        builds = {'holy': ['rune_holybash', 'rune_holycollapse'], 'heavy': ['rune_destroyer'],
                  'status': ['rune_fire', 'rune_plague']}
        for key, build in builds.items():
            c = ctx(3, permanent=build)
            for other in A.config()['archetypes'][key]['core'] + ['rune_giant', 'rune_focus', 'rune_lightning']:
                if other in self.cat.items and other != 'rune_echo':
                    self.assertEqual(self.best(build, c, ['rune_echo', other]), 'rune_echo', (key, other))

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

    def test_shadow_over_core_runes_open_or_committed(self):
        for build in ([], ['rune_holybash', 'rune_holycollapse'], ['rune_destroyer'], ['rune_fire', 'rune_plague']):
            c = ctx(3, permanent=build)
            for other in ('rune_holybash', 'rune_destroyer', 'rune_plague', 'rune_giant', 'rune_portals'):
                self.assertEqual(self.best(build, c, ['rune_shadow', other]), 'rune_shadow', (build, other))

    def test_shadow_needs_no_portal(self):
        row = A.build_value(self.cat, [], ctx(0), 'rune_shadow')
        self.assertTrue(row['top'])
        self.assertGreater(row['value'], 100)

    def test_echo_beats_shadow(self):
        self.assertEqual(self.best([], ctx(0), ['rune_shadow', 'rune_echo']), 'rune_echo')

    def test_shadow_does_not_commit_to_portal(self):
        """Taken in any build, Shadow says nothing about the build: a permanent Shadow does not commit the run to
        Portal, and a Holy run that took it keeps valuing Holy Bash as its own."""
        self.assertIsNone(A.commitment(self.cat, ['rune_shadow'], ctx(2, permanent=['rune_shadow']))[1])
        build = ['rune_shadow', 'rune_holybash']
        c = ctx(2, permanent=build)
        self.assertEqual(A.commitment(self.cat, build, c)[1], 'holy')
        self.assertIn('stacks your Holy build', A.build_value(self.cat, build, c, 'rune_holycollapse')['why'])


if __name__ == '__main__':
    unittest.main()


class ContestedRun(unittest.TestCase):
    """A run split between two builds commits to neither: the lead needs commit.margin over the runner-up."""
    cat = Cat()

    def lead(self, ids):
        return A.commitment(self.cat, ids, ctx(2, permanent=ids))[1]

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
        self.cat.items['rune_holylaser'] = dict(id='rune_holylaser', typeName='rune',
                                                bonuses=[{'type': 'holyLaser', 'amount': 1.0}], unlockable=False,
                                                rare=False, requirementName=None)
        self.cat.items['trinket_holycd'] = dict(id='trinket_holycd', typeName='trinket',
                                                bonuses=[{'type': 'holyCooldown', 'amount': 139.5}], unlockable=False,
                                                rare=False, requirementName=None)
        c = ctx(2, permanent=['rune_holybash'])
        plain = A.build_value(self.cat, ['rune_holybash'], c, 'rune_holylaser')['value']
        stacked = A.build_value(self.cat, ['rune_holybash', 'trinket_holycd'], c, 'rune_holylaser')['value']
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
