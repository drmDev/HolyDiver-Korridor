"""The Holy calculator (tools/holy.py) against hand-worked examples of the game's formulas (docs/FORMULAS.md)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import holy  # noqa: E402
from holy_cat import HolyCat, ctx  # noqa: E402


def dps(ids, **kw):
    return holy.holy_dps(HolyCat(), ids, ctx(**kw))


LANES = 1.75 / 3                      # collapse: lanes x1, x0.5, x0.25, one target averaged over them


class Effects(unittest.TestCase):
    def test_bash_one_copy(self):          # armor round(30*1.3)=39, 1 hit x 39*3 = 117 per cast, no fervor: cd 14
        self.assertAlmostEqual(dps(['rune_holybash'])['total'], 117 / 14, places=2)

    def test_bash_two_copies(self):        # armor round(60*1.6)=96, 2 hits x 288 = 576 per cast
        self.assertAlmostEqual(dps(['rune_holybash'] * 2)['total'], 576 / 14, places=2)

    def test_bullet(self):                 # round(0 + 800 * 1) per cast
        self.assertAlmostEqual(dps(['rune_holybullet'])['total'], 800 / 14, places=2)

    def test_collapse_lanes(self):         # MaxHP 600+200*1 = 800 -> round(32) x the lanes
        self.assertAlmostEqual(dps(['rune_holycollapse'])['total'], 32 * LANES / 14, places=2)

    def test_collapse_extension(self):     # lanes x1, x0.75, x0.5
        self.assertAlmostEqual(dps(['rune_holycollapse', 't_collapse_ext'])['total'], 32 * 2.25 / 3 / 14, places=2)

    def test_hammer_uptime(self):          # fervor: uptime 3/14, one hit a second
        self.assertAlmostEqual(dps(['rune_holyhammer'])['total'], 800 * 3 / 14, places=2)

    def test_hammer_at_the_floor(self):    # cd 14/5 = 2.8 < duration 3 -> cd 3, uptime 1
        d = dps(['rune_holyhammer', 't_cd400'])
        self.assertAlmostEqual(d['cooldown'], 3.0, places=2)
        self.assertAlmostEqual(d['uptime'], 1.0, places=2)
        self.assertAlmostEqual(d['total'], 800.0, places=2)

    def test_laser_adds_its_bonus_over_the_bullet_it_replaces(self):   # 5 shots/s x T(holyLaser) 1 x 3/14
        self.assertAlmostEqual(dps(['rune_holylaser'])['parts']['laser'], 5 * 1 * 3 / 14, places=2)

    def test_fervor_adds_to_the_gun(self):  # gun 6 x 5 = 30/s, in fervor 6 x 20 = 120/s: (120-30) x 3/14
        self.assertAlmostEqual(dps(['rune_holyfervor'])['parts']['fervor'], 90 * 3 / 14, places=2)

    def test_burst_adds_bullets_and_its_delay(self):   # cycle (0.2 + 0.066) for 2 bullets; damage 6 + 2
        out, inn = 2 / 0.266, 4 * 2 / 0.266
        self.assertAlmostEqual(dps(['rune_holyfervor', 'rune_burst'])['parts']['fervor'], 8 * (inn - out) * 3 / 14,
                               places=2)

    def test_holy_bullet_rides_every_burst_bullet(self):
        self.assertAlmostEqual(dps(['rune_holybullet', 'rune_burst'])['parts']['bullet'], 800 * 2 / 14, places=2)

    def test_focus_on_every_bullet(self):             # +15 per bullet; +30 fire rate: 6.5 and 21.5 bullets/s
        self.assertAlmostEqual(dps(['rune_holyfervor', 'rune_focus'])['parts']['fervor'], 21 * 15 * 3 / 14, places=2)

    def test_focus_lost_on_laser_strikes(self):
        """In fervor the laser strikes 7 x 21.5 = 150.5/s (no Focus) for the 21 x 6.5 = 136.5/s of bullets outside:
        +14/s while fervor is on (3/14 of the time). The faster bullets with Focus (21 x 21.5) never happen, so the
        laser's own share is nothing."""
        d = dps(['rune_holyfervor', 'rune_holylaser', 'rune_focus'])
        self.assertAlmostEqual(d['parts']['laser'] + d['parts']['fervor'], 14 * 3 / 14, places=6)
        self.assertEqual(d['parts']['laser'], 0.0)

    def test_echo_multiplies_every_part(self):
        self.assertAlmostEqual(dps(['rune_holybash', 'rune_echo'])['total'], 117 / 14 * 1.5, places=2)

    def test_shadow_on_bash_not_collapse(self):
        d = dps(['rune_holybash', 'rune_holycollapse', 'rune_shadow'])
        self.assertAlmostEqual(d['parts']['bash'], 117 / 14 * 1.33, places=2)
        self.assertAlmostEqual(d['parts']['collapse'], round(0.04 * 800) * LANES / 14, places=2)

    def test_half_second_minimum(self):    # no fervor, 14/33 = 0.42 -> 0.5
        self.assertAlmostEqual(dps(['rune_holybash'] + ['t_cd400'] * 8)['cooldown'], 0.5, places=2)

    def test_parts_sum_to_the_total(self):
        d = dps(['rune_holybash', 'rune_holyhammer', 'rune_holylaser', 'rune_echo'])
        self.assertAlmostEqual(sum(d['parts'].values()), d['total'], places=6)
        self.assertEqual(set(d['parts']), set(holy.PARTS))

    def test_nothing_held(self):
        self.assertEqual(dps([])['total'], 0.0)

    def test_unknown_and_suffixed_ids(self):
        self.assertAlmostEqual(dps(['rune_holybash-permanent', 'no_such_item'])['total'], 117 / 14, places=2)

    def test_missing_settings_fall_back(self):
        cat = HolyCat()
        cat.settings = {}
        self.assertAlmostEqual(holy.holy_dps(cat, ['rune_holybash'], ctx())['total'], 117 / 14, places=2)

    def test_bonus_types_cover_what_it_reads(self):
        self.assertIn('holyLaser', holy.BONUS_TYPES)
        self.assertIn('holyBashAmount', holy.BONUS_TYPES)


