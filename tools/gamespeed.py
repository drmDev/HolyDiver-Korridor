"""Game speed: Unity Time.timeScale, raised or lowered with + / - in the game (ported from korribrr's gobrr).
THIS WRITES GAME MEMORY (one float). The speed is applied only while a level is being played (states play / boss);
pause, choices and menus are left to the game, which sets timeScale itself there. 1x is written back on exit.

Address discovery (no hardcoded addresses):
  GameAssembly: UnityEngine.Time::set_timeScale -> `mov rax, [rip+SLOT]` (resolved icall pointer) -> native fn
  native fn:    `mov rcx, [rip+TM]` (TimeManager global) ; jmp impl
  impl:         `movss dword ptr [rcx + OFF], xmm1`  -> timeScale = *TM + OFF

Settings: config/speed.ini (written with defaults when missing).
"""
import configparser
import logging
import os
import re
import struct
import threading
import time

try:
    import capstone
except ImportError:
    capstone = None

log = logging.getLogger('mod')

RIP = re.compile(r'\[rip ([+-]) (0x[0-9a-f]+)\]')
ACTIVE_STATES = ('play', 'boss')
TOLERANCE = 1e-3

SPEED_DEFAULTS = dict(default=1.0, step=0.5, min=0.5, max=10.0, slow=1.0, auto_slow=True)
SPEED_TEMPLATE = """; KORRIDOR game speed (Unity Time.timeScale). The helper writes game memory to apply it.
; In the game: + (or =, numpad +) faster, - (numpad -) slower. The panel left of the track shows the speed.
; Edit and press F5 in the game (or restart the helper) to apply.

[speed]
; speed each start of the helper begins with (1 = normal)
default = 1.0
; how much one + / - press changes it (hold the key to repeat)
step = 0.5
; limits for + / -
min = 0.5
max = 10.0
; auto-slow: when a boss fight starts the speed drops to `slow`; + / - still work during the fight, and the speed
; you had before comes back when the fight is over. true / false
auto_slow = true
slow = 1.0
"""

# the template up to 0.9001 (step 0.25): a file still identical to it was never edited and is upgraded in place
OLD_TEMPLATES = (SPEED_TEMPLATE.replace('; how much one + / - press changes it (hold the key to repeat)\nstep = 0.5\n',
                                        '; how much one + / - press changes it\nstep = 0.25\n'),)


def load_speed(path):
    """Settings from config/speed.ini (created with defaults when missing). Bad values fall back to the defaults."""
    cfg = dict(SPEED_DEFAULTS)
    if not os.path.exists(path):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(SPEED_TEMPLATE)
            log.info('speed: wrote default settings to %s', path)
        except OSError as ex:
            log.warning('speed: could not write %s: %s', path, ex)
        return cfg
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
        if text in OLD_TEMPLATES:
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(SPEED_TEMPLATE)
            log.info('speed: %s was the unedited old template, upgraded (step 0.5)', path)
    except OSError as ex:
        log.warning('speed: could not upgrade %s: %s', path, ex)
    cp = configparser.ConfigParser(inline_comment_prefixes=(';', '#'))
    try:
        cp.read(path, encoding='utf-8')
    except configparser.Error as ex:
        log.warning('speed: %s unreadable (%s), using defaults', path, ex)
        return cfg
    for key in ('default', 'step', 'min', 'max', 'slow'):
        try:
            v = cp.getfloat('speed', key, fallback=cfg[key])
            if v > 0:
                cfg[key] = v
            else:
                log.warning('speed: %s = %r must be above 0, using %g', key, v, cfg[key])
        except ValueError:
            log.warning('speed: %s is not a number, using %g', key, cfg[key])
    try:
        cfg['auto_slow'] = cp.getboolean('speed', 'auto_slow', fallback=cfg['auto_slow'])
    except ValueError:
        log.warning('speed: auto_slow must be true or false, using %s', cfg['auto_slow'])
    if cfg['min'] > cfg['max']:
        cfg['min'], cfg['max'] = cfg['max'], cfg['min']
    cfg['default'] = clamp(cfg['default'], cfg)
    cfg['slow'] = clamp(cfg['slow'], cfg)
    return cfg


def clamp(v, cfg):
    return min(cfg['max'], max(cfg['min'], v))


