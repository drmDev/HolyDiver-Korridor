"""GameWriter's game-speed writes (game_writer.py): what step_speed, write_speed_now, tick and shutdown do to
Time.timeScale. The restore on a level's end and the shutdown basics are in test_difficulty.py. No game needed."""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import game_writer as GW  # noqa: E402
import gamespeed as GS  # noqa: E402

PLAY = dict(state='play', in_level=True, started=True)
BOSS = dict(state='boss', in_level=True, started=True)


def writer(game_value=1.0, **speed_cfg):
    """A GameWriter without threads or a game: a fake Time.timeScale holding game_value, every write recorded."""
    g = object()
    k = GW.GameWriter.__new__(GW.GameWriter)
    k.lv = types.SimpleNamespace(g=g, alive=lambda: True, reset=lambda why: None)
    k.writes = []
    k.value = [game_value]
    k.ts = types.SimpleNamespace(addr=0x1234, g=g, err=None, get=lambda: k.value[0],
                                 set=lambda v: (k.writes.append(v), k.value.__setitem__(0, v)))
    k.ts_at, k.ts_err, k.ts_written, k.speed_live = 0.0, None, False, False
    k.speed = GS.SpeedControl(dict(GS.SPEED_DEFAULTS, **speed_cfg))
    k.logged = []
    k.log = k.logged.append
    return k


class ConstructionStartsNothing(unittest.TestCase):
    def test_init_reads_configs_only_and_start_is_explicit(self):
        """GameWriter(root, live) starts no thread and schedules no tick; start() does both; shutdown() before
        start() is safe."""
        import threading
        scheduled = []
        root = types.SimpleNamespace(after=lambda ms, fn: scheduled.append(ms))
        live = types.SimpleNamespace(g=None, state=lambda max_age: {}, alive=lambda: False, reset=lambda why: None)
        before = threading.active_count()
        k = GW.GameWriter(root, live)
        self.assertEqual(threading.active_count(), before)
        self.assertEqual(scheduled, [])
        self.assertIsNone(k.speed_keys)
        self.assertIsNone(k.f1_key)
        k.shutdown()
        self.assertTrue(k.done)


class StepSpeed(unittest.TestCase):
    def test_the_target_is_written_as_an_absolute_value_once(self):
        k = writer(game_value=1.0, default=2.0)
        k.step_speed(PLAY)
        k.step_speed(PLAY)
        k.step_speed(PLAY)
        self.assertEqual(k.writes, [2.0])
        self.assertTrue(k.ts_written)

    def test_it_never_compounds(self):
        """x2 over a game value of 4.0 (a stale write) is x2, not x8: the target is stock x multiplier."""
        k = writer(game_value=4.0, default=2.0)
        k.step_speed(PLAY)
        self.assertEqual(k.writes, [2.0])

    def test_nothing_is_written_while_paused_or_in_menus(self):
        for st in (dict(state='pause', in_level=True, started=True), dict(in_level=False, started=False),
                   dict(state='choice', in_level=True, started=True)):
            k = writer(game_value=1.0, default=2.0)
            k.step_speed(st)
            self.assertEqual(k.writes, [], st)
            self.assertFalse(k.speed_live, st)

    def test_boss_auto_slow_writes_the_slow_speed_then_brings_the_speed_back(self):
        k = writer(game_value=3.0, default=3.0, slow=1.0)
        k.step_speed(PLAY)
        k.step_speed(BOSS)
        self.assertEqual(k.writes, [1.0])
        k.step_speed(PLAY)
        self.assertEqual(k.writes, [1.0, 3.0])

    def test_a_pause_inside_a_boss_fight_keeps_the_slow_speed(self):
        k = writer(game_value=3.0, default=3.0, slow=1.0)
        k.step_speed(BOSS)
        k.step_speed(dict(state='pause', in_level=True, started=True))
        self.assertEqual(k.writes, [1.0])
        self.assertEqual(k.value[0], 1.0)

    def test_a_reattached_game_finds_timescale_again(self):
        k = writer(default=2.0)
        k.ts.g = object()                          # the game process was replaced
        made = []
        def fake_timescale(game):
            made.append(game)
            return types.SimpleNamespace(addr=None, g=game, err='not found', find=lambda: None)
        real, GS.TimeScale = GS.TimeScale, fake_timescale
        self.addCleanup(setattr, GS, 'TimeScale', real)
        k.step_speed(PLAY)
        self.assertEqual(made, [k.lv.g])
        self.assertTrue(any('not found yet' in s for s in k.logged))
        k.step_speed(PLAY)                          # retried only after TS_RETRY
        self.assertEqual(sum('not found yet' in s for s in k.logged), 1)


