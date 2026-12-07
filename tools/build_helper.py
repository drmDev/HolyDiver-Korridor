"""KORRIDOR Helper: the mod's one script. No window: it runs the in-game overlay (build, shop, rune and boss advice)
and the mod itself, which WRITES game memory: the difficulty (config/difficulty.ini: Rosaries per run, starting HP,
gem multipliers), the game speed (+ / - in the game, config/speed.ini, tools/gamespeed.py) and the F4 key
(+3 Rosaries).
Stock values are written back on exit (End in the game, Ctrl+C or closing the console window).
F5 in the game reloads the mod from the files on disk (the started process supervises the mod process).

Everything useful for debugging goes to the log: the console window and logs/debug.txt (see AGENTS.md, Logging).
Settings: config/overlay.json (overlay parts), config/difficulty.ini (difficulty), config/speed.ini (game speed).

Run:  python tools/build_helper.py            (kh.bat does the same)
      python tools/build_helper.py --selftest (checks the install, writes logs/selftest.txt)
"""
import json
import os
import sys
import threading
import time
import tkinter as tk
from collections import Counter
import configparser
import ctypes
import signal
import struct

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _add_user_site():
    """Packages installed with `pip install --user` (capstone) live in %APPDATA%/Python/PythonXY/site-packages.
    A launch from the .bat / Explorer does not always have that folder on sys.path: add it explicitly."""
    import site
    ver = 'Python%d%d' % sys.version_info[:2]
    cands = []
    try:
        cands.append(site.getusersitepackages())
    except Exception:     # runs before logging is set up; the APPDATA candidates below cover the same folder
        pass
    for base in (os.environ.get('APPDATA'),
                 os.path.join(os.environ.get('USERPROFILE') or os.path.expanduser('~'), 'AppData', 'Roaming')):
        if base:
            cands.append(os.path.join(base, 'Python', ver, 'site-packages'))
    for p in cands:
        if p and os.path.isdir(p) and p not in sys.path:
            site.addsitedir(p)


_add_user_site()
import catalog as C  # noqa: E402
import gamespeed as GS  # noqa: E402
import logging  # noqa: E402
import logging.handlers  # noqa: E402

log = logging.getLogger('helper')
LOG_FILE = os.path.join(C.ROOT, 'logs', 'debug.txt')


def setup_logging(level=logging.INFO):
    """One log for the whole mod: the console window and logs/debug.txt (rotated at 1 MB, one backup).
    Any module logs with logging.getLogger(<area>); see AGENTS.md for what to log and how."""
    root = logging.getLogger()
    if getattr(root, '_korridor', False):
        return
    root._korridor = True
    root.setLevel(level)
    for name in ('urllib3',):
        logging.getLogger(name).setLevel(logging.WARNING)
    try:
        sys.stderr.reconfigure(errors='replace')      # item names the console code page cannot show
    except (AttributeError, ValueError):              # no console (frozen exe without one) or a wrapped stream
        pass
    if sys.stderr:
        con = logging.StreamHandler(sys.stderr)
        con.setFormatter(logging.Formatter('%(asctime)s %(levelname)-7s %(name)-7s %(message)s', '%H:%M:%S'))
        root.addHandler(con)
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        f = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=1, encoding='utf-8')
        f.setFormatter(logging.Formatter('%(asctime)s %(levelname)-7s %(name)-7s %(message)s', '%Y-%m-%d %H:%M:%S'))
        root.addHandler(f)
    except OSError as ex:
        log.warning('logs/debug.txt not writable: %s', ex)


try:
    import live as L  # noqa: E402  (needs pymem; without it the helper works from the save file only)
except Exception:  # pragma: no cover
    L = None

CFG_PATH = os.path.join(C.ROOT, 'config', 'overlay.json')
try:
    from esp import DEFAULT_OPTS as E_DEFAULTS
except Exception:  # pragma: no cover
    E_DEFAULTS = {}


def load_overlay_cfg(path=None):
    """config/overlay.json (feature switches, edited by hand); {} when missing. A file that does not parse is
    logged, so a typo is not mistaken for 'everything on'."""
    path = path or CFG_PATH
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding='utf-8') as f:
            cfg = json.load(f)
    except (OSError, ValueError) as ex:
        log.error('%s unreadable, using the defaults (every feature on): %s', path, ex)
        return {}
    if not isinstance(cfg, dict):
        log.error('%s is not a JSON object, using the defaults', path)
        return {}
    return cfg


