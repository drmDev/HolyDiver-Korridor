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
        self.assertEqual(c.speed, 1.5)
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
        self.assertEqual((c['default'], c['step'], c['min'], c['max'], c['auto_slow']), (4.0, 0.5, 0.5, 4.0, False))

    def test_default_step_is_half(self):
        self.assertEqual(GS.SPEED_DEFAULTS['step'], 0.5)

    def test_unedited_old_template_is_upgraded(self):
        p = os.path.join(tempfile.mkdtemp(), 'speed.ini')
        with open(p, 'w', encoding='utf-8', newline=chr(10)) as f:
            f.write(GS.OLD_TEMPLATES[0])
        self.assertEqual(GS.load_speed(p)['step'], 0.5)
        self.assertEqual(open(p, encoding='utf-8').read(), GS.SPEED_TEMPLATE)

    def test_edited_file_is_kept(self):
        p = os.path.join(tempfile.mkdtemp(), 'speed.ini')
        text = GS.OLD_TEMPLATES[0].replace('max = 10.0', 'max = 6.0')
        with open(p, 'w', encoding='utf-8', newline=chr(10)) as f:
            f.write(text)
        self.assertEqual(GS.load_speed(p)['step'], 0.25)
        self.assertEqual(open(p, encoding='utf-8').read(), text)

    def test_shipped_file_matches_the_template(self):
        self.assertEqual(open(os.path.join(ROOT, 'config', 'speed.ini'), encoding='utf-8').read(), GS.SPEED_TEMPLATE)


class Keys(unittest.TestCase):
    """SpeedKeys: every tap counts, a held key repeats, presses in other windows are ignored."""

    def make(self, focused=True):
        self.down, self.writes, self.focus = set(), [], [focused]
        c = GS.SpeedControl(cfg(default=1.0, step=0.5, min=0.5, max=10.0))
        k = GS.SpeedKeys(c, (1, 2), (3,), lambda: self.focus[0], self.writes.append,
                         keystate=lambda vk: vk in self.down)
        return c, k

    def test_quick_taps_each_step_and_write_at_once(self):
        c, k = self.make()
        t = 0.0
        for _ in range(3):
            self.down = {1}
            k.step(t)
            self.down = set()
            k.step(t + 0.02)
            t += 0.05
        self.assertEqual(c.speed, 2.5)
        self.assertEqual(self.writes, [1.5, 2.0, 2.5])

    def test_hold_repeats_after_delay(self):
        c, k = self.make()
        self.down = {2}
        k.step(0.0)
        k.step(0.2)                                           # before the repeat delay: nothing
        self.assertEqual(c.speed, 1.5)
        k.step(GS.KEY_REPEAT_DELAY)
        k.step(GS.KEY_REPEAT_DELAY + GS.KEY_REPEAT)
        self.assertEqual(c.speed, 2.5)

    def test_switch_direction_and_clamp(self):
        c, k = self.make()
        self.down = {3}
        k.step(0.0)
        self.assertEqual(c.speed, 0.5)
        k.step(0.01)
        self.down = set()
        k.step(0.02)
        self.down = {3}
        k.step(0.03)                                          # at min: no write
        self.assertEqual(self.writes, [0.5])

    def test_press_in_another_window_is_ignored_until_released(self):
        c, k = self.make(focused=False)
        self.down = {1}
        k.step(0.0)
        self.focus[0] = True
        k.step(1.0)                                           # still the same press: ignored
        self.assertEqual(c.speed, 1.0)
        self.down = set()
        k.step(1.1)
        self.down = {1}
        k.step(1.2)
        self.assertEqual(c.speed, 1.5)


class PanelLine(unittest.TestCase):
    def setUp(self):
        import types
        for m in ('pymem', 'pymem.process'):
            sys.modules.setdefault(m, types.ModuleType(m))
        import esp
        self.esp = esp

    def test_normal_speed_is_quiet(self):
        self.assertEqual(self.esp.Esp.speed_status(dict(speed=1.0)), ('1x', self.esp.P_PARCH))
        self.assertEqual(self.esp.Esp.speed_status(dict(speed=1.25)), ('1.25x', self.esp.P_CYAN))

    def test_boss_auto_slow_and_error(self):
        out = self.esp.Esp.speed_status(dict(speed=1.0, speed_auto_slow=True, speed_after=2.5))
        self.assertEqual(out[0], '1x → 2.5x')
        out = self.esp.Esp.speed_status(dict(speed=2.0, speed_error='icall not resolved yet'))
        self.assertEqual(out, ('n/a', self.esp.P_RED))

    def test_popup_on_change_only(self):
        e = self.esp.Esp.__new__(self.esp.Esp)
        at = lambda sp, t, auto=False: e.speed_popup(dict(speed=sp, speed_auto_slow=auto), 1920, 1080, now=t)
        self.assertEqual(at(1.0, 0), [])                                      # the starting speed: no popup
        out = at(1.5, 1)
        self.assertEqual([l[0] for s in out for l in s[3]], ['SPEED', '1.5x'])
        self.assertTrue(at(1.5, 1 + self.esp.SPEED_POPUP - 0.1))             # stays a moment...
        self.assertEqual(at(1.5, 1 + self.esp.SPEED_POPUP + 0.1), [])        # ...then goes
        self.assertEqual(at(1.0, 10, auto=True), [])                          # boss auto-slow: the banner says it

class TapKeyTests(unittest.TestCase):
    """F4 fires once per press on its own thread (not in the 100 ms tick, where a quick tap could be lost)."""

    def key(self, focused=True, blocked=()):
        self.down, self.taps = set(), []
        return GS.TapKey(0x73, lambda: focused, lambda: self.taps.append(1), blocked=blocked,
                         keystate=lambda vk: vk in self.down)

    def test_a_press_fires_once_however_long_it_is_held(self):
        k = self.key()
        self.down.add(0x73)
        self.assertTrue(k.step())
        for _ in range(50):
            self.assertFalse(k.step())
        self.assertEqual(len(self.taps), 1)

    def test_a_second_press_fires_again(self):
        k = self.key()
        for _ in range(3):
            self.down.add(0x73)
            k.step()
            self.down.discard(0x73)
            k.step()
        self.assertEqual(len(self.taps), 3)

    def test_a_press_in_another_window_is_ignored_until_released(self):
        k = self.key(focused=False)
        self.down.add(0x73)
        self.assertFalse(k.step())
        self.down.discard(0x73)
        k.step()
        self.assertEqual(self.taps, [])

    def test_alt_f4_does_nothing(self):
        k = self.key(blocked=(0x12,))
        self.down.update({0x12, 0x73})
        self.assertFalse(k.step())
        self.assertEqual(self.taps, [])

    def test_a_failing_tap_does_not_kill_the_poll(self):
        k = GS.TapKey(0x73, lambda: True, lambda: 1 / 0, keystate=lambda vk: True)
        with self.assertLogs('mod', 'ERROR'):
            self.assertTrue(k.step())


if __name__ == '__main__':
    unittest.main()