class SpeedControl:
    """What speed the game should run at (no game access: testable). `speed` is the target while playing; during a boss
    fight with auto-slow, `saved` is the speed that comes back when the fight is over."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.speed = cfg['default']
        self.saved = None                     # set while auto-slow holds the speed down
        self.lock = threading.Lock()          # the key thread (SpeedKeys) and the mod tick both change the speed

    def adjust(self, steps):
        """+ / - pressed: change the target by `steps` steps (clamped). Returns the new speed."""
        with self.lock:
            self.speed = clamp(round(self.speed + steps * self.cfg['step'], 2), self.cfg)   # 2 decimals: no drift
            return self.speed

    def update(self, boss):
        """Call with whether a boss fight is on. Returns 'on' / 'off' when auto-slow starts / ends, else None."""
        if not self.cfg['auto_slow']:
            return None
        with self.lock:
            if boss and self.saved is None:
                self.saved, self.speed = self.speed, self.cfg['slow']
                return 'on'
            if not boss and self.saved is not None:
                self.speed, self.saved = self.saved, None
                return 'off'
        return None

    @property
    def auto_slow(self):
        return self.saved is not None


KEY_POLL = 0.01               # seconds between key polls in SpeedKeys: a quick tap is never missed
KEY_REPEAT_DELAY = 0.35       # a held + / - starts repeating after this long...
KEY_REPEAT = 0.12             # ...and then steps this often


def _key_down(vk):
    import ctypes
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


class SpeedKeys(threading.Thread):
    """The + / - keys on their own thread, so a press changes the speed at once. They used to be polled in the mod's
    100 ms tick after a full game-state read: a quick tap could fall between two polls and be lost, and a press
    waited for the next tick before it was written, so the game lagged behind the keys.

    faster / slower: tuples of virtual keys. focused(): whether the game window has focus (checked on a press only).
    apply(speed): writes the new speed to the game right away (it decides itself whether that is allowed now).
    changed(old, new, sign): for the log. keystate(vk) and step(now) are separate for tests."""

    def __init__(self, control, faster, slower, focused, apply, changed=None, keystate=_key_down):
        super().__init__(name='speed-keys', daemon=True)
        self.control, self.faster, self.slower = control, faster, slower
        self.focused, self.apply, self.changed, self.keystate = focused, apply, changed, keystate
        self.held = 0                 # +1 / -1 while a key is held, 0 when none
        self.next_at = 0.0            # when a held key steps again
        self.stop_event = threading.Event()

    def step(self, now):
        """Poll the keys once. Returns the steps taken (+1, -1 or 0)."""
        up = any(self.keystate(vk) for vk in self.faster)
        down = any(self.keystate(vk) for vk in self.slower)
        sign = (1 if up else 0) - (1 if down else 0)
        if sign == 0:
            self.held = 0
            return 0
        if self.held == 2:                          # pressed in another window: ignored until all are released
            return 0
        if sign == self.held:
            if now < self.next_at:
                return 0
            self.next_at = now + KEY_REPEAT
        else:
            self.held, self.next_at = sign, now + KEY_REPEAT_DELAY
            if not self.focused():
                self.held = 2
                return 0
        old = self.control.speed
        new = self.control.adjust(sign)
        if new != old:
            try:
                self.apply(new)
            except Exception:
                log.exception('speed: immediate write failed (the mod tick retries)')
            if self.changed:
                self.changed(old, new, sign)
        return sign

    def run(self):
        log.info('speed: key thread started (poll %d ms, repeat after %d ms)', KEY_POLL * 1000, KEY_REPEAT_DELAY * 1000)
        while not self.stop_event.wait(KEY_POLL):
            try:
                self.step(time.monotonic())
            except Exception:
                log.exception('speed: key poll failed')
                self.stop_event.wait(1.0)

    def stop(self):
        self.stop_event.set()


class TapKey(threading.Thread):
    """One key that fires once per press, on its own thread (like SpeedKeys): the F4 key used to be polled in the
    mod's 100 ms tick after a full game-state read, so a quick tap between two polls was lost and a press waited for
    the tick. A press in another window (or with a `blocked` key held, Alt for Alt+F4) is ignored until the key is
    released. tap() runs on this thread: keep it short. keystate(vk) and step() are separate for tests."""

    def __init__(self, vk, focused, tap, blocked=(), keystate=_key_down, name='tap-key'):
        super().__init__(name=name, daemon=True)
        self.vk, self.focused, self.tap, self.blocked, self.keystate = vk, focused, tap, tuple(blocked), keystate
        self.was_down = False
        self.stop_event = threading.Event()

    def step(self):
        """Poll once. True when this poll fired the tap."""
        down = self.keystate(self.vk)
        if not down:
            self.was_down = False
            return False
        if self.was_down:
            return False
        self.was_down = True                       # a new press: fire once, however long it is held
        if any(self.keystate(b) for b in self.blocked) or not self.focused():
            return False
        try:
            self.tap()
        except Exception:
            log.exception('%s: tap failed', self.name)
        return True

    def run(self):
        while not self.stop_event.wait(KEY_POLL):
            try:
                self.step()
            except Exception:
                log.exception('%s: key poll failed', self.name)
                self.stop_event.wait(1.0)

    def stop(self):
        self.stop_event.set()


def _rip_target(ins):
    m = RIP.search(ins.op_str)
    return ins.address + ins.size + int(m.group(2), 16) * (1 if m.group(1) == '+' else -1) if m else None


_TS_VA = {}                         # (GameAssembly.dll path, size) -> file VA of Time.set_timeScale


def set_timescale_va():
    """File VA of Time.set_timeScale in GameAssembly.dll, from the metadata (il2cpp_code.build_index: ~0.25 s, so
    it is done once per DLL build; TimeScale.find retries every few seconds until the icall is resolved)."""
    import il2cpp_code as C
    key = (C.DLL, os.path.getsize(C.DLL) if os.path.exists(C.DLL) else 0)
    if key not in _TS_VA:
        _, _, idx = C.build_index(extra=('UnityEngine.CoreModule.dll',))
        _TS_VA.clear()
        _TS_VA[key] = idx['Time']['set_timeScale'][0]
    return _TS_VA[key]


class TimeScale:
    """Finds and writes Unity's Time.timeScale float. `game` = memreader game (.bytes, .q, .delta, .pm)."""

    def __init__(self, game):
        self.g = game
        self.cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64) if capstone else None
        self.addr = None
        self.err = None

    def _dis(self, a, n=0x200):
        b = self.g.bytes(a, n)
        return list(self.cs.disasm(b, a)) if b else []

    def find(self):
        """Locate the timeScale float. Returns its address or None (self.err says why)."""
        if self.addr:
            return self.addr
        if self.cs is None:
            self.err = 'capstone is not installed (run install.bat)'
            return None
        try:
            va = set_timescale_va() + self.g.delta
            slot = next((_rip_target(i) for i in self._dis(va, 64)
                         if i.mnemonic == 'mov' and i.op_str.startswith('rax, qword ptr [rip')), None)
            fn = self.g.q(slot) if slot else 0
            if not fn:
                self.err = 'icall not resolved yet (pause and unpause the game once)'
                return None
            ins = self._dis(fn, 32)
            tm_global = _rip_target(ins[0]) if ins and ins[0].mnemonic == 'mov' else None
            impl = next((int(i.op_str, 16) for i in ins if i.mnemonic == 'jmp' and i.op_str.startswith('0x')), None)
            tm = self.g.q(tm_global) if tm_global else 0
            off = None
            seen, todo = set(), [impl or fn]
            while todo and off is None:
                a = todo.pop()
                if a in seen:
                    continue
                seen.add(a)
                for i in self._dis(a, 512):
                    m = re.match(r'dword ptr \[rcx \+ (0x[0-9a-f]+)\], xmm1', i.op_str)
                    if i.mnemonic == 'movss' and m:
                        off = int(m.group(1), 16)
                        break
                    if i.mnemonic.startswith('j') and i.op_str.startswith('0x'):
                        todo.append(int(i.op_str, 16))
                    if i.mnemonic == 'ret':
                        break
            if not tm or off is None:
                self.err = 'TimeManager (%s) or the field (%s) not found' % (hex(tm or 0), off)
                return None
            v = struct.unpack('<f', self.g.bytes(tm + off, 4))[0]
            if not 0.0 <= v <= 100.0:
                self.err = 'sanity check failed: timeScale = %r' % v
                return None
            self.addr = tm + off
            log.info('speed: Time.timeScale at %s (TimeManager %s + 0x%x), now x%g', hex(self.addr), hex(tm), off, v)
            return self.addr
        except Exception as ex:
            self.err = str(ex)
            return None

    def get(self):
        a = self.find()
        return struct.unpack('<f', self.g.bytes(a, 4))[0] if a else None

    def set(self, value):
        a = self.find()
        if a:
            self.g.pm.write_float(a, float(value))
        return a is not None