def gain(ids, option, **kw):
    return holy.gain(HolyCat(), ids, ctx(**kw), option)


class Gain(unittest.TestCase):
    def test_first_holy_rune_starts_holy(self):
        g = gain([], 'rune_holybash')
        self.assertGreater(g['value'], 0)
        self.assertIsNone(g['pct'])
        self.assertEqual((g['short'], g['why']), ('Starts Holy', 'Starts Holy'))

    def test_second_bash_gains_more_than_first(self):
        self.assertGreater(gain(['rune_holybash'], 'rune_holybash')['value'], gain([], 'rune_holybash')['value'])

    def test_cooldown_at_the_floor_gains_nothing(self):
        g = gain(['rune_holyhammer', 't_cd400'], 't_cd60')
        self.assertAlmostEqual(g['value'], 0.0, places=6)
        self.assertEqual(g['short'], 'Nothing for Cleanse')

    def test_duration_without_fervor_gains_nothing(self):
        self.assertAlmostEqual(gain(['rune_holybash'], 't_dur15')['value'], 0.0, places=6)

    def test_duration_at_the_floor_costs(self):
        g = gain(['rune_holybash', 'rune_holyhammer', 't_cd400'], 't_dur15')
        self.assertLess(g['value'], 0)
        self.assertEqual(g['short'], 'Hurts Bash')

    def test_armor_helps_only_bash(self):
        g = gain(['rune_holybash'], 'gem_armor')
        self.assertGreater(g['value'], 0)
        self.assertEqual(g['grows'], ['Bash'])
        self.assertAlmostEqual(gain(['rune_holylaser'], 'gem_armor')['value'], 0.0, places=6)

    def test_giant_helps_only_collapse(self):
        self.assertGreater(gain(['rune_holycollapse'], 'rune_giant')['value'], 0)
        self.assertAlmostEqual(gain(['rune_holybash'], 'rune_giant')['value'], 0.0, places=6)

    def test_echo_grows_every_held_part(self):
        g = gain(['rune_holybash', 'rune_holylaser'], 'rune_echo')
        self.assertEqual(g['grows'], ['Bash', 'Laser'])
        self.assertEqual(g['short'], '+50% holy')
        self.assertEqual(g['why'], '+50% holy: Bash, Laser')

    def test_echo_alone_is_nothing(self):
        self.assertEqual(gain([], 'rune_echo')['short'], 'Nothing for Holy')

    def test_fervor_makes_damage_count(self):
        self.assertAlmostEqual(gain([], 'gem_damage')['value'], 0.0, places=6)
        self.assertGreater(gain(['rune_holyfervor'], 'gem_damage')['value'], 0)

    def test_unknown_option(self):
        g = gain(['rune_holybash'], 'no_such_item')
        self.assertEqual((g['value'], g['why'], g['short']), (0.0, 'not in the catalog', ''))

    def test_describe(self):
        d = holy.describe(HolyCat(), [], ctx())
        self.assertEqual((d['state'], d['name'], d['words']), ('none', 'No Holy', []))
        d = holy.describe(HolyCat(), ['rune_holybash', 'rune_holylaser'], ctx())
        self.assertEqual((d['state'], d['name'], d['words']), ('holy', 'Holy', ['Bash', 'Laser']))


