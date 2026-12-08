"""Self-check after a game update: the bonus types the Holy calculator reads (holy.BONUS_TYPES) that no item has."""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import holy  # noqa: E402
import selfcheck as SC  # noqa: E402


def cat(bonus_types):
    return types.SimpleNamespace(items={'item_%d' % n: {'bonuses': [{'type': t, 'amount': 1}]}
                                        for n, t in enumerate(bonus_types)})


class HolyGaps(unittest.TestCase):
    def test_holy_gaps_names_missing_bonus_types(self):
        self.assertIn('holyLaser', SC.holy_gaps(cat([t for t in holy.BONUS_TYPES if t != 'holyLaser'])))

    def test_no_gaps_when_every_type_is_there(self):
        self.assertEqual(SC.holy_gaps(cat(holy.BONUS_TYPES)), [])

    def test_the_games_bonus_enum_counts_even_without_an_item(self):
        c = cat([])                                    # holyWeight: in the game's BonusType enum, no item gives it
        c.bonus_types = set(holy.BONUS_TYPES)
        self.assertEqual(SC.holy_gaps(c), [])
        c.bonus_types = set(holy.BONUS_TYPES) - {'holyLaser'}
        self.assertEqual(SC.holy_gaps(c), ['holyLaser'])


if __name__ == '__main__':
    unittest.main()
