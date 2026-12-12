"""The mod's game-memory writers, headless. These WRITE game memory, on purpose:
- the difficulty (config/difficulty.ini): Rosaries per run, nothing else. No HP bonus and no gem multipliers: starting
  HP and the gems are the game's own in every preset and never written;
- the F1 key: +3 Rosaries;
- the game speed (Time.timeScale, + / - in the game, boss auto-slow; config/speed.ini, tools/gamespeed.py).

The game speed is always written as stock x multiplier (never compounding), and GameWriter.shutdown() writes the stock
speed back on exit. The save file is never written.

Safe mode: `off` ({writer: reason}, selfcheck.writers_off: 'rosary', 'speed') names the writers a game update may have
broken; they write nothing until a check passes (the overlay's title screen and panel say so). Before every Rosary write
the item list is checked to still be a List<string> (string_list_problem).

Interface (build_helper.Mod is the one user):
    w = GameWriter(root, live)   # reads the configs, starts nothing
    w.start()                    # key threads (+ / -, F1) and the 100 ms tick on root.after
    w.overlay_info()             # what the in-game info panel shows from the writer
    w.shutdown()                 # stops the key threads, game speed back to stock; runs once
"""
import configparser
import logging
import os
import re
import struct
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gamespeed as GS  # noqa: E402
import runlog  # noqa: E402
import target as TG  # noqa: E402
from paths import ROOT  # noqa: E402

log = logging.getLogger('mod')


DIFFICULTY_CFG = os.path.join(ROOT, 'config', 'difficulty.ini')

# key -> (Doom-style name, Rosaries per run)
DIFF_PRESETS = {
    'easy': dict(name="I'm Too Holy to Die", rosaries=3),
    'normal': dict(name='Hey, Not Too Penitent', rosaries=1),
    'hard': dict(name='Smite Me Plenty', rosaries=0),
}
DIFF_ORDER = ('easy', 'normal', 'hard')
DIFF_DEFAULT = 'easy'


def difficulty_perks(key):
    """'3 Rosaries', '1 Rosary' or 'base game, no Rosaries'."""
    n = DIFF_PRESETS[key]['rosaries']
    return '%d Rosar%s' % (n, 'y' if n == 1 else 'ies') if n else 'base game, no Rosaries'


def difficulty_effect(key):
    """The picker's effect line: '3 Rosaries', '1 Rosary', or 'No Rosaries: the original game' for hard."""
    n = DIFF_PRESETS[key]['rosaries']
    return '%d Rosar%s' % (n, 'y' if n == 1 else 'ies') if n else 'No Rosaries: the original game'


def describe_difficulty(key):
    return '%s (%s): %s' % (DIFF_PRESETS[key]['name'], key, difficulty_perks(key))


def parse_level(text):
    """'easy' / 'Easy' / the Doom-style name -> preset key; None when not recognised."""
    t = (text or '').strip().strip('"\'').lower()
    for key, p in DIFF_PRESETS.items():
        if t in (key, p['name'].lower()):
            return key
    return None


DIFF_TEMPLATE = """; KORRIDOR difficulty settings. The helper writes game memory to apply them.
; Edit and restart the helper to apply (Ctrl+C in its console, then start it again).

[difficulty]
; Which difficulty the helper applies. One of: easy, normal, hard.
; The only thing it changes is how many Rosaries (a revive each) a run starts with.
; Starting HP and the gems are the game's own in every difficulty.
;
;   easy       "I'm Too Holy to Die"      - each run starts with 3 Rosaries
;   normal     "Hey, Not Too Penitent"    - each run starts with 1 Rosary
;   hard       "Smite Me Plenty"          - the base game: no Rosaries
level = easy
"""