# ============================================================================================================
# Difficulty and the F4 key. These WRITE game memory, on purpose: F4 +3 Rosaries, and the difficulty
#   (config/difficulty.ini): Rosaries per run, starting HP, gem multipliers. Stock values come back on close.
# ============================================================================================================

DIFFICULTY_CFG = os.path.join(C.ROOT, 'config', 'difficulty.ini')

# key -> (Doom-style name, rosaries per run, starting HP bonus, {gem id: multiplier})
GEMS_PLUS_50 = {'gem_regen': 1.5, 'gem_armor': 1.5, 'gem_holy': 1.5}
DIFF_PRESETS = {
    'easy': dict(name="I'm Too Holy to Die", rosaries=3, hp_bonus=2000.0, gem_mult=GEMS_PLUS_50),
    'normal': dict(name='Hey, Not Too Penitent', rosaries=3, hp_bonus=2000.0, gem_mult={}),
    'hard': dict(name='Smite Me Plenty', rosaries=1, hp_bonus=0.0, gem_mult={}),
    'impossible': dict(name='Ultra-Martyrdom', rosaries=0, hp_bonus=0.0, gem_mult={}),
}
DIFF_ORDER = ('easy', 'normal', 'hard', 'impossible')
DIFF_DEFAULT = 'easy'

# Stock values from the game's own assets (data/catalog.json gem bonuses, data/player_settings.json baseHP).
STOCK_BASE_HP = 600.0
STOCK_GEMS = {'gem_damage': 1.0, 'gem_reload': 5.0, 'gem_armor': 10.0, 'gem_regen': 6.0, 'gem_holy': 3.0}
TOLERANCE = 1e-3

def difficulty_perks(key):
    """'3 Rosaries, +2000 HP, Regen/Armor/Holy gems +50%' (or 'base game, no bonuses')."""
    p = DIFF_PRESETS[key]
    if not (p['rosaries'] or p['hp_bonus'] or p['gem_mult']):
        return 'base game, no bonuses'
    parts = ['%d Rosar%s' % (p['rosaries'], 'y' if p['rosaries'] == 1 else 'ies')]
    if p['hp_bonus']:
        parts.append('+%g HP' % p['hp_bonus'])
    if p['gem_mult']:
        parts.append('Regen/Armor/Holy gems +%g%%' % round((max(p['gem_mult'].values()) - 1) * 100))
    return ', '.join(parts)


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
; Which difficulty the helper applies. One of: easy, normal, hard, impossible.
;
;   easy       "I'm Too Holy to Die"
;              - each run starts with 3 Rosaries (a revive each)
;              - +2000 starting HP (PlayerSettings.baseHP 600 -> 2600)
;              - Regen, Armor and Holy Cooldown gems give +50%
;                (regen 6 -> 9, armor 10 -> 15, holy cooldown 3 -> 4.5)
;
;   normal     "Hey, Not Too Penitent"
;              - each run starts with 3 Rosaries
;              - +2000 starting HP
;              - gems unchanged
;
;   hard       "Smite Me Plenty"
;              - each run starts with 1 Rosary
;              - no HP bonus (stock 600 starting HP)
;              - gems unchanged
;
;   impossible "Ultra-Martyrdom"
;              - the base game: no Rosaries, no HP bonus, gems unchanged
;
; Stock values are written back when the helper closes.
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


# ---------------------------------------------------------------------------------------------- game memory
def player_settings(g):
    """The PlayerSettings instance: a static field of class R (R.player), checked by its class name."""
    if not g.klass('R'):
        return 0
    names = ['player'] + [f for f, (_, st) in g.fields('R').items() if st and f != 'player']
    for field in names:
        a = g.static('R', field)
        p = g.q(a) if a else 0
        if p and g.learn(p) == 'PlayerSettings':
            return p
    return 0