if __name__ == '__main__':
    unittest.main()


def crowd(ids, stage=2, **kw):
    return holy.holy_dps(HolyCat(), ids, ctx(stage=stage, single=False, **kw))


def crowd_gain(ids, option, stage=2):
    return holy.gain(HolyCat(), ids, ctx(stage=stage, single=False), option)


class Crowd(unittest.TestCase):
    """The crowd model (the default outside these tests): the stage's measured crowd, a soft HP cap."""

    def test_bash_hits_many_and_the_gem_widens_it(self):
        one = dps(['rune_holybash'], stage=2)['total']
        many = crowd(['rune_holybash'])['total']
        self.assertGreater(many, 3 * one)                      # several enemies in its lanes
        g = crowd_gain(['rune_holybash'], 't_widebash')
        self.assertGreater(g['value'], 0)
        self.assertEqual(g['single'], 0)                       # one target: the width does nothing
        wide = crowd(['rune_holybash', 't_widebash'])['potential'] / crowd(['rune_holybash'])['potential']
        self.assertAlmostEqual(wide, holy.BASH_LANES_WIDE / holy.BASH_LANES, places=6)     # before the supply cap

    def test_lightning_chains_holy_hits(self):
        self.assertGreater(crowd_gain(['rune_holybash'], 'rune_lightning')['value'], 0)
        self.assertEqual(crowd_gain([], 'rune_lightning')['value'], 0)      # nothing to chain without Holy

    def test_lightning_chains_the_gun_in_a_crowd_only(self):
        """Every bullet chains (docs/RUNES.md): the crowd gun number grows with Lightning, the single-target one
        only pays its weight."""
        plain, chained = crowd(['rune_holybash'])['gun'], crowd(['rune_holybash', 'rune_lightning'])['gun']
        self.assertGreater(chained, plain * 1.5)
        self.assertLess(dps(['rune_holybash', 'rune_lightning'])['gun'], dps(['rune_holybash'])['gun'])  # weight only

    def test_overkill_counts_less_early(self):
        """More Bash damage is worth more where enemies have more HP: a share of the stage 5 gain at stage 0."""
        def share(stage):
            g = crowd_gain(['rune_holybash'] * 2 + ['gem_armor'] * 20, 'gem_armor', stage)
            return g['value'] / g['before']
        self.assertLess(share(0), share(5))

    def test_cap_never_exceeds_the_hit(self):
        for st in range(holy.STAGES):
            self.assertLessEqual(crowd(['rune_holybash'], stage=st)['parts']['bash'],
                                 dps(['rune_holybash'])['parts']['bash'] * holy.CROWD[st]['ahead15'] + 1e-6)

    def test_eye_adds_the_gems_of_the_stages_left(self):
        early, late = crowd_gain(['rune_holybash'], 't_eyeholy', 0), crowd_gain(['rune_holybash'], 't_eyeholy', 5)
        self.assertGreater(early['value'], late['value'] > 0)
        n = round(holy.PRIESTS_PER_STAGE['gem_holy'] * (holy.STAGES - 0.5))
        self.assertEqual(holy.eye_gems(HolyCat(), 't_eyeholy', ctx(stage=0)), ['gem_holy'] * n)
        self.assertEqual(holy.eye_gems(HolyCat(), 'gem_holy', ctx(stage=0)), [])

    def test_bloodlust_needs_a_blood_effect_and_lasers(self):
        T = holy.C.totals(HolyCat(), ['rune_bloodlust'])
        stacks = holy.bloodlust_stacks(T, holy.CROWD[2])
        exp = __import__('math').exp
        raw = 1 - exp(-holy.CROWD[2]['deaths'] * 1.2)                     # Poisson: P(a death within 1.2 s)
        cap = holy.BLOODLUST_SEEN                                         # softly capped at what play showed
        self.assertAlmostEqual(stacks, cap * (1 - exp(-raw / cap)), places=6)
        self.assertLess(stacks, cap)
        self.assertEqual(holy.bloodlust_stacks(holy.C.totals(HolyCat(), []), holy.CROWD[2]), 0)
        self.assertEqual(crowd_gain(['rune_holybash'], 'rune_bloodlust')['value'], 0)      # no fervor: gun only
        # its fire rate adds alike in and out of fervor, so Holy gains only where fervor's shots hit harder: lasers
        self.assertLessEqual(abs(crowd_gain(['rune_holyfervor'], 'rune_bloodlust')['value']), holy.HELPS)
        self.assertGreater(crowd_gain(['rune_holyfervor', 'rune_holylaser'], 'rune_bloodlust')['value'], 0)

    def test_weight_hurts_the_laser(self):
        g = crowd_gain(['rune_holyfervor', 'rune_holylaser'], 'rune_heavy')
        self.assertLess(g['value'], 0)
        self.assertEqual(g['short'], 'Hurts Laser, Fervor')

    def test_fire_and_plague_ride_the_holy_hits(self):
        self.assertEqual(crowd_gain([], 'rune_fire')['value'], 0)                          # no holy hit to carry it
        for held in (['rune_holybash'], ['rune_holycollapse'], ['rune_holyhammer'],
                     ['rune_holyfervor', 'rune_holylaser']):
            g = crowd_gain(held, 'rune_fire')
            self.assertGreater(g['value'], 0, held)
            self.assertAlmostEqual(crowd(held + ['rune_fire'])['potential'] - crowd(held)['potential'],
                                   crowd(held + ['rune_fire'])['raw_parts']['fire'], places=6, msg=held)
        self.assertGreater(crowd_gain(['rune_holyfervor', 'rune_holylaser'], 'rune_plague')['value'], 0)
        self.assertGreater(gain(['rune_holybash'], 'rune_fire')['value'], 0)             # the one target burns too

    def test_stacks_count_only_below_the_hp_cap(self):
        late = crowd_gain(['rune_holyfervor', 'rune_holylaser'], 'rune_fire', stage=5)
        early = crowd_gain(['rune_holyfervor', 'rune_holylaser'], 'rune_fire', stage=0)
        self.assertGreater(late['pct'], early['pct'])                                    # tougher enemies, less waste

    def test_a_tiny_gain_never_says_plus_zero(self):
        self.assertEqual((holy.pct_words(0.003), holy.pct_words(0.005), holy.pct_words(0.12)),
                         ('+<1% holy', '+<1% holy', '+12% holy'))

    def test_burst_repeats_hit_the_enemies_behind_the_dead(self):
        """Each Burst repeat is its own bullet: what the first kills leaves room for the next to hit those behind."""
        self.assertEqual([round(n, 3) for n in holy.volley_hits(10000, 100, 2, 3, 6)], [2, 2, 2])  # kills: fresh ones
        sweep = holy.volley_hits(10000, 100, 6, 3, 6)                     # one bullet already reaches the whole lane
        self.assertEqual(sweep[0], 6)
        self.assertLess(sum(sweep[1:]), 0.01)
        self.assertEqual([round(n, 3) for n in holy.volley_hits(1, 100, 2, 3, 2)], [2, 1.98, 1.96])  # same enemies
        self.assertEqual(holy.volley_hits(500, 100, 2, 3, 0), [0, 0, 0])

    def test_side_cannon_angles(self):
        T = lambda ids: holy.C.totals(HolyCat(), ids)
        self.assertEqual(holy.side_angles(T(['rune_sidecannons']), 1), [16.5, 16.5])
        self.assertEqual(holy.side_angles(T([]), 2), [11.0, 11.0, 22.0, 22.0])
        self.assertEqual(holy.side_angles(T(['t_cannongem']), 1), [10.25, 10.25])        # (66 - 25) / 4

    def test_every_cannon_strikes_its_own_laser(self):
        laser = ['rune_holyfervor', 'rune_holylaser']
        beams = crowd_gain(laser, 't_lasergem')['value']                                 # two more beams in holy
        bullets = crowd_gain(['rune_holybash'], 't_lasergem')['value']                   # two half bullets in holy
        self.assertGreater(beams, 5 * bullets)
        self.assertGreater(crowd_gain(laser, 'rune_sidecannons')['value'], 0)            # beams beat its weight
        self.assertEqual(crowd_gain(laser, 't_cannongem')['value'], 0)                   # no side cannons to turn
        # a narrower spread keeps the side beams on the track longer
        self.assertGreater(crowd_gain(laser + ['rune_sidecannons'], 't_cannongem')['value'], 0)

    def test_cleanse_radius(self):
        T = lambda ids: holy.C.totals(HolyCat(), ids)
        self.assertAlmostEqual(holy.hammer_size(T(['rune_holyhammer'])), 3.2)
        self.assertAlmostEqual(holy.hammer_size(T(['rune_holyhammer', 'rune_holyhammer'])), 4.8)

    def test_cleanse_gem_sets_the_bloodlust_range(self):
        laser = ['rune_holyfervor', 'rune_holylaser', 'rune_bloodlust']
        self.assertEqual(crowd_gain(['rune_holyfervor', 'rune_holylaser'], 't_hammergem')['value'], 0)  # no blood
        self.assertGreater(crowd_gain(laser + ['rune_holyhammer'] * 2, 't_hammergem')['value'], 0)   # 4.8 > 3.2
        self.assertAlmostEqual(crowd_gain(laser + ['rune_holyhammer'], 't_hammergem')['value'], 0)   # 3.2 = 3.2
        self.assertEqual(crowd_gain(laser, 't_hammergem')['short'], 'Hurts Laser')                   # 1.6 < 3.2

    def test_single_is_logged_beside_the_crowd_value(self):
        g = crowd_gain(['rune_holybash'], 'rune_echo')
        self.assertIn('single', g)
        self.assertNotIn('single', holy.gain(HolyCat(), ['rune_holybash'], ctx(), 'rune_echo'))


