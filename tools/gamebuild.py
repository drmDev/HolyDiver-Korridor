"""The game build the mod runs against, read from the game's files (never from memory):

    fingerprint(game_dir)   GameAssembly.dll's SHA-1 (its `id` is the first 10 hex digits), its size and time, the Unity
                            version (KORRIDOR_Data/globalgamemanagers' header) and Steam's build id and update time
                            (steamapps/appmanifest_3739580.acf), when the game is a Steam install
    current()               the fingerprint of the installed game, made once per process (None without a game folder)
    remember(fp)            adds a build never seen before to data/game_builds.json (first_seen); returns the list
    label(game, start)      a run's build for the reports: the id its start / resume line recorded, else the last
                            remembered build installed before it started ('earlier' before the first one)

update_data.outdated() compares the fingerprint with data/game_build.json (the build the data was made from), so a
patch that keeps the DLL's size is still seen. The SHA-1 is recomputed only when the DLL's size or time changed.
UNITY_CHECKED is the Unity version the native offsets (unitynative.py, heapscan.py, esp_scene.CAM_FOV_OFF) and the
Time.timeScale finder were checked on; selfcheck turns the game speed off on another one (safe mode).
"""
import hashlib
import json
import logging
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402

log = logging.getLogger('helper')

STEAM_APP = 3739580
UNITY_CHECKED = '6000.2'                 # major.minor the native offsets were read on (2026-12)
DATA_BUILD = os.path.join(ROOT, 'data', 'game_build.json')       # the build data/ was made from
BUILDS = os.path.join(ROOT, 'data', 'game_builds.json')           # every build seen, oldest first
UNITY_RE = re.compile(rb'(\d{4,}\.\d+\.\d+[abfp]\d+)')
_current = {}


def unity_version(game_dir):
    """'6000.2.14f1' from the header of KORRIDOR_Data/globalgamemanagers, or None."""
    try:
        with open(os.path.join(game_dir, 'KORRIDOR_Data', 'globalgamemanagers'), 'rb') as f:
            m = UNITY_RE.search(f.read(256))
        return m.group(1).decode() if m else None
    except OSError:
        return None


def unity_branch(version):
    """'6000.2' of '6000.2.14f1' (the offsets change between branches, not between patch releases)."""
    return '.'.join((version or '').split('.')[:2]) or None


def steam_manifest(game_dir, app=STEAM_APP):
    """{'build': '27319837', 'updated': 1797006140} from the Steam library that holds the game, or {}."""
    d = os.path.abspath(game_dir)
    for _ in range(5):
        d = os.path.dirname(d)
        if os.path.basename(d).lower() == 'steamapps':
            try:
                with open(os.path.join(d, 'appmanifest_%d.acf' % app), encoding='utf-8', errors='ignore') as f:
                    text = f.read()
            except OSError:
                return {}
            build = re.search(r'"buildid"\s+"(\d+)"', text)
            upd = re.search(r'"LastUpdated"\s+"(\d+)"', text)
            return dict(build=build.group(1) if build else None, updated=int(upd.group(1)) if upd else None)
    return {}


def _stored(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def dll_hash(path, known=None):
    """SHA-1 of the DLL; `known` (a stored fingerprint) is reused while the size and the time are the same."""
    st = os.stat(path)
    if known and known.get('dll_size') == st.st_size and known.get('dll_mtime') == int(st.st_mtime):
        return known['dll_sha1']
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def fingerprint(game_dir):
    """The build in game_dir (see the module doc), or None when it has no GameAssembly.dll."""
    dll = os.path.join(game_dir or '', 'GameAssembly.dll')
    if not game_dir or not os.path.exists(dll):
        return None
    st = os.stat(dll)
    sha = dll_hash(dll, _stored(DATA_BUILD))
    steam = steam_manifest(game_dir)
    return dict(id=sha[:10], dll_sha1=sha, dll_size=st.st_size, dll_mtime=int(st.st_mtime),
                unity=unity_version(game_dir), steam_build=steam.get('build'), steam_updated=steam.get('updated'))


def current(fresh=False):
    """The installed game's fingerprint (once per process; fresh=True reads the files again)."""
    if fresh or 'fp' not in _current:
        try:
            import gamepath
            _current['fp'] = fingerprint(gamepath.find())
        except Exception:
            log.warning('game build fingerprint failed', exc_info=True)
            _current['fp'] = None
    return _current['fp']


def describe(fp):
    """'build 27319837 (c8ad38b273), Unity 6000.2.14f1' for the log."""
    if not fp:
        return 'game build unknown'
    steam = 'build %s (%s)' % (fp['steam_build'], fp['id']) if fp.get('steam_build') else 'build %s' % fp['id']
    return '%s, Unity %s' % (steam, fp.get('unity') or '?')


def remember(fp, path=None, now=None):
    """Add fp to the builds seen (data/game_builds.json) unless it is there; returns the list, oldest first."""
    path = path or BUILDS
    builds = _stored(path) or []
    if fp and not any(b.get('id') == fp['id'] for b in builds):
        builds.append(dict(id=fp['id'], steam_build=fp.get('steam_build'), steam_updated=fp.get('steam_updated'),
                           unity=fp.get('unity'), first_seen=int(time.time() if now is None else now)))
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(builds, f, indent=1)
            log.info('new game build: %s', describe(fp))
        except OSError:
            log.warning('could not write %s', path, exc_info=True)
    return builds


def save_data_build(fp):
    """The build data/ was just made from (update_data.rebuild)."""
    with open(DATA_BUILD, 'w', encoding='utf-8') as f:
        json.dump(fp, f, indent=1)


def data_build():
    return _stored(DATA_BUILD)


def of_run(run, builds=None):
    """label() of a run_report Run: the last build its start / resume lines recorded (run.games), at its start."""
    games = [g for g in getattr(run, 'games', None) or [] if g]
    return label(games[-1] if games else None, getattr(run, 'start_ts', None), builds)


def label(game, start_ts, builds=None):
    """A run's build for the reports: the id it recorded; without one (run files before 0.9159) the last remembered
    build installed before it started (Steam's update time, else when the mod first saw it), or 'earlier' when it
    started before the first one, 'unknown' without a time or a remembered build."""
    if game:
        return game
    if builds is None:
        builds = _stored(BUILDS) or remember(current())      # the reports may run before the mod ever started
    if not builds or start_ts is None:
        return 'unknown'
    try:
        ts = start_ts if isinstance(start_ts, (int, float)) else time.mktime(time.strptime(start_ts[:19],
                                                                                           '%Y-%m-%d %H:%M:%S'))
    except (TypeError, ValueError):
        return 'unknown'
    out = 'earlier'
    for b in builds:
        at = b.get('steam_updated') or b.get('first_seen')
        if at and at <= ts:
            out = b['id']
    return out
