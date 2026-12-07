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


if __name__ == '__main__':
    unittest.main()
