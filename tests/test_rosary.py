"""Rosary grant logic (build_helper.py) with a fake game memory. python -m unittest discover tests"""
import os
import struct
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import build_helper as BH  # noqa: E402


class FakeGame:
    """A List<string> at 0x1000 whose backing array sits at 0x2000 (length at +0x18, data at +0x20)."""
    def __init__(self, size, cap):
        self.mem = {}
        self.w(0x1000 + 0x10, 0x2000, 8)
        self.w(0x1000 + 0x18, size, 4)
        self.w(0x1000 + 0x1C, 7, 4)
        self.w(0x2000 + 0x18, cap, 8)
        self.pm = self

    def w(self, a, v, n):
        self.mem[a] = (v, n)

    def q(self, a):
        return self.mem[a][0]

    def i32(self, a):
        return self.mem[a][0]

    def array(self, a):
        return a + 0x20, self.q(a + 0x18)

    def write_bytes(self, a, b, n):
        self.mem[a] = (struct.unpack('<Q', b)[0], 8)

    def write_int(self, a, v):
        self.mem[a] = (v, 4)


class Rules(unittest.TestCase):
    def test_owned_counts_suffixed_ids(self):
        self.assertEqual(BH.owned(['trinket_revive', 'trinket_revive-rome1', 'rune_burst']), 2)

    def test_wanted_once_per_run_and_not_while_playing(self):
        self.assertEqual(BH.wanted([], False, True, 'choose'), 3)
        self.assertEqual(BH.wanted(['trinket_revive'], False, True, 'choose'), 2)   # total of 3, not 3 more
        self.assertEqual(BH.wanted([], True, True, 'choose'), 0)                    # already granted
        self.assertEqual(BH.wanted([], False, True, 'play'), 0)
        self.assertEqual(BH.wanted([], False, False, 'choose'), 0)


class Append(unittest.TestCase):
    def test_appends_and_bumps_size_and_version(self):
        g = FakeGame(size=2, cap=8)
        self.assertEqual(BH.append_ptr(g, 0x1000, 0xABC, 3), 3)
        self.assertEqual(g.i32(0x1000 + 0x18), 5)
        self.assertEqual(g.i32(0x1000 + 0x1C), 8)
        self.assertEqual([g.q(0x2000 + 0x20 + 8 * i) for i in (2, 3, 4)], [0xABC] * 3)

    def test_limited_by_capacity(self):
        g = FakeGame(size=7, cap=8)
        self.assertEqual(BH.append_ptr(g, 0x1000, 0xABC, 3), 1)
        self.assertEqual(BH.append_ptr(FakeGame(8, 8), 0x1000, 0xABC, 3), 0)


class Hotkey(unittest.TestCase):
    def test_hotkey_adds_three_on_top_and_is_consumed_once_added(self):
        class G(FakeGame):
            def static(self, cls, field):
                return 1

            def ptr(self, obj, cls, field):
                return {'currentGameSave': 0x1000}.get(field, 0x1000)
        g = G(size=2, cap=16)
        g.q = lambda a, _q=g.q: 1 if a == 1 else _q(a)
        r = BH.Rosary(lambda: g)
        r.ptr = 0xABC
        r.granted = True                                     # the per-run top-up is done: only the hotkey adds
        r.request(3)
        self.assertEqual(r.extra, 3)
        note = r.step(dict(started=True, state='choose', items=['trinket_revive'] * 3))
        self.assertEqual(r.extra, 0)
        self.assertIn('+3', note)
        self.assertEqual(g.i32(0x1000 + 0x18), 5)


class HotkeyFeedbackAndLocate(unittest.TestCase):
    def game(self, size=2):
        class G(FakeGame):
            def static(self, cls, field):
                return 1

            def ptr(self, obj, cls, field):
                return {'currentGameSave': 0x1000}.get(field, 0x1000)
        g = G(size=size, cap=16)
        g.q = lambda a, _q=g.q: 1 if a == 1 else _q(a)
        return g

    def test_the_overlay_is_told_when_the_f4_rosaries_land(self):
        said = []
        g = self.game()
        r = BH.Rosary(lambda: g, report=lambda big, small: said.append((big, small)))
        r.ptr, r.granted = 0xABC, True
        r.request(3)
        r.step(dict(started=True, state='play', items=['trinket_revive'] * 3))
        self.assertEqual(said[0][0], '+3')
        self.assertIn('next wave', said[0][1])             # the game's counter lags during play

    def test_the_item_is_searched_as_soon_as_a_run_is_on(self):
        class R(BH.Rosary):
            searched = False

            def safe_find(self):
                self.searched = True
                time.sleep(0.3)                                  # a real search takes seconds
        r = R(lambda: self.game())
        r.granted = True
        r.step(dict(started=True, state='cinematic', items=['trinket_revive'] * 3))   # nothing to add, F4 not pressed
        time.sleep(0.1)
        self.assertTrue(r.searched)

    def test_an_address_from_a_game_that_restarted_is_dropped(self):
        class R(BH.Rosary):
            def safe_find(self):
                pass
        old, new = self.game(), self.game()
        r = R(lambda: new)
        r.ptr, r.ptr_game = 0xABC, old
        self.assertIsNotNone(r.locate())                    # a new search, not the stale address
        self.assertEqual(r.ptr, 0)


if __name__ == '__main__':
    unittest.main()
