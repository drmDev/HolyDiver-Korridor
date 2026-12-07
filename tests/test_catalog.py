"""Game data helpers without the game: the armor and max HP formulas behind the danger marks and the HP ring.
python -m unittest discover tests"""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import catalog as C  # noqa: E402


def cat(**items):
    """A fake catalog: items as {id: [(bonus type, amount)]}, the game's base player settings."""
    return types.SimpleNamespace(
        settings={'baseHP': 600.0, 'baseHPPerMark': 10.0},
        items={i: {'bonuses': [{'type': t, 'amount': a} for t, a in b]} for i, b in items.items()})


class Vitals(unittest.TestCase):
    def test_vitals_base_hp_and_armor(self):
        self.assertEqual(C.vitals(cat(), [], {}), dict(hp=600.0, armor=0))

    def test_vitals_marks_and_health_multiplier(self):
        c = cat(trinket_big=[('healthMultiplier', 50)])
        self.assertAlmostEqual(C.vitals(c, ['trinket_big'], {'marks': 2})['hp'], (600 + 2 * 10) * 1.5)

    def test_vitals_armor_multiplier(self):
        c = cat(gem_armor=[('armor', 10)], trinket_plate=[('armorMultiplier', 50)])
        self.assertEqual(C.vitals(c, ['gem_armor', 'trinket_plate'], {})['armor'], 15)

    def test_vitals_hp_per_level_counts_the_floor(self):
        c = cat(rune_giant=[('maxHPPerLevel', 100)])
        self.assertEqual(C.vitals(c, ['rune_giant'], {'stage': 2})['hp'], 600 + 100 * 3)


class GemOfBonus(unittest.TestCase):
    def test_gem_buffs_and_double_drops_name_their_gem(self):
        self.assertIsNone(C.gem_of_bonus(None, 'holyGemBuff'))          # a paint: Holy gems give 50 gold, no stat
        self.assertEqual(C.gem_of_bonus(None, 'priestsGive2Gems_Holy'), 'gem_holy')
        self.assertIsNone(C.gem_of_bonus(None, 'baseDamage'))
