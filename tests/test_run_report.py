"""tools/run_report.py: a run's decisions out of the log, as a paste-ready timeline. Synthetic logs, no game.
python -m unittest discover tests"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import run_report as RR  # noqa: E402


def line(ts, area, text, level='INFO'):
    return '2026-12-07 %s %-7s %-7s %s' % (ts, level, area, text)


def decide(ts, **p):
    return line(ts, 'decide', 'decide ' + json.dumps(p, ensure_ascii=True, separators=(',', ':')))


def start(ts, n):
    return line(ts, 'helper', 'decision log: run %d started' % n)


GATE = dict(seq=1, run=1, kind='gate', stage=2, gold=410, marks=3, rerolls=4, build='Holy', owned=['Holy Bash'], gems=5,
            options=[dict(id='rune_a', name='Damocles', value=68.1, why='supports your Holy build'),
                     dict(id='rune_b', name='Silver Bullet', value=None, why='flexible')], either=None, reroll=None)


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def write(self, name, *lines):
        p = os.path.join(self.dir.name, name)
        with open(p, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
        return p

    def report(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = RR.main(list(argv))
        return code, out.getvalue(), err.getvalue()


class Parsing(Case):
    def test_parse_skips_bad_json_and_counts(self):
        p = self.write('a.txt', decide('05:00:01', **GATE), line('05:00:02', 'decide', 'decide {"seq":2,"run":1,"ki'))
        entries, skipped = RR.parse_log([p])
        self.assertEqual(skipped, 1)
        self.assertEqual([e['data']['seq'] for e in entries if e['data']], [1])

    def test_reads_files_in_the_order_given(self):
        a = self.write('a.txt', line('05:00:01', 'helper', 'first'))
        b = self.write('b.txt', line('05:00:02', 'helper', 'second'))
        entries, _ = RR.parse_log([a, b])
        self.assertEqual([e['text'] for e in entries], ['first', 'second'])

    def test_outcome_merged_by_seq(self):
        p = self.write('a.txt', start('05:00:00', 1), decide('05:00:01', **GATE),
                       decide('05:00:05', seq=1, outcome='took Damocles'))
        runs = RR.group_runs(RR.parse_log([p])[0])
        self.assertEqual(runs[0].decisions[0]['outcome'], 'took Damocles')

    def test_run_ids_repeat_after_a_restart_and_stay_separate_runs(self):
        p = self.write('a.txt', start('05:00:00', 1), decide('05:00:01', **GATE),
                       start('06:00:00', 1), decide('06:00:01', **dict(GATE, seq=1)))
        runs = RR.group_runs(RR.parse_log([p])[0])
        self.assertEqual([r.n for r in runs], [1, 2])
        self.assertEqual([len(r.decisions) for r in runs], [1, 1])

    def test_start_missing_flagged(self):
        p = self.write('a.txt', decide('05:00:01', **GATE))
        runs = RR.group_runs(RR.parse_log([p])[0])
        self.assertTrue(runs[0].start_missing)
        p = self.write('b.txt', start('05:00:00', 1), decide('05:00:01', **GATE))
        self.assertFalse(RR.group_runs(RR.parse_log([p])[0])[0].start_missing)

    def test_decisions_outside_a_run_are_kept_apart(self):
        p = self.write('a.txt', decide('05:00:01', **dict(GATE, run=None)))
        runs = RR.group_runs(RR.parse_log([p])[0])
        self.assertEqual(len(runs), 1)
        self.assertIsNone(runs[0].game_id)


class Output(Case):
    def log(self):
        return self.write('debug.txt', start('05:00:00', 1), decide('05:00:01', **GATE),
                          decide('05:00:05', seq=1, outcome='took Damocles'),
                          line('05:00:06', 'helper', 'items gained: Damocles x1'),
                          start('06:00:00', 2), decide('06:00:01', **dict(GATE, seq=2, run=2)))

    def test_latest_run_is_default_and_run_flag_selects(self):
        code, out, _ = self.report('--log', self.log())
        self.assertEqual(code, 0)
        self.assertIn('run 2', out)
        self.assertNotIn('run 1', out.split('\n')[0])
        code, out, _ = self.report('--log', self.log(), '--run', '1')
        self.assertIn('took Damocles', out)

    def test_list(self):
        code, out, _ = self.report('--log', self.log(), '--list')
        self.assertEqual(code, 0)
        self.assertIn('2026-12-07 05:00:00 -> 05:00:01', out)          # the time span of the run
        self.assertEqual([l for l in out.splitlines() if l.startswith('run ')].__len__(), 2)

    def test_null_value_prints_na_and_unicode_name_prints(self):
        g = json.loads(json.dumps(GATE))
        g['options'][0]['name'] = 'Cœur "Saint"'
        p = self.write('a.txt', start('05:00:00', 1), decide('05:00:01', **g))
        code, out, _ = self.report('--log', p)
        self.assertIn('Silver Bullet n/a', out)
        self.assertIn('Cœur "Saint"', out)

    def test_missing_start_warns(self):
        p = self.write('a.txt', decide('05:00:01', **GATE))
        _, out, _ = self.report('--log', p)
        self.assertIn('start of this run is not in the log', out)

    def test_missing_log_exits_1_with_message(self):
        code, out, err = self.report('--log', os.path.join(self.dir.name, 'nope.txt'))
        self.assertEqual(code, 1)
        self.assertIn('no log', err.lower())

    def test_log_without_decisions_exits_1(self):
        p = self.write('a.txt', line('05:00:00', 'helper', 'nothing here'))
        code, _, err = self.report('--log', p)
        self.assertEqual(code, 1)
        self.assertIn('no decisions', err.lower())

    def test_raw_interleaves_run_and_item_lines(self):
        p = self.write('a.txt', start('05:00:00', 1), decide('05:00:01', **GATE),
                       line('05:00:02', 'helper', 'items gained: Damocles x1'),
                       line('05:00:03', 'helper', 'run: in_level=True started=True state=play stage=2 gold=1 marks=1 hp=9'),
                       line('05:00:04', 'overlay', 'gate: noise that is not a run line'))
        _, out, _ = self.report('--log', p, '--raw')
        self.assertIn('items gained: Damocles x1', out)
        self.assertIn('run: in_level=True', out)
        self.assertNotIn('noise that is not a run line', out)
        self.assertLess(out.index('### #1'), out.index('items gained'))

    def test_raw_keeps_the_hub_lines_between_stages(self):
        """in_level=False with started=True is the hub (shop, wall): the run is not over there."""
        p = self.write('a.txt', start('05:00:00', 1), decide('05:00:01', **GATE),
                       line('05:00:03', 'helper', 'run: in_level=False started=True state=None stage=2 gold=1 marks=1 hp=9'),
                       line('05:00:04', 'helper', 'items gained: Hub buy x1'),
                       line('05:00:05', 'helper', 'run: in_level=False started=False state=None stage=- gold=0 marks=0 hp=0'),
                       line('05:00:06', 'helper', 'items gained: After the run x1'))
        _, out, _ = self.report('--log', p, '--raw')
        self.assertIn('Hub buy', out)
        self.assertNotIn('After the run', out)

    def test_resumed_after_a_reload_continues_the_same_run(self):
        p = self.write('a.txt', start('05:00:00', 1), decide('05:00:01', **GATE),
                       line('05:10:00', 'helper', 'decision log: run 1 resumed'),
                       decide('05:10:01', **dict(GATE, seq=1)))
        runs = RR.group_runs(RR.parse_log([p])[0])
        self.assertEqual(len(runs), 1)
        self.assertEqual(len(runs[0].decisions), 2)

    def test_resumed_after_the_run_ended_is_a_new_run_with_no_start(self):
        p = self.write('a.txt', start('05:00:00', 1), decide('05:00:01', **GATE),
                       line('05:05:00', 'helper', 'run: in_level=False started=False state=None stage=- gold=0 marks=0 hp=0'),
                       line('05:10:00', 'helper', 'decision log: run 1 resumed'),
                       decide('05:10:01', **dict(GATE, seq=1)))
        runs = RR.group_runs(RR.parse_log([p])[0])
        self.assertEqual(len(runs), 2)
        self.assertTrue(runs[1].start_missing)

    def test_shop_favor_and_rune_pick_render(self):
        p = self.write('a.txt', start('05:00:00', 1),
                       decide('05:00:01', seq=1, run=1, kind='shop', stage=1, gold=900, holy_dps=8.36,
                              holy_parts={'bash': 8.36, 'laser': 0.0}, holy_cooldown=14.0, holy_uptime=0.0,
                              options=[dict(id='t_a', name='Red Mare', value=5.5, why='+20% holy: Bash', price=300,
                                            currency='gold', buy=True),
                                       dict(id='t_b', name='Paint', value=None, why='', price=90, currency='gold')],
                              buys=['t_a'], reroll=True, dice=2, hope=['Goliath'],
                              why='Looking for Holy gear: Goliath'),
                       decide('05:00:02', seq=2, run=1, kind='favor', stage=1, id='rune_x', name='Haste', value=6.0,
                              mark='favor', why='+40% holy: Bash', verdict={'Haste': 'favor', 'Scar': 'ban'}),
                       decide('05:00:03', seq=3, run=1, kind='rune_pick', stage=1, advised='Holy Bash',
                              options=[dict(id='rune_h', name='Holy Bash', value=6.0, why='+40% holy: Bash')]),
                       decide('05:00:04', seq=4, run=1, kind='gate', stage=1,
                              options=[dict(id='rune_b', name='Burst', value=0.0, why='Nothing for Bash')],
                              reroll=dict(advised=True, dice=2, best='Burst', best_value=0.0, why='Nothing for Bash')))
        _, out, _ = self.report('--log', p)
        for want in ('Buy: Red Mare', 'Red Mare 5.5 (+20% holy: Bash) 300 gold', 'Paint n/a', 'Reroll: yes (dice 2)',
                     'Why: Looking for Holy gear: Goliath', 'Favor Haste (+6.00 holy/s) +40% holy: Bash',
                     'Plan for the wall: Haste favor, Scar ban', 'Advised: Holy Bash',
                     'Reroll: yes (dice 2; best here Burst +0.00 holy/s) Nothing for Bash', 'Outcome: none seen',
                     'Holy: 8.36/s (bash 8.36) | cooldown 14.0 s | fervor uptime 0%'):
            self.assertIn(want, out)
        for gone in ('ban gain', 'margin', 'odds', 'Hunting', 'favor from'):
            self.assertNotIn(gone, out)


if __name__ == '__main__':
    unittest.main()


def rec(t, type_, **f):
    return json.dumps(dict(t='2026-12-09 ' + t, type=type_, **f))


KEEP = dict(seq=1, run=1, kind='gate', stage=1, build='No Holy', holy_dps=0.0, holy_parts={},
            options=[dict(id='rune_pierce', name='Pierce', value=0.0, why='For Bullet, Fervor (no Holy yet)'),
                     dict(id='rune_x', name='Hystery', value=0.0, why='Nothing for Holy')])
GATE2 = dict(seq=2, run=1, kind='gate', stage=3, build='Holy', holy_dps=1500.0, holy_parts=dict(laser=1500.0),
             options=[dict(id='rune_a', name='Echo', value=300.0, why='+20% holy: Laser'),
                      dict(id='rune_b', name='Burst', value=100.0, why='+<1% holy: Laser')])
GEM = dict(seq=3, run=1, kind='gate', stage=3, build='Holy', options=[],
           fallback=dict(id='gem_fireRate', name='Fire Rate Gem', why='More gun damage'))
BAN = dict(seq=1, run=1, kind='ban', stage=3, id='rune_pierce', name='Pierce', value=-40.0, why='Hurts Laser')
CROWD = dict(run=1, stage=2, segment=0, samples=10, mean=dict.fromkeys(['ahead15'], 2.0), peak=dict(ahead15=4),
             level=2, hp=500.0, maxhp=800.0, xs={'0.0': 10}, px={'0.0': 10}, secs=100.0,
             flow=dict(arrived=150, arrived_hp=100000.0, killed=140, passed=10, dealt=95000.0))


class RunFiles(Case):
    """logs/runs/*.jsonl (runlog.py): one file per run, read without the log; --summary for the review."""

    def runs(self):
        d = os.path.join(self.dir.name, 'runs')
        os.makedirs(d)
        with open(os.path.join(d, '2026-12-09_120000.jsonl'), 'w', encoding='utf-8') as f:
            f.write('\n'.join([
                rec('12:00:00', 'start', version='0.9050'),
                rec('12:00:01', 'run', in_level=True, state='play', stage=1, level=2, descending=True),
                rec('12:00:05', 'decide', **KEEP),
                rec('12:00:09', 'decide', seq=1, outcome='took Pierce'),
                rec('12:01:00', 'speed', speed=2.0, why='+'),
                rec('12:05:00', 'decide', **GATE2),
                rec('12:05:03', 'decide', seq=2, outcome='took Burst'),
                rec('12:05:30', 'items', gained={'Burst': 1, 'Damage gem': 1}),
                rec('12:06:00', 'crowd', **CROWD),
                rec('12:07:00', 'decide', **GEM),
                rec('12:07:02', 'decide', seq=3, outcome='took Fire rate gem'),
                rec('12:10:00', 'resume', version='0.9051'),
                rec('12:10:05', 'decide', **BAN),
                rec('12:10:09', 'decide', seq=1, outcome='banned rune_pierce'),
                rec('12:20:00', 'end')]) + '\n')
        return d

    def watch(self):
        p = os.path.join(self.dir.name, 'WATCH.md')
        with open(p, 'w', encoding='utf-8') as f:
            f.write('# Watch list\n\n## Open\n\n'
                    '- **No plus zero**: nothing says +0% holy. (0.9048)\n  check: absent "+0% holy"\n'
                    '- **Tiny gains**: say +<1%. (0.9048)\n  check: present "+<1% holy"\n'
                    '- **Supply cap**: below the supply. (0.9050)\n  check: model_below_supply\n'
                    '- **Keeper**: Pierce is no keeper. (0.9050)\n  check: not_keeper rune_pierce\n'
                    '- **Visual**: in game only. (0.9050)\n\n## Verified\n\n- **Old**: done.\n  check: absent "x"\n')
        return p

    def test_a_run_file_is_a_run(self):
        code, out, _ = self.report('--runs', self.runs(), '--list')
        self.assertEqual(code, 0)
        self.assertIn('run 1 | 2026-12-09 12:00:00 -> 12:20:00 | 4 decisions | deepest stage 3', out)
        code, out, _ = self.report('--runs', os.path.join(self.dir.name, 'runs'))
        self.assertIn('Outcome: took Pierce', out)
        self.assertIn('Outcome: banned rune_pierce', out)            # seq 1 again after the reload: its own outcome

    def test_summary(self):
        code, out, _ = self.report('--runs', self.runs(), '--summary', '--watch', self.watch())
        self.assertEqual(code, 0)
        self.assertIn('Versions: 0.9050 at 12:00:00, 0.9051 at 12:10:00 (F5)', out)
        self.assertIn('Mode: Descend (first level recorded: Toulouse)', out)
        self.assertIn('| 3 | Toulouse | 100 | 1000 | 950 | 1500 | 150% |', out)    # stage 3: level, game s, supply, dealt, model, share
        self.assertIn('Decisions: gate 3', out)
        self.assertNotIn('followed', out)       # the player's picks are not the advice's verdict (fast, inaccurate play)
        self.assertIn('Kept before Holy, banned later: Pierce', out)
        self.assertIn('Model above the supply: stage 3 (150%)', out)
        self.assertNotIn('took ', out)                                # what was taken is not judged in the summary
        self.assertIn('[pass] No plus zero', out)
        self.assertIn('[pass] Tiny gains', out)
        self.assertIn('[FAIL] Supply cap: stage 3 at 150% of the supply', out)
        self.assertIn('[FAIL] Keeper: kept 12:00:05', out)
        self.assertIn('[look] Visual', out)
        self.assertNotIn('Old', out)                                  # Verified lines are not checked

    def test_spikes(self):
        runs = self.runs()
        code, out, _ = self.report('--runs', runs, '--spikes')
        self.assertEqual(code, 0)
        self.assertIn('| 12:05:30 | ', out)
        self.assertIn('| Burst |', out)
        self.assertNotIn('Damage gem', out)
        code, out, _ = self.report('--runs', runs, '--summary', '--watch', self.watch())
        self.assertIn('Power spikes: none in 1 rune / trinket gains', out)

    def test_the_log_is_still_read_with_log(self):
        code, out, _ = self.report('--log', self.write('debug.txt', start('05:00:00', 1), decide('05:00:01', **GATE)))
        self.assertIn('Damocles', out)