def gem_configs(g):
    """{gem id: ItemConfig ptr} from R.itemConfigByID (Dictionary<string, ItemConfig>: entries +0x18, count +0x20,
    entry = hash, next, key, value: 0x18 bytes)."""
    a = g.static('R', 'itemConfigByID') if g.klass('R') else 0
    d = g.q(a) if a else 0
    if not d:
        return {}
    count = g.i32(d + 0x20)
    data, length = g.array(g.q(d + 0x18))
    out = {}
    for i in range(min(count, length)):
        e = data + i * 0x18
        k, v = g.q(e + 0x08), g.q(e + 0x10)
        if k and v:
            gid = g.mstr(k)
            if gid in STOCK_GEMS:
                out[gid] = v
    return out


def gem_bonuses(g, cfg):
    """[(bonus ptr, amount, amount offset)] of an ItemConfig's bonuses array."""
    g.learn(cfg)
    data, length = g.array(g.ptr(cfg, 'ItemConfig', 'bonuses'))
    out = []
    for i in range(length):
        b = g.q(data + 8 * i)
        if b:
            bc = g.learn(b) or 'Bonus'
            out.append((b, g.num(b, bc, 'amount', 'f'), g.off(bc, 'amount')))
    return out


class Difficulty:
    """Keeps PlayerSettings.baseHP and the gem amounts at the preset's values. Call apply() every second or so."""

    def __init__(self, game_getter, key=DIFF_DEFAULT, log=lambda s: None):
        self.game = game_getter
        self.log = log
        self.key = key
        self.written = {}          # address -> value we wrote (to tell our own writes from a game update)
        self.warned = set()
        self.note = ''

    @property
    def preset(self):
        return DIFF_PRESETS[self.key]

    def targets(self, key=None):
        p = DIFF_PRESETS[key or self.key]
        return STOCK_BASE_HP + p['hp_bonus'], {gid: stock * p['gem_mult'].get(gid, 1.0) for gid, stock in STOCK_GEMS.items()}

    def _write(self, g, addr, cur, stock, target, what):
        """Write target unless the value is neither stock nor ours (then a game update changed it: leave it)."""
        if cur is None:
            return False
        if abs(cur - target) <= TOLERANCE:
            self.written[addr] = target
            return True
        if abs(cur - stock) > TOLERANCE and abs(cur - self.written.get(addr, stock)) > TOLERANCE:
            if what not in self.warned:
                self.warned.add(what)
                self.log('difficulty: %s is %.3g (neither stock %g nor ours), skipped' % (what, cur, stock))
            return False
        g.pm.write_float(addr, float(target))
        self.written[addr] = target
        self.log('difficulty %s: %s %.3g -> %.3g' % (self.key, what, cur, target))
        return True

    def apply(self, key=None):
        """Bring the game to the preset (key: switch preset first). Returns a status line."""
        if key:
            self.key = key
        g = self.game()
        hp_target, gem_targets = self.targets()
        ok = []
        ps = player_settings(g)
        off = g.off('PlayerSettings', 'baseHP') if ps else None
        if ps and off is not None:
            a = ps + off
            if self._write(g, a, g.f32(a), STOCK_BASE_HP, hp_target, 'baseHP'):
                ok.append('base HP %.0f' % hp_target)
        for gid, cfg in gem_configs(g).items():
            for b, amount, aoff in gem_bonuses(g, cfg):
                if aoff is not None:
                    self._write(g, b + aoff, amount, STOCK_GEMS[gid], gem_targets[gid], gid)
        self.note = '%s%s' % (self.preset['name'], (' (%s)' % ', '.join(ok)) if ok else ' (waiting for game data)')
        return self.note

    def restore(self):
        """Stock values back (on exit)."""
        key = self.key
        try:
            self.key = 'impossible'
            self.apply()
        finally:
            self.key = key


ROSARY_ITEM = 'trinket_revive'
ROSARY_TOTAL = 3


def owned(items):
    """How many Rosaries the build holds (ids carry suffixes such as '-rome1')."""
    return sum(1 for i in items or [] if isinstance(i, str) and i.split('-')[0] == ROSARY_ITEM)


def wanted(items, granted, started, state, total=ROSARY_TOTAL):
    """Rosaries to add now: only once per run, with the run going, and not while playing a level."""
    if granted or not started or state == 'play' or total <= 0:
        return 0
    return max(0, total - owned(items))


