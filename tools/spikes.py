"""Power spikes: when a rune or trinket you gained made you clear a stage much faster.

Reads a run file's records (run_report.load_run_file): the crowd sampler's segments (crowd.py: per segment the damage
dealt, kills and enemies that walked past, in game seconds) and the events (items gained, speed changes, the
evaluator's `eval` records from 0.9053). For each gain (gems and Rosaries left out; gains with no combat segment
between them are one), the median damage dealt per second of up to WINDOW segments before it is compared with the
same after it, in the same stage only (enemy HP grows with the stage). A segment that spans the gain counts on neither
side. A jump of SPIKE or more is a spike, a fall to DIP or less a dip. `model` is what the advisor expected: its holy +
shots per second after the gain over before (None without eval records).

Dealt per second only measures power while enemies get away. When next to none walk past on either side (BOUND_PASSED)
you killed what arrived, and dealt/s follows the level's arrivals instead (run 3 of Dec 9: Burst read +140% against a
model of +6% while the arrivals doubled): such a gain is 'bound', no reading. A change in dealt/s that the arrived HP
per second made too (SPIKE / DIP the same way) is 'arrivals'. Each row also carries the arrived HP per second and the
share of it dealt (dealt / arrived HP over the window), which the arrivals do not move.

Reuse: power_changes(records, events) gives the rows, render(rows) the table; run_report prints it in --summary
(spikes and dips) and --spikes (every gain)."""
import datetime as _dt
import statistics

WINDOW = 3                     # segments on each side
SPIKE, DIP = 1.3, 0.77         # after / before
BOUND_PASSED = 0.05            # walked past at most this share on both sides: you killed what arrived (no reading)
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
    """dict(dealt, kills, arrived: medians per second; passed: share walked past; share: dealt / arrived HP) of the
    segments, every value None without segments."""
    if not segs:
        return dict.fromkeys(('dealt', 'kills', 'arrived', 'passed', 'share'))
    k, p = sum(s['flow']['killed'] for s in segs), sum(s['flow']['passed'] for s in segs)
    hp = sum(s['flow'].get('arrived_hp') or 0 for s in segs)
    return dict(dealt=statistics.median(s['flow']['dealt'] / s['secs'] for s in segs),
                kills=statistics.median(s['flow']['killed'] / s['secs'] for s in segs),
                arrived=statistics.median((s['flow'].get('arrived_hp') or 0) / s['secs'] for s in segs),
                passed=p / (k + p) if k + p else None,
                share=sum(s['flow']['dealt'] for s in segs) / hp if hp else None)


def reading(ratio, b, a):
    """'spike', 'dip', 'bound' (nobody got away: dealt/s follows the arrivals), 'arrivals' (the arrived HP moved the
    same way) or None (no change, or nothing to compare)."""
    if ratio is None:
        return None
    if b['passed'] is not None and a['passed'] is not None and max(b['passed'], a['passed']) <= BOUND_PASSED:
        return 'bound'
    kind = 'spike' if ratio >= SPIKE else 'dip' if ratio <= DIP else None
    flow = a['arrived'] / b['arrived'] if kind and b['arrived'] and a['arrived'] is not None else None
    if flow is not None and (flow >= SPIKE if kind == 'spike' else flow <= DIP):
        return 'arrivals'
    return kind


def power_changes(records, events, window=WINDOW):
    """[dict(t, names, stage (from 1), before, after, ratio, kills_before, kills_after, passed_before, passed_after,
    arrived_before, arrived_after, share_before, share_after, model, kind = reading())] for every rune or trinket gain
    of the run (see the module doc)."""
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
        rb, ra = _rates(before), _rates(after)
        ratio = ra['dealt'] / rb['dealt'] if ra['dealt'] is not None and rb['dealt'] else None
        model = None
        if evals:
            until = after[0]['_end'] if after else c['last'] + _dt.timedelta(seconds=10)
            pre = [v for t, v in evals if t < c['first']]     # an eval in the gain's own second already holds it
            post = [v for t, v in evals if c['last'] <= t <= until]
            if pre and post and pre[-1] > 0:
                model = post[-1] / pre[-1]
        out.append(dict(t=c['t'], names=c['names'], stage=None if stage is None else stage + 1,
                        before=rb['dealt'], after=ra['dealt'], ratio=ratio, kills_before=rb['kills'],
                        kills_after=ra['kills'], passed_before=rb['passed'], passed_after=ra['passed'],
                        arrived_before=rb['arrived'], arrived_after=ra['arrived'], share_before=rb['share'],
                        share_after=ra['share'], model=model, kind=reading(ratio, rb, ra)))
    return out


READINGS = {'spike': 'spike', 'dip': 'dip', 'bound': 'supply-bound: no reading',
            'arrivals': 'follows the arrivals'}


def render(rows):
    """Markdown table lines of power_changes rows ([] for none)."""
    if not rows:
        return []

    def num(v, fmt):
        return 'n/a' if v is None else fmt % v

    def pct(v):
        return num(None if v is None else 100 * v, '%.0f%%')
    lines = ['| time | stage | gained | dealt/s before -> after | arrived HP/s | dealt / arrived | kills/s | walked past '
             '| model | reading |',
             '|---|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        change = ' (%+.0f%%)' % (100 * (r['ratio'] - 1)) if r['ratio'] is not None else ''
        model = 'n/a' if r['model'] is None else '%+.0f%%' % (100 * (r['model'] - 1))
        lines.append('| %s | %s | %s | %s -> %s%s | %s -> %s | %s -> %s | %s -> %s | %s -> %s | %s | %s |' % (
            (r['t'] or '')[11:], num(r['stage'], '%d'), ', '.join(r['names']),
            num(r['before'], '%.0f'), num(r['after'], '%.0f'), change,
            num(r.get('arrived_before'), '%.0f'), num(r.get('arrived_after'), '%.0f'),
            pct(r.get('share_before')), pct(r.get('share_after')),
            num(r['kills_before'], '%.1f'), num(r['kills_after'], '%.1f'),
            pct(r['passed_before']), pct(r['passed_after']), model, READINGS.get(r['kind'], '')))
    return lines
