"""Self-check after a game update: what the build engine (config/archetypes.json) can no longer place."""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import selfcheck as SC  # noqa: E402

CFG = {'archetypes': {'holy': {'core': ['rune_holybash'], 'gems': ['gem_holy'], 'trinkets': ['trinket_renamed'],
                               'rules': {'rune_holybash': {'needs_any': ['trinket_weight']}}}},
       'general': {'rune_focus': {'value': 0.4}}, 'risky': {'runes': ['rune_hystery']}}


def cat(*ids):
    return types.SimpleNamespace(items={i: {'typeName': i.split('_')[0]} for i in ids})


class ArchetypeGaps(unittest.TestCase):
    def test_ids_the_config_names_but_the_game_lost(self):
        missing, _ = SC.archetype_gaps(cat('rune_holybash', 'gem_holy', 'trinket_weight', 'rune_focus',
                                           'rune_hystery'), CFG)
        self.assertEqual(missing, ['trinket_renamed'])

    def test_only_new_runes_named_nowhere_are_flagged(self):
        c = cat('rune_holybash', 'rune_focus', 'rune_onde', 'rune_brandnew', 'trinket_brandnew')
        _, unplaced = SC.archetype_gaps(c, CFG, added=['rune_brandnew', 'trinket_brandnew', 'rune_focus'])
        self.assertEqual(unplaced, ['rune_brandnew'])      # Onde is old and unassigned on purpose: no warning