def load_difficulty(path=DIFFICULTY_CFG, log=lambda s: None):
    """Preset key from the ini (written with defaults when missing). Unknown values fall back to DIFF_DEFAULT."""
    if not os.path.exists(path):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(DIFF_TEMPLATE)
        except OSError as ex:
            log('difficulty.ini not written: %s' % ex)
        return DIFF_DEFAULT
    cp = configparser.ConfigParser(inline_comment_prefixes=(';', '#'))
    try:
        cp.read(path, encoding='utf-8')
    except configparser.Error as ex:
        log('difficulty.ini unreadable (%s), using %s' % (ex, DIFF_DEFAULT))
        return DIFF_DEFAULT
    raw = cp.get('difficulty', 'level', fallback=DIFF_DEFAULT)
    key = parse_level(raw)
    if key is None:
        log('difficulty.ini: unknown difficulty %r, using %s' % (raw, DIFF_DEFAULT))
    return key or DIFF_DEFAULT


def save_difficulty(key, path=DIFFICULTY_CFG):
    """Write `level = key` into the ini, keeping its comments (the template with that level when the file is missing
    or has no level line). The title screen's up / down picker calls it."""
    text = None
    if os.path.exists(path):
        with open(path, encoding='utf-8', newline='') as f:
            text = f.read()
    pat = re.compile(r'^level[ \t]*=.*$', re.M)
    if text is None or not pat.search(text):
        text = DIFF_TEMPLATE
    text = pat.sub('level = %s' % key, text, count=1)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


ROSARY_ITEM = 'trinket_revive'
ROSARY_TOTAL = 3


def owned(items):
    """How many Rosaries the build holds (ids carry suffixes such as '-rome1')."""
    return sum(1 for i in items or [] if isinstance(i, str) and i.split('-')[0] == ROSARY_ITEM)


def wanted(items, granted, started, state, total=ROSARY_TOTAL):
    """Rosaries to add now: only once per run, with the run going, and not while playing a level, unless the item
    list is still empty (a run just started or restarted: the first level is already playing, and there is nothing in
    the list for the game to be walking)."""
    if granted or not started or total <= 0 or (state == 'play' and items):
        return 0
    return max(0, total - owned(items))


def grow_list(g, list_obj, need):
    """Give a List<string> room for `need` more entries: a new backing array is allocated in the game process (a
    managed array is a header and the entries: class pointer, monitor, bounds, length at +0x18, entries at +0x20; the
    header is copied from the current array, even the shared empty one a new run starts with) and the list is pointed at
    it. The game's own Add replaces it by a normal array when it next outgrows it, and the garbage collector ignores
    a pointer outside its heap. True when the list now has room."""
    arr, size = g.q(list_obj + 0x10), g.i32(list_obj + 0x18)
    head = g.bytes(arr, 0x20) if arr else None
    if not head:
        return False
    cap = max(8, 2 * (size + need))
    old = g.bytes(arr + 0x20, 8 * size) if size else b''
    if size and not old:
        return False
    block = head[:0x18] + struct.pack('<Q', cap) + old + bytes(8 * (cap - size))
    addr = g.pm.allocate(len(block))
    g.pm.write_bytes(addr, block, len(block))
    g.pm.write_bytes(list_obj + 0x10, struct.pack('<Q', addr), 8)
    log.info('rosary: the item list had no room (size %d): new backing array of %d at %#x', size, cap, addr)
    return True


def string_list_problem(g, list_obj, ptr):
    """None when list_obj is a List<string> (class List`1 over a String[] backing array) and ptr a string, else why
    not: a game update that changed GameSave.itemIDs would turn append_ptr's writes into garbage."""
    kind = g.learn(list_obj) if list_obj else None
    if kind != 'List`1':
        return 'GameSave.itemIDs is a %s, not a List' % kind
    arr = g.q(list_obj + 0x10)
    held = g.learn(arr) if arr else None
    if held != 'String[]':
        return 'GameSave.itemIDs holds %s, not strings' % held
    if g.learn(ptr) != 'String':
        return "the Rosary's id is a %s, not a string" % g.learn(ptr)
    return None


