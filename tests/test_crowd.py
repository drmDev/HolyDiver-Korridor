"""The crowd sampler (tools/crowd.py): what one frame counts, one line per segment, and the per-stage summary
run_report --crowd prints. No game needed."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import crowd as CR  # noqa: E402
import run_report as RR  # noqa: E402


def foe(x, z, hp=100.0, boss=False, ptr=None):
    return dict(pos=(x, 0.0, z), hp=hp, maxhp=hp * 2, boss=boss, ptr=ptr)


def frame(*foes, player=(0.0, 0.0, 0.0)):
    return dict(player=player, enemies=list(foes))


class Count(unittest.TestCase):
    def test_counts_by_reach_lane_and_radius(self):
        s = CR.count(frame(foe(0.0, 3.0), foe(0.3, 12.0), foe(2.0, 10.0), foe(0.0, 25.0), foe(-1.0, -2.0),
                           foe(0.0, 4.0, boss=True)))
        self.assertEqual((s['ahead15'], s['ahead30'], s['lane15'], s['lane30']), (3, 4, 2, 3))
        self.assertEqual((s['near4'], s['near5'], s['near6']), (2, 2, 2))       # the one at z 3 and the one behind
        self.assertEqual(s['hp'], 100.0)
        self.assertEqual(s['maxhp'], 200.0)
        self.assertEqual(sorted(s['xs']), [0.0, 0.0, 0.5, 2.0])                  # 0.3 rounds to the half unit

    def test_bash_reach_by_width_and_size(self):
        # |dx| < 1.2 + size x 1.25 / 2 (normal), 3.6 + that with the Bash Gem; within 15 ahead
        s = CR.count(frame(foe(1.8, 5.0), foe(1.9, 5.0), dict(foe(2.4, 5.0), size=2), foe(4.0, 5.0), foe(4.3, 5.0),
                           foe(0.0, 16.0)))
        self.assertEqual((s['bash15'], s['wide15']), (2, 4))

    def test_counts_relative_to_the_player(self):
        s = CR.count(frame(foe(3.5, 104.0), player=(3.4, 0.0, 100.0)))
        self.assertEqual((s['lane15'], s['near5'], s['px']), (1, 1, 3.5))

    def test_nobody_ahead(self):
        s = CR.count(frame())
        self.assertEqual((s['ahead30'], s['hp']), (0, None))

    def test_no_player_no_sample(self):
        self.assertIsNone(CR.count(dict(enemies=[])))


class Sampler(unittest.TestCase):
    def test_one_line_per_segment_once_a_second(self):
        c = CR.CrowdSampler()
        with self.assertLogs('crowd', 'INFO') as cm:
            for t in (0.0, 0.5, 1.0, 2.0):                      # 0.5 is too soon: three samples
                c.sample(frame(foe(0.0, 5.0)), 1, 2, 7, 100.0 + t)
            c.sample(frame(), 1, 2, 8, 103.0)                    # a new segment writes the old one
        self.assertEqual(len(cm.output), 1)
        rec = json.loads(cm.output[0].split('crowd ', 1)[1])
        self.assertEqual((rec['run'], rec['stage'], rec['segment'], rec['samples']), (1, 2, 7, 3))
        self.assertEqual((rec['mean']['lane15'], rec['peak']['ahead30'], rec['hp']), (1.0, 1, 100.0))

    def test_deaths_near_the_player_every_frame(self):
        """An enemy gone from the frame (or back far away: the object reused) died where it was last seen."""
        c = CR.CrowdSampler()
        c.sample(frame(foe(0, 2.0, ptr=1), foe(0, 4.5, ptr=2), foe(0, 20.0, ptr=3), foe(0, 3.0, ptr=4)), 1, 1, 1, 10.0)
        c.sample(frame(foe(0, 3.0, ptr=4)), 1, 1, 1, 10.1)                 # 1, 2 and 3 died; 4 still alive
        c.sample(frame(foe(0, 40.0, ptr=4)), 1, 1, 1, 10.2)                # 4 reused far away: it died at 3
        self.assertEqual(dict(c.deaths), {3.2: 2, 4: 2, 5: 3})

    def test_fire_and_plague_stacks_in_the_line(self):
        lists = {10: [6, 2], 11: [3], 20: [5]}                       # list address -> ticks left per stack
        burning = dict(foe(0, 5.0), dots=(10, 20))
        other = dict(foe(1, 8.0), dots=(11, 0))
        boss = dict(foe(0, 3.0, boss=True), dots=(10, 20))          # the boss is left out
        c = CR.CrowdSampler()
        with self.assertLogs('crowd', 'INFO') as cm:
            c.sample(frame(burning, other, boss), 1, 3, 1, 10.0, read=lists.get, per_tick=dict(fire=4.0, plague=3.0))
            c.sample(frame(foe(0, 5.0)), 1, 3, 1, 11.0, read=lists.get, per_tick=dict(fire=4.0, plague=3.0))
            c.flush()
        rec = json.loads(cm.output[0].split('crowd ', 1)[1])
        d = rec['dots']                                              # two samples: the second has no stacks
        self.assertEqual((d['fire_on'], d['fire_stacks'], d['fire_ticks']), (1.0, 1.5, 5.5))
        self.assertAlmostEqual(d['fire_dps'], round(3 * 4.0 / 0.4375 / 2, 2))
        self.assertEqual((d['plague_on'], d['plague_stacks']), (0.5, 0.5))
        s = CR.summary([rec])[3]
        self.assertEqual(s['dots']['fire_stacks'], 1.5)
        self.assertIsNone(CR.summary([dict(rec, dots=None)])[3]['dots'])  # older lines: no stacks counted

    def test_bloodlust_and_deaths_in_the_line(self):
        c = CR.CrowdSampler()
        with self.assertLogs('crowd', 'INFO') as cm:
            c.sample(dict(frame(foe(0, 2.0, ptr=1)), bl_stacks=1), 1, 1, 1, 10.0)
            c.sample(dict(frame(), bl_stacks=0), 1, 1, 1, 11.0)
            c.flush()
        rec = json.loads(cm.output[0].split('crowd ', 1)[1])
        self.assertEqual((rec['deaths']['3.2'], rec['secs'], rec['bl'], rec['bl_on']), (1, 1.0, 0.5, 0.5))
        s = CR.summary([rec])[1]
        self.assertEqual((s['death_rate']['3.2'], s['bl_on']), (1.0, 0.5))

    def test_priests_seen_and_killed_by_gem(self):
        """A priest that vanishes ahead was killed; one that vanishes behind walked past. A priest is seen once, even
        across segments (a pause flushes the segment)."""
        def priest(z, ptr, gem='gem_holy'):
            return dict(foe(0, z, ptr=ptr), item=gem)
        c = CR.CrowdSampler()
        with self.assertLogs('crowd', 'INFO') as cm:
            c.sample(frame(priest(10.0, 1), priest(-0.5, 2), priest(12.0, 3, 'gem_armor')), 1, 1, 1, 10.0)
            c.flush()                                                         # a pause: the same priests again
            c.sample(frame(priest(9.0, 1), priest(-0.5, 2), priest(12.0, 3, 'gem_armor')), 1, 1, 1, 11.0)
            c.sample(frame(priest(-3.0, 2)), 1, 1, 1, 11.1)                   # 1 and 3 killed, 2 behind now
            c.sample(frame(), 1, 1, 1, 11.2)                                  # 2 gone behind: walked past
            c.flush()
        recs = [json.loads(line.split('crowd ', 1)[1]) for line in cm.output]
        s = CR.summary(recs)[1]
        self.assertEqual(dict(s['pseen']), {'gem_holy': 2, 'gem_armor': 1})
        self.assertEqual(dict(s['pkilled']), {'gem_holy': 1, 'gem_armor': 1})

    def test_flow_arrivals_damage_kills_and_walk_pasts(self):
        """Every frame: an enemy new to the segment arrived (not on its first frame: those were already there) with
        its max HP; HP lost by an enemy still there was dealt, and one that vanished ahead was killed with the HP it
        had left; one that vanished behind walked past."""
        c = CR.CrowdSampler()
        with self.assertLogs('crowd', 'INFO') as cm:
            c.sample(frame(foe(0, 10.0, hp=100.0, ptr=1), foe(0, -0.5, hp=50.0, ptr=2)), 1, 1, 1, 10.0)
            c.sample(frame(foe(0, 9.0, hp=70.0, ptr=1), foe(0, -3.0, hp=50.0, ptr=2),
                           foe(1, 29.0, hp=300.0, ptr=3)), 1, 1, 1, 10.5)          # 1 loses 30; 3 arrives (600 max)
            c.sample(frame(foe(1, 28.0, hp=250.0, ptr=3)), 1, 1, 1, 11.0)        # 1 killed (70 left), 2 walked past
            c.sample(frame(foe(1, 40.0, hp=300.0, ptr=3)), 1, 1, 1, 12.0)        # 3 reused far away: killed + arrived
            c.flush()
        f = json.loads(cm.output[0].split('crowd ', 1)[1])['flow']
        self.assertEqual(f, dict(arrived=2, arrived_hp=1200.0, killed=2, passed=1, dealt=30.0 + 70.0 + 50.0 + 250.0,
                                 own_dealt=50.0 + 250.0, life=1.5, lived=1))
        # own_dealt, life and lived count only the enemies that arrived in the segment: 3 arrived at 10.5, lost 50,
        # and was killed at 12.0 with 250 left, 1.5 game seconds later (1 was there from the first frame)
        s = CR.summary([json.loads(cm.output[0].split('crowd ', 1)[1])])[1]
        self.assertEqual((s['flow']['arrive_rate'], s['flow']['supply'], s['flow']['dealt']), (1.0, 600.0, 200.0))
        self.assertIsNone(CR.summary([dict(stage=1, samples=1, secs=2.0)])[1]['flow'])   # older lines: no flow

    def test_an_enemy_that_walks_past_has_no_life(self):
        """Only kills count toward the time from arrival to death; a walk-past ends its clock without counting."""
        c = CR.CrowdSampler()
        with self.assertLogs('crowd', 'INFO') as cm:
            c.sample(frame(), 1, 1, 1, 10.0)
            c.sample(frame(foe(0, 20.0, hp=100.0, ptr=1), foe(0, 5.0, hp=100.0, ptr=2)), 1, 1, 1, 11.0)
            c.sample(frame(foe(0, -2.0, hp=100.0, ptr=2)), 1, 1, 1, 14.0)       # 1 killed after 3 s; 2 behind
            c.sample(frame(), 1, 1, 1, 15.0)                                     # 2 walked past
            c.flush()
        f = json.loads(cm.output[0].split('crowd ', 1)[1])['flow']
        self.assertEqual((f['killed'], f['passed'], f['life'], f['lived']), (1, 1, 3.0, 1))

    def test_burning_enemies_by_distance(self):
        """Where the burning enemies are: behind you, past 30 ahead, and the farthest one ahead (the laser's reach)."""
        lists = {10: [6]}
        c = CR.CrowdSampler()
        with self.assertLogs('crowd', 'INFO') as cm:
            c.sample(frame(dict(foe(0, -2.0), dots=(10, 0)), dict(foe(0, 12.0), dots=(10, 0)),
                           dict(foe(0, 45.0), dots=(10, 0)), foe(0, 50.0)), 1, 3, 1, 10.0,
                     read=lists.get, per_tick=dict(fire=4.0, plague=0.0))
            c.flush()
        rec = json.loads(cm.output[0].split('crowd ', 1)[1])
        d = rec['dots']
        self.assertEqual((d['fire_on'], d['fire_behind'], d['fire_past30'], d['fire_far']), (3.0, 1.0, 1.0, 45.0))
        self.assertEqual((rec['mean']['behind'], rec['mean']['past30']), (1.0, 2.0))

    def test_flush_without_samples_writes_nothing(self):
        c = CR.CrowdSampler()
        with self.assertNoLogs('crowd', 'INFO'):
            c.flush()


class Report(unittest.TestCase):
    def test_summary_weights_segments_by_samples(self):
        recs = [dict(stage=1, samples=3, mean=dict(dict.fromkeys(CR.COUNTS, 0), lane15=1.0), peak={}, hp=100, maxhp=200,
                     xs={'0.0': 3}),
                dict(stage=1, samples=1, mean=dict(dict.fromkeys(CR.COUNTS, 0), lane15=5.0), peak={'lane15': 6}, hp=500,
                     maxhp=600, xs={'1.5': 1})]
        s = CR.summary(recs)[1]
        self.assertEqual((s['samples'], s['segments'], s['mean']['lane15'], s['peak']['lane15']), (4, 2, 2.0, 6))
        self.assertEqual((s['hp'], s['maxhp']), (200.0, 300.0))

    def test_run_report_crowd(self):
        rec = dict(run=1, stage=2, segment=3, samples=5, mean=dict.fromkeys(CR.COUNTS, 1.5),
                   peak=dict.fromkeys(CR.COUNTS, 4), hp=80.0, maxhp=120.0, xs={'0.0': 5}, px={'0.0': 5}, secs=10.0,
                   flow=dict(arrived=20, arrived_hp=8000.0, killed=15, passed=5, dealt=2000.0))
        model = dict(seq=0, run=1, kind='gate', stage=2, holy_dps=900.0, holy_parts=dict(laser=700.0, fire=200.0))
        lines = ['2026-12-08 12:00:00 INFO     helper   decision log: run 1 started',
                 '2026-12-08 12:00:01 INFO     decide   decide ' + json.dumps(model),
                 '2026-12-08 12:00:05 INFO     crowd    crowd ' + json.dumps(rec),
                 '2026-12-08 12:00:06 INFO     decide   decide ' + json.dumps(dict(seq=1, run=1, kind='gate', stage=2))]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'debug.txt')
            with open(p, 'w', encoding='utf-8') as f:
                f.write('\n'.join(lines) + '\n')
            entries, _ = RR.parse_log([p])
            runs = [r for r in RR.group_runs(entries) if r.decisions]
            text = RR.render_crowd(runs[-1], RR.crowd_for(entries, runs[-1], runs))
        self.assertIn('## Stage 3: 5 samples over 1 segments', text)      # the third stage, as the decisions number it
        self.assertIn('lane15 1.50 (peak 4)', text)
        self.assertIn('0: 100%', text)
        self.assertIn('Flow: 2.00 enemies/s arrive with 800 HP/s; 1.50/s killed, 0.50/s walk past; damage dealt 200/s '
                      '(25% of what arrives)', text)
        self.assertIn('holy 900/s, fire 200, laser 700', text)


if __name__ == '__main__':
    unittest.main()
