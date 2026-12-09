"""Run report: the mod's decisions in one run, out of the log, as a paste-ready timeline.

    python tools/run_report.py                the latest run
    python tools/run_report.py --list         every run in the log
    python tools/run_report.py --run 3        one run (the number --list shows)
    python tools/run_report.py --raw          also the run's `run:` and `items` lines, in time order
    python tools/run_report.py --log PATH     read this log instead (repeatable; a log someone sent you)

Reads logs/debug.txt.1 and logs/debug.txt (the helper's one log, see AGENTS.md) and uses the `decide {json}` records
written by tools/decisions.py. Run numbers count the runs in what was read, in order: the game-side run id starts
again at 1 whenever the helper restarts (F5 too)."""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crowd as CR  # noqa: E402
import paths  # noqa: E402

LINE = re.compile(r'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (\w+)\s+(\S+)\s+(.*)$')   # build_helper.LOG_FORMAT
START = re.compile(r'^decision log: run (\d+) (started|resumed)')
RAW_PREFIXES = ('run:', 'items gained:', 'items lost:', 'decision log:')


class Run:
    """One run's decisions. n: 1.. in order of appearance (0 = decisions made outside any run); game_id: the id the
    helper gave it; start_missing: its `decision log: run N started` line is not in what was read."""

    def __init__(self, n, game_id, start_i=None, start_ts=None):
        self.n, self.game_id, self.start_i, self.start_ts = n, game_id, start_i, start_ts
        self.start_missing = start_i is None and game_id is not None
        self.ended = False                 # a `started=False` run line came after it
        self.decisions = []

    @property
    def last_ts(self):
        return self.decisions[-1]['_full'] if self.decisions else self.start_ts

    @property
    def first_ts(self):
        return self.start_ts or (self.decisions[0]['_full'] if self.decisions else None)

    @property
    def stage_max(self):
        return max((d.get('stage') or 0 for d in self.decisions), default=0)


def parse_log(paths_):
    """(entries, skipped): entries are dicts i, ts, area, text and data (the parsed `decide` payload or None), in file
    order over the given files; skipped counts `decide` lines that are not valid JSON (cut off by a rotation)."""
    entries, skipped = [], 0
    for path in paths_:
        with open(path, encoding='utf-8', errors='replace') as f:
            for raw in f:
                m = LINE.match(raw.rstrip('\n'))
                if not m:
                    continue                                   # traceback lines and the like
                ts, _level, area, text = m.groups()
                data = None
                if area == 'decide' and text.startswith('decide '):
                    try:
                        data = json.loads(text[len('decide '):])
                    except ValueError:
                        skipped += 1
                        continue
                entries.append(dict(i=len(entries), ts=ts, area=area, text=text, data=data))
    return entries, skipped


def group_runs(entries):
    """[Run] in order of appearance. A `decision log: run N started` line opens a run; decisions go to the open run
    with their id (a run whose start line is missing is opened by its first decision); outcome records merge into the
    decision with their seq (seq counts from 1 again after a restart: the latest one wins)."""
    runs, cur, norun, by_seq = [], None, None, {}
    for e in entries:
        m = START.match(e['text']) if e['area'] == 'helper' else None
        if m:
            gid = int(m.group(1))
            if m.group(2) == 'resumed' and cur is not None and not cur.ended:
                cur.game_id = gid                  # an F5 reload in the middle of the run: the same run goes on
            else:
                cur = Run(0, gid, None if m.group(2) == 'resumed' else e['i'], e['ts'])
                runs.append(cur)
            by_seq.clear()
            continue
        if cur is not None and e['area'] == 'helper' and e['text'].startswith('run:') and 'started=False' in e['text']:
            cur.ended = True
            continue
        d = e['data']
        if not d:
            continue
        if 'outcome' in d:
            target = by_seq.get(d.get('seq'))
            if target is not None:
                target['outcome'] = d['outcome']
            continue
        rid = d.get('run')
        if rid is None:
            if norun is None:
                norun = Run(0, None)
                runs.append(norun)
            run = norun
        else:
            if cur is None or cur.game_id != rid:
                cur = Run(0, rid)
                runs.append(cur)
            run = cur
        d['_full'], d['_ts'], d['_i'] = e['ts'], e['ts'][11:], e['i']
        run.decisions.append(d)
        by_seq[d.get('seq')] = d
    for k, run in enumerate((r for r in runs if r.game_id is not None), 1):
        run.n = k
    return runs