def append_ptr(g, list_obj, ptr, n=1):
    """Append the managed string `ptr` n times to a List<string>. Returns how many fit (no growing)."""
    if not list_obj or not ptr:
        return 0
    arr, size = g.q(list_obj + 0x10), g.i32(list_obj + 0x18)
    _, cap = g.array(arr)
    room = max(0, min(n, cap - size))
    for k in range(room):
        g.pm.write_bytes(arr + 0x20 + 8 * (size + k), struct.pack('<Q', ptr), 8)
    if room:
        g.pm.write_int(list_obj + 0x18, size + room)                    # _size
        g.pm.write_int(list_obj + 0x1C, g.i32(list_obj + 0x1C) + 1)     # _version
    return room


class Rosary:
    """Finds the Rosary's id string once (background heap scan), then tops the run up to `total`."""

    def __init__(self, game_getter, log=lambda s: None, total=ROSARY_TOTAL):
        self.total = total
        self.game = game_getter
        self.log = log
        self.ptr = 0
        self.scan = None
        self.granted = False
        self.note = ''
        self.retry_at = 0.0
        self.extra = 0                                            # Rosaries asked for with the hotkey
        self.scan_retry_at = 0.0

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
                self.ptr = p
                return

    def request(self, n=3):
        """Hotkey: n more Rosaries on top of the per-run top-up (added as soon as the item is located)."""
        self.extra += n

    def locate(self):
        """None once the Rosary's id string is known, otherwise a status line (a scan runs in the background)."""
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
            return ''
        auto = wanted(st.get('items'), self.granted, st.get('started'), st.get('state'), self.total)
        if not auto and not self.extra:
            self.granted = self.granted or owned(st.get('items')) >= self.total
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
        added = append_ptr(g, lst, self.ptr, need)
        self.log('rosary: needed %d (%d auto + %d hotkey), added %d' % (need, auto, self.extra, added))
        self.granted = self.granted or (auto > 0 and added >= auto)
        self.extra = max(0, self.extra - max(0, added - auto))
        if added == need:
            self.note = 'Rosary: +%d' % added + (' (takes effect when the next level loads)' if st.get('state') == 'play' else '')
        else:
            self.note = 'Rosary: no room in the item list (added %d of %d)' % (added, need)
            self.retry_at = time.time() + 5
        return self.note

    def safe_find(self):
        try:
            self.find_string()
        except Exception as ex:
            self.log('rosary scan failed: %s' % ex)


VK_F4 = 0x73                       # +3 Rosaries
VK_FASTER = (0xBB, 0x6B)           # + : the =/+ key (with or without Shift) and numpad +
VK_SLOWER = (0xBD, 0x6D)           # - : the -/_ key and numpad -
SPEED_CFG = os.path.join(C.ROOT, 'config', 'speed.ini')
TS_RETRY = 5.0                     # seconds between attempts to locate Time.timeScale
VK_END = 0x23                      # quit the mod (only while KORRIDOR has focus, so typing elsewhere is safe)
VK_F5 = 0x74                       # hot reload: restart the mod from the files on disk (also only while KORRIDOR has focus)
RELOAD_EXIT = 3                    # exit code of a mod process that asks the supervisor for a fresh start
CHILD_ENV = 'KH_CHILD'             # set in the mod process the supervisor starts


