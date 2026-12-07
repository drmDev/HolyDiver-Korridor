"""Difficulty presets (build_helper.py): config parsing and the gem writes, with a fake game memory.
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
            for raw, want in (('hard', 'hard'), ('Impossible ; comment', 'impossible'),
                              ('"Hey, Not Too Penitent"', 'normal'), ('nonsense', 'easy')):
                with open(p, 'w', encoding='utf-8') as f:
                    f.write('[difficulty]\nlevel = %s\n' % raw)
                self.assertEqual(BH.load_difficulty(p), want, raw)

    def test_template_matches_repo_file(self):
        with open(os.path.join(ROOT, 'config', 'difficulty.ini'), encoding='utf-8') as f:
            self.assertEqual(f.read(), BH.DIFF_TEMPLATE)


class Presets(unittest.TestCase):
    def test_effects(self):
        d = BH.Difficulty(lambda: None)
        gems = d.targets('easy')
        self.assertEqual((gems['gem_regen'], gems['gem_armor'], gems['gem_holy']), (9, 15, 4.5))
        self.assertEqual((gems['gem_damage'], gems['gem_reload']), (1, 5))
        for key in ('normal', 'hard', 'impossible'):
            self.assertEqual(d.targets(key), BH.STOCK_GEMS, key)

    def test_no_preset_raises_starting_hp(self):
        self.assertFalse([k for k, p in BH.DIFF_PRESETS.items() if 'hp_bonus' in p])
        self.assertNotIn('HP', ' '.join(BH.difficulty_perks(k) for k in BH.DIFF_ORDER))
        self.assertEqual([BH.DIFF_PRESETS[k]['rosaries'] for k in BH.DIFF_ORDER], [3, 3, 1, 0])

    def test_rosary_total(self):
        self.assertEqual(BH.wanted([], False, True, 'choose', 1), 1)
        self.assertEqual(BH.wanted([], False, True, 'choose', 0), 0)


class FakeGame:
    """R statics: player -> PlayerSettings at 0x100 (baseHP at +0x20); itemConfigByID -> dict at 0x200 with
    gem_regen (ItemConfig 0x400, one Bonus 0x500 amount at +0x14)."""
    def __init__(self, base_hp=600.0, regen=6.0):
        self.m = {0x10: 0x100, 0x18: 0x200,                        # R.player, R.itemConfigByID
                  0x200 + 0x18: 0x300, 0x200 + 0x20: 1,            # entries array, count
                  0x300 + 0x18: 1, 0x320 + 0x08: 0x600, 0x320 + 0x10: 0x400,
                  0x400 + 0x30: 0x700, 0x700 + 0x18: 1, 0x720: 0x500}
        self.f = {0x120: base_hp, 0x514: regen}
        self.cls = {0x100: 'PlayerSettings', 0x400: 'ItemConfig', 0x500: 'Bonus'}
        self.pm = self

    def klass(self, n):
        return 1

    def fields(self, n):
        return {'player': (0x10, True), 'itemConfigByID': (0x18, True)}

    def static(self, cls, field):
        return {'player': 0x10, 'itemConfigByID': 0x18}.get(field, 0)

    def off(self, cls, field):
        return {'baseHP': 0x20, 'bonuses': 0x30, 'amount': 0x14}.get(field)

    def q(self, a):
        return self.m.get(a, 0)

    def i32(self, a):
        return self.m.get(a, 0)

    def f32(self, a):
        return self.f.get(a)

    def learn(self, p):
        return self.cls.get(p)

    def mstr(self, a):
        return 'gem_regen' if a == 0x600 else None

    def array(self, a):
        return (a + 0x20, self.m.get(a + 0x18, 0)) if a else (0, 0)

    def ptr(self, obj, cls, field):
        return self.q(obj + self.off(cls, field))

    def num(self, obj, cls, field, kind='i'):
        return self.f.get(obj + self.off(cls, field)) if kind == 'f' else self.i32(obj + self.off(cls, field))

    def write_float(self, a, v):
        self.f[a] = v


class Writes(unittest.TestCase):
    def test_easy_then_restore(self):
        g = FakeGame()
        d = BH.Difficulty(lambda: g, 'easy')
        d.apply()
        self.assertEqual((g.f[0x120], g.f[0x514]), (600, 9))     # base HP is never written, in any preset
        d.apply()                                               # idempotent: never compounds
        self.assertEqual((g.f[0x120], g.f[0x514]), (600, 9))
        d.apply('hard')
        self.assertEqual((g.f[0x120], g.f[0x514]), (600, 6))
        d.apply('easy')
        d.restore()
        self.assertEqual((g.f[0x120], g.f[0x514]), (600, 6))
        self.assertEqual(d.key, 'easy')

    def test_unknown_value_left_alone(self):
        g = FakeGame(regen=7.0)                                 # a game update changed the gem: do not guess
        BH.Difficulty(lambda: g, 'easy').apply()
        self.assertEqual(g.f[0x514], 7.0)


if __name__ == '__main__':
    unittest.main()


class Shutdown(unittest.TestCase):
    """TestKeys.shutdown: what runs on End, Ctrl+C and closing the console. Stock values must come back, the game
    speed too when the mod changed it, and a second call (console handler, then the finally) does nothing."""

    def keys(self, ts_written=True, attached=True):
        import types
        calls = []
        k = BH.TestKeys.__new__(BH.TestKeys)
        k.speed_keys = types.SimpleNamespace(stop=lambda: calls.append('keys stopped'))
        k.lv = types.SimpleNamespace(g=object() if attached else None)
        k.diff = types.SimpleNamespace(restore=lambda: calls.append('stock difficulty'))
        k.ts = types.SimpleNamespace(addr=0x1234, set=lambda v: calls.append('speed x%g' % v))
        k.ts_written = ts_written
        k.log = lambda text: None
        return k, calls

    def test_restores_difficulty_and_speed_once(self):
        k, calls = self.keys()
        k.shutdown()
        k.shutdown()
        self.assertEqual(calls, ['keys stopped', 'stock difficulty', 'speed x1'])

    def test_speed_left_alone_when_the_mod_never_wrote_it(self):
        k, calls = self.keys(ts_written=False)
        k.shutdown()
        self.assertEqual(calls, ['keys stopped', 'stock difficulty'])

    def test_nothing_written_without_a_game(self):
        k, calls = self.keys(attached=False)
        k.shutdown()
        self.assertEqual(calls, ['keys stopped'])

    def test_a_failed_restore_is_logged_not_raised(self):
        k, calls = self.keys()
        lines = []
        k.log = lines.append
        def boom():
            raise OSError('game closed')
        k.diff.restore = boom
        k.shutdown()
        self.assertTrue(any('restore failed' in s for s in lines))
