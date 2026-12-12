"""Holy Diver: the mod's one script. No window: it runs the in-game overlay (build, shop and rune advice)
and the mod itself, which WRITES game memory (tools/game_writer.py): the difficulty (config/difficulty.ini: Rosaries
per run), the game speed (+ / - in the game, config/speed.ini, tools/gamespeed.py) and the F1 key (+3 Rosaries).
The game speed is written back to stock on exit (End in the game, Ctrl+C or closing the console window).
F5 in the game reloads the mod from the files on disk (the started process supervises the mod process).
Updates (tools/updater.py): the mod process downloads and checks a newer GitHub release in the background; the title
screen then offers F6, and the supervisor installs it before the next mod process (F6, or the next start).

Everything useful for debugging goes to the log: the console window and logs/debug.txt (see AGENTS.md, Logging).
Settings: config/overlay.json (overlay parts), config/difficulty.ini (difficulty), config/speed.ini (game speed).

Run:  python tools/build_helper.py            (holydiver.bat does the same)
      python tools/build_helper.py --selftest (checks the install, writes logs/selftest.txt)
"""
import json
import os
import sys
import threading
import time
import tkinter as tk
from collections import Counter
import ctypes
import signal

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
import decisions  # noqa: E402
from game_writer import GameWriter  # noqa: E402  (writes game memory: difficulty, Rosaries, F1, game speed)
import runlog  # noqa: E402
import logging  # noqa: E402
import logging.handlers  # noqa: E402

log = logging.getLogger('helper')
LOG_FILE = os.path.join(C.ROOT, 'logs', 'debug.txt')
LOG_FORMAT = '%(asctime)s %(levelname)-7s %(name)-7s %(message)s'         # time LEVEL area message (AGENTS.md)


def _version():
    """tools/version.py's version, '?' when unreadable (the run file's start line)."""
    try:
        from version import __version__
        return __version__
    except Exception:
        logging.getLogger('helper').warning('version unreadable', exc_info=True)
        return '?'


def _game_build():
    """The installed game build's id for the run files (gamebuild.current), None when unknown."""
    try:
        import gamebuild
        fp = gamebuild.current()
        return fp['id'] if fp else None
    except Exception:
        logging.getLogger('helper').warning('game build unreadable', exc_info=True)
        return None


def debug_wanted(argv=None, env=None):
    """Verbose logging is on with `--debug` on the command line (holydiver.bat --debug) or HD_DEBUG=1 in the environment.
    Both survive an F5 reload (the supervisor hands its arguments and environment to the mod process)."""
    argv = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    return '--debug' in argv or str(env.get('HD_DEBUG', '')).strip().lower() in ('1', 'true', 'yes', 'on')


def setup_logging(level=None):
    """One log for the whole mod: the console window and logs/debug.txt (rotated at 1 MB, one backup).
    Any module logs with logging.getLogger(<area>); see AGENTS.md for what to log and how."""
    root = logging.getLogger()
    if getattr(root, '_korridor', False):
        return
    root._korridor = True
    root.setLevel(level if level is not None else logging.DEBUG if debug_wanted() else logging.INFO)
    for name in ('urllib3', 'pymem'):
        logging.getLogger(name).setLevel(logging.WARNING)
    try:
        sys.stderr.reconfigure(errors='replace')      # item names the console code page cannot show
    except (AttributeError, ValueError):              # no console (frozen exe without one) or a wrapped stream
        pass
    if sys.stderr:
        con = logging.StreamHandler(sys.stderr)
        con.setFormatter(logging.Formatter(LOG_FORMAT, '%H:%M:%S'))
        root.addHandler(con)
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        f = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=1, encoding='utf-8')
        f.setFormatter(logging.Formatter(LOG_FORMAT, '%Y-%m-%d %H:%M:%S'))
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


VK_END = 0x23                      # quit the mod (only while KORRIDOR has focus, so typing elsewhere is safe)
VK_F5 = 0x74                       # hot reload: restart the mod from the files on disk (also only while KORRIDOR has focus)
RELOAD_EXIT = 3                    # exit code of a mod process that asks the supervisor for a fresh start
VK_F6 = 0x75                       # install a downloaded update (title screen only, KORRIDOR focused)
UPDATE_EXIT = 4                    # exit code of a mod process that asks the supervisor to install the update
CHILD_ENV = 'HD_CHILD'             # set in the mod process the supervisor starts