def append_ptr(g, list_obj, ptr, n=1):
    """Append the managed string `ptr` n times to a List<string>, growing it (grow_list) when it has no room: a new
    run's list is empty with capacity 0. Returns how many were added."""
    if not list_obj or not ptr:
        return 0
    arr, size = g.q(list_obj + 0x10), g.i32(list_obj + 0x18)
    _, cap = g.array(arr)
    if cap - size < n:
        try:
            if grow_list(g, list_obj, n):
                arr = g.q(list_obj + 0x10)
                _, cap = g.array(arr)
        except Exception:
            log.exception('rosary: could not grow the item list (size %d, capacity %d)', size, cap)
    room = max(0, min(n, cap - size))
    for k in range(room):
        g.pm.write_bytes(arr + 0x20 + 8 * (size + k), struct.pack('<Q', ptr), 8)
    if room:
        g.pm.write_int(list_obj + 0x18, size + room)                    # _size
        g.pm.write_int(list_obj + 0x1C, g.i32(list_obj + 0x1C) + 1)     # _version
    return room


class Rosary:
    """Finds the Rosary's id string once (background heap scan), then tops the run up to `total`."""

    def __init__(self, game_getter, log=lambda s: None, total=ROSARY_TOTAL, report=lambda big, small: None):
        self.report = report                                      # (big, small): what the overlay's plaque says
        self.total = total
        self.game = game_getter
        self.log = log
        self.ptr = 0
        self.ptr_game = None                                      # the game the pointer belongs to
        self.scan = None
        self.granted = False
        self.note = ''
        self.retry_at = 0.0
        self.extra = 0                                            # Rosaries asked for with the hotkey
        self.last_n = 0                                           # items held at the last step (a restart empties the list)
        self.scan_retry_at = 0.0
        self.problem = None                                       # string_list_problem's last answer (logged on change)

    def find_string(self):
        import heapscan as HS
        g = self.game()
        g.find_klasses_by_name(['ItemConfig'], full_scan=True)
        k = g.klasses.get('ItemConfig')
        if not k:
            return
        for obj in HS.find_instances(g, [k]).get(k, []):
            p = g.ptr(obj, 'ItemConfig', 'ItemId')
            if p and g.mstr(p) == ROSARY_ITEM:
                self.ptr, self.ptr_game = p, g
                self.log('rosary: item located at %#x' % p)
                return

    def request(self, n=3):
        """Hotkey: n more Rosaries on top of the per-run top-up (added as soon as the item is located)."""
        self.extra += n

    def locate(self):
        """None once the Rosary's id string is known, otherwise a status line (a scan runs in the background)."""
        if self.ptr and self.ptr_game is not None and self.ptr_game is not self.game():          # the game restarted: the old address is meaningless
            self.log('rosary: game reattached, locating the item again')
            self.ptr, self.ptr_game, self.scan = 0, None, None
        if self.ptr:
            return None
        if self.scan is None:
            self.scan = threading.Thread(target=self.safe_find, daemon=True)
            self.scan.start()
        if self.scan.is_alive():
            return 'Rosary: looking for the item in game memory…'
        if time.time() > self.scan_retry_at:                      # scan finished without finding it: try again later
            self.scan_retry_at = time.time() + 30
            self.scan = None
        return 'Rosary: item not found in memory (retrying)'

    def step(self, st):
        """Call every tick with the live state; returns a short status line."""
        if not st.get('started'):
            self.granted = False                                  # next run gets its own Rosaries
            self.last_n = 0
            return ''
        n = len(st.get('items') or ())
        if self.granted and n == 0 and self.last_n >= 2:          # Restart: the items vanished at once (spending a
            self.granted = False                                  # Rosary takes one at a time, 3, 2, 1, 0)
            self.log('rosary: the run was restarted (%d items gone at once), topping up again' % self.last_n)
        self.last_n = n
        auto = wanted(st.get('items'), self.granted, st.get('started'), st.get('state'), self.total)
        if not auto and not self.extra:
            self.granted = self.granted or owned(st.get('items')) >= self.total
            self.locate()                                         # find the item now, so F1 later is instant
            return self.note
        status = self.locate()
        if status:
            return status
        if time.time() < self.retry_at:
            return self.note
        g = self.game()
        sf = g.q(g.static('Data', 'saveFile'))
        gs = g.ptr(sf, 'SaveFile', 'currentGameSave') if sf else 0
        lst = g.ptr(gs, 'GameSave', 'itemIDs') if gs else 0
        need = auto + self.extra
        problem = string_list_problem(g, lst, self.ptr) if lst else None
        if problem != self.problem:
            self.problem = problem
            if problem:
                log.error('rosary: not written, %s (a game update changed it?)', problem)
        if problem:
            self.retry_at = time.time() + 30
            self.note = 'Rosary: off, the item list changed (log)'
            return self.note
        added = append_ptr(g, lst, self.ptr, need)
        self.log('rosary: needed %d (%d auto + %d hotkey), added %d' % (need, auto, self.extra, added))
        self.granted = self.granted or (auto > 0 and added >= auto)
        hot = min(self.extra, max(0, added - auto))               # of the added ones, the F1 ones
        if hot:
            self.report('+%d' % hot, 'added')
        elif self.extra and not added:
            self.report('+0', 'no room')
        self.extra = max(0, self.extra - max(0, added - auto))
        if added == need:
            self.note = 'Rosary: +%d' % added + (' (takes effect when the next level loads)' if st.get('state') == 'play' else '')
        else:
            # append_ptr never grows the list: with no spare capacity (a fresh run's empty list) nothing fits
            size = g.i32(lst + 0x18) if lst else None
            cap = g.array(g.q(lst + 0x10))[1] if lst else None
            self.note = 'Rosary: no room in the item list (added %d of %d; list %s, size %s, capacity %s)' % (
                added, need, hex(lst) if lst else 'not found', size, cap)
            self.retry_at = time.time() + 5
        return self.note

    def safe_find(self):
        try:
            self.find_string()
        except Exception as ex:
            self.log('rosary scan failed: %s' % ex)


