"""Run digests: each run file parsed once into a JSON cache (logs/digests/<run file>.json), read back instead of the
run file by the pooled review (pool.py, run_report --pool and --versus).

A digest holds exactly what run_report.load_run_file returns for the run (its decisions and the run's start / resume
lines, its crowd records, its events, after cut_endless), so the readers get the same structures from either source.
It is rebuilt when the run file's size or time changes, or when SCHEMA does. The run file stays the source of truth:
deleting logs/digests/ only costs a re-parse.

Reuse: load_runs_digest(runs_dir) gives the same (Run, records, events) list as run_report.load_runs, with the cache
in logs/digests (or the cache_dir given). `python tools/digest.py` writes every digest and says what it did."""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import run_report as RR  # noqa: E402
import spikes as SPK  # noqa: E402

SCHEMA = 4                      # bump when what a digest holds changes; a digest of another schema is rebuilt
# the modules whose code decides what a digest holds (a change to any of them rebuilds every digest)
DERIVED_FROM = ('run_report.py', 'digest.py', 'spikes.py', 'boss.py', 'crowd.py')
TABLES = ('decisions', 'stages', 'gains', 'bosses')


class RunView(RR.Run):
    """A run_report.Run built from a digest: the same attributes and properties (first_ts, last_ts, stage_max)."""

    def __init__(self, n, d):
        super().__init__(n, 'file', 0, d['start_ts'])
        self.path = d.get('path')
        self.versions = [tuple(v) for v in d['versions']]
        self.games = d['games']
        self.targets = d.get('targets') or []
        self.end_ts = d['end_ts']
        self.endless = d['endless']
        self.decisions = d['decisions']


def cache_path(path, cache_dir):
    return os.path.join(cache_dir, os.path.basename(path) + '.json')


def code_stamp():
    """A hash of the modules in DERIVED_FROM: a digest built by other code is rebuilt."""
    h = hashlib.sha1()
    here = os.path.dirname(os.path.abspath(__file__))
    for name in DERIVED_FROM:
        with open(os.path.join(here, name), 'rb') as f:
            h.update(f.read())
    return h.hexdigest()[:16]


def decision_rows(run):
    """One row per decision: what the advisor said (advised / reroll / the options' names, values and why), its
    context (gold, marks, dice, gems, the holy damage per second), and the outcome. Never a judgment of the player."""
    rows = []
    for d in run.decisions:
        opts = d.get('options') or []
        rr = d.get('reroll')
        fb = d.get('fallback')
        if d.get('kind') == 'gate':
            advised = (fb or (opts[0] if opts else None) or {})
            advised = advised.get('name') or advised.get('id')
        elif d.get('kind') == 'shop':
            names = {o.get('id'): o.get('name') or o.get('id') for o in opts}
            advised = ', '.join(names.get(i, i) for i in d.get('buys') or []) or 'nothing'
        elif d.get('kind') in ('favor', 'ban'):
            advised = d.get('name') or d.get('id')
        else:
            advised = d.get('advised')
        rows.append(dict(seq=d.get('seq'), t=d.get('_ts'), kind=d.get('kind'), stage=d.get('stage'),
                         gold=d.get('gold'), marks=d.get('marks'), dice=d.get('rerolls'), gems=d.get('gems'),
                         build=d.get('build'), holy_dps=d.get('holy_dps'), advised=advised,
                         reroll=(rr.get('advised') if isinstance(rr, dict) else rr),
                         options=[dict(id=o.get('id'), name=o.get('name') or o.get('id'), value=o.get('value'),
                                       why=o.get('why'), horizon=o.get('horizon')) for o in opts],
                         why=d.get('why') or (rr.get('why') if isinstance(rr, dict) else None),
                         either=d.get('either'), fallback=fb.get('rule') if isinstance(fb, dict) else None,
                         outcome=d.get('outcome')))
    return rows