class Supply(unittest.TestCase):
    """The flow cap: holy damage per second can never pass the enemy HP the stage sends per second (CROWD supply,
    measured per game second); delivered = supply x (1 - e^(-potential / supply))."""

    BIG = ['rune_holybash', 'rune_holybullet', 'rune_holycollapse', 'rune_holyhammer', 'rune_holylaser',
           'rune_holyfervor', 'rune_echo', 'rune_shadow'] + ['t_holydmg30'] * 20 + ['t_cd60'] * 3

    def test_every_stage_has_a_supply(self):
        self.assertTrue(all(row['supply'] > 0 for row in holy.CROWD))

    def test_a_strong_build_stays_under_the_supply(self):
        for st in range(holy.STAGES):
            d = crowd(self.BIG, stage=st)
            self.assertLess(d['total'], holy.CROWD[st]['supply'])
            self.assertGreater(d['potential'], d['total'])

    def test_the_cap_follows_the_formula_and_keeps_the_parts_summed(self):
        import math
        d = crowd(self.BIG, stage=2)
        s = holy.CROWD[2]['supply']
        self.assertAlmostEqual(d['total'], s * (1 - math.exp(-d['potential'] / s)), places=6)
        self.assertAlmostEqual(sum(d['parts'].values()), d['total'], places=6)

    def test_a_weak_build_is_barely_touched(self):
        d = crowd(['rune_holybullet'], stage=5)
        self.assertGreater(d['total'], 0.97 * d['potential'])

    def test_more_holy_gains_less_near_the_cap(self):
        """The same +30 holy damage is a smaller share of what you deal once the stage's HP runs out."""
        near = crowd_gain(self.BIG, 't_holydmg30', 2)
        self.assertLess(near['value'], crowd(self.BIG + ['t_holydmg30'], 2)['potential'] - crowd(self.BIG, 2)['potential'])

    def test_the_level_sets_the_supply(self):
        """Enemies arrive at the level's rate with the stage's HP (Inab thin, Toulouse dense); an unknown level keeps
        the stage's mean."""
        inab, toulouse = holy.crowd_at(dict(stage=4, level=4)), holy.crowd_at(dict(stage=4, level=2))
        self.assertAlmostEqual(inab['supply'], holy.LEVEL_RATE[4] * holy.ARRIVE_HP[4])
        self.assertGreater(toulouse['supply'], 1.5 * inab['supply'])
        self.assertEqual(holy.crowd_at(dict(stage=4, level=3)), holy.CROWD[4])     # Marseille: not measured
        self.assertEqual(holy.crowd_at(dict(stage=4)), holy.CROWD[4])
        big = dict(stage=4, single=False)
        self.assertLess(holy.holy_dps(HolyCat(), self.BIG, dict(big, level=4))['total'],
                        holy.holy_dps(HolyCat(), self.BIG, dict(big, level=2))['total'])

    def test_the_single_target_number_has_no_cap(self):
        d = dps(self.BIG)
        self.assertEqual(d['total'], d['potential'])


