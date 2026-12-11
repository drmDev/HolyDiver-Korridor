"""Run files as pandas tables: one DataFrame per kind of record, for ad-hoc questions across every run.

    python tools/runframes.py                  the shape of every table and the first rows of each
    python tools/runframes.py --csv DIR        also write each table to DIR/<name>.csv (for a spreadsheet)

    import runframes as RF
    t = RF.load()                              dict of DataFrames (runs read from logs/runs/*.jsonl)
    t['segments'].groupby(['run', 'stage_no'])['flow.holy_dealt'].sum()

Tables (one row each, keys in brackets):
    runs       [run]                  file, start, end, versions, decisions, boss fights, deepest stage
    segments   [run, stage_no, segment]  every crowd segment: scalars, and the nested dicts flattened with dots
               (mean.*, peak.*, flow.*, dots.*, deaths.*, types.*, type_kills.*), `model` = the holy dps the
               advisor had (`model_parts.*` = its parts); `t` the time it was logged
    decisions  [run, seq]             one row per decision (gate, reroll, shop, wall, gems ...): the scalars, the
               holy parts as holy_<part>, `outcome` as the text it was given (when it has one)
    options    [run, seq, option]     the options of each decision: id, name, value, why, before, after, single
    gains      [run, t, name]         items gained (+1) and lost (-1), with their kind (rune, trinket, gem ...)
    bosses     [run, boss]            one row per boss fight: the scalars, by_type.<id>.* flattened, the boss names
    speed      [run, t]               game speed changes: speed and why ('+', '-', 'boss', 'boss over' ...)

Stages: segments and crowd records count stages from 0 inside the game data; `stage_no` is the stage number the
reports print (from 1). Run numbers are run_report's: 1.. in the order the run files were read. Everything here is
read from the run files only; a run file the reader cannot parse is skipped the same way run_report skips it.

pandas is optional: not in requirements.txt, and the tool is the only thing that imports it. Install with
`python -m pip install pandas`.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd  # noqa: E402
import run_report as RR  # noqa: E402
import paths  # noqa: E402

DEFAULT_DIR = os.path.join(paths.ROOT, 'logs', 'runs')
NESTED = ('mean', 'peak', 'flow', 'dots', 'deaths', 'types', 'type_kills', 'priests', 'xs', 'px')


def _flat(d, prefix):
    """{'a': {'x': 1}, 'b': 2} -> {'prefix.a.x': 1, 'prefix.b': 2}: one level of nesting; lists stay as they are."""
    out = {}
    for k, v in (d or {}).items():
        if isinstance(v, dict):
            for k2, v2 in v.items():
                out['%s.%s.%s' % (prefix, k, k2)] = v2
        else:
            out['%s.%s' % (prefix, k)] = v
    return out


def _scalars(r, skip=()):
    return {k: v for k, v in r.items() if k not in skip and not isinstance(v, (list, dict))}


def _segment_row(run, r):
    row = _scalars(r, skip=('t', 'type', 'run', 'stage', 'segment') + NESTED + ('_model', '_t'))
    row.update(run=run, stage=r.get('stage'), stage_no=(r.get('stage') or 0) + 1, segment=r.get('segment'),
               t=r.get('_t') or r.get('t'))
    for key in NESTED:
        if isinstance(r.get(key), dict):
            row.update(_flat(r[key], key))
    model = r.get('_model') or {}
    row['model'] = model.get('total')
    row.update({'model_parts.' + k: v for k, v in model.items() if k != 'total'})
    return row


def _decision_rows(run, decisions):
    rows, options = [], []
    for d in decisions:
        key = dict(run=run, seq=d.get('seq'))
        row = _scalars(d, skip=('_full', '_ts', '_i', 'run', 'seq', 'owned', 'outcome'))
        row.update(key, t=d.get('_full'), owned=len(d.get('owned') or []),
                   outcome=json.dumps(d['outcome'], default=str) if 'outcome' in d else None)
        for part, v in (d.get('holy_parts') or {}).items():
            row['holy_' + part] = v
        rows.append(row)
        for o in d.get('options') or []:
            options.append(dict(key, option=o.get('id'), **{k: v for k, v in o.items() if k != 'id'}))
    return rows, options


def _boss_row(run, e):
    row = _scalars(e, skip=('t', 'type', 'run', 'bosses', 'by_type', 'curve', 'model', 'others', 'taken',
                            'scenery', 'jumps', 'deaths', 'death_causes', 'lanes'))
    row.update(run=run, t=e.get('t'), boss=len(e.get('bosses') or []),
               boss_names=', '.join(b.get('name', '?') for b in e.get('bosses') or []))
    row.update(_flat(e.get('by_type'), 'by_type'))
    row.update(_flat(e.get('model'), 'model'))
    return row


def load(runs_dir=None):
    """Every run file in runs_dir (default logs/runs) as the tables of the module docstring."""
    runs_rows, seg, dec, opt, gains, bosses, speed = [], [], [], [], [], [], []
    for path in RR.run_files(runs_dir or DEFAULT_DIR):
        run, records, events = RR.load_run_file(path, len(runs_rows) + 1)
        if not run.decisions:
            continue
        n = run.n
        boss_events = [e for e in events if e.get('type') == 'boss']
        stages = [e['stage'] for e in events if e.get('type') == 'run' and isinstance(e.get('stage'), int)]
        runs_rows.append(dict(run=n, file=os.path.basename(path), start=run.start_ts, end=run.end_ts,
                              versions=', '.join(str(v) for _, _, v in run.versions),
                              decisions=len(run.decisions), boss_fights=len(boss_events),
                              deepest_stage=max(stages) if stages else None))
        seg.extend(_segment_row(n, r) for r in records)
        rows, options = _decision_rows(n, run.decisions)
        dec.extend(rows)
        opt.extend(options)
        for e in events:
            typ = e.get('type')
            if typ == 'items':
                kinds = e.get('kinds') or {}
                for sign, field in ((1, 'gained'), (-1, 'lost')):
                    for name, count in (e.get(field) or {}).items():
                        gains.append(dict(run=n, t=e.get('t'), name=name, kind=kinds.get(name), change=sign * count))
            elif typ == 'speed':
                speed.append(dict(run=n, t=e.get('t'), speed=e.get('speed'), why=e.get('why')))
        bosses.extend(_boss_row(n, e) for e in boss_events)
    tables = dict(runs=runs_rows, segments=seg, decisions=dec, options=opt, gains=gains, bosses=bosses, speed=speed)
    return {k: pd.DataFrame(v) for k, v in tables.items()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--dir', default=DEFAULT_DIR, help='the run files folder (default logs/runs)')
    ap.add_argument('--csv', metavar='DIR', help='also write every table to DIR/<name>.csv')
    args = ap.parse_args(argv)
    tables = load(args.dir)
    pd.set_option('display.width', 200)
    pd.set_option('display.max_columns', 12)
    for name, df in tables.items():
        print('%s: %d rows x %d columns' % (name, len(df), len(df.columns)))
        if len(df):
            print(df.head(3).to_string(max_colwidth=24))
        print()
    if args.csv:
        os.makedirs(args.csv, exist_ok=True)
        for name, df in tables.items():
            df.to_csv(os.path.join(args.csv, name + '.csv'), index=False)
        print('wrote %d tables to %s' % (len(tables), args.csv))
    return 0


if __name__ == '__main__':
    sys.exit(main())
