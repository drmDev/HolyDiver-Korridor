"""Decision log: structured `decide` records with run ids (tools/decisions.py).
python -m unittest discover tests"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import decisions  # noqa: E402


def payloads(cm):
    """The JSON payloads of the `decide` lines an assertLogs context captured."""
    out = []
    for msg in cm.output:
        text = msg.split(':decide:', 1)[1]
        assert text.startswith('decide '), text
        out.append(json.loads(text[len('decide '):]))
    return out


class Records(unittest.TestCase):
    def setUp(self):
        decisions.reset()

    def test_record_is_one_valid_json_line(self):
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('gate', 'k1', stage=2, options=[{'name': 'Damocles', 'value': 68.1}])
        self.assertEqual(len(cm.output), 1)
        self.assertNotIn('\n', cm.output[0])
        p = payloads(cm)[0]
        self.assertEqual((p['seq'], p['run'], p['kind'], p['stage']), (1, None, 'gate', 2))

    def test_nan_and_inf_become_null(self):
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('gate', 'k', options=[{'value': float('nan')}, {'value': float('inf')}])
        text = cm.output[0].split('decide ', 1)[1]
        p = json.loads(text, parse_constant=lambda c: self.fail('non-JSON constant ' + c))
        self.assertEqual([o['value'] for o in p['options']], [None, None])

    def test_same_key_is_not_logged_twice(self):
        with self.assertLogs('decide', 'INFO') as cm:
            self.assertEqual(decisions.record('gate', 'same'), 1)
            self.assertIsNone(decisions.record('gate', 'same'))
            self.assertEqual(decisions.record('gate', 'other'), 2)
            self.assertEqual(decisions.record('gate', 'same'), 3)       # only the LAST key per kind is remembered
        self.assertEqual(len(cm.output), 3)

    def test_kinds_dedupe_independently(self):
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('gate', 'x')
            decisions.record('shop', 'x')
        self.assertEqual(len(cm.output), 2)

    def test_run_ids_advance_and_tag(self):
        self.assertIsNone(decisions.current_run())
        self.assertEqual(decisions.start_run(), 1)
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('gate', 'a')
            decisions.end_run()
            decisions.record('gate', 'b')
        self.assertEqual([p['run'] for p in payloads(cm)], [1, None])
        self.assertEqual(decisions.start_run(), 2)

    def test_start_run_resets_dedupe(self):
        decisions.start_run()
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('gate', 'k')
            decisions.start_run()
            decisions.record('gate', 'k')
        self.assertEqual(len(cm.output), 2)

    def test_outcome_links_by_seq_once(self):
        with self.assertLogs('decide', 'INFO') as cm:
            s = decisions.record('gate', 'k')
            decisions.outcome(s, 'took Damocles')
            decisions.outcome(s, 'again')
        self.assertEqual(payloads(cm)[1], {'seq': s, 'outcome': 'took Damocles'})
        self.assertEqual(len(cm.output), 2)
        self.assertEqual(decisions.open_decisions(), [])

    def test_non_ascii_names_survive(self):
        name = 'Cœur "Saint"'
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('gate', 'k', options=[{'name': name}])
        self.assertTrue(cm.output[0].isascii())
        self.assertEqual(payloads(cm)[0]['options'][0]['name'], name)


class Gains(unittest.TestCase):
    def setUp(self):
        decisions.reset()

    def test_note_gains_resolves_matching_gate(self):
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('gate', 'k', options=[{'id': 'rune_a', 'name': 'A'}, {'id': 'rune_b', 'name': 'B'}])
            decisions.note_gains({'rune_b': 1}, lambda i: i.upper())
        self.assertEqual(payloads(cm)[1]['outcome'], 'took RUNE_B')
        self.assertEqual(decisions.open_decisions(), [])

    def test_note_gains_ignores_unrelated_items(self):
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('gate', 'k', options=[{'id': 'rune_a'}, {'id': 'rune_b'}])
            decisions.note_gains({'gem_x': 1}, str)
        self.assertEqual(len(cm.output), 1)
        self.assertEqual(len(decisions.open_decisions('gate')), 1)

    def test_shop_buys_resolve_from_buys_field(self):
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('shop', 'k', buys=['trinket_k'])
            decisions.note_gains({'trinket_k': 1}, str)
        self.assertEqual(payloads(cm)[1]['outcome'], 'took trinket_k')

    def test_favor_and_ban_are_not_resolved_by_item_gains(self):
        with self.assertLogs('decide', 'INFO'):
            decisions.record('favor', 'k', id='rune_a')
            decisions.note_gains({'rune_a': 1}, str)
        self.assertEqual(len(decisions.open_decisions('favor')), 1)


class RunEvents(unittest.TestCase):
    """Mod.log_run_events starts and ends decision-log runs from the game state."""

    def setUp(self):
        decisions.reset()
        import build_helper
        import types
        self.mod = build_helper.Mod.__new__(build_helper.Mod)
        self.mod.run_last, self.mod.items_last = None, None
        self.mod.cat = types.SimpleNamespace(name=str)

    def state(self, **kw):
        return dict(dict(in_level=True, started=True, state='play', stage=0, gold=0, marks=0, hp=1), **kw)

    def test_run_starts_once_and_ends_on_defeat(self):
        self.mod.log_run_events(self.state(started=False))
        self.assertIsNone(decisions.current_run())
        self.mod.log_run_events(self.state())
        self.mod.log_run_events(self.state(state='boss', stage=1))          # still the same run
        self.assertEqual(decisions.current_run(), 1)
        self.mod.log_run_events(self.state(started=False, state='defeat'))
        self.assertIsNone(decisions.current_run())
        self.mod.log_run_events(self.state())
        self.assertEqual(decisions.current_run(), 2)

    def test_leaving_the_level_ends_the_run(self):
        self.mod.log_run_events(self.state())
        self.mod.log_run_events(self.state(in_level=False, started=False))
        self.assertIsNone(decisions.current_run())

    def test_gain_resolves_open_decision(self):
        self.mod.log_run_events(self.state(items=[]))
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('gate', 'k', options=[{'id': 'rune_a'}])
            self.mod.log_run_events(self.state(items=['rune_a']))
        self.assertEqual(payloads(cm)[1]['outcome'], 'took rune_a')


class Pool(unittest.TestCase):
    def setUp(self):
        decisions.reset()

    def test_favor_outcome_from_pool_change(self):
        decisions.note_pool([], [])                                      # baseline: writes nothing
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('favor', 'k', id='rune_x')
            decisions.record('ban', 'k', id='rune_y')
            decisions.note_pool([], ['rune_x'])
            decisions.note_pool(['rune_y'], ['rune_x'])
        self.assertEqual([p.get('outcome') for p in payloads(cm)[2:]], ['favored rune_x', 'banned rune_y'])

    def test_first_call_is_only_a_baseline(self):
        with self.assertLogs('decide', 'INFO') as cm:
            decisions.record('favor', 'k', id='rune_x')
            decisions.note_pool([], ['rune_x'])                          # already favored before: no outcome
        self.assertEqual(len(cm.output), 1)


if __name__ == '__main__':
    unittest.main()