class Scar(unittest.TestCase):
    """Scar (docs/FORMULAS.md, Scar): every hit fills the enemy's scar counter (a holy Bash, Cleanse or Collapse hit
    16, a bullet or laser strike 4); every 16 x ScarActivationMultiplier() points it takes ScarDamage() = round(60 x
    (1 + scarDamageMultiplier/100) x DamageMultiplier()). The part 'scar' is what the holy hits add that way."""
    WEIGHT = 1 / 1.05                                   # Scar's weight 5 slows the gun

    def test_every_bash_hit_is_a_whole_scar_hit(self):
        d = dps(['rune_holybash', 'rune_scar'])
        self.assertAlmostEqual(d['parts']['scar'], 60 / 14.0)          # one Bash hit per cast, 14 s apart

    def test_the_gem_needs_twice_the_points_for_five_times_the_damage(self):
        d = dps(['rune_holybash', 'rune_scar', 't_scargem'])
        self.assertAlmostEqual(d['parts']['scar'], 300 / 2 / 14.0)

    def test_cleanse_hits_once_a_second_in_fervor(self):
        d = dps(['rune_holyhammer', 'rune_scar'])
        self.assertAlmostEqual(d['parts']['scar'], 60 * d['uptime'])

    def test_fervor_adds_the_scar_of_its_extra_bullets(self):
        d = dps(['rune_holyfervor', 'rune_scar'])
        on, off = d['shots']['on'], d['shots']['off']
        self.assertAlmostEqual(d['parts']['scar'], 15 * (on - off) * d['uptime'])   # 4 points: 60 / 4 per bullet

    def test_no_holy_no_scar_part_but_the_shots_carry_it(self):
        d = dps(['rune_scar'])
        self.assertEqual(d['total'], 0)
        self.assertAlmostEqual(d['gun'], (6 + 15) * 5 * self.WEIGHT)    # each bullet: 6 + a quarter scar hit

    def test_in_a_crowd_scar_helps_bash_and_is_kept_for_holy_hits(self):
        self.assertGreater(crowd(['rune_holybash', 'rune_scar'])['raw_parts']['scar'], 0)
        self.assertGreater(crowd_gain(['rune_holybash'], 'rune_scar')['value'], 0)
        self.assertEqual(crowd_gain([], 'rune_scar')['short'], 'Nothing for Holy')
