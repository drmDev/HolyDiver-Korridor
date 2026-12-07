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

try:
    import capstone
except ImportError:
    capstone = None

log = logging.getLogger('mod')

RIP = re.compile(r'\[rip ([+-]) (0x[0-9a-f]+)\]')
ACTIVE_STATES = ('play', 'boss')
TOLERANCE = 1e-3

SPEED_DEFAULTS = dict(default=1.0, step=0.25, min=0.5, max=10.0, slow=1.0, auto_slow=True)
SPEED_TEMPLATE = """; KORRIDOR game speed (Unity Time.timeScale). The helper writes game memory to apply it.
; In the game: + (or =, numpad +) faster, - (numpad -) slower. The panel left of the track shows the speed.
; Edit and press F5 in the game (or restart the helper) to apply.

[speed]
; speed each start of the helper begins with (1 = normal)
default = 1.0
; how much one + / - press changes it
step = 0.25
; limits for + / -
min = 0.5
max = 10.0
; auto-slow: when a boss fight starts the speed drops to `slow`; + / - still work during the fight, and the speed
; you had before comes back when the fight is over. true / false
auto_slow = true
slow = 1.0
"""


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

    def adjust(self, steps):
        """+ / - pressed: change the target by `steps` steps (clamped). Returns the new speed."""
        self.speed = clamp(round(self.speed + steps * self.cfg['step'], 2), self.cfg)    # 2 decimals: no float drift
        return self.speed

    def update(self, boss):
        """Call with whether a boss fight is on. Returns 'on' / 'off' when auto-slow starts / ends, else None."""
        if not self.cfg['auto_slow']:
            return None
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


def _rip_target(ins):
    m = RIP.search(ins.op_str)
    return ins.address + ins.size + int(m.group(2), 16) * (1 if m.group(1) == '+' else -1) if m else None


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
            import il2cpp_code as C
            _, _, idx = C.build_index(extra=('UnityEngine.CoreModule.dll',))
            va = idx['Time']['set_timeScale'][0] + self.g.delta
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
