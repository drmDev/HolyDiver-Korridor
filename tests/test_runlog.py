"""tools/runlog.py: one JSON file per run, kept across F5 reloads. No game.
python -m unittest discover tests"""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import runlog as RL  # noqa: E402


class RunFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(RL.reset)
        RL.reset()

    def lines(self, path):
        with open(path, encoding='utf-8') as f:
            return [json.loads(x) for x in f]

    def test_a_run_writes_its_own_file(self):
        p = RL.start(False, '0.9051', now=1000.0, runs_dir=self.dir.name)
        RL.write('decide', dict(seq=1, kind='gate', type='ignored'), now=1001.0)
        RL.write('speed', speed=2.0, why='+', now=1002.0)
        RL.end(now=1003.0, runs_dir=self.dir.name)
        recs = self.lines(p)
        self.assertEqual([r['type'] for r in recs], ['start', 'decide', 'speed', 'end'])
        self.assertEqual((recs[0]['version'], recs[1]['seq'], recs[2]['speed']), ('0.9051', 1, 2.0))
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, RL.POINTER)))
        RL.write('decide', dict(seq=2), now=1004.0)                # outside a run: nothing
        self.assertEqual(len(self.lines(p)), 4)

    def test_an_f5_reload_goes_on_in_the_same_file(self):
        p = RL.start(False, '0.9050', now=1000.0, runs_dir=self.dir.name)
        RL.reset()                                                  # the process restarts
        q = RL.start(True, '0.9051', now=1100.0, runs_dir=self.dir.name)
        self.assertEqual(p, q)
        self.assertEqual([(r['type'], r['version']) for r in self.lines(p)], [('start', '0.9050'), ('resume', '0.9051')])

    def test_a_late_resume_or_no_pointer_starts_a_new_file(self):
        p = RL.start(False, 'v', now=1000.0, runs_dir=self.dir.name)
        RL.reset()
        q = RL.start(True, 'v', now=1000.0 + RL.RESUME_GAP + 5, runs_dir=self.dir.name)
        self.assertNotEqual(p, q)
        RL.end(now=1000.0 + RL.RESUME_GAP + 6, runs_dir=self.dir.name)
        r = RL.start(True, 'v', now=1000.0 + RL.RESUME_GAP + 9, runs_dir=self.dir.name)
        self.assertNotEqual(q, r)

    def test_off_until_enabled(self):
        saved = RL.RUNS_DIR
        self.addCleanup(setattr, RL, 'RUNS_DIR', saved)
        RL.RUNS_DIR = None
        self.assertIsNone(RL.start(False, 'v'))
        RL.end()
