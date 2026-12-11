"""Decision log: one structured `decide` line in the normal log for every recommendation the mod makes
(gate rune, permanent rune, favor, ban, shop buy), tagged with the run it belongs to, so a run can be replayed from
logs/debug.txt with tools/run_report.py. Format: `decide {json}` (area `decide`), one line per record.

A record is written once per encounter (`key` names the encounter, never the player's progress on it), and the
player's follow-up (took X, favored Y) is a second line `{"seq": N, "outcome": ...}`."""
import json
import logging
import math

import runlog

log = logging.getLogger('decide')

ENCOUNTER_KINDS = ('gate', 'rune_pick', 'shop')   # decisions an item gain can resolve

_run = None            # current run id, None outside a run
_runs = 0              # runs started so far
_seq = 0               # records written so far (process-wide)
_last_key = {}         # kind -> key of the last record of that kind
_open = {}             # seq -> payload of records without an outcome
_pool = None           # (banned, favored) as last seen


def reset():
    """Forget everything (tests)."""
    global _run, _runs, _seq, _pool
    _run, _runs, _seq, _pool = None, 0, 0, None
    _last_key.clear()
    _open.clear()


def start_run():
    """A run started: new id, de-duplication and open decisions forgotten."""
    global _run, _runs
    _runs += 1
    _run = _runs
    _last_key.clear()
    _open.clear()
    return _run


def end_run():
    """The run is over: later decisions carry no run id."""
    global _run
    _run = None
    _last_key.clear()
    _open.clear()


def current_run():
    return _run


def clean(v):
    """JSON-safe copy: non-finite floats become None, unknown objects become their str()."""
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set, frozenset)):
        return [clean(x) for x in v]
    if v is None or isinstance(v, (bool, int, str)):
        return v
    return str(v)


def emit(payload):
    log.debug('decide %s', json.dumps(payload, ensure_ascii=True, separators=(',', ':')))
    runlog.write('decide', payload)                  # the run file too (runlog.py)


def record(kind, key, **fields):
    """Log one decision of `kind` and return its seq; None (nothing logged) when the last record of this kind had
    the same `key` (the same encounter, seen again)."""
    global _seq
    if kind in _last_key and _last_key[kind] == key:
        return None
    _last_key[kind] = key
    if kind in ENCOUNTER_KINDS:                       # a new gate / shelf / rune choice: the old one is over
        for old, p in list(_open.items()):
            if p['kind'] == kind:
                outcome(old, 'none taken before the next %s' % kind.replace('_', ' '))
    _seq += 1
    payload = clean(dict(seq=_seq, run=_run, kind=kind, **fields))
    _open[_seq] = payload
    emit(payload)
    return _seq


def outcome(seq, what):
    """Log what the player did about decision `seq` (once; later calls are ignored)."""
    if _open.pop(seq, None) is not None:
        emit({'seq': seq, 'outcome': what})


def open_decisions(kind=None):
    """Decisions of the current run that have no outcome yet (copies of what was logged)."""
    return [dict(p) for p in _open.values() if kind is None or p['kind'] == kind]


def note_gains(gained, name_of):
    """Items just gained ({item id: count}): resolve the open gate, rune pick and shop decisions that offered one of
    them with 'took <name>' (a shop buy the mod did not advise says what it advised). Each gained item resolves at
    most one decision, the newest that offered it; gains that match nothing leave every decision open."""
    left = set(gained)
    for seq in sorted(_open, reverse=True):
        p = _open[seq]
        if p['kind'] not in ENCOUNTER_KINDS:
            continue
        offered = [o.get('id') for o in p.get('options') or [] if isinstance(o, dict)] + list(p.get('buys') or [])
        hit = next((i for i in gained if i in left and i in offered), None)
        if hit is None:
            continue
        left.discard(hit)
        what = 'took %s' % name_of(hit)
        if p['kind'] == 'shop' and hit not in (p.get('buys') or []):
            what += ' (advised %s)' % (', '.join(name_of(i) for i in p['buys']) or 'nothing')
        outcome(seq, what)


def option(row, **extra):
    """One offered option of a decision record, from an advice row: id, name, value, why, before, after, single,
    horizon ('run' when the row was judged over the stages ahead, advice.run_gain / judge 'kept', else 'now'),
    stages (the stages a 'run' row averaged), plus `extra` (a shop row's price, currency, buy, tier)."""
    out = {k: row.get(k) for k in ('name', 'value', 'why', 'before', 'after', 'single')}
    out['horizon'] = row.get('horizon') or ('run' if row.get('stages') else 'now')
    if row.get('stages'):
        out['stages'] = list(row['stages'])
    return dict(id=row['id'], **out, **extra)


def note_pool(banned, favored):
    """The save's banned and favored rune ids, read now: a rune that newly appears resolves the open `ban` / `favor`
    decision about it. The first call only stores the baseline."""
    global _pool
    now = (set(banned), set(favored))
    last, _pool = _pool, now
    if last is None:
        return
    for seq, p in list(_open.items()):
        if p['kind'] == 'favor' and p.get('id') in now[1] - last[1]:
            outcome(seq, 'favored %s' % p['id'])
        elif p['kind'] == 'ban' and p.get('id') in now[0] - last[0]:
            outcome(seq, 'banned %s' % p['id'])
