"""Live game state for KORRIDOR, read-only.

python tools/live.py           print state once
python tools/live.py --watch   log every change to logs/live_YYYYmmdd_HHMMSS.jsonl (Ctrl+C to stop)
"""
import ctypes
import json
import logging
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memreader as M  # noqa: E402
import unitynative  # noqa: E402

GAME_STATES = {0: 'play', 1: 'boss', 2: 'pause', 3: 'defeat', 4: 'cinematic', 5: 'choosePermanentRune',
               6: 'win', 7: 'forgive'}


log = logging.getLogger('helper')
STILL_ACTIVE = 259                  # GetExitCodeProcess: the process is running
ALIVE_EVERY = 1.0                   # seconds between checks that the attached game still runs (attach())


class Live:
    """The game process as seen by the whole mod: ONE per process (build_helper.Mod makes it and hands it to the
    overlay and the memory writers), so the game is attached, class-scanned and read once instead of three times.
    state() serves the run state read at most every `max_age` seconds; reset() drops the attachment when the game
    is gone (alive() says so), and everyone reattaches on their next call. attach() itself checks once a second
    that the attached game still runs: a closed game's handle reads nothing without raising, so a game closed and
    started again while the mod ran was read as an empty title screen (no overlay) until F5."""

    def __init__(self):
        self.g = None
        self.last_scan = 0
        self._st, self._st_t = None, 0.0
        self._alive_t = 0.0
        self.attaches = 0                   # game processes attached so far (2+: the game was restarted under the mod)

    def attach(self):
        now = time.time()
        if self.g is not None and now - self._alive_t >= ALIVE_EVERY:
            self._alive_t = now
            if not self.alive():
                self.reset('the game closed')
        if self.g is None:
            self.g = M.Game()
            self._alive_t = now
            self.attaches += 1
            log.info('game attached (pid %s, GameAssembly at 0x%x)%s', getattr(self.g.pm, 'process_id', '?'),
                     self.g.base, ', a new game process' if self.attaches > 1 else '')
        return self.g

    def alive(self):
        """True while the attached game process is still running (False when not attached)."""
        g = self.g
        if g is None:
            return False
        code = ctypes.c_ulong(0)
        try:
            ok = ctypes.windll.kernel32.GetExitCodeProcess(ctypes.c_void_p(g.pm.process_handle), ctypes.byref(code))
        except Exception:
            log.warning('game process check failed', exc_info=True)
            return False
        return bool(ok) and code.value == STILL_ACTIVE

    def reset(self, why=''):
        """Forget the attachment (the game closed or restarted): the next attach() starts over."""
        g, self.g, self._st = self.g, None, None
        if g is not None:
            log.info('game detached%s', ': ' + why if why else '')
            try:
                g.pm.close_process()
            except Exception:
                log.warning('closing the game process handle failed', exc_info=True)

    def state(self, max_age=0.1):
        """read(), shared: a read younger than max_age seconds is served again (the overlay, the mod tick and
        the run-event log all ask). Callers must not change the dict."""
        now = time.time()
        if self._st is None or now - self._st_t >= max_age:
            self.attach()
            self._st, self._st_t = self.read(), now
        return self._st

    def singleton(self, cls):
        g = self.g
        if time.time() - self.last_scan > 3 and cls not in g.klasses:
            g.find_klasses()
            self.last_scan = time.time()
        obj = g.q(g.static(cls, 'I')) if g.klass(cls) else 0
        if obj and not g.q(obj + 0x10):
            return 0                 # static still points to an object of an unloaded scene (no native object)
        if obj:
            g.learn(obj)
        return obj

    def read(self):
        g = self.attach()
        st = dict(t=round(time.time(), 2))
        sf = g.q(g.static('Data', 'saveFile'))
        if sf:
            g.learn(sf)
            st['teeth'] = g.num(sf, 'SaveFile', 'teeth')
            st['descending'] = bool(g.num(sf, 'SaveFile', 'descending', 'b'))   # the menu's Descend: starts in Toulouse
            gs = g.ptr(sf, 'SaveFile', 'currentGameSave')
            if gs:
                g.learn(gs)
                st.update(started=bool(g.num(gs, 'GameSave', 'started', 'b')),
                          level=g.num(gs, 'GameSave', 'currentLevel'), stage=g.num(gs, 'GameSave', 'currentStage'),
                          hp=round(g.num(gs, 'GameSave', 'hp', 'f') or 0, 1),
                          gold=round(g.num(gs, 'GameSave', 'gold', 'f') or 0, 1),
                          marks=g.num(gs, 'GameSave', 'marks'), rerolls=g.num(gs, 'GameSave', 'rerolls'),
                          items=g.list_str(g.ptr(gs, 'GameSave', 'itemIDs')))
        mm = self.singleton('MainManager')
        st['in_level'] = bool(mm)
        if mm:
            gsv = g.num(mm, 'MainManager', 'gameState')
            st['state'] = GAME_STATES.get(gsv, gsv)
            st['segment'] = g.num(mm, 'MainManager', 'currentSegment')
        menu = self.singleton('MenuManager')                # the title screen's menu (settings / credits / quit)
        st['menu'] = bool(menu)
        if menu:                                            # start clicked: the transition to the stage has begun
            st['menu_starting'] = bool(g.num(menu, 'MenuManager', 'starting', 'b'))
        if menu:                                            # the book (BookManagerUI.Display / Hide toggle its parent)
            book = self.singleton('BookManagerUI')
            if book:
                st['book_open'] = bool(unitynative.go_active(g, g.ptr(book, 'BookManagerUI', 'parent')))
        rc = self.singleton('PermanentRuneChoiceManager')
        if rc:
            st['rune_choice'] = dict(items=g.list_str(g.ptr(rc, 'PermanentRuneChoiceManager', 'itemIDs')),
                                     can_choose=bool(g.num(rc, 'PermanentRuneChoiceManager', 'canChoose', 'b')),
                                     picked=bool(g.num(rc, 'PermanentRuneChoiceManager', 'picked', 'b')))
        return st


def main():
    lv = Live()
    if '--watch' not in sys.argv:
        print(json.dumps(lv.read(), ensure_ascii=False, indent=1))
        print('field types:', {k: v for k, v in lv.g.fields('SegmentGate').items()} if lv.g.klass('SegmentGate') else '')
        return
    os.makedirs(os.path.join(M.ROOT, 'logs'), exist_ok=True)
    path = os.path.join(M.ROOT, 'logs', time.strftime('live_%Y%m%d_%H%M%S.jsonl'))
    last = None
    print('logging to', path)
    with open(path, 'a', encoding='utf-8') as f:
        while True:
            try:
                st = lv.read()
            except Exception as ex:  # game closed / restarting
                st = dict(t=round(time.time(), 2), error=str(ex))
                lv.g = None
                time.sleep(2)
            key = {k: v for k, v in st.items() if k not in ('t', 'hp', 'gold')}
            if key != last:
                f.write(json.dumps(st, ensure_ascii=False) + '\n')
                f.flush()
                last = key
            time.sleep(0.3)


if __name__ == '__main__':
    main()