def raw_for(entries, run, runs):
    """The `run:` / items lines that belong to a run: from its start (or first decision) to the line that says the run
    is over, or the next run's start."""
    first = run.start_i if run.start_i is not None else (run.decisions[0]['_i'] if run.decisions else 0)
    last = run.decisions[-1]['_i'] if run.decisions else first
    later = [r.start_i for r in runs if r.start_i is not None and r.start_i > first]
    stop = min(later) if later else len(entries)
    out = []
    for e in entries[first:stop]:
        if e['area'] != 'helper' or not e['text'].startswith(RAW_PREFIXES):
            continue
        out.append(e)
        if e['i'] > last and e['text'].startswith('run:') and 'started=False' in e['text']:
            break                                   # (in_level=False alone is the hub between stages: the run goes on)
    return out


def num(v, fmt='%.1f'):
    return 'n/a' if v is None else fmt % v


def single(o):
    """' [one target 12.30]': the old single-target value beside the crowd one (0.9038 on), '' before."""
    return ' [one target %s]' % num(o['single']) if o.get('single') is not None else ''


def options_lines(options):
    return ['- %s %s%s%s' % (o.get('name') or o.get('id'), num(o.get('value')), single(o),
                             ' (%s)' % o['why'] if o.get('why') else '')
            for o in options or []]


def render_decision(d):
    kind = d.get('kind')
    head = ['#%s %s' % (d.get('seq'), kind), d.get('_ts')]
    for label, key in (('stage', 'stage'), ('gold', 'gold'), ('build', 'build')):
        if d.get(key) is not None:
            head.append('%s %s' % (label, d[key]))
    out = ['### ' + ' | '.join(h for h in head if h)]
    ctx = [('dice', 'rerolls'), ('marks', 'marks'), ('gems', 'gems')]
    parts = ['%s %s' % (label, d[key]) for label, key in ctx if d.get(key) is not None]
    if d.get('owned'):
        parts.append('owned: ' + ', '.join(d['owned']))
    if parts:
        out.append('Context: ' + ' | '.join(parts))
    if d.get('holy_dps') is not None:
        held = ', '.join('%s %.2f' % (k, v) for k, v in (d.get('holy_parts') or {}).items() if v)
        out.append('Holy: %.2f/s%s | cooldown %s s | fervor uptime %s' % (
            d['holy_dps'], ' (%s)' % held if held else '', num(d.get('holy_cooldown')),
            num(None if d.get('holy_uptime') is None else d['holy_uptime'] * 100, '%.0f%%')))
    if kind == 'gate':
        out += options_lines(d.get('options'))
        opts = d.get('options') or []
        fb = d.get('fallback')
        if fb:
            out.append('Advised: %s (%s; fallback: %s, by %s)' % (fb.get('name') or fb.get('id'), d.get('either'),
                                                                   fb.get('why'), fb.get('rule')))
        elif opts:
            out.append('Advised: %s%s' % (opts[0].get('name') or opts[0].get('id'),
                                          ' (either is fine: %s)' % d['either'] if d.get('either') else ''))
        r = d.get('reroll')
        if r:
            out.append('Reroll: %s (dice %s; best here %s %s holy/s) %s' % (
                'yes' if r.get('advised') else 'no', r.get('dice'), r.get('best'), num(r.get('best_value'), '%+.2f'),
                r.get('why') or ''))
    elif kind == 'rune_pick':
        out += options_lines(d.get('options'))
        out.append('Advised: %s' % d.get('advised'))
    elif kind in ('favor', 'ban'):
        out.append('%s %s (%s holy/s) %s' % (kind.capitalize(), d.get('name') or d.get('id'),
                                             num(d.get('value'), '%+.2f'), d.get('why') or ''))
        if d.get('verdict'):
            out.append('Plan for the wall: ' + ', '.join('%s %s' % (n, a) for n, a in d['verdict'].items()))
    elif kind == 'shop':
        for o in d.get('options') or []:
            out.append('- %s %s%s%s %s %s%s' % (o.get('name') or o.get('id'), num(o.get('value')), single(o),
                                               ' (%s)' % o['why'] if o.get('why') else '', num(o.get('price'), '%d'),
                                               o.get('currency') or 'gold', ' | buy' if o.get('buy') else ''))
        names = {o.get('id'): o.get('name') or o.get('id') for o in d.get('options') or []}
        out.append('Buy: ' + (', '.join(names.get(i, i) for i in d.get('buys') or []) or 'nothing'))
        out.append('Reroll: %s (dice %s)' % ('yes' if d.get('reroll') else 'no', d.get('dice')))
        if d.get('why'):
            out.append('Why: ' + d['why'])
    out.append('Outcome: %s' % (d.get('outcome') or 'none seen'))
    return out