VK_F1 = 0x70                       # +3 Rosaries
VK_MENU = 0x12                     # Alt: Alt+F4 closes the game, it must not add Rosaries
VK_FASTER = (0xBB, 0x6B)           # + : the =/+ key (with or without Shift) and numpad +
VK_SLOWER = (0xBD, 0x6D)           # - : the -/_ key and numpad -
VK_UP, VK_DOWN = 0x26, 0x28        # the title screen's difficulty picker: the arrow keys and the D-pad
VK_LEFT, VK_RIGHT = 0x25, 0x27     # the title screen's target picker (target.py): the arrow keys and the D-pad
PAD_LEFT, PAD_RIGHT = 0x0004, 0x0008   # XINPUT_GAMEPAD_DPAD_LEFT / _RIGHT
SPEED_CFG = os.path.join(ROOT, 'config', 'speed.ini')
TS_RETRY = 5.0                     # seconds between attempts to locate Time.timeScale
TICK_MS = 100                      # the writer's tick on the Tk loop


class GameWriter:
    """Headless: applies the difficulty, keeps the run's Rosaries topped up, handles F1 (+3 Rosaries) and the game
    speed (+ / -, config/speed.ini). The constructor only reads the configs; start() starts the key threads and the
    tick, shutdown() stops them and writes the stock game speed back."""

    off = {}                             # safe mode (see __init__); a class default for writers built without it

    def __init__(self, root, live, off=None):
        self.root = root                 # the Tk root: the tick runs on root.after
        self.lv = live                   # the one game reader, shared with the overlay (Mod)
        self.off = dict(off or {})       # safe mode: {writer: reason} of selfcheck.writers_off, nothing written for them
        for key, why in sorted(self.off.items()):
            log.warning('safe mode: %s off after the game update (%s); --trust-update forces it on', key, why)
        self.f1_hits = 0                  # F1 presses seen by the key thread, taken by the tick
        self.rosary_event = (0, '', '')   # (counter, big word, small word): the overlay shows a plaque when it changes
        self.msg = 'waiting for the game…'
        self.speed_keys = self.f1_key = None   # key threads, made by start()
        self.diff_up = self.diff_down = None   # the difficulty picker's key threads (title screen only)
        self.diff_steps = 0               # picker steps the key threads saw (-1 up, +1 down), taken by the tick
        self.target_left = self.target_right = None   # the target picker's key threads (title screen only)
        self.target_steps = 0             # target picker steps (-1 left, +1 right), taken by the tick
        self.target = TG.load(log=self.log)
        self.log('target: %s (config/target.ini)' % TG.TARGETS[self.target]['name'])
        self.on_title = False             # the title screen is up (MenuManager read, no level, start not clicked)
        key = load_difficulty(log=self.log)
        self.difficulty = key
        self.rosary = Rosary(lambda: self.g, self.log, total=DIFF_PRESETS[key]['rosaries'], report=self.tell)
        self.log('difficulty: %s (config/difficulty.ini)' % describe_difficulty(key))
        self.speed = GS.SpeedControl(GS.load_speed(SPEED_CFG))
        self.ts, self.ts_at, self.ts_err, self.ts_written = None, 0.0, None, False
        self.ts_value = None                             # the speed the mod last wrote to Time.timeScale
        c = self.speed.cfg
        self.log('speed: x%g at start, + / - (and the D-pad up / down during a stage) by 1 (x1..x%g), boss auto-slow %s '
                 '(config/speed.ini)' % (c['default'], c['max'], ('to x%g' % c['slow']) if c['auto_slow'] else 'off'))
        self.speed_live = False          # a level is being played: + / - may write Time.timeScale at once
        self.stage_on = False            # a stage has begun (in a level, run started): the D-pad steps the speed

    def start(self):
        """Start the key threads (+ / -, F1, only while KORRIDOR has focus) and the tick on the Tk loop."""
        import overlay as O
        self.speed_keys = GS.SpeedKeys(self.speed, VK_FASTER, VK_SLOWER, O.game_is_foreground, self.write_speed_now,
                                       self.speed_changed, pad_enabled=self.pad_speed_ok)
        self.speed_keys.start()
        self.f1_key = GS.TapKey(VK_F1, O.game_is_foreground, self.f1_pressed, blocked=(VK_MENU,), name='f1-key')
        self.f1_key.start()
        # the difficulty picker: up / down (arrows or D-pad) on the title screen only; the pad is read only there
        on_title = lambda: O.game_is_foreground() and self.on_title
        held = lambda vk, bit: self.on_title and (GS._key_down(vk) or GS._pad_down(bit))
        side = lambda vk, bit: self.on_title and (GS._key_down(vk) or GS._pad_side(bit))
        self.diff_up = GS.TapKey('up', on_title, lambda: self.diff_pressed(-1),
                                 keystate=lambda _: held(VK_UP, GS.PAD_FASTER), name='difficulty-up')
        self.diff_down = GS.TapKey('down', on_title, lambda: self.diff_pressed(1),
                                   keystate=lambda _: held(VK_DOWN, GS.PAD_SLOWER), name='difficulty-down')
        self.diff_up.start()
        self.diff_down.start()
        # the target picker: left / right (arrows or D-pad), title screen only
        self.target_left = GS.TapKey('left', on_title, lambda: self.target_pressed(-1),
                                     keystate=lambda _: side(VK_LEFT, PAD_LEFT), name='target-left')
        self.target_right = GS.TapKey('right', on_title, lambda: self.target_pressed(1),
                                      keystate=lambda _: side(VK_RIGHT, PAD_RIGHT), name='target-right')
        self.target_left.start()
        self.target_right.start()
        self.tick()

    # ------------------------------------------------------------------ game access
    @property
    def g(self):
        return self.lv.g

    def read(self):
        return self.lv.state(max_age=0.1)

    def log(self, text):
        log.info(text)

    # ------------------------------------------------------------------ game speed
    def pad_speed_ok(self):
        """Key thread: the D-pad steps the speed from the start of a stage on (stage_on, set by the tick). The pad is
        still passed to the game, so in menus it moves the cursor as well. Before a stage it is not read at all."""
        return self.stage_on

    def speed_changed(self, old, new, sign):
        """Key thread: log a + / - press (nothing in safe mode: the speed is not written)."""
        if 'speed' in self.off:
            return
        self.log('speed: x%g -> x%g (%s pressed)%s' % (old, new, '+' if sign > 0 else '-',
                 ' during boss auto-slow, x%g comes back after the fight' % self.speed.saved
                 if self.speed.auto_slow else ''))
        # also during auto-slow (boss=True): the boss fight's game seconds use the speed you set in it, and the run
        # file's speed changes said nothing between 'boss' and 'boss over' (run 20: x1 to x9 in the stage-6 fight)
        runlog.write('speed', speed=new, why='+' if sign > 0 else '-', **({'boss': True} if self.speed.auto_slow else {}))

    def write_speed_now(self, speed):
        """Key thread: write a new speed at once when a level is being played and Time.timeScale is known; otherwise
        the tick applies it when play resumes."""
        ts = self.ts
        if self.speed_live and ts is not None and ts.addr:
            ts.set(speed)
            self.ts_written, self.ts_value = True, speed

    def new_run(self):
        """A new run starts (not an F5 inside one): the speed target goes back to `default`, as at the helper's start,
        whatever + / - the last run ended at (and a boss auto-slow that was on, which ends with the run)."""
        with self.speed.lock:
            old = self.speed.speed
            self.speed.speed = self.speed.cfg['default']
            self.speed.saved = None
        if old != self.speed.speed:
            self.log('speed: new run, back to x%g (was x%g)' % (self.speed.speed, old))
            runlog.write('speed', speed=self.speed.speed, why='new run')

    def step_speed(self, st):
        """The target speed (changed by + / - on the key thread, SpeedKeys) is written to Time.timeScale only while a
        level is played (play / boss). Auto-slow holds it at `slow` during a boss fight (a pause inside the fight
        keeps it). Safe mode ('speed' off): nothing, the game keeps its own speed."""
        if 'speed' in self.off:
            self.speed_live = self.stage_on = False
            return
        state = st.get('state')
        fight = state == 'boss' or (state == 'pause' and self.speed.auto_slow)
        ev = self.speed.update(bool(st.get('in_level') and st.get('started') and fight))
        if ev == 'on':
            self.log('speed: boss fight, auto-slow to x%g (x%g comes back after)' % (self.speed.speed, self.speed.saved))
            runlog.write('speed', speed=self.speed.speed, why='boss')
        elif ev == 'off':
            self.log('speed: boss fight over, back to x%g' % self.speed.speed)
            runlog.write('speed', speed=self.speed.speed, why='boss over')
        self.stage_on = bool(st.get('in_level') and st.get('started'))
        self.speed_live = self.stage_on and state in GS.ACTIVE_STATES
        if not self.speed_live:
            self.restore_stock(st)
            return                                       # pause, choices, menus: the game sets timeScale itself
        if self.ts is None or self.ts.g is not self.g:   # first time, or the game was reattached
            self.ts, self.ts_err = GS.TimeScale(self.g), None
        if self.ts.addr is None:
            if time.time() < self.ts_at:
                return
            self.ts_at = time.time() + TS_RETRY
            if self.ts.find() is None:
                if self.ts.err != self.ts_err:
                    self.ts_err = self.ts.err
                    self.log('speed: Time.timeScale not found yet: %s' % self.ts.err)
                return
            self.ts_err = None
        cur = self.ts.get()
        if cur is not None and abs(cur - self.speed.speed) > GS.TOLERANCE:
            self.ts.set(self.speed.speed)
            self.ts_written, self.ts_value = True, self.speed.speed

    def restore_stock(self, st):
        """The level is over (death, win, the menu, the catacombs): the game does not reset Time.timeScale itself, so a
        speed the mod set would leave the menus in fast motion. Written back to stock (1.0) once, and only while it
        still holds the speed the mod wrote (a value the game set itself is left alone, as is the pause menu, which
        holds timeScale at 0). 'The speed the mod wrote' is ts_value, the last value written, not today's target: when
        a boss fight ends the target drops to `default` at once, while timeScale still holds the speed set in the fight
        (2026-12-11: x9 kept running through the kill transition while the run file said x1)."""
        ts = self.ts
        if not self.ts_written or ts is None or not ts.addr or ts.g is not self.g:
            return
        if st.get('state') == 'pause' and st.get('in_level'):
            return
        cur = ts.get()
        if cur is None:
            return
        mine = getattr(self, 'ts_value', None)
        mine = self.speed.speed if mine is None else mine
        if abs(cur - mine) <= GS.TOLERANCE and abs(cur - 1.0) > GS.TOLERANCE:
            ts.set(1.0)
            self.log('speed: level over (%s), game speed back to x1 (was x%g)' % (st.get('state') or 'menu', cur))
        if abs(cur - 1.0) <= GS.TOLERANCE or abs(cur - mine) <= GS.TOLERANCE:
            self.ts_written = False                      # stock again: the next level writes the speed afresh

    # ------------------------------------------------------------------ actions
    def f1_pressed(self):
        """Key thread: F1 was pressed in the game. Logged; the tick does the work and the plaque shows once, with the
        result (an early 'asking the game' plaque that the result then replaced and resized flickered)."""
        self.f1_hits += 1
        log.info('F1 pressed (Rosary item %s)', 'known' if self.rosary.ptr else 'not located yet')

    def diff_pressed(self, step):
        """Key thread: up (-1, easier) or down (+1, harder) on the title screen; the tick applies it."""
        self.diff_steps += step

    def set_difficulty(self, step):
        """Move the difficulty `step` places in DIFF_ORDER (no wrap), apply it to the Rosaries of the next run and save
        it to config/difficulty.ini."""
        i = DIFF_ORDER.index(self.difficulty)
        key = DIFF_ORDER[max(0, min(len(DIFF_ORDER) - 1, i + step))]
        if key == self.difficulty:
            return
        self.difficulty = key
        self.rosary.total = DIFF_PRESETS[key]['rosaries']
        self.log('difficulty: %s, picked on the title screen' % describe_difficulty(key))
        try:
            save_difficulty(key)
        except OSError as ex:
            self.log('difficulty.ini not saved: %s' % ex)

    def target_pressed(self, step):
        """Key thread: left (-1) or right (+1) on the title screen; the tick applies it."""
        self.target_steps += step

    def set_target(self, step):
        """Move the target `step` places in target.ORDER, wrapping around like a carousel (left on the first gives
        the last, right on the last the first), and save it to config/target.ini. The advice reads it from the next
        frame on (esp puts it in ctx)."""
        i = TG.ORDER.index(self.target)
        key = TG.ORDER[(i + step) % len(TG.ORDER)]
        if key == self.target:
            return
        self.target = key
        self.log('target: %s, picked on the title screen' % TG.TARGETS[key]['name'])
        try:
            TG.save(key)
        except OSError as ex:
            self.log('target.ini not saved: %s' % ex)

    def tell(self, big, small):
        """A line for the overlay's Rosary plaque (esp.rosary_popup)."""
        self.rosary_event = (self.rosary_event[0] + 1, big, small)

    def add_rosaries(self):
        st = self.read()
        if st.get('started'):
            self.rosary.request(3)
            self.msg = 'F1: +3 Rosaries requested'
        else:
            self.msg = 'F1: only during a run'
            self.tell('F1', 'in a run only')

    def overlay_info(self):
        """What the in-game info panel shows from the mod."""
        r = self.rosary
        # Rosaries still being added for this run (the item is located by a heap scan and the top-up waits for a
        # moment outside active play): the panel hides the count meanwhile instead of showing a misleading 0
        pending = bool(r.total > 0 and not r.granted)
        sp = self.speed
        return dict(rosary_pending=pending, speed=sp.speed, speed_auto_slow=sp.auto_slow, speed_after=sp.saved,
                    speed_error='off after the game update' if 'speed' in self.off else self.ts_err,
                    rosary_event=self.rosary_event, safe_off=tuple(sorted(self.off)),
                    difficulty=DIFF_ORDER.index(self.difficulty),
                    difficulty_names=tuple(DIFF_PRESETS[k]['name'] for k in DIFF_ORDER),
                    difficulty_effects=tuple(difficulty_effect(k) for k in DIFF_ORDER),
                    target=getattr(self, 'target', TG.DEFAULT), target_index=TG.ORDER.index(getattr(self, 'target', TG.DEFAULT)),
                    target_names=tuple(TG.TARGETS[k]['name'] for k in TG.ORDER),
                    target_effects=tuple(TG.TARGETS[k]['effect'] for k in TG.ORDER))

    def shutdown(self):
        """Game speed back to stock (on exit). Runs once; safe before start()."""
        if getattr(self, 'done', False):
            return
        self.done = True
        for keys in (getattr(self, 'speed_keys', None), getattr(self, 'f1_key', None),
                     getattr(self, 'diff_up', None), getattr(self, 'diff_down', None),
                     getattr(self, 'target_left', None), getattr(self, 'target_right', None)):
            if keys is not None:
                keys.stop()
        self.speed_live = False
        try:
            if self.lv.g is not None:
                if self.ts is not None and self.ts.addr and self.ts_written:
                    self.ts.set(1.0)
                    self.log('speed: x1 restored')
        except Exception as ex:
            self.log('restore failed: %s' % ex)

    # ------------------------------------------------------------------ loop
    def tick(self):
        try:
            self.step()
        except Exception as ex:          # game closed / restarting
            self.speed_live = self.stage_on = False
            if not self.lv.alive():
                self.lv.reset('mod tick failed and the game is not running')
                self.ts, self.ts_err = None, None        # a new game process: find Time.timeScale again
            self.msg = 'no game: %s' % ex
        if self.msg != getattr(self, 'last_msg', None):
            self.last_msg = self.msg
            self.log(self.msg)
        self.root.after(TICK_MS, self.tick)

    def step(self):
        st = self.read()
        self.on_title = bool(st.get('menu')) and not st.get('in_level') and not st.get('menu_starting')
        steps, self.diff_steps = self.diff_steps, 0
        if steps and self.on_title:
            self.set_difficulty(steps)
        steps, self.target_steps = getattr(self, 'target_steps', 0), 0
        if steps and self.on_title:
            self.set_target(steps)
        while self.f1_hits > 0:                           # presses the key thread saw since the last tick
            self.f1_hits -= 1
            if 'rosary' in self.off:
                self.tell('F1', 'off: game updated')
            else:
                self.add_rosaries()
        try:
            self.step_speed(st)
        except Exception:
            log.exception('speed step failed')
        if 'rosary' in self.off:
            return
        if self.rosary.total > 0 or self.rosary.extra:
            note = self.rosary.step(st)
            if note:
                self.msg = note