def derive(run, records, events):
    """The tables --table reads: decisions, the stage rows, the rune / trinket gains and the boss fights against the
    corridor. Each is what run_report computes from the same records, stored once."""
    stages = RR.stage_rows(records)
    return dict(
        decisions=decision_rows(run),
        stages=[dict(stage=st, **row) for st, row in sorted(stages.items())],
        gains=[dict(c) for c in SPK.power_changes(records, events)],
        bosses=[dict(**{k: v for k, v in b.items() if k != 'groups'},
                     groups={g: list(v) for g, v in b['groups'].items()})
                for b in RR.boss_vs_corridor(records, events)])


def build(path, n):
    """The digest dict of one run file: what load_run_file returns, the derived tables, and the file's stamp."""
    run, records, events = RR.load_run_file(path, n)
    st = os.stat(path)
    return dict(schema=SCHEMA, code=code_stamp(), stamp=dict(size=st.st_size, mtime=st.st_mtime),
                run=dict(path=os.path.basename(path), versions=[list(v) for v in run.versions], games=run.games,
                         targets=getattr(run, 'targets', []),
                         start_ts=run.start_ts, end_ts=getattr(run, 'end_ts', None),
                         endless=getattr(run, 'endless', None), decisions=run.decisions),
                records=records, events=events, tables=derive(run, records, events))


def _fresh(d, path):
    st = os.stat(path)
    return (d.get('schema') == SCHEMA and d.get('code') == code_stamp()
            and d.get('stamp', {}).get('size') == st.st_size and d.get('stamp', {}).get('mtime') == st.st_mtime)


def load(path, n, cache_dir=None, tables=False):
    """(RunView, records, events) of a run file: from its digest when that is fresh, else built and cached. With
    tables=True, (RunView, records, events, tables) instead."""
    cache_dir = cache_dir or os.path.join(paths.ROOT, 'logs', 'digests')
    cp = cache_path(path, cache_dir)
    d = None
    if os.path.exists(cp):
        try:
            with open(cp, encoding='utf-8') as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = None
        if d is not None and not _fresh(d, path):
            d = None
    if d is None:
        d = build(path, n)
        os.makedirs(cache_dir, exist_ok=True)
        tmp = cp + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, cp)
    if tables:
        return RunView(n, d['run']), d['records'], d['events'], d['tables']
    return RunView(n, d['run']), d['records'], d['events']


def load_runs_digest(runs_dir, cache_dir=None):
    """run_report.load_runs through the digests: [(RunView, records, events)] of every run file that holds a decision,
    numbered 1.. oldest first."""
    out = []
    for p in RR.run_files(runs_dir):
        run, records, events = load(p, len(out) + 1, cache_dir)
        if run.decisions:
            out.append((run, records, events))
    return out


def tables_rows(runs_dir, name, cache_dir=None):
    """The rows of one table (TABLES) over every run file: [dict], in run order."""
    if name not in TABLES:
        raise ValueError('no table %r (have %s)' % (name, ', '.join(TABLES)))
    rows, n = [], 0
    for p in RR.run_files(runs_dir):
        run, _, _, tables = load(p, n + 1, cache_dir, tables=True)
        if not run.decisions:
            continue
        n += 1
        rows += [dict(r, run=n) for r in tables[name]]
    return rows


def main(argv=None):
    runs_dir = (argv or sys.argv[1:] or [os.path.join(paths.ROOT, 'logs', 'runs')])[0]
    made = kept = 0
    cache_dir = os.path.join(paths.ROOT, 'logs', 'digests')
    for p in RR.run_files(runs_dir):
        cp = cache_path(p, cache_dir)
        before = os.path.getmtime(cp) if os.path.exists(cp) else None
        load(p, 0, cache_dir)
        after = os.path.getmtime(cp)
        made += before != after
        kept += before == after
    print('digests: %d written, %d already current (%s)' % (made, kept, os.path.join(paths.ROOT, 'logs', 'digests')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