class Mod:
    """The whole mod without a window: the in-game overlay, the difficulty and the F1 key, run events in the log."""

    def __init__(self, root, off=None):
        self.root = root
        self.cat = C.Catalog()
        self.cfg = load_overlay_cfg()
        self.lv = L.Live()               # the one game reader, shared with the overlay and the memory writers
        self.live_retry, self.attach_err = 0.0, None
        self.data_checked = 1                   # Live.attaches whose game data was checked (main() checked the first)
        self.reload_wanted = False              # the game was updated under the mod: ExitWatcher reloads it
        self.update_ready = None                # version of a downloaded, checked update (updater.stage_latest)
        self.run_last, self.items_last = None, None
        self.esp = None
        if self.cfg.get('overlay', True):
            try:
                import esp as E
                self.esp = E.Esp(root, self.cat, live=self.lv)
                self.esp.opts.update({k: v for k, v in self.cfg.items() if k in E.DEFAULT_OPTS})
            except Exception:
                log.exception('in-game overlay disabled')
        self.keys = GameWriter(root, self.lv, off=off)     # off: the writers safe mode leaves alone
        self.keys.start()
        if self.esp is not None:
            self.esp.mod_info = self.overlay_info
        self.log_settings()
        self.start_update_check()
        self.tick()

    def overlay_info(self):
        """GameWriter.overlay_info plus the update waiting for F6 ('update': its version, or None)."""
        return dict(self.keys.overlay_info(), update=self.update_ready)

    def start_update_check(self):
        """Look for a newer release in the background (updater.stage_latest); the title screen offers it when
        it is downloaded and checked. Only under the supervisor, which installs it."""
        if not os.environ.get(CHILD_ENV):
            return
        import updater

        def run():
            try:
                self.update_ready = updater.stage_latest(_version())
            except Exception:
                logging.getLogger('update').exception('update check failed')
        threading.Thread(target=run, name='update-check', daemon=True).start()

    def opt(self, name):
        return self.cfg.get(name, E_DEFAULTS.get(name, True))

    def log_settings(self):
        try:
            from version import __version__ as ver
        except Exception:
            log.warning('version unreadable', exc_info=True)
            ver = '?'
        on = [k for k in E_DEFAULTS if self.opt(k)]
        off = [k for k in E_DEFAULTS if not self.opt(k)]
        log.info('Holy Diver %s, overlay %s (V or F7 hides / shows it in game)', ver, 'on' if self.esp else 'off')
        log.debug('log level: %s (--debug or HD_DEBUG=1 for verbose)', logging.getLevelName(logging.getLogger().level))
        log.debug('overlay parts on: %s', ', '.join(on) or '-')
        log.debug('overlay parts off: %s (config/overlay.json)', ', '.join(off) or '-')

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
            if self.lv.g is None:                    # attach() found the game closed and none to attach to yet
                log.info('waiting for the game: it closed')
                self.live_retry = now
                return
            log.warning('reading the game failed', exc_info=True)
            if not self.lv.alive():
                self.lv.reset('the game is not running')
            return
        self.check_new_game()
        self.log_run_events(st)

    def check_new_game(self):
        """A game started again under the running mod may be an updated one: its data (offsets, catalog) is rebuilt
        only at start, so an outdated one asks for a reload (ExitWatcher; the new process rebuilds it)."""
        if self.lv.attaches <= self.data_checked:
            return
        self.data_checked = self.lv.attaches
        try:
            import update_data
            if update_data.outdated():
                import gamebuild
                log.info('the game was updated while the mod ran (%s): reloading to extract its data',
                         gamebuild.describe(gamebuild.current()))
                self.reload_wanted = True
        except Exception:
            log.warning('game data check after the game restarted failed', exc_info=True)

    def log_run_events(self, st):
        if getattr(self, 'esp', None) is not None:     # a boss fight that just ended, written before the file closes
            try:
                self.esp.boss.watch(st)
            except Exception:
                log.warning('boss fight record failed', exc_info=True)
        run = (bool(st.get('in_level')), bool(st.get('started')), st.get('state'), st.get('stage'))
        if run != self.run_last:
            # a run is `started` the whole time, also between stages in the catacombs (in_level False: shop, rune wall)
            was_running = bool(self.run_last and self.run_last[1])
            if run[1] and not was_running:
                # attaching (or reloading with F5) in the middle of a run: it goes on, it is not a new one
                midrun = self.run_last is None and ((st.get('gold') or 0) > 0 or (st.get('stage') or 0) > 0)
                log.debug('decision log: run %d %s', decisions.start_run(), 'resumed' if midrun else 'started')
                runlog.start(midrun, _version(), game=_game_build(),
                             target=getattr(getattr(self, 'keys', None), 'target', None))
                if not midrun and getattr(self, 'keys', None) is not None:
                    self.keys.new_run()                  # a new run starts at the default speed (not the last one's)
            elif was_running and not run[1]:
                decisions.end_run()
                runlog.end()
            self.run_last = run
            log.debug('run: in_level=%s started=%s state=%s stage=%s level=%s%s gold=%s marks=%s hp=%.0f',
                     run[0], run[1], run[2], (run[3] or 0) + 1 if run[1] else '-',
                     C.level_name(st.get('level')) if run[1] else '-', ' (Descend)' if st.get('descending') else '',
                     st.get('gold'), st.get('marks'), st.get('hp') or 0)
            runlog.write('run', in_level=run[0], state=run[2], stage=(run[3] or 0) + 1 if run[1] else None,
                         level=st.get('level') if run[1] else None, descending=bool(st.get('descending')),
                         gold=st.get('gold'), marks=st.get('marks'), hp=round(st.get('hp') or 0))
        items = Counter(C.norm_id(i) for i in (st.get('items') or []) if i)
        if self.items_last is None and items:
            # the first read after a start or an F5: the whole build, so run_report --pool can replay it exactly
            runlog.write('items', held={self.cat.name(i): n for i, n in items.items()})
        if self.items_last is not None and items != self.items_last:
            got, lost = items - self.items_last, self.items_last - items
            if got:
                log.debug('items gained: %s', ', '.join('%s x%d' % (self.cat.name(i), n) for i, n in got.items()))
                runlog.write('items', gained={self.cat.name(i): n for i, n in got.items()},
                             kinds={self.cat.name(i): C.item_kind(self.cat, i) for i in got}
                             if getattr(self.cat, 'items', None) is not None else None)
                decisions.note_gains(got, self.cat.name)
            if lost:
                log.debug('items lost: %s', ', '.join('%s x%d' % (self.cat.name(i), n) for i, n in lost.items()))
                runlog.write('items', lost={self.cat.name(i): n for i, n in lost.items()})
        self.items_last = items