class TestKeys:
    """Headless: applies the difficulty, keeps the run's Rosaries topped up, handles F4 (+3 Rosaries) and the game
    speed (+ / -, config/speed.ini)."""

    def __init__(self, root, live=None):
        self.root = root
        self.lv = live or L.Live()       # shared with the overlay (Mod)
        self.keys = {}
        self.msg = 'waiting for the game…'
        key = load_difficulty(log=self.log)
        self.diff = Difficulty(lambda: self.g, key, self.log)
        self.rosary = Rosary(lambda: self.g, self.log, total=DIFF_PRESETS[key]['rosaries'])
        self.diff_at = 0.0
        self.last_note = None
        self.log('difficulty: %s (config/difficulty.ini)' % describe_difficulty(key))
        self.speed = GS.SpeedControl(GS.load_speed(SPEED_CFG))
        self.ts, self.ts_at, self.ts_err, self.ts_written = None, 0.0, None, False
        c = self.speed.cfg
        self.log('speed: x%g at start, + / - by %g (x%g..x%g), boss auto-slow %s (config/speed.ini)' % (
            c['default'], c['step'], c['min'], c['max'], ('to x%g' % c['slow']) if c['auto_slow'] else 'off'))
        self.speed_live = False          # a level is being played: + / - may write Time.timeScale at once
        import overlay as O
        self.speed_keys = GS.SpeedKeys(self.speed, VK_FASTER, VK_SLOWER, O.game_is_foreground, self.write_speed_now,
                                       self.speed_changed)
        self.speed_keys.start()
        self.tick()

    # ------------------------------------------------------------------ game access
    @property
    def g(self):
        return self.lv.g

    def read(self):
        return self.lv.state(max_age=0.1)

    def pressed(self, vk):
        down = bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
        hit = down and not self.keys.get(vk)
        self.keys[vk] = down
        return hit

    def log(self, text):
        logging.getLogger('mod').info(text)

    # ------------------------------------------------------------------ game speed
    def speed_changed(self, old, new, sign):
        """Key thread: log a + / - press."""
        self.log('speed: x%g -> x%g (%s pressed)%s' % (old, new, '+' if sign > 0 else '-',
                 ' during boss auto-slow, x%g comes back after the fight' % self.speed.saved
                 if self.speed.auto_slow else ''))

    def write_speed_now(self, speed):
        """Key thread: write a new speed at once when a level is being played and Time.timeScale is known; otherwise
        the tick applies it when play resumes."""
        ts = self.ts
        if self.speed_live and ts is not None and ts.addr:
            ts.set(speed)
            self.ts_written = True

    def step_speed(self, st):
        """The target speed (changed by + / - on the key thread, SpeedKeys) is written to Time.timeScale only while a
        level is played (play / boss). Auto-slow holds it at `slow` during a boss fight (a pause inside the fight
        keeps it)."""
        state = st.get('state')
        fight = state == 'boss' or (state == 'pause' and self.speed.auto_slow)
        ev = self.speed.update(bool(st.get('in_level') and st.get('started') and fight))
        if ev == 'on':
            self.log('speed: boss fight, auto-slow to x%g (x%g comes back after)' % (self.speed.speed, self.speed.saved))
        elif ev == 'off':
            self.log('speed: boss fight over, back to x%g' % self.speed.speed)
        self.speed_live = bool(st.get('in_level') and st.get('started') and state in GS.ACTIVE_STATES)
        if not self.speed_live:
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
            self.ts_written = True

    # ------------------------------------------------------------------ actions
    def add_rosaries(self):
        st = self.read()
        if st.get('started'):
            self.rosary.request(3)
            self.msg = 'F4: +3 Rosaries requested'
        else:
            self.msg = 'F4: only during a run'

    def overlay_info(self):
        """What the in-game info panel shows from the mod."""
        key = self.diff.key
        r = self.rosary
        # Rosaries still being added for this run (the item is located by a heap scan and the top-up waits for a
        # moment outside active play): the panel hides the count meanwhile instead of showing a misleading 0
        pending = bool(r.total > 0 and not r.granted)
        sp = self.speed
        return dict(difficulty=DIFF_PRESETS[key]['name'], level=key, perks=difficulty_perks(key),
                    rosary_pending=pending, speed=sp.speed, speed_auto_slow=sp.auto_slow, speed_after=sp.saved,
                    speed_error=self.ts_err)

    def shutdown(self):
        """Stock HP / gem values back (on exit). Runs once."""
        if getattr(self, 'done', False):
            return
        self.done = True
        self.speed_keys.stop()
        self.speed_live = False
        try:
            if self.lv.g is not None:
                self.diff.restore()
                self.log('difficulty: stock values restored')
                if self.ts is not None and self.ts.addr and self.ts_written:
                    self.ts.set(1.0)
                    self.log('speed: x1 restored')
        except Exception as ex:
            self.log('difficulty restore failed: %s' % ex)

    # ------------------------------------------------------------------ loop
    def tick(self):
        try:
            self.step()
        except Exception as ex:          # game closed / restarting
            self.speed_live = False
            if not self.lv.alive():
                self.lv.reset('mod tick failed and the game is not running')
                self.ts, self.ts_err = None, None        # a new game process: find Time.timeScale again
            self.msg = 'no game: %s' % ex
        if self.msg != getattr(self, 'last_msg', None):
            self.last_msg = self.msg
            self.log(self.msg)
        self.root.after(100, self.tick)

    def step(self):
        st = self.read()
        if self.pressed(VK_F4):
            self.add_rosaries()
        try:
            self.step_speed(st)
        except Exception:
            logging.getLogger('mod').exception('speed step failed')
        if self.rosary.total > 0 or self.rosary.extra:
            note = self.rosary.step(st)
            if note:
                self.msg = note
        if time.time() >= self.diff_at:
            self.diff_at = time.time() + 1.0
            try:
                self.diff.apply()
            except Exception as ex:
                self.diff.note = 'difficulty: %s' % ex
        if self.diff.note != self.last_note:               # log what changed, not every tick
            self.last_note = self.diff.note
            self.log('difficulty state: %s' % (self.diff.note or '-'))


