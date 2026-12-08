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
        self.assertEqual(set(d['parts']), {'bash', 'bullet', 'collapse', 'hammer', 'laser', 'fervor'})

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


if __name__ == '__main__':
    unittest.main()
