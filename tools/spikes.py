"""Power spikes: when a rune or trinket you gained made you clear a stage much faster.

Reads a run file's records (run_report.load_run_file): the crowd sampler's segments (crowd.py: per segment the damage
dealt, kills and enemies that walked past, in game seconds) and the events (items gained, speed changes, the
evaluator's `eval` records from 0.9053). For each gain (gems and Rosaries left out; gains with no combat segment
between them are one), the median damage dealt per second of up to WINDOW segments before it is compared with the
same after it, in the same stage only (enemy HP grows with the stage). A segment that spans the gain counts on neither
side. A jump of SPIKE or more is a spike, a fall to DIP or less a dip. `model` is what the advisor expected: its holy +
shots per second after the gain over before (None without eval records).

Reuse: power_changes(records, events) gives the rows, render(rows) the table; run_report prints it in --summary
(spikes and dips) and --spikes (every gain)."""
import datetime as _dt
import statistics

WINDOW = 3                     # segments on each side
SPIKE, DIP = 1.3, 0.77         # after / before
MIN_SECS, MAX_SECS = 5.0, 60.0  # combat segments: shorter are blips (an Epiphany cut), longer had a pause in them
TS = '%Y-%m-%d %H:%M:%S'


def _time(ts):
    try:
        return _dt.datetime.strptime(ts or '', TS)
    except ValueError:
        return None


def _skip_gain(name, kind):
    if kind is not None:
        return kind not in ('rune', 'trinket')
    low = (name or '').lower()
    return low.endswith(' gem') or low == 'rosary'


def gain_events(events):
    """[(ts, [names])] of the runes and trinkets gained, in order (the record's `kinds` decide when present, from
    0.9054; older files: gems and Rosaries are left out by name)."""
    out = []
    for e in events:
        if e.get('type') != 'items' or not e.get('gained'):
            continue
        kinds = e.get('kinds') or {}
        names = [n for n in e['gained'] if not _skip_gain(n, kinds.get(n))]
        if names:
            out.append((e.get('t'), names))
    return out


def usable(r):
    """A combat segment: a real length, enemies arrived, flow measured."""
    f = r.get('flow') or {}
    return MIN_SECS <= (r.get('secs') or 0) <= MAX_SECS and (f.get('arrived') or 0) > 0 and r.get('_t')


def _speed_at(speeds, t):
    sp = 1.0
    for ts, v in speeds:
        if ts <= t:
            sp = v or 1.0
    return sp


def _rates(segs):
    if not segs:
        return None, None, None
    dealt = statistics.median(s['flow']['dealt'] / s['secs'] for s in segs)
    kills = statistics.median(s['flow']['killed'] / s['secs'] for s in segs)
    k, p = sum(s['flow']['killed'] for s in segs), sum(s['flow']['passed'] for s in segs)
    return dealt, kills, (p / (k + p) if k + p else None)


def power_changes(records, events, window=WINDOW):
    """[dict(t, names, stage (from 1), before, after, ratio, kills_before, kills_after, passed_before, passed_after,
    model, kind = 'spike' / 'dip' / None)] for every rune or trinket gain of the run (see the module doc)."""
    speeds = sorted((_time(e.get('t')), e.get('speed')) for e in events
                    if e.get('type') == 'speed' and _time(e.get('t')))
    evals = sorted((_time(e.get('t')), (e.get('holy') or 0.0) + (e.get('shots') or 0.0)) for e in events
                   if e.get('type') == 'eval' and _time(e.get('t')))
    segs = []
    for r in records:
        if usable(r):
            end = _time(r['_t'])
            if end:
                start = end - _dt.timedelta(seconds=r['secs'] / _speed_at(speeds, end))
                segs.append(dict(r, _end=end, _start=start))
    slack = _dt.timedelta(seconds=1)
    clusters = []
    for ts, names in gain_events(events):
        t = _time(ts)
        if t is None:
            continue
        if clusters and not any(clusters[-1]['last'] < s['_end'] <= t for s in segs):
            clusters[-1]['names'] += names
            clusters[-1]['last'] = t
        else:
            clusters.append(dict(t=ts, first=t, last=t, names=list(names)))
    out = []
    for c in clusters:
        after_all = [s for s in segs if s['_start'] >= c['last'] - slack]
        before_all = [s for s in segs if s['_end'] <= c['first'] + slack]
        stage = after_all[0]['stage'] if after_all else before_all[-1]['stage'] if before_all else None
        after = [s for s in after_all if s['stage'] == stage][:window]
        before = [s for s in before_all if s['stage'] == stage][-window:]
        b, kb, pb = _rates(before)
        a, ka, pa = _rates(after)
        ratio = a / b if a is not None and b else None
        model = None
        if evals:
            until = after[0]['_end'] if after else c['last'] + _dt.timedelta(seconds=10)
            pre = [v for t, v in evals if t < c['first']]     # an eval in the gain's own second already holds it
            post = [v for t, v in evals if c['last'] <= t <= until]
            if pre and post and pre[-1] > 0:
                model = post[-1] / pre[-1]
        kind = None if ratio is None else 'spike' if ratio >= SPIKE else 'dip' if ratio <= DIP else None
        out.append(dict(t=c['t'], names=c['names'], stage=None if stage is None else stage + 1, before=b, after=a,
                        ratio=ratio, kills_before=kb, kills_after=ka, passed_before=pb, passed_after=pa,
                        model=model, kind=kind))
    return out


def render(rows):
    """Markdown table lines of power_changes rows ([] for none)."""
    if not rows:
        return []

    def num(v, fmt):
        return 'n/a' if v is None else fmt % v

    def pct(v):
        return num(None if v is None else 100 * v, '%.0f%%')
    lines = ['| time | stage | gained | dealt/s before -> after | kills/s | walked past | model | |',
             '|---|---|---|---|---|---|---|---|']
    for r in rows:
        change = ' (%+.0f%%)' % (100 * (r['ratio'] - 1)) if r['ratio'] is not None else ''
        model = 'n/a' if r['model'] is None else '%+.0f%%' % (100 * (r['model'] - 1))
        lines.append('| %s | %s | %s | %s -> %s%s | %s -> %s | %s -> %s | %s | %s |' % (
            (r['t'] or '')[11:], num(r['stage'], '%d'), ', '.join(r['names']),
            num(r['before'], '%.0f'), num(r['after'], '%.0f'), change,
            num(r['kills_before'], '%.1f'), num(r['kills_after'], '%.1f'),
            pct(r['passed_before']), pct(r['passed_after']), model, r['kind'] or ''))
    return lines