class Mod:
    """The whole mod without a window: the in-game overlay, the difficulty and the F4 key, run events in the log and
    the update check."""

    def __init__(self, root):
        self.root = root
        self.cat = C.Catalog()
        self.cfg = load_overlay_cfg()
        self.lv = L.Live()               # the one game reader, shared with the overlay and the memory writers
        self.live_retry, self.attach_err = 0.0, None
        self.run_last, self.items_last = None, None
        self.esp = None
        if self.cfg.get('overlay', True):
            try:
                import esp as E
                self.esp = E.Esp(root, self.cat, live=self.lv)
                self.esp.opts.update({k: v for k, v in self.cfg.items() if k in E.DEFAULT_OPTS})
            except Exception:
                log.exception('in-game overlay disabled')
        self.keys = TestKeys(root, live=self.lv)
        if self.esp is not None:
            self.esp.mod_info = self.keys.overlay_info
        self.log_settings()
        if self.opt('update'):
            threading.Thread(target=self.check_update, daemon=True).start()
        self.tick()

    def opt(self, name):
        return self.cfg.get(name, E_DEFAULTS.get(name, True))

    def log_settings(self):
        try:
            from version import __version__ as ver
        except Exception:
            ver = '?'
        on = [k for k in E_DEFAULTS if self.opt(k)]
        off = [k for k in E_DEFAULTS if not self.opt(k)]
        log.info('KORRIDOR Helper %s, overlay %s (F7 toggles in game)', ver, 'on' if self.esp else 'off')
        log.info('overlay parts on: %s', ', '.join(on) or '-')
        log.info('overlay parts off: %s (config/overlay.json)', ', '.join(off) or '-')

    def check_update(self):
        try:
            import updater
            info = updater.check()
        except Exception as ex:
            log.info('update check skipped: %s', ex)
            return
        if info:
            log.warning('version %s is available: download it from the GitHub releases page (%s)', info['version'],
                        info['url'])

    def tick(self):
        try:
            self.poll_live()
        except Exception:
            log.exception('game state poll failed')
        self.root.after(300 if self.lv.g is not None else 1000, self.tick)

    def poll_live(self):
        """Read the running game and log run events (state, stage, items)."""
        now = time.time()
        if self.lv.g is None:
            if now - self.live_retry < 5:
                return
            self.live_retry = now
            try:
                self.lv.attach()
            except Exception as ex:
                if str(ex) != self.attach_err:              # retried every 5 s: log each new reason once
                    self.attach_err = str(ex)
                    log.info('waiting for the game: %s', ex)
                return
        try:
            st = self.lv.state(max_age=0.3)
        except Exception:
            log.warning('reading the game failed', exc_info=True)
            if not self.lv.alive():
                self.lv.reset('the game is not running')
            return
        self.log_run_events(st)

    def log_run_events(self, st):
        run = (bool(st.get('in_level')), bool(st.get('started')), st.get('state'), st.get('stage'))
        if run != self.run_last:
            self.run_last = run
            log.info('run: in_level=%s started=%s state=%s stage=%s gold=%s marks=%s hp=%.0f',
                     run[0], run[1], run[2], (run[3] or 0) + 1 if run[1] else '-', st.get('gold'), st.get('marks'),
                     st.get('hp') or 0)
        items = Counter(C.norm_id(i) for i in (st.get('items') or []) if i)
        if self.items_last is not None and items != self.items_last:
            got, lost = items - self.items_last, self.items_last - items
            if got:
                log.info('items gained: %s', ', '.join('%s x%d' % (self.cat.name(i), n) for i, n in got.items()))
            if lost:
                log.info('items lost: %s', ', '.join('%s x%d' % (self.cat.name(i), n) for i, n in lost.items()))
        self.items_last = items

