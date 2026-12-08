"""Difficulty presets (build_helper.py): config parsing and what each level grants.
python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import build_helper as BH  # noqa: E402


class Config(unittest.TestCase):
    def test_repo_config_defaults_to_easy(self):
        self.assertEqual(BH.load_difficulty(os.path.join(ROOT, 'config', 'difficulty.ini')), 'easy')

    def test_missing_file_is_written_with_default(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'config', 'difficulty.ini')
            self.assertEqual(BH.load_difficulty(p), 'easy')
            self.assertTrue(os.path.exists(p))
            self.assertEqual(BH.load_difficulty(p), 'easy')

    def test_levels_and_doom_names_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'difficulty.ini')
            for raw, want in (('hard', 'hard'), ('Hard ; comment', 'hard'), ('"Hey, Not Too Penitent"', 'normal'), ('nonsense', 'easy')):
                with open(p, 'w', encoding='utf-8') as f:
                    f.write('[difficulty]\nlevel = %s\n' % raw)
                self.assertEqual(BH.load_difficulty(p), want, raw)

    def test_template_matches_repo_file(self):
        with open(os.path.join(ROOT, 'config', 'difficulty.ini'), encoding='utf-8') as f:
            self.assertEqual(f.read(), BH.DIFF_TEMPLATE)


class Presets(unittest.TestCase):
    def test_rosaries_per_level(self):
        self.assertEqual(BH.DIFF_ORDER, ('easy', 'normal', 'hard'))
        self.assertEqual([BH.DIFF_PRESETS[k]['rosaries'] for k in BH.DIFF_ORDER], [3, 1, 0])

    def test_presets_change_nothing_but_rosaries(self):
        for key, p in BH.DIFF_PRESETS.items():
            self.assertEqual(set(p), {'name', 'rosaries'}, key)          # no HP bonus, no gem multipliers
        self.assertFalse(hasattr(BH, 'Difficulty'))                       # nothing writes gems any more
        self.assertEqual([BH.difficulty_perks(k) for k in BH.DIFF_ORDER], ['3 Rosaries', '1 Rosary', 'base game, no Rosaries'])

    def test_rosary_total(self):
        self.assertEqual(BH.wanted([], False, True, 'choose', 1), 1)
        self.assertEqual(BH.wanted([], False, True, 'choose', 0), 0)


class LevelOver(unittest.TestCase):
    """Screenshot report: after dying on level 6 the menu ran in fast motion, because the game does not reset
    Time.timeScale itself. When the level is over the mod writes stock (1.0) back once, and only while timeScale
    still holds the speed the mod wrote."""

    def keys(self, current, speed=2.0, written=True):
        import types
        calls = []
        g = object()
        k = BH.GameWriter.__new__(BH.GameWriter)
        k.lv = types.SimpleNamespace(g=g)
        k.ts = types.SimpleNamespace(addr=0x1234, g=g, get=lambda: current[0],
                                     set=lambda v: (calls.append(v), current.__setitem__(0, v)))
        k.ts_written = written
        k.speed = types.SimpleNamespace(speed=speed)
        k.log = lambda text: calls.append(text)
        return k, calls

    def test_death_puts_the_speed_back_once(self):
        cur = [2.0]
        k, calls = self.keys(cur)
        k.restore_stock(dict(state='defeat', in_level=True, started=True))
        self.assertEqual(cur[0], 1.0)
        self.assertEqual(calls[0], 1.0)
        self.assertFalse(k.ts_written)
        k.restore_stock(dict(state='defeat', in_level=True, started=True))
        self.assertEqual([c for c in calls if isinstance(c, float)], [1.0])      # once

    def test_the_menu_after_the_run_too(self):
        cur = [2.5]
        k, calls = self.keys(cur, speed=2.5)
        k.restore_stock(dict(in_level=False, started=False))
        self.assertEqual(cur[0], 1.0)

    def test_the_pause_menu_is_left_alone(self):
        cur = [2.0]
        k, calls = self.keys(cur)
        k.restore_stock(dict(state='pause', in_level=True, started=True))
        self.assertEqual(cur[0], 2.0)

    def test_a_value_the_game_set_itself_is_left_alone(self):
        cur = [0.3]                                         # e.g. the game's own slow motion
        k, calls = self.keys(cur)
        k.restore_stock(dict(state='defeat', in_level=True, started=True))
        self.assertEqual(cur[0], 0.3)
        self.assertTrue(k.ts_written)                       # still watching

    def test_never_written_means_never_touched(self):
        cur = [2.0]
        k, calls = self.keys(cur, written=False)
        k.restore_stock(dict(in_level=False, started=False))
        self.assertEqual(cur[0], 2.0)


class Shutdown(unittest.TestCase):
    """GameWriter.shutdown: what runs on End, Ctrl+C and closing the console. The game speed must come back when the
    mod changed it, and a second call (console handler, then the finally) does nothing."""

    def keys(self, ts_written=True, attached=True):
        import types
        calls = []
        k = BH.GameWriter.__new__(BH.GameWriter)
        k.speed_keys = types.SimpleNamespace(stop=lambda: calls.append('keys stopped'))
        k.lv = types.SimpleNamespace(g=object() if attached else None)
        k.ts = types.SimpleNamespace(addr=0x1234, set=lambda v: calls.append('speed x%g' % v))
        k.ts_written = ts_written
        k.log = lambda text: None
        return k, calls

    def test_restores_speed_once(self):
        k, calls = self.keys()
        k.shutdown()
        k.shutdown()
        self.assertEqual(calls, ['keys stopped', 'speed x1'])

    def test_speed_left_alone_when_the_mod_never_wrote_it(self):
        k, calls = self.keys(ts_written=False)
        k.shutdown()
        self.assertEqual(calls, ['keys stopped'])

    def test_nothing_written_without_a_game(self):
        k, calls = self.keys(attached=False)
        k.shutdown()
        self.assertEqual(calls, ['keys stopped'])

    def test_a_failed_restore_is_logged_not_raised(self):
        k, calls = self.keys()
        lines = []
        k.log = lines.append
        def boom(v):
            raise OSError('game closed')
        k.ts.set = boom
        k.shutdown()
        self.assertTrue(any('restore failed' in s for s in lines))
