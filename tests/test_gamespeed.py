"""Game speed: + / - control, boss auto-slow, config/speed.ini, the panel line."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import gamespeed as GS  # noqa: E402


def cfg(**kw):
    return dict(GS.SPEED_DEFAULTS, **kw)


class Control(unittest.TestCase):
    def test_steps_and_limits(self):
        c = GS.SpeedControl(cfg(default=1.0, step=0.25, min=0.5, max=1.5))
        self.assertEqual(c.adjust(1), 1.25)
        self.assertEqual(c.adjust(1), 1.5)
        self.assertEqual(c.adjust(1), 1.5)                  # capped at max
        for _ in range(10):
            c.adjust(-1)
        self.assertEqual(c.speed, 0.5)                      # floored at min

    def test_no_float_drift(self):
        c = GS.SpeedControl(cfg(default=1.0, step=0.1, max=10.0))
        for _ in range(7):
            c.adjust(1)
        self.assertEqual(c.speed, 1.7)

    def test_boss_auto_slow_and_restore(self):
        c = GS.SpeedControl(cfg(default=3.0, slow=1.0))
        self.assertEqual(c.update(True), 'on')
        self.assertEqual((c.speed, c.saved, c.auto_slow), (1.0, 3.0, True))
        self.assertIsNone(c.update(True))
        c.adjust(1)                                         # + during the fight changes the fight speed only
        self.assertEqual(c.speed, 1.25)
        self.assertEqual(c.update(False), 'off')
        self.assertEqual((c.speed, c.auto_slow), (3.0, False))

    def test_auto_slow_off(self):
        c = GS.SpeedControl(cfg(default=3.0, auto_slow=False))
        self.assertIsNone(c.update(True))
        self.assertEqual(c.speed, 3.0)


class Settings(unittest.TestCase):
    def test_missing_file_is_written_with_defaults(self):
        p = os.path.join(tempfile.mkdtemp(), 'config', 'speed.ini')
        self.assertEqual(GS.load_speed(p), GS.SPEED_DEFAULTS)
        self.assertEqual(open(p, encoding='utf-8').read(), GS.SPEED_TEMPLATE)
        self.assertEqual(GS.load_speed(p), GS.SPEED_DEFAULTS)    # the template parses back to the defaults

    def test_values_bad_values_and_clamping(self):
        p = os.path.join(tempfile.mkdtemp(), 'speed.ini')
        open(p, 'w').write('[speed]\ndefault = 20\nstep = abc\nmin = -1\nmax = 4\nauto_slow = no\n')
        c = GS.load_speed(p)
        self.assertEqual((c['default'], c['step'], c['min'], c['max'], c['auto_slow']), (4.0, 0.25, 0.5, 4.0, False))

    def test_shipped_file_matches_the_template(self):
        self.assertEqual(open(os.path.join(ROOT, 'config', 'speed.ini'), encoding='utf-8').read(), GS.SPEED_TEMPLATE)


class PanelLine(unittest.TestCase):
    def setUp(self):
        import types
        for m in ('pymem', 'pymem.process'):
            sys.modules.setdefault(m, types.ModuleType(m))
        import esp
        self.esp = esp

    def test_normal_speed_is_quiet(self):
        self.assertEqual(self.esp.Esp.speed_status(dict(speed=1.0)), ('×1 speed', self.esp.P_DIM))
        self.assertEqual(self.esp.Esp.speed_status(dict(speed=1.25)), ('×1.25 speed', self.esp.P_CYAN))

    def test_boss_auto_slow_and_error(self):
        out = self.esp.Esp.speed_status(dict(speed=1.0, speed_auto_slow=True, speed_after=2.5))
        self.assertEqual(out[0], '×1 boss · ×2.5 after')
        out = self.esp.Esp.speed_status(dict(speed=2.0, speed_error='icall not resolved yet'))
        self.assertEqual(out, ('speed n/a', self.esp.P_RED))

if __name__ == '__main__':
    unittest.main()