def selftest():
    """`HolyDiver.exe --selftest`: check the parts an exe build can lose (numpy, capstone, pillow, fonts,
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
    step('pillow (panel art)', lambda: '%s, icon %dx%d' % ((__import__('PIL').__version__,)
         + __import__('panel_art').load('icon_rosary', 24).size))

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


def log_selfcheck():
    """Run the game-data selfcheck (every start: it is cheap) and log its summary (errors as errors, warnings as
    warnings). Returns the writers it found unsafe ({writer: reason}, selfcheck.writers_off); a selfcheck that fails
    itself leaves them all off."""
    try:
        import selfcheck
        res = selfcheck.run()
        selfcheck.save(res)
        text, kind = selfcheck.summary(res)            # one (text, kind); text None when all is fine
        if text:
            (log.error if kind == 'bad' else log.warning)('selfcheck: %s', text)
        else:
            log.info('selfcheck: all fine')
        return res.get('off') or {}
    except Exception:
        log.exception('selfcheck failed')
        import selfcheck
        return {k: 'the selfcheck failed (log)' for k in selfcheck.WRITERS}


def trust_update(argv=None):
    """`--trust-update` on the command line: the memory writers run even when the selfcheck would leave them off
    (survives an F5 reload: the supervisor hands its arguments on)."""
    return '--trust-update' in (sys.argv[1:] if argv is None else argv)


class ExitWatcher:
    """Ends the Tk loop on Ctrl+C or End in the game (`stop`) and on F5 in the game (`reload`: the supervisor then
    starts a fresh mod process, see supervise). Polled every 200 ms on the Tk loop, which does not see Ctrl+C unless
    Python runs now and then. Every F5 press is logged once, accepted or not (and why not)."""

    def __init__(self, root, mod=None):
        self.root = root
        self.mod = mod                   # Mod.reload_wanted: the game was updated under the mod
        self.stop = self.reload = False
        self.f5_armed = False            # F5 seen released: a fresh process ignores one still held from the last
        self.f5_seen = False             # this press was already logged
        self.update = False              # F6: the supervisor installs the downloaded update
        self.f6_was_down = True          # a press needs a release first (one held from the last process is none)
        self.warned = False

    def request_stop(self):
        self.stop = True

    def watch(self):
        import overlay as O
        user32 = ctypes.windll.user32
        if not self.stop and user32.GetAsyncKeyState(VK_END) & 0x8000 and O.game_is_foreground():
            log.info('End pressed in the game: quitting')
            self.stop = True
        # 0x8000: held now; 0x0001: pressed since the last check (a tap shorter than the 200 ms poll)
        f5 = user32.GetAsyncKeyState(VK_F5)
        f5_down, f5_tapped = bool(f5 & 0x8000), bool(f5 & 0x0001)
        if not f5_down and not self.f5_armed:
            self.f5_armed = True                     # seen released ...
            f5_tapped = False                        # ...and a press from before the process started is no press
        if (f5_down or f5_tapped) and not self.f5_seen:
            self.f5_seen = True
            self.on_f5(O)
        elif not f5_down and not f5_tapped:
            self.f5_seen = False
        f6_down = bool(user32.GetAsyncKeyState(VK_F6) & 0x8000)
        if f6_down and not self.f6_was_down:
            self.on_f6(O)
        self.f6_was_down = f6_down
        if not self.stop and getattr(self.mod, 'reload_wanted', False):
            self.mod.reload_wanted = False
            if os.environ.get(CHILD_ENV):
                self.reload = self.stop = True
            else:
                log.warning('the game data is outdated: start the mod again (no supervisor to reload it)')
        if self.stop:
            self.root.quit()
        else:
            self.root.after(200, self.watch)

    def on_f5(self, O):
        if self.stop:
            log.info('F5 pressed: ignored, already stopping')
        elif not self.f5_armed:
            log.info('F5 pressed: ignored, it was already held when the mod started (release it and press again)')
        elif not O.game_is_foreground():
            log.info('F5 pressed: ignored, KORRIDOR is not the active window (active: %r)', O.foreground_title())
        elif not os.environ.get(CHILD_ENV):
            if not self.warned:
                self.warned = True
                log.warning('F5 reload needs the supervisor: start the helper normally (holydiver.bat or build_helper.py)')
        else:
            log.info('F5 pressed in the game: restoring the game speed and reloading the mod from disk')
            self.reload = self.stop = True


    def on_f6(self, O):
        """F6 on the title screen with an update downloaded: quit so the supervisor installs it and starts again."""
        version = getattr(self.mod, 'update_ready', None)
        keys = getattr(self.mod, 'keys', None)
        if self.stop or not version:
            return                                   # nothing to install: F6 is the game's
        if not O.game_is_foreground():
            log.info('F6 pressed: ignored, KORRIDOR is not the active window')
        elif not getattr(keys, 'on_title', False):
            log.info('F6 pressed: ignored, the update installs from the title screen only')
        elif not os.environ.get(CHILD_ENV):
            log.warning('F6: the update needs the supervisor: start the helper normally')
        else:
            log.info('F6 pressed on the title screen: restoring the game speed and installing update %s', version)
            self.update = self.stop = True


def main():
    import faulthandler
    import traceback
    setup_logging()
    runlog.enable()                                   # logs/runs/<start>.jsonl, one file per run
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
    except Exception:
        log.exception('game data check failed')
    off = log_selfcheck()
    if off and trust_update():
        log.warning('safe mode overridden (--trust-update): %s written anyway', ', '.join(sorted(off)))
        off = {}
    try:
        import gamebuild
        fp = gamebuild.current()
        gamebuild.remember(fp)
        log.info('game: %s', gamebuild.describe(fp))
    except Exception:
        log.warning('game build check failed', exc_info=True)
    if not os.path.exists(os.path.join(C.ROOT, 'data', 'catalog.json')):
        log.error('KORRIDOR not found and no game data: start the game and run again, or put the game folder (the '
                  'one with GameAssembly.dll) into config\\game_path.txt')
        return 1
    root = tk.Tk()
    root.withdraw()                                  # no window: the root only hosts the overlay and the timers
    try:
        mod = Mod(root, off=off)
    except Exception:
        log.exception('could not start')
        return 1
    try:
        import updater
        updater.mark_healthy(_version())          # a freshly installed update started: the supervisor keeps it
    except Exception:
        logging.getLogger('update').warning('could not mark the update as started', exc_info=True)
    watcher = ExitWatcher(root, mod)
    signal.signal(signal.SIGINT, lambda *a: watcher.request_stop())
    watcher.watch()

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
        mod.keys.shutdown()                          # game speed back to stock
        log.info('installing the update' if watcher.update else 'reloading' if watcher.reload else 'stopped')
    return UPDATE_EXIT if watcher.update else RELOAD_EXIT if watcher.reload else 0


def child_command(argv=None, frozen=None, exe=None, script=None):
    """Command line that starts the mod process again: the exe itself when frozen, else python + this script."""
    argv = sys.argv[1:] if argv is None else argv
    frozen = getattr(sys, 'frozen', False) if frozen is None else frozen
    exe = exe or sys.executable
    return [exe] + list(argv) if frozen else [exe, script or os.path.abspath(__file__)] + list(argv)


def supervise():
    """The process the player starts: runs the mod as a child and starts a fresh one (re-reading every file from
    disk) whenever it exits with RELOAD_EXIT (F5 in the game). Ctrl+C reaches the child through the shared console,
    which restores the game speed and exits; the supervisor then returns its exit code."""
    import subprocess
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    # console only: the child owns logs/debug.txt (two processes rotating one file would clash); the child's own
    # 'reloading' line is in the file, these lines show the restart in the console
    slog = logging.getLogger('reload')
    slog.propagate = False
    if sys.stderr and not slog.handlers:
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(logging.Formatter(LOG_FORMAT, '%H:%M:%S'))
        slog.addHandler(h)
        slog.setLevel(logging.INFO)
    env = dict(os.environ, **{CHILD_ENV: '1'})
    n = 0
    install = True                                   # at start: an update downloaded last time is installed now
    while True:
        if install:
            install = False
            update_step(slog)
        code = subprocess.call(child_command(), env=env)
        if settle_step(slog) == 'rolled back':
            slog.info('starting the previous version again')
            continue
        if code == UPDATE_EXIT:
            install = True
            slog.info('F6: installing the update, then starting the mod again')
            continue
        if code != RELOAD_EXIT:
            slog.info('mod process ended (exit code %s)', code)
            return code
        n += 1
        slog.info('F5 reload #%d: starting the mod again from the files on disk', n)


def update_step(slog):
    """The supervisor installs a downloaded update (updater.apply) before it starts the mod process. The version is
    read from version.py on disk: after an install it is the new one."""
    try:
        import updater
        n = updater.clean_old()
        if n:
            slog.info('removed %d file(s) an earlier update replaced', n)
        version = updater.apply(_disk_version())
        if version:
            slog.info('update %s installed', version)
    except Exception:
        slog.exception('installing the update failed')


def settle_step(slog):
    """After a mod process: keep a fresh update that started, else roll it back (updater.settle)."""
    try:
        import updater
        return updater.settle()
    except Exception:
        slog.exception('checking the installed update failed')
        return None


def _disk_version():
    """The installed version: version.txt next to the exe (the frozen build carries version.py inside the exe, so
    the file is what an update changed), else tools/version.py read from disk."""
    import re
    for path in (os.path.join(C.ROOT, 'version.txt'), os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                     'version.py')):
        try:
            m = re.search(r'(\d+(?:\.\d+)+)', open(path, encoding='utf-8').read())
            if m:
                return m.group(1)
        except OSError:
            continue
    return _version()


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        selftest()
    elif os.environ.get(CHILD_ENV):
        sys.exit(main())
    else:
        sys.exit(supervise())