class WriteSpeedNow(unittest.TestCase):
    def test_writes_at_once_only_while_a_level_is_played(self):
        k = writer(default=2.0)
        k.write_speed_now(2.5)
        self.assertEqual(k.writes, [])
        k.speed_live = True
        k.write_speed_now(2.5)
        self.assertEqual(k.writes, [2.5])
        self.assertTrue(k.ts_written)

    def test_nothing_without_a_known_timescale(self):
        k = writer()
        k.speed_live, k.ts = True, None
        k.write_speed_now(2.0)
        self.assertEqual(k.writes, [])


class TickSurvivesTheGameClosing(unittest.TestCase):
    def test_a_failed_step_with_the_game_gone_forgets_timescale(self):
        k = writer()
        resets, scheduled = [], []
        k.lv.alive = lambda: False
        k.lv.reset = resets.append
        k.root = types.SimpleNamespace(after=lambda ms, fn: scheduled.append(ms))
        k.speed_live = True
        def boom():
            raise OSError('ReadProcessMemory failed')
        k.step = boom
        k.tick()
        self.assertIsNone(k.ts)
        self.assertFalse(k.speed_live)
        self.assertEqual(len(resets), 1)
        self.assertEqual(scheduled, [100])          # the loop keeps running
        self.assertTrue(any('no game' in s for s in k.logged))


class ShutdownStopsEveryThread(unittest.TestCase):
    def test_both_key_threads_are_stopped(self):
        k = writer()
        stopped = []
        k.speed_keys = types.SimpleNamespace(stop=lambda: stopped.append('speed'))
        k.f1_key = types.SimpleNamespace(stop=lambda: stopped.append('f4'))
        k.ts_written = True
        k.shutdown()
        self.assertEqual(stopped, ['speed', 'f4'])
        self.assertEqual(k.writes, [1.0])
        self.assertFalse(k.speed_live)

    def test_a_failing_restore_still_stops_the_threads_first(self):
        k = writer()
        stopped = []
        k.speed_keys = types.SimpleNamespace(stop=lambda: stopped.append('speed'))
        k.f1_key = types.SimpleNamespace(stop=lambda: stopped.append('f4'))
        k.ts_written = True
        def boom(v):
            raise OSError('game closed')
        k.ts.set = boom
        k.shutdown()
        self.assertEqual(stopped, ['speed', 'f4'])
        self.assertTrue(any('restore failed' in s for s in k.logged))


if __name__ == '__main__':
    unittest.main()


class F1ShowsOneResult(unittest.TestCase):
    def test_pressing_f1_shows_nothing_until_there_is_a_result(self):
        """The plaque said 'asking the game' at the press and 'added' later: two sizes in a row, a visible jump. Now one
        plaque, with the result, in two words."""
        k = writer()
        k.f1_hits, k.rosary_event = 0, (0, '', '')
        k.rosary = types.SimpleNamespace(ptr=None)
        k.f1_pressed()
        self.assertEqual((k.f1_hits, k.rosary_event), (1, (0, '', '')))
        k.tell('+3', 'added')
        self.assertEqual(k.rosary_event, (1, '+3', 'added'))
