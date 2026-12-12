"""Run file: one JSON line per event of a run in logs/runs/<start>.jsonl, so a run can be read without the log.

Written beside logs/debug.txt (which keeps every line as before): the decision records and their outcomes
(decisions.py), the crowd segments (crowd.py), run state lines, items gained and lost, game speed changes, the build
plan when it changes, and the version at the start and at every F5 reload. tools/run_report.py reads these files
first (one file = one run, never cut by the log's rotation).

Each line: {"t": "YYYY-MM-DD HH:MM:SS", "type": ..., ...fields}. Types: start / resume (version), end, decide (a
decisions record or outcome, as logged), crowd (a crowd.py segment), boss (a boss.py fight), run (state, stage, gold, marks, hp), items
(gained, lost), speed (speed, why), plan (the panel's build plan).

An F5 reload starts a new process in the same run: logs/runs/current.json points at the open file, and a resumed
run within RESUME_GAP seconds of its last line goes on in that file. Nothing here raises: a failure is logged once
and the run file is skipped.
"""
import json
import logging
import os
import threading
import time

import paths

log = logging.getLogger('helper')

DEFAULT_DIR = os.path.join(paths.ROOT, 'logs', 'runs')
RUNS_DIR = None                       # off until enable(): build_helper.main turns it on (tests never write the real folder)
POINTER = 'current.json'
RESUME_GAP = 30 * 60                  # seconds: an F5 reload after a longer silence starts a new file
POINTER_EVERY = 10.0                  # seconds between pointer refreshes (its `updated` time)

_lock = threading.Lock()
_path = None                          # the open run file, None outside a run
_pointer_at = 0.0
_failed = set()


def _fail(what):
    if what not in _failed:
        _failed.add(what)
        log.warning('run file: %s failed', what, exc_info=True)


def _stamp(now):
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now))


def enable(runs_dir=None):
    """Turn run files on (build_helper.main), in runs_dir (default logs/runs)."""
    global RUNS_DIR
    RUNS_DIR = runs_dir or DEFAULT_DIR


def current():
    """The open run file's path, or None."""
    return _path


def _write_pointer(now, runs_dir):
    global _pointer_at
    _pointer_at = now
    with open(os.path.join(runs_dir, POINTER), 'w', encoding='utf-8') as f:
        json.dump(dict(path=os.path.basename(_path), updated=now), f)


def start(resumed, version, now=None, runs_dir=None, game=None, target=None):
    """A run started (resumed: attached or reloaded in the middle of one). A resumed run goes on in the file the
    pointer names when its last line is recent; otherwise a new file. Writes a start / resume line, with `game`, the
    game build's id (gamebuild.py), when known, and `target`, the build the advice coaches (target.py)."""
    global _path
    now = time.time() if now is None else now
    runs_dir = runs_dir or RUNS_DIR
    if not runs_dir:
        return None                                 # not enabled (tests, tools)
    with _lock:
        try:
            os.makedirs(runs_dir, exist_ok=True)
            path = None
            if resumed:
                try:
                    with open(os.path.join(runs_dir, POINTER), encoding='utf-8') as f:
                        ptr = json.load(f)
                    cand = os.path.join(runs_dir, ptr['path'])
                    if now - float(ptr['updated']) <= RESUME_GAP and os.path.exists(cand):
                        path = cand
                except (OSError, ValueError, KeyError, TypeError):
                    path = None                     # no pointer (first run, or the last one ended): a new file
            if path is None:
                path = os.path.join(runs_dir, time.strftime('%Y-%m-%d_%H%M%S', time.localtime(now)) + '.jsonl')
            _path = path
            _write_pointer(now, runs_dir)
            log.debug('run file: %s (%s)', path, 'resumed' if resumed else 'new')
        except Exception:
            _fail('start')
            _path = None
            return None
    write('resume' if resumed else 'start', version=version, now=now, **({'game': game} if game else {}),
          **({'target': target} if target else {}))
    return _path


def end(now=None, runs_dir=None):
    """The run is over: an end line, and the pointer goes (a later resume starts a new file)."""
    global _path
    write('end', now=now)
    with _lock:
        _path = None
        if not (runs_dir or RUNS_DIR):
            return
        try:
            p = os.path.join(runs_dir or RUNS_DIR, POINTER)
            if os.path.exists(p):
                os.remove(p)
        except Exception:
            _fail('end')


def write(type_, data=None, now=None, **fields):
    """Append one line to the open run file (nothing outside a run): data (a dict, e.g. a decision record) and the
    keyword fields, after `t` and `type`."""
    now = time.time() if now is None else now
    with _lock:
        if _path is None:
            return
        try:
            rec = dict(t=_stamp(now), type=type_)
            rec.update(data or {})
            rec.update(fields)
            rec['t'], rec['type'] = _stamp(now), type_
            with open(_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=True, separators=(',', ':')) + '\n')
            if now - _pointer_at >= POINTER_EVERY:
                _write_pointer(now, os.path.dirname(_path))
        except Exception:
            _fail('write')


def reset():
    """Forget the open file (tests)."""
    global _path, _pointer_at
    with _lock:
        _path, _pointer_at = None, 0.0
        _failed.clear()
