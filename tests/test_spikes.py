"""Power spikes (tools/spikes.py): a rune or trinket gained, then the damage dealt per second jumps, measured by the
crowd sampler's segments in the run file. python -m unittest tests.test_spikes"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import spikes as SP  # noqa: E402


def seg(t, stage, segment, dealt, secs=10.0, killed=10, passed=5, arrived=20, arrived_hp=1000.0, own=None, life=None,
        lived=None):
    """A crowd segment; own / life / lived (crowd.py from 0.9064) only when given, like an older run file without."""
    flow = dict(arrived=arrived, arrived_hp=arrived_hp, killed=killed, passed=passed, dealt=dealt)
    if lived is not None:
        flow.update(own_dealt=own if own is not None else dealt, life=life, lived=lived)
    return dict(_t='2026-12-09 00:%s' % t, stage=stage, segment=segment, secs=secs, flow=flow)


def gain(t, **names):
    return dict(type='items', t='2026-12-09 00:%s' % t, gained=names)


class PowerChanges(unittest.TestCase):
    def test_a_rune_that_doubles_the_damage_is_a_spike(self):
        records = [seg('01:00', 1, 1, 1000), seg('01:10', 1, 2, 1100), seg('01:20', 1, 3, 900),
                   seg('01:40', 1, 4, 2000, killed=40), seg('01:50', 1, 5, 2200), seg('02:00', 1, 6, 2100)]
        events = [gain('01:25', **{'Holy Laser': 1}), dict(type='speed', t='2026-12-09 00:00:00', speed=1.0)]
        ch = SP.power_changes(records, events)
        self.assertEqual(len(ch), 1)
        c = ch[0]
        self.assertEqual((c['names'], c['stage'], c['kind']), (['Holy Laser'], 2, 'spike'))   # stage from 1
        self.assertAlmostEqual(c['before'], 100.0)                       # median dealt per second
        self.assertAlmostEqual(c['after'], 210.0)
        self.assertAlmostEqual(c['ratio'], 2.1)

    def test_gems_and_rosaries_are_not_gains_and_runes_close_together_are_one(self):
        records = [seg('01:00', 0, 1, 1000), seg('01:10', 0, 2, 1000), seg('01:40', 0, 3, 1000)]
        events = [gain('01:12', **{'Damage gem': 1}), gain('01:13', Rosary=3), gain('01:15', Portals=1),
                  gain('01:18', Hystery=1)]
        ch = SP.power_changes(records, events)
        self.assertEqual([c['names'] for c in ch], [['Portals', 'Hystery']])
        self.assertIsNone(ch[0]['kind'])                                 # no change: neither spike nor dip

    def test_the_kinds_written_with_the_gain_decide_when_present(self):
        ev = dict(gain('01:15', **{'Sketch of Crusaders': 1, 'Fire rate gem': 1}),
                  kinds={'Sketch of Crusaders': 'trinket', 'Fire rate gem': 'gem'})
        self.assertEqual(SP.gain_events([ev]), [('2026-12-09 00:01:15', ['Sketch of Crusaders'])])
        rosary = dict(gain('01:16', Rosary=3), kinds={'Rosary': 'trinket'})    # a trinket by kind, never a gain
        self.assertEqual(SP.gain_events([rosary]), [])

    def test_only_the_same_stage_counts_and_odd_segments_are_skipped(self):
        """A stage's enemies have more HP: segments of another stage never count. Pauses (a very long segment), the
        stage end (nothing arrived) and blips under a few seconds are not combat."""
        records = [seg('01:00', 0, 30, 500), seg('01:10', 0, 31, 500),
                   seg('02:00', 1, 0, 4000, secs=200.0), seg('02:10', 1, 1, 4000, secs=0.2),
                   seg('02:20', 1, 2, 4000, arrived=0), seg('02:30', 1, 3, 3000)]
        ch = SP.power_changes(records, [gain('01:30', Pierce=1)])
        self.assertEqual(len(ch), 1)
        self.assertIsNone(ch[0]['before'])                               # stage 1's segments do not count
        self.assertIsNone(ch[0]['kind'])

    def test_a_segment_that_spans_the_gain_counts_on_neither_side(self):
        """The segment flushed just after the gain was mostly played before it (seconds = game seconds / speed)."""
        records = [seg('01:00', 0, 1, 1000), seg('01:10', 0, 2, 1000), seg('01:20', 0, 3, 9000),
                   seg('01:30', 0, 4, 1000), seg('01:40', 0, 5, 1000)]
        events = [dict(type='speed', t='2026-12-09 00:00:00', speed=2.0), gain('01:18', Spread=1)]
        c = SP.power_changes(records, events)[0]
        self.assertAlmostEqual(c['after'], 100.0)                        # 01:20 started at 01:15: skipped

    def test_the_model_says_what_it_expected(self):
        records = [seg('01:00', 0, 1, 1000), seg('01:40', 0, 2, 3000)]
        events = [dict(type='eval', t='2026-12-09 00:00:50', holy=100.0, shots=100.0),
                  gain('01:20', **{'Holy Laser': 1}),
                  dict(type='eval', t='2026-12-09 00:01:21', holy=500.0, shots=100.0)]
        c = SP.power_changes(records, events)[0]
        self.assertAlmostEqual(c['model'], 3.0)                          # (500 + 100) / (100 + 100)
        self.assertEqual(c['kind'], 'spike')

    def test_an_eval_in_the_gains_own_second_already_holds_it(self):
        """The panel logs its eval the second the item lands: that one is the after, not the before (run 1: every
        model read +0%)."""
        records = [seg('01:00', 0, 1, 1000), seg('01:40', 0, 2, 3000)]
        events = [dict(type='eval', t='2026-12-09 00:00:50', holy=100.0, shots=100.0),
                  gain('01:20', **{'Holy Laser': 1}),
                  dict(type='eval', t='2026-12-09 00:01:20', holy=500.0, shots=100.0)]
        self.assertAlmostEqual(SP.power_changes(records, events)[0]['model'], 3.0)

    def test_killing_everything_is_supply_bound(self):
        """Run 3 of Dec 9, Burst in stage 4: next to nobody walked past before or after, so dealt/s followed the
        level's arrivals (2,500 -> 5,000 HP/s) and read +140% against a model of +6%. No reading then."""
        records = [seg('01:00', 0, 1, 2300, killed=26, passed=0, arrived_hp=2500.0),
                   seg('01:10', 0, 2, 2200, killed=25, passed=1, arrived_hp=2400.0),
                   seg('01:40', 0, 3, 5400, killed=59, passed=2, arrived_hp=5500.0),
                   seg('01:50', 0, 4, 5000, killed=50, passed=1, arrived_hp=5100.0)]
        c = SP.power_changes(records, [gain('01:20', Burst=1)])[0]
        self.assertEqual(c['kind'], 'bound')
        self.assertGreater(c['ratio'], 2.0)                              # the raw number stays in the row
        self.assertAlmostEqual(c['arrived_before'], 245.0)              # median arrived HP per second
        self.assertAlmostEqual(c['arrived_after'], 530.0)
        self.assertIsNone(c['share_before'])                             # a run before 0.9064: no own_dealt
        self.assertIsNone(c['life_before'])

    def test_killing_everything_reads_on_enemy_life(self):
        """Nobody gets away, but enemies die in half the time after the gain: a spike the arrivals cannot fake."""
        def bound(t, n, dealt, hp, life):
            return seg(t, 0, n, dealt, killed=25, passed=0, arrived_hp=hp, own=dealt * 0.9, life=life * 25, lived=25)
        records = [bound('01:00', 1, 2300, 2500.0, 4.0), bound('01:10', 2, 2200, 2400.0, 4.0),
                   bound('01:40', 3, 2300, 2500.0, 2.0), bound('01:50', 4, 2200, 2400.0, 2.0)]
        c = SP.power_changes(records, [gain('01:20', Burst=1)])[0]
        self.assertEqual(c['kind'], 'life spike')
        self.assertAlmostEqual(c['life_before'], 4.0)
        self.assertAlmostEqual(c['life_after'], 2.0)
        self.assertAlmostEqual(c['share_before'], 4500 * 0.9 / 4900)    # own_dealt / arrived HP: at most 100%
        records[2], records[3] = bound('01:40', 3, 2300, 2500.0, 3.8), bound('01:50', 4, 2200, 2400.0, 3.8)
        self.assertIsNone(SP.power_changes(records, [gain('01:20', Burst=1)])[0]['kind'])   # life held: no change
        records[2], records[3] = bound('01:40', 3, 2300, 2500.0, 6.0), bound('01:50', 4, 2200, 2400.0, 6.0)
        self.assertEqual(SP.power_changes(records, [gain('01:20', Burst=1)])[0]['kind'], 'life dip')

    def test_gains_inside_each_others_window_overlap(self):
        """Run 4 of Dec 9, stage 4: Holy Laser, Lightning, Haste and Holy Laser within 66 s shared their segments."""
        records = [seg('01:00', 0, 1, 1000), seg('01:10', 0, 2, 1000), seg('01:30', 0, 3, 1000),
                   seg('01:50', 0, 4, 1000), seg('03:00', 0, 5, 1000), seg('03:10', 0, 6, 1000),
                   seg('05:00', 0, 7, 1000), seg('05:10', 0, 8, 1000), seg('05:20', 0, 9, 1000)]
        events = [gain('01:15', Lightning=1), gain('01:35', Haste=1), gain('04:00', Echo=1)]
        rows = SP.power_changes(records, events)
        self.assertEqual([r['overlaps'] for r in rows], [['Haste'], ['Lightning'], []])
        self.assertIn('| overlaps Haste |', '\n'.join(SP.render(rows[:1])))

    def test_a_change_that_follows_the_arrivals_is_no_spike(self):
        """Enemies still walk past, but twice the HP arrived after the gain: the jump is the level, not the rune."""
        records = [seg('01:00', 0, 1, 1000, passed=10), seg('01:10', 0, 2, 1000, passed=10),
                   seg('01:40', 0, 3, 2000, passed=10, arrived_hp=2000.0),
                   seg('01:50', 0, 4, 2000, passed=10, arrived_hp=2000.0)]
        self.assertEqual(SP.power_changes(records, [gain('01:20', Noise=1)])[0]['kind'], 'arrivals')

    def test_a_real_spike_kills_more_of_what_arrives(self):
        records = [seg('01:00', 0, 1, 500, killed=10, passed=10, lived=0, life=0.0),
                   seg('01:10', 0, 2, 500, killed=10, passed=10, lived=0, life=0.0),
                   seg('01:40', 0, 3, 1000, killed=18, passed=2, lived=0, life=0.0),
                   seg('01:50', 0, 4, 1000, killed=18, passed=2, lived=0, life=0.0)]
        c = SP.power_changes(records, [gain('01:20', **{'Holy Laser': 1})])[0]
        self.assertEqual(c['kind'], 'spike')
        self.assertAlmostEqual(c['share_before'], 0.5)
        self.assertAlmostEqual(c['share_after'], 1.0)

    def test_render(self):
        records = [seg('01:00', 0, 1, 1000), seg('01:40', 0, 2, 3000, killed=30)]
        rows = SP.power_changes(records, [gain('01:20', **{'Holy Laser': 1})])
        text = '\n'.join(SP.render(rows))
        self.assertIn('| 00:01:20 | 1 | Holy Laser | 100 -> 300 (+200%) | 100 -> 100 | n/a -> n/a | n/a -> n/a | '
                      '1.0 -> 3.0 | 33% -> 14% | n/a | spike |', text)
        bound = '\n'.join(SP.render([dict(rows[0], kind='bound')]))
        self.assertIn('| supply-bound: no reading |', bound)
        life = '\n'.join(SP.render([dict(rows[0], kind='life spike', life_before=4.0, life_after=2.0)]))
        self.assertIn('| 4.0 -> 2.0 |', life)
        self.assertIn('| spike: enemies die faster |', life)
        self.assertEqual(SP.render([]), [])


if __name__ == '__main__':
    unittest.main()