def title(run):
    if run.game_id is None:
        return 'no run'
    return 'run %d' % run.n


def summary(run):
    span = '%s -> %s' % (run.first_ts or '?', (run.last_ts or '?')[11:] if run.last_ts else '?')
    return '%s | %s | %d decisions | deepest stage %d' % (title(run), span, len(run.decisions), run.stage_max)


def render(run, raw=None, skipped=0):
    """The report for one run, as markdown text."""
    out = ['# ' + summary(run)]
    if run.start_missing:
        out.append('Note: the start of this run is not in the log (rotated away, or the helper started mid-run).')
    if run.game_id is None:
        out.append('Note: these decisions were made while no run was going.')
    if skipped:
        out.append('Note: %d unreadable decision lines were skipped.' % skipped)
    out.append('')
    items = [(d['_i'], render_decision(d)) for d in run.decisions]
    items += [(e['i'], ['    | %s %s' % (e['ts'][11:], e['text'])]) for e in raw or []]
    for _, lines in sorted(items, key=lambda t: t[0]):
        out += lines + ['']
    return '\n'.join(out).rstrip() + '\n'


def crowd_for(entries, run, runs):
    """The crowd records (crowd.py) of a run: `crowd` lines made in a run, from its start (or first decision) to the
    next run's. Each carries '_model': the holy damage per second (total and parts) the last decision before it
    logged, to set beside what the segment measured."""
    def first(r):
        return r.start_i if r.start_i is not None else (r.decisions[0]['_i'] if r.decisions else None)
    lo = first(run) or 0
    later = [first(r) for r in runs if first(r) is not None and first(r) > lo]
    hi = min(later) if later else float('inf')
    out, model = [], None
    for e in entries:
        if e['area'] == 'decide' and lo <= e['i'] < hi and '"holy_dps"' in e['text']:
            try:
                d = json.loads(e['text'][len('decide '):])
                model = dict(d.get('holy_parts') or {}, total=d['holy_dps'])
            except (ValueError, KeyError):
                pass
        if e['area'] == 'crowd' and e['text'].startswith('crowd ') and lo <= e['i'] < hi:
            try:
                d = json.loads(e['text'][len('crowd '):])
            except ValueError:
                continue
            if d.get('run') is not None:              # an F5 reload gives the same run a new id: the window decides
                out.append(dict(d, _model=model))
    return out


def render_crowd(run, records):
    """Per stage: the mean (and peak) enemies each holy effect would reach, their HP, and where enemies stand across
    the track (the lanes). What to paste for the crowd measurements."""
    out = ['# Crowd: ' + summary(run)]
    if not records:
        out.append('No crowd records in this run (it needs version 0.9033 or later, and level combat).')
        return '\n'.join(out) + '\n'
    models = model_means(records)
    for stage, s in sorted(CR.summary(records).items(), key=lambda t: (t[0] is None, t[0] or 0)):
        out.append('')
        out.append('## Stage %s: %d samples over %d segments' % (stage, s['samples'], s['segments']))
        out.append('  '.join('%s %.2f (peak %d)' % (k, s['mean'][k], s['peak'][k]) for k in CR.COUNTS
                             if s['mean'][k] is not None))
        out.append('HP ahead: mean %s, max HP mean %s' % (num(s['hp'], '%.0f'), num(s['maxhp'], '%.0f')))
        out.append('Deaths near you per second: %s (over %.0f s) | bloodlust: %.2f stacks on average, on %.0f%% of '
                   'the time' % (', '.join('within %s %.2f' % (k, v) for k, v in sorted(s['death_rate'].items(),
                                                                                         key=lambda t: float(t[0])))
                                 or 'n/a', s['secs'], s['bl'], 100 * s['bl_on']))
        if s.get('dots'):
            d = s['dots']
            out.append('Stacks on the enemies: ' + ' | '.join(
                '%s: %.1f enemies, %.1f stacks, about %.0f damage/s' % (k.title(), d[k + '_on'], d[k + '_stacks'],
                                                                       d[k + '_dps']) for k in CR.DOT_TICK))
            if all(d.get(k + '_behind') is not None for k in CR.DOT_TICK) and s['mean']['behind'] is not None:
                out.append('Burning where: ' + ' | '.join(
                    '%s: %.1f behind you, %.1f past 30 ahead, farthest %.1f ahead' % (
                        k.title(), d[k + '_behind'], d[k + '_past30'], d[k + '_far'])
                    for k in CR.DOT_TICK if d[k + '_on'] > 0) + ' (enemies: %.1f behind, %.1f past 30)' % (
                    s['mean']['behind'], s['mean']['past30']))
        f = s.get('flow')
        if f:
            out.append('Flow: %.2f enemies/s arrive with %.0f HP/s; %.2f/s killed, %.2f/s walk past; damage dealt %.0f/s '
                       '(%.0f%% of what arrives)' % (f['arrive_rate'], f['supply'], f['kill_rate'], f['pass_rate'],
                                                     f['dealt'], 100.0 * f['dealt'] / f['supply'] if f['supply'] else 0))
        m = models.get(stage)
        if m:
            out.append('Model (the last decision before each segment, by time): holy %.0f/s' % m['total'] + ''.join(
                ', %s %.0f' % (k, m[k]) for k in sorted(m) if k != 'total' and m[k] > 0))
        gems = sorted(set(s['pseen']) | set(s['pkilled']))
        out.append('Priests (killed / seen): ' + (', '.join('%s %d / %d' % (g.replace('gem_', ''), s['pkilled'][g],
                                                                          s['pseen'][g]) for g in gems) or 'none'))
        total = sum(s['xs'].values()) or 1
        out.append('Enemies across the track (x: share): ' + ', '.join(
            '%g: %.0f%%' % (x, 100.0 * n / total) for x, n in sorted(s['xs'].items()) if n / total >= 0.01))
    return '\n'.join(out) + '\n'