def selftest():
    """`KORRIDOR Helper.exe --selftest`: check the parts an exe build can lose (numpy, capstone, pillow, fonts,
    game path) and write logs/selftest.txt. For diagnosing a player's machine."""
    import traceback
    out = []

    def step(name, fn):
        try:
            out.append('OK   %s: %s' % (name, fn()))
        except Exception as ex:
            out.append('FAIL %s: %s' % (name, ''.join(traceback.format_exception_only(type(ex), ex)).strip()))
    step('version', lambda: __import__('version').__version__)
    step('numpy', lambda: __import__('numpy').__version__)
    step('capstone', lambda: __import__('capstone').__version__)
    step('pillow (demon art)', lambda: '%s, demon %dx%d' % ((__import__('PIL').__version__,)
         + __import__('demon_art').load('demon', 165).size))

    def data():
        import update_data
        if update_data.outdated():
            update_data.rebuild()
            return 'extracted from the game'
        return 'up to date'
    step('game data', data)

    step('display font', lambda: '%s present' % __import__('overlay').FONT_FILES['display'][0] if os.path.exists(
        os.path.join(C.ROOT, 'assets', 'fonts', __import__('overlay').FONT_FILES['display'][0])) else 1 / 0)
    step('game folder', lambda: __import__('gamepath').find())
    d = os.path.join(C.ROOT, 'logs')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'selftest.txt'), 'w', encoding='utf-8') as f:
        f.write(time.strftime('%Y-%m-%d %H:%M:%S\n') + '\n'.join(out) + '\n')


def main():
    import faulthandler
    import traceback
    setup_logging()
    d = os.path.join(C.ROOT, 'logs')
    os.makedirs(d, exist_ok=True)
    faulthandler.enable(open(os.path.join(d, 'helper_crash.txt'), 'a', encoding='utf-8'))   # native crashes only
    sys.excepthook = lambda *a: log.critical('crash', exc_info=a)
    threading.excepthook = lambda a: log.critical('crash in thread %s', a.thread, exc_info=(a.exc_type, a.exc_value,
                                                                                              a.exc_traceback))
    tk.Tk.report_callback_exception = lambda self, *a: log.error('error in a timer callback', exc_info=a)
    log.info('starting (End in the game quits, F5 in the game reloads from disk; Ctrl+C here or closing this window also quits)')
    if L is None:
        log.error('pymem is not installed: run install.bat (pip install --user -r requirements.txt)')
        return 1
    try:
        import update_data
        if update_data.outdated():
            log.info('the game was updated: extracting data from its files (about a minute)')
            update_data.rebuild()
            log.info('game data rebuilt')
            try:
                import selfcheck
                res = selfcheck.run()
                selfcheck.save(res)
                text, kind = selfcheck.summary(res)        # one (text, kind); text None when all is fine
                if text:
                    (log.error if kind == 'bad' else log.warning)('selfcheck: %s', text)
                else:
                    log.info('selfcheck: all fine')
            except Exception:
                log.exception('selfcheck failed')
    except Exception:
        log.exception('game data check failed')
    if not os.path.exists(os.path.join(C.ROOT, 'data', 'catalog.json')):
        log.error('KORRIDOR not found and no game data: start the game and run again, or put the game folder (the '
                  'one with GameAssembly.dll) into config\\game_path.txt')
        return 1
    root = tk.Tk()
    root.withdraw()                                  # no window: the root only hosts the overlay and the timers
    try:
        mod = Mod(root)
    except Exception:
        log.exception('could not start')
        return 1
    stop, reload, f5_armed, f5_state = [], [], [], []
    signal.signal(signal.SIGINT, lambda *a: stop.append(True))

    import overlay as O

    warned = []

    def log_once_f5():
        if not warned:
            warned.append(True)
            log.warning('F5 reload needs the supervisor: start the helper normally (kh.bat or build_helper.py)')

    def watch_stop():                                # Ctrl+C: Tk's loop does not see it unless Python runs now and then
        if not stop and ctypes.windll.user32.GetAsyncKeyState(VK_END) & 0x8000 and O.game_is_foreground():
            log.info('End pressed in the game: quitting')
            stop.append(True)
        # 0x8000: held now; 0x0001: pressed since the last check (a tap shorter than the 200 ms poll)
        f5 = ctypes.windll.user32.GetAsyncKeyState(VK_F5)
        f5_down, f5_tapped = bool(f5 & 0x8000), bool(f5 & 0x0001)
        if not f5_down and not f5_armed:
            f5_armed.append(True)                    # seen released: a fresh process ignores an F5 still held from the last
            f5_tapped = False                        # ...and a press from before it started
        if (f5_down or f5_tapped) and not f5_state:  # each press logged once, accepted or not (and why not)
            f5_state.append(True)
            if stop:
                log.info('F5 pressed: ignored, already stopping')
            elif not f5_armed:
                log.info('F5 pressed: ignored, it was already held when the mod started (release it and press again)')
            elif not O.game_is_foreground():
                log.info('F5 pressed: ignored, KORRIDOR is not the active window (active: %r)', O.foreground_title())
            elif not os.environ.get(CHILD_ENV):
                log_once_f5()
            else:
                log.info('F5 pressed in the game: restoring stock values and reloading the mod from disk')
                reload.append(True)
                stop.append(True)
        elif not f5_down and not f5_tapped:
            f5_state.clear()
        if stop:
            root.quit()
        else:
            root.after(200, watch_stop)
    watch_stop()

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
    def on_console_close(event):                    # console window closed / logoff / shutdown: restore, then die
        if event in (2, 5, 6):
            mod.keys.shutdown()
        return 0
    try:
        ctypes.windll.kernel32.SetConsoleCtrlHandler(on_console_close, True)
    except Exception:
        log.warning('console close handler not installed: closing the console may skip the stock-value restore',
                    exc_info=True)
    try:
        root.mainloop()
    finally:
        mod.keys.shutdown()                          # stock HP / gems back
        log.info('reloading' if reload else 'stopped')
    return RELOAD_EXIT if reload else 0


def child_command(argv=None, frozen=None, exe=None, script=None):
    """Command line that starts the mod process again: the exe itself when frozen, else python + this script."""
    argv = sys.argv[1:] if argv is None else argv
    frozen = getattr(sys, 'frozen', False) if frozen is None else frozen
    exe = exe or sys.executable
    return [exe] + list(argv) if frozen else [exe, script or os.path.abspath(__file__)] + list(argv)


def supervise():
    """The process the player starts: runs the mod as a child and starts a fresh one (re-reading every file from
    disk) whenever it exits with RELOAD_EXIT (F5 in the game). Ctrl+C reaches the child through the shared console,
    which restores the stock values and exits; the supervisor then returns its exit code."""
    import subprocess
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    # console only: the child owns logs/debug.txt (two processes rotating one file would clash); the child's own
    # 'reloading' line is in the file, these lines show the restart in the console
    slog = logging.getLogger('reload')
    slog.propagate = False
    if sys.stderr and not slog.handlers:
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(logging.Formatter('%(asctime)s %(levelname)-7s %(name)-7s %(message)s', '%H:%M:%S'))
        slog.addHandler(h)
        slog.setLevel(logging.INFO)
    env = dict(os.environ, **{CHILD_ENV: '1'})
    n = 0
    while True:
        code = subprocess.call(child_command(), env=env)
        if code != RELOAD_EXIT:
            slog.info('mod process ended (exit code %s)', code)
            return code
        n += 1
        slog.info('F5 reload #%d: starting the mod again from the files on disk', n)


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        selftest()
    elif os.environ.get(CHILD_ENV):
        sys.exit(main())
    else:
        sys.exit(supervise())