def model_means(records):
    """{stage: {part: mean}}: the holy damage per second the decisions logged ('_model', see crowd_for), weighted
    by each segment's seconds; stages without one are left out."""
    sums, secs = {}, {}
    for r in records:
        m, w = r.get('_model'), r.get('secs') or 0.0
        if not m or w <= 0:
            continue
        acc = sums.setdefault(r.get('stage'), {})
        for k, v in m.items():
            acc[k] = acc.get(k, 0.0) + (v or 0.0) * w
        secs[r.get('stage')] = secs.get(r.get('stage'), 0.0) + w
    return {st: {k: v / secs[st] for k, v in acc.items()} for st, acc in sums.items()}


def default_logs():
    base = os.path.join(paths.ROOT, 'logs')
    return [p for p in (os.path.join(base, 'debug.txt.1'), os.path.join(base, 'debug.txt')) if os.path.exists(p)]


def main(argv=None):
    ap = argparse.ArgumentParser(description="The mod's decisions in one run, out of the log.")
    ap.add_argument('--list', action='store_true', help='list the runs in the log')
    ap.add_argument('--run', type=int, help='the run number --list shows (default: the latest)')
    ap.add_argument('--raw', action='store_true', help="also the run's `run:` and items lines")
    ap.add_argument('--crowd', action='store_true', help='the crowd measurements of the run, per stage')
    ap.add_argument('--log', action='append', metavar='PATH', help='a log file to read (repeatable)')
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors='replace')               # item names the console code page cannot show
    except (AttributeError, ValueError):
        pass
    logs = args.log or default_logs()
    if not logs:
        print('no log found in %s' % os.path.join(paths.ROOT, 'logs'), file=sys.stderr)
        return 1
    missing = [p for p in logs if not os.path.exists(p)]
    if missing:
        print('no log file: %s' % ', '.join(missing), file=sys.stderr)
        return 1
    entries, skipped = parse_log(logs)
    runs = [r for r in group_runs(entries) if r.decisions]
    if not runs:
        print('no decisions in %s (play a run with this version of the mod first)' % ', '.join(logs), file=sys.stderr)
        return 1
    if args.list:
        for r in runs:
            print(summary(r) + (' | start not in the log' if r.start_missing else ''))
        return 0
    if args.run is not None:
        picked = next((r for r in runs if r.n == args.run), None)
        if picked is None:
            print('no run %d (have %s)' % (args.run, ', '.join(str(r.n) for r in runs)), file=sys.stderr)
            return 1
    else:
        numbered = [r for r in runs if r.game_id is not None]
        picked = (numbered or runs)[-1]
    if args.crowd:
        sys.stdout.write(render_crowd(picked, crowd_for(entries, picked, runs)))
        return 0
    sys.stdout.write(render(picked, raw_for(entries, picked, runs) if args.raw else None, skipped))
    return 0


if __name__ == '__main__':
    sys.exit(main())
