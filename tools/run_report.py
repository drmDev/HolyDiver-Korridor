"""Run report: the mod's decisions in one run, out of the log, as a paste-ready timeline.

    python tools/run_report.py                the latest run
    python tools/run_report.py --list         every run in the log
    python tools/run_report.py --run 3        one run (the number --list shows)
    python tools/run_report.py --raw          also the run's `run:` and `items` lines, in time order
    python tools/run_report.py --summary      a short digest for the review: versions, a table per stage, decision
                                              counts, anomalies, and the docs/WATCH.md checks (`check:` lines)
    python tools/run_report.py --pool         every run that reached stage 6 together (pool.py): the supply by part of
                                              the stage and level, today's model re-priced over every run against the
                                              supply and the burn, and every rune / trinket gain pooled by name
    python tools/run_report.py --pool --build current   only the runs of the installed game build (or a build id)
    python tools/run_report.py --boss         the run's boss fights: against the corridor, by damage type, the checks
    python tools/run_report.py --versus       every boss fight of every run file against its stage's corridor
    python tools/run_report.py --log PATH     read this log instead (repeatable; a log someone sent you)

Reads the run files logs/runs/*.jsonl (runlog.py, from 0.9052: one file per run, F5 reloads included) when there are
any, else logs/debug.txt.1 and logs/debug.txt (the helper's one log, see AGENTS.md) with the `decide {json}` records
written by tools/decisions.py. Run numbers count the runs in what was read, in order. Stages are numbered from 1 in
every output (the crowd records count from 0 inside)."""
import argparse
import json
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boss as B  # noqa: E402
import catalog as C  # noqa: E402
import crowd as CR  # noqa: E402
import paths  # noqa: E402
import spikes as SPK  # noqa: E402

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
        end = getattr(self, 'end_ts', None)              # a run file's last line
        return end or (self.decisions[-1]['_full'] if self.decisions else self.start_ts)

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
    ctx = [('dice', 'rerolls'), ('marks', 'marks'), ('teeth', 'teeth'), ('gems', 'gems')]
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
    elif kind == 'pages':
        out.append('Seller order: ' + ', '.join('%s %s' % (o.get('mark'), o.get('name') or o.get('id'))
                                                for o in d.get('options') or []))
        out.append('Pay: %s more x %sg (gold covers %s; paid before %s)' % (d.get('pay'), d.get('price'),
                                                                         d.get('afford'), d.get('paid')))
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


def run_target(run):
    """The build the advice coached in the run (target.py): 'Survival' when any start / resume line says so, else
    'Holy' (every run before 0.9193)."""
    return 'Survival' if 'survival' in (getattr(run, 'targets', None) or ()) else 'Holy'


def summary(run, records=None, events=None):
    span = '%s -> %s' % (run.first_ts or '?', (run.last_ts or '?')[11:] if run.last_ts else '?')
    line = '%s | %s | %d decisions | deepest stage %d' % (title(run), span, len(run.decisions), run.stage_max)
    if run_target(run) != 'Holy':
        line += ' | ' + run_target(run)
    if records is not None or events is not None:
        line += ' | ' + route_text(route(records or (), events or ()))
    return line


def route(records, events):
    """(mode, {stage from 1: level index}) of a run: 'Descend' or 'Play' from the run records (SaveFile.descending:
    a Descend run starts in Toulouse, Play in Anagni; None before 0.9053) and each stage's level, the level most of
    its crowd segments were in (the run record's level can be the last level's at a stage's first frame). The mode
    sets only the first level; the catacomb doors pick the rest, so two runs compare stage by stage only where their
    levels match: the level sets the enemies' arrival rate, their mix and the boss (catalog.LEVELS)."""
    runs = [e for e in events if e.get('type') == 'run' and e.get('level') is not None]
    seen = {}
    for r in records:
        if 'segment' in r and r.get('level') is not None and isinstance(r.get('stage'), int):
            seen.setdefault(r['stage'] + 1, {}).setdefault(r['level'], 0)
            seen[r['stage'] + 1][r['level']] += 1
    levels = {st: max(c, key=c.get) for st, c in sorted(seen.items())}
    return run_mode(runs, levels), levels


SLEEP_LEVEL = C.LEVELS.index('Cluny')  # a run that starts in Cluny is the menu's Sleep (catalog.LEVELS note)


def run_mode(runs, levels):
    """'Descend' (SaveFile.descending: starts in Toulouse), 'Sleep' (not descending, stage 1 in Cluny) or 'Play'
    (starts in Anagni); None before the run records carried the level (0.9053)."""
    if not runs:
        return None
    if any(e.get('descending') for e in runs):
        return 'Descend'
    return 'Sleep' if levels.get(1) == SLEEP_LEVEL else 'Play'


# a 'room' record's class (CatacombsInteractionManager_X) as the path shows it; the base class itself (no suffix) is
# every room without its own manager (the passages and treasure rooms between the boss and the shops)
ROOM_NAMES = {'BanWall': 'Rune wall', 'LevelDoor': 'Level door', 'CatacombsInteractionManager': 'Room'}


def path_steps(records, events, decisions=()):
    """The player's path through the run: [(stage from 1, level index or None, [rooms after it])]. Each room (the
    'room' records, esp.log_room, from 0.9186) goes after the last stage that began before it; a shop is named by
    its shop decision ('Shop (rome)')."""
    starts = {}
    for r in records:
        if isinstance(r.get('stage'), int) and r.get('_t'):
            st = r['stage'] + 1
            starts[st] = min(starts.get(st, r['_t']), r['_t'])
    levels = route(records, events)[1]
    steps = {st: [] for st in sorted(set(starts) | set(levels))}
    rooms = [e for e in events if e.get('type') == 'room' and e.get('t')]
    shops = [d for d in decisions if d.get('kind') == 'shop' and d.get('shop') and d.get('_full')]
    for k, e in enumerate(rooms):
        before = [st for st, t in starts.items() if t <= e['t']]
        st = max(before) if before else min(steps, default=e.get('stage') or 1)
        name = ROOM_NAMES.get(e.get('room'), e.get('room') or '?')
        if e.get('room') == 'Shop':
            until = rooms[k + 1]['t'] if k + 1 < len(rooms) else None
            shop = next((d['shop'] for d in shops if d['_full'] >= e['t'] and (until is None or d['_full'] < until)),
                        None)
            name += ' (%s)' % shop if shop else ''
        steps.setdefault(st, []).append(name)
    return [(st, levels.get(st), steps[st]) for st in sorted(steps)]


def path_text(steps, events=()):
    """'1 Anagni -> Shop (rome), Rune wall -> 2 Cluny -> ...' (ASCII: the console's code page); None without
    'room' records (before 0.9186): the Route line already gives the levels."""
    if not steps or not any(e.get('type') == 'room' for e in events):
        return None
    out = []
    for st, lvl, rooms in steps:
        out.append('%d %s' % (st, C.level_name(lvl) or '?'))
        if rooms:
            out.append(', '.join(rooms))
    return ' -> '.join(out)


def same_stage_rows(rows, others, target='Holy'):
    """Like for like: per stage of this run, the other runs at the same stage AND level (the level sets the
    arrivals, the enemy mix and the boss; the stage the HP), never just the same stage number, and the same build
    target (run_target: the advice coached another build). rows: stage_rows of this run; others: [(run number,
    stage_rows[, build target])], 'Holy' when left out; target: this run's. Table lines: the same build's medians of
    supply and dealt per game second beside this run's, and the other build's runs here with their median dealt."""
    def med(xs):
        xs = [x for x in xs if x is not None]
        return statistics.median(xs) if xs else None
    out = ['| stage | level | other runs here | supply/s (them / this run) | dealt/s (them / this run) | this run / '
           'them | other build: runs (dealt/s) |', '|---|---|---|---|---|---|---|']
    for st, r in sorted(rows.items()):
        lvl = r.get('level')
        if lvl is None:
            out.append('| %d | not read | - | - | - | - | - |' % st)
            continue
        here = [(o[0], o[1][st], o[2] if len(o) > 2 else 'Holy') for o in others
                if st in o[1] and o[1][st].get('level') == lvl]
        peers = [(n, p) for n, p, t in here if t == target]
        apart = [(n, p, t) for n, p, t in here if t != target]
        sup, dealt = med(p['supply'] for _, p in peers), med(p['dealt'] for _, p in peers)
        ratio = '%.2f' % (r['dealt'] / dealt) if dealt and r.get('dealt') else 'n/a'
        other = ('%s: %s (dealt %s)' % ('/'.join(sorted({t for _, _, t in apart})), ', '.join(str(n) for n, _, _ in apart),
                                 num(med(p['dealt'] for _, p, _ in apart), '%.0f')) if apart else '-')
        out.append('| %d | %s | %s | %s / %s | %s / %s | %s | %s |' % (
            st, C.level_name(lvl), ', '.join(str(n) for n, _ in peers) or 'none (first time here)',
            num(sup, '%.0f'), num(r.get('supply'), '%.0f'), num(dealt, '%.0f'), num(r.get('dealt'), '%.0f'), ratio,
            other))
    return out


def held_rows(events):
    """What each held rune gave by the model, from the last `eval` record of each stage (esp_panel): its share now
    and over the run of the target's measure and, in a Survival run (from 0.9202), apart, its share of the seconds
    you last (defense) and of the damage dealt. [] when no eval record holds a rune."""
    last = {}
    for e in events:
        if e.get('type') == 'eval' and e.get('held'):
            last[e.get('stage')] = e
    if not last:
        return []
    pc = lambda v: '-' if v is None else '%+.0f%%' % (100 * v)                   # noqa: E731
    out = ['| stage | rune | share now | over the run | defense | damage |', '|---|---|---|---|---|---|']
    for st, e in sorted(last.items(), key=lambda t: t[0] or 0):
        for h in e['held']:
            out.append('| %s | %s | %s | %s | %s | %s |' % (st or '?', h.get('name'), pc(h.get('now')),
                                                          pc(h.get('run')), pc(h.get('defense')),
                                                          pc(h.get('damage'))))
    return out


def route_text(rt):
    """'Play: Anagni, Cluny, Inab, Anagni, Cluny, Sorbonne' ('?' for a stage with no level read)."""
    mode, levels = rt
    if not levels:
        return '%s: route not recorded' % (mode or 'mode unknown')
    top = max(levels)
    return '%s: %s' % (mode or 'mode unknown', ', '.join(C.level_name(levels[st]) if st in levels else '?'
                                                         for st in range(1, top + 1)))


BOSS_OF_LEVEL = ('Philip the Fair', 'Hugh of Semur', 'Simon and Amaury', 'Philip and Joan', 'Bernard of Clairvaux',
                 'Sloth')               # catalog.LEVELS order: the boss each level ends with (the boss records, 2026-12-11)


def boss_name(b, level=None):
    """The fight's boss: the biggest by max HP (a Bernard Cross or a shield is another enemy), else the level's
    (BOSS_OF_LEVEL; records before 0.9145 did not read the stage-6 Sloth)."""
    bosses = [x for x in bosses_of(b) if x.get('name')]
    if bosses:
        return max(bosses, key=lambda x: x.get('maxhp') or 0)['name']
    level = b.get('level') if level is None else level
    return BOSS_OF_LEVEL[level] if isinstance(level, int) and 0 <= level < len(BOSS_OF_LEVEL) else 'not read'


def level_of_fight(b, records):
    """The level of a boss fight: its record's level (boss.py), else the route's level for its stage."""
    if b.get('level') is not None:
        return b['level']
    return route(records, ())[1].get(b.get('stage'))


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


def obs_line(s):
    """The crowd 'obs' counts of one stage as rates (per game second of the stage's segments): Bash/Collapse hit frames,
    Bash-typed hits another type overwrote (and the HP they held), scar points and procs, and how many scar reads
    were usable (scar_unread: the counter did not read as an int). crowd.py _observe says what each count is."""
    o, secs = s['obs'], s.get('secs') or 0.0
    rate = (lambda k: o.get(k, 0) / secs) if secs > 0 else (lambda k: 0.0)
    reads = o.get('scar_read', 0) + o.get('scar_unread', 0)
    top = ', '.join('%s %d' % kv for kv in sorted(s.get('masked_to', {}).items(), key=lambda kv: -kv[1])[:3])
    return ('Bash / scar: Bash hit frames %.1f/s; Bash hits overwritten by another type %.1f/s (%.0f HP, %s); '
            'scar points %.0f/s, procs %.2f/s; scar read %s' % (
                rate('bash_hit'), rate('bash_masked'), o.get('bash_masked_hp', 0), top or 'none',
                rate('scar_points'), rate('scar_procs'),
                '%.0f%%' % (100.0 * o.get('scar_read', 0) / reads) if reads else 'n/a'))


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
        out.append('## Stage %s: %d samples over %d segments' % (stage + 1 if stage is not None else '?', s['samples'],
                                                                 s['segments']))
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
        if s.get('obs'):
            out.append(obs_line(s))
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


# ---------------------------------------------------------------- run files (runlog.py)
def run_files(runs_dir):
    """The run files in runs_dir, oldest first (their names are their start times)."""
    if not os.path.isdir(runs_dir):
        return []
    return [os.path.join(runs_dir, n) for n in sorted(os.listdir(runs_dir)) if n.endswith('.jsonl')]


def load_run_file(path, n):
    """(Run, crowd records, events) of one run file. Decisions get their outcomes by seq (seq counts from 1 again
    after an F5 reload: a resume line starts a new count); each crowd record gets '_model', the holy damage per second
    of the last decision before it (as crowd_for does for the log)."""
    run = Run(n, 'file', 0, None)
    run.path, run.versions, run.games, run.targets = path, [], [], []
    records, events, by_seq, model = [], [], {}, None
    with open(path, encoding='utf-8', errors='replace') as f:
        lines = f.readlines()
    for i, raw in enumerate(lines):
        try:
            r = json.loads(raw)
        except ValueError:
            continue                                   # a line cut off when the game or the helper stopped
        t, typ = r.pop('t', None), r.pop('type', None)
        if run.start_ts is None:
            run.start_ts = t
        run.end_ts = t
        if typ in ('start', 'resume'):
            run.versions.append((t, typ, r.get('version')))
            run.games.append(r.get('game'))
            run.targets.append(r.get('target') or 'holy')         # the build the advice coached (from 0.9193)
            by_seq.clear()
        if typ == 'decide':
            if 'outcome' in r:
                if r.get('seq') in by_seq:
                    by_seq[r['seq']]['outcome'] = r['outcome']
                continue
            r['_full'], r['_ts'], r['_i'] = t, (t or '')[11:], i
            run.decisions.append(r)
            by_seq[r.get('seq')] = r
            if r.get('holy_dps') is not None:
                model = dict(r.get('holy_parts') or {}, total=r['holy_dps'])
        elif typ == 'crowd':
            records.append(dict(r, _model=model, _t=t))
        else:
            events.append(dict(r, t=t, type=typ))
    return cut_endless(run, records, events)


def endless_start(events):
    """The time the endless mode began: the run file's 'endless' record (boss.py, from 0.9153), else the end of the
    first fight with the run's last boss (boss.ENDLESS_BOSSES, as a boss or, before 0.9145, among the other enemies);
    None when the run never got there."""
    for e in events:
        if e.get('type') == 'endless':
            return e.get('t')
    for e in events:
        if e.get('type') != 'boss':
            continue
        names = {b.get('name') for b in e.get('bosses') or ()} | set(((e.get('others') or {}).get('by_name') or {}))
        if names & set(B.ENDLESS_BOSSES) and e.get('outcome') != 'defeat':
            return e.get('t')
    return None


def cut_endless(run, records, events):
    """(run, records, events) without what came after the run's last boss: the stage-6 Sloth ends the run as the game
    counts it and sends you on into an endless mode (user, 2026-12-11), which is not stage 6: its crowd segments,
    decisions and records stay out of every table, the spikes and the pool. run.endless says what was left out
    (None when nothing was)."""
    run.endless = None
    t0 = endless_start(events)
    if t0 is None:
        return run, records, events
    keep = lambda t: t is None or t <= t0                        # noqa: E731
    late_r = [r for r in records if not keep(r.get('_t'))]
    late_d = [d for d in run.decisions if not keep(d.get('_full'))]
    late_e = [e for e in events if not keep(e.get('t')) and e.get('type') not in ('endless', 'end')]
    if late_r or late_d or late_e:
        sloth = [e.get('outcome') for e in events if e.get('type') == 'boss'
                 and {b.get('name') for b in e.get('bosses') or ()} & set(B.ENDLESS_BOSSES)]
        run.endless = dict(at=t0, records=len(late_r), decisions=len(late_d), events=len(late_e),
                           outcome=sloth[0] if sloth else None)
        run.decisions = [d for d in run.decisions if keep(d.get('_full'))]
        records = [r for r in records if keep(r.get('_t'))]
        events = [e for e in events if keep(e.get('t')) or e.get('type') in ('endless', 'end')]
    return run, records, events


def load_runs(runs_dir):
    """[(Run, records, events)] of every run file that holds a decision, numbered 1.. oldest first."""
    out = []
    for p in run_files(runs_dir):
        run, records, events = load_run_file(p, len(out) + 1)
        if run.decisions:
            out.append((run, records, events))
    return out


# ---------------------------------------------------------------- the summary
def stage_rows(records):
    """{stage (from 1): dict(secs, supply, dealt, model)} from the crowd records (secs: game seconds from 0.9050)."""
    models = model_means(records)
    out = {}
    for stage, s in CR.summary(records).items():
        if stage is None:
            continue
        f = s.get('flow') or {}
        m = models.get(stage) or {}
        levels = [r.get('level') for r in records if r.get('type', 'crowd') == 'crowd' and r.get('stage') == stage
                  and r.get('level') is not None]
        out[stage + 1] = dict(secs=s['secs'], supply=f.get('supply'), dealt=f.get('dealt'), model=m.get('total'),
                              level=max(set(levels), key=levels.count) if levels else None)
    return out


def anomalies(run, rows):
    """{name: [lines]}: what a review should look at first."""
    out = {}
    over = ['stage %d (%.0f%%)' % (st, 100.0 * r['model'] / r['supply']) for st, r in sorted(rows.items())
            if r['model'] and r['supply'] and r['model'] > r['supply']]
    if over:
        out['Model above the supply'] = [', '.join(over)]
    banned = {d.get('id'): d for d in run.decisions if d.get('kind') == 'ban'}
    kept = []
    for d in run.decisions:
        if d.get('kind') != 'gate':
            continue
        for o in d.get('options') or []:
            if '(no Holy yet)' in (o.get('why') or '') and o.get('id') in banned:
                kept.append(o.get('name') or o.get('id'))
    if kept:
        out['Kept before Holy, banned later'] = [', '.join(sorted(set(kept)))]
    return out


def decision_counts(run):
    """What the advisor decided, by kind. Never what the player took: fast, inaccurate play (high game speed, gates
    missed) says nothing about the advice, which is judged on its own."""
    lines = []
    for kind in ('gate', 'rune_pick', 'shop', 'pages', 'favor', 'ban'):
        ds = [d for d in run.decisions if d.get('kind') == kind]
        if not ds:
            continue
        extra = ''
        if kind == 'gate':
            rer = sum(1 for d in ds if (d.get('reroll') or {}).get('advised'))
            extra = ' (reroll advised %d)' % rer if rer else ''
        elif kind == 'shop':
            buys = sum(1 for d in ds if d.get('buys'))
            extra = ' (a buy advised %d)' % buys if buys else ''
        lines.append('%s %d%s' % (kind, len(ds), extra))
    return lines


def option_texts(run):
    """Every few words of why the run showed (options, reroll reasons, wall marks)."""
    out = []
    for d in run.decisions:
        out += [o.get('why') or '' for o in d.get('options') or []]
        out.append(d.get('why') or '')
        rr = d.get('reroll')                        # a gate's reroll is a dict; a shop's is True / False
        out.append(rr.get('why') or '' if isinstance(rr, dict) else '')
    return out


CHECK = re.compile(r'^\s+check:\s*(\w+)\s*(.*)$')
ITEM = re.compile(r'^- \*\*(.+?)\*\*')


def watch_items(path):
    """[(title, [(check, arg)])] of the Open section of docs/WATCH.md: each `- **Title**` line and the `check:` lines
    under it."""
    items, inside = [], False
    try:
        with open(path, encoding='utf-8') as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    for ln in lines:
        if ln.startswith('## '):
            inside = ln.strip() == '## Open'
            continue
        if not inside:
            continue
        m = ITEM.match(ln)
        if m:
            items.append((m.group(1), []))
            continue
        c = CHECK.match(ln)
        if c and items:
            items[-1][1].append((c.group(1), c.group(2).strip().strip('"')))
    return items


def run_check(name, arg, run, rows):
    """('pass' | 'FAIL' | 'n/a', detail) of one watch check against the run."""
    if name in ('absent', 'present'):
        hits = sum(1 for t in option_texts(run) if arg in t)
        if name == 'absent':
            return ('pass', '') if not hits else ('FAIL', '%d times' % hits)
        return ('pass', '%d times' % hits) if hits else ('FAIL', 'never shown')
    if name == 'game_build':                        # the run file recorded its game build (gamebuild.py, 0.9161)
        games = [g for g in getattr(run, 'games', None) or [] if g]
        return ('pass', games[-1]) if games else ('FAIL', 'no game build recorded')
    if name == 'endless':
        endless = getattr(run, 'endless', None)
        if not endless:
            return 'n/a', 'the run never reached the Sloth'
        if endless.get('outcome') != 'win':
            return 'FAIL', 'endless mode cut, but the Sloth fight reads %s' % endless.get('outcome')
        return 'pass', 'Sloth won, %d crowd segments left out' % endless['records']
    if name == 'model_below_supply':
        known = [(st, r) for st, r in sorted(rows.items()) if r['model'] and r['supply']]
        if not known:
            return 'n/a', 'no stage with both numbers'
        over = ['stage %d at %.0f%% of the supply' % (st, 100.0 * r['model'] / r['supply']) for st, r in known
                if r['model'] > r['supply']]
        return ('FAIL', ', '.join(over)) if over else ('pass', '%d stages' % len(known))
    if name == 'not_keeper':
        kept = [d.get('_full') for d in run.decisions for o in d.get('options') or []
                if o.get('id') == arg and '(no Holy yet)' in (o.get('why') or '')]
        return ('FAIL', 'kept ' + ', '.join(t[11:] for t in kept)) if kept else ('pass', '')
    return 'n/a', 'unknown check %r' % name


def run_build(run):
    """The game build a run was played on (gamebuild.label): the id its file recorded (from 0.9159), else the build
    installed when it started, 'earlier' before the first remembered build."""
    import gamebuild
    return gamebuild.of_run(run)


def render_summary(run, records, events, watch=None, others=None):
    """The review digest: a header, one table row per stage, decision counts, anomalies and the watch checks.
    others: [(run number, stage_rows)] of the other runs, for the like-for-like table (same stage and level)."""
    out = ['# Summary: ' + summary(run)]
    versions = getattr(run, 'versions', None) or []
    if versions:
        out.append('Versions: ' + ', '.join('%s at %s%s' % (v, (t or '')[11:], ' (F5)' if typ == 'resume' else '')
                                             for t, typ, v in versions) + '; game build ' + run_build(run))
    runs = [e for e in events if e.get('type') == 'run' and e.get('level') is not None]
    rt = route(records, events)
    if runs:
        # the level is recorded from 0.9053 on: a run begun on an older version has its first level later
        first = runs[0]
        out.append('Mode: %s (first level recorded: %s%s)' % (
            rt[0], C.level_name(first['level']),
            ' at stage %s' % first['stage'] if first.get('stage') and first['stage'] > 1 else ''))
    out.append('Route: %s (a stage is compared with other runs only at the same stage and level: the table below, '
               '--versus by boss, --pool by stage and level)' % route_text(rt))
    path = path_text(path_steps(records, events, run.decisions), events)
    if path:
        out.append('Path: ' + path)
    endless = getattr(run, 'endless', None)
    if endless:
        out.append('Endless mode from %s (after the run\'s last boss, the Sloth): left out %d crowd segments, %d '
                   'decisions, %d other records' % ((endless['at'] or '')[11:], endless['records'],
                                                     endless['decisions'], endless['events']))
    speeds = [e for e in events if e.get('type') == 'speed']
    if speeds:
        out.append('Speed changes: %d (last x%g)' % (len(speeds), speeds[-1].get('speed') or 1))
    rows = stage_rows(records)
    if rows:
        out += ['', '| stage | level | game s | supply/s | dealt/s | model holy/s | model / supply |',
                '|---|---|---|---|---|---|---|']
        for st, r in sorted(rows.items()):
            share = '%.0f%%' % (100.0 * r['model'] / r['supply']) if r['model'] and r['supply'] else 'n/a'
            out.append('| %d | %s | %.0f | %s | %s | %s | %s |' % (
                st, C.level_name(r.get('level')) or 'n/a', r['secs'], num(r['supply'], '%.0f'),
                num(r['dealt'], '%.0f'), num(r['model'], '%.0f'), share))
        held = held_rows(events)
        if held:
            out += ['', '## Held runes by the model (last evaluation of each stage)'] + held
        if others is not None:
            out += ['', '## Same stage and level in other runs (like for like)'] + same_stage_rows(rows, others, run_target(run))
    sources = top_sources(records, events)
    if sources:
        out += ['', '## Damage sources by stage', SOURCES_NOTE, ''] + sources
    dmg = damage_rows(records, events)
    if dmg:
        out += ['', '## Damage by type (level fights: HP lost to each DamageType)'] + dmg
    changes = SPK.power_changes(records, events)
    marked = [c for c in changes if c['kind'] in SPK.MARKED]
    if marked:
        out += ['', '## Power spikes (dealt/s, or enemy life when nobody got away; %d segments before vs after, same '
                'stage; all gains: --spikes)' % SPK.WINDOW] + SPK.render(marked)
    elif changes:
        out += ['', 'Power spikes: none in %d rune / trinket gains' % len(changes)]
    unread = [c for c in changes if c['kind'] in SPK.UNREAD]
    if unread:
        out.append('No reading for %d gains: %d supply-bound (nobody got away), %d following the arrivals (--spikes)'
                   % (len(unread), sum(c['kind'] == 'bound' for c in unread),
                      sum(c['kind'] == 'arrivals' for c in unread)))
    fights = boss_fights(events)
    if fights:
        out += ['', '## Boss fights (--boss for the damage by type)'] + boss_rows(fights)
        vs = render_vs(boss_vs_corridor(records, events))
        if vs:
            out += ['', '## Boss fight vs corridor (dealt per game s; every run: --versus)'] + vs
        checks = damage_checks(fights)
        if checks:
            out += ['', '## Damage checks (big enemies of the boss fights; every run: --checks)'] + checks
    out += ['', 'Decisions: ' + '; '.join(decision_counts(run))]
    bad = anomalies(run, rows)
    if bad:
        out += ['', '## Anomalies']
        for k, lines in bad.items():
            out += ['%s: %s' % (k, lines[0])] + ['  ' + ln for ln in lines[1:]]
    items = watch_items(watch) if watch else []
    if items:
        out += ['', '## Watch checks']
        for title_, checks in items:
            if not checks:
                out.append('[look] %s' % title_)
                continue
            res = [run_check(c, a, run, rows) for c, a in checks]
            verdict = 'FAIL' if any(r[0] == 'FAIL' for r in res) else 'n/a' if all(r[0] == 'n/a' for r in res) \
                else 'pass'
            detail = '; '.join(d for _, d in res if d)
            out.append('[%s] %s%s' % (verdict, title_, ': ' + detail if detail else ''))
    return '\n'.join(out) + '\n'


damage_type_name = CR.type_name       # DamageType names (crowd.DAMAGE_TYPES); holyBash 9 is Bash and Collapse alike
DAMAGE_FOCUS = 'damocles'             # the type the damage table gives its own columns (raised 2026-12-10)
DAMAGE_TOP = 4                        # types named per stage


def damage_rows(records, events=()):
    """The damage-by-type table of level fights (crowd records' `types`, from 0.9134): per stage the game seconds,
    DAMAGE_FOCUS's HP lost per game second, its share and its kills, and the DAMAGE_TOP biggest types with their
    share; then one line per boss fight with the focus type's share of the boss HP lost. [] when no record has types."""
    stages = {st: s for st, s in CR.summary(records).items() if s['types']}
    if not stages:
        return []
    out = ['| stage | game s | %s/s | %s share | %s kills | biggest types |' % ((DAMAGE_FOCUS,) * 3),
           '|---|---|---|---|---|---|']
    for st, s in sorted(stages.items(), key=lambda t: (t[0] is None, t[0] or 0)):
        total = sum(s['types'].values()) or 1.0
        secs = s['type_secs'] or 0.0
        mine = s['types'].get(DAMAGE_FOCUS, 0.0)
        top = ', '.join('%s %.0f%%' % (k, 100.0 * v / total) for k, v in s['types'].most_common(DAMAGE_TOP))
        out.append('| %s | %.0f | %s | %.1f%% | %d | %s |' % (
            st + 1 if st is not None else '?', secs, '%.0f' % (mine / secs) if secs else 'n/a', 100.0 * mine / total,
            s['type_kills'].get(DAMAGE_FOCUS, 0), top))
    for f in boss_fights(events):
        by = f.get('by_type') or {}
        total = sum(v.get('dealt') or 0.0 for v in by.values())
        mine = sum(v.get('dealt') or 0.0 for k, v in by.items() if damage_type_name(k) == DAMAGE_FOCUS)
        if total:
            out.append('Boss, stage %s: %s %.1f%% of the boss HP lost (%.0f of %.0f)' % (
                f.get('stage') or '?', DAMAGE_FOCUS,                    # boss.py: 1-based already
                100.0 * mine / total, mine, total))
    return out


def boss_fights(events):
    """The run's boss records (boss.py, from 0.9104), in order."""
    return [e for e in events if e.get('type') == 'boss']


CHECK_HP = 20000        # an other enemy of a boss fight this big that came at you is a damage check (RollingJoan:
                        # 20,000 HP at stage 2, 130,000 at stage 5, 2026-12-10)


def check_verdict(o, deaths=()):
    """'failed' (it reached you, even if killed after: reached_at; the revive's blast took part of it; or a Rosary
    went while it lived: older fights without rosary_dealt), 'passed' (killed before that), else 'open' (it left or
    outlived the fight)."""
    born, ended = o.get('born') or 0, o.get('ended_at')
    died = any(born <= d <= (ended if ended is not None else 1e9) + 0.5 for d in deaths or ())
    if o.get('end') == 'reached you' or o.get('reached_at') is not None or (o.get('rosary_dealt') or 0) > 0 or died:
        return 'failed'
    return 'passed' if o.get('end') == 'killed' else 'open'


def still(o):
    """An other enemy that stands still (boss.STILL_SPEED; older records used 0.1, so the Cluny Walls at 0.26 came
    out with a need/s): no damage check, it never comes at you."""
    return bool(o.get('stationary')) or (o.get('reached_at') is None and o.get('speed') is not None
                                         and o['speed'] < B.STILL_SPEED)


def bosses_of(b):
    """The record's bosses without scenery (records before 0.9145 could list a Cluny Closing Wall seen on the track
    for a frame: x past boss.SCENERY_X, or its name under scenery)."""
    off = {sc.get('name') for sc in b.get('scenery') or ()}
    return [x for x in b.get('bosses') or ()
            if x.get('name') not in off and (x.get('x') is None or abs(x['x']) <= B.SCENERY_X)]


def boss_hp_text(b, bosses):
    """The boss HP cell: 'killed' for a win (the last HP read is a phase's, not what was left), else the share of the
    last phase left; the phases and their HP pool when it refilled."""
    top = sum(x.get('maxhp') or 0 for x in bosses)
    if not top:
        return 'n/a'
    if b.get('outcome') == 'win':
        hp = 'killed, max %.0f' % top
    else:
        hp = '%.0f%% left of %.0f' % (100.0 * sum(x.get('hp_end') or 0 for x in bosses) / top, top)
    phases = max((x.get('phases') or 1 for x in bosses), default=1)
    if phases > 1:
        hp += ' (%d phases, pool %.0f)' % (phases, sum(x.get('hp_pool') or 0 for x in bosses))
    return hp


def boss_place(x):
    """Where a boss stood: its mean x as lanes (boss.lane_of; from 0.9145 counted per frame) and Holy Collapse's
    multiplier there (holy.COLLAPSE_LANES by the distance to the nearer wall)."""
    lanes = {int(k): v for k, v in (x.get('lanes') or {}).items()}
    if not lanes and x.get('x') is not None:
        lanes = {B.lane_of(x['x']): 1}
    if not lanes:
        return 'n/a'
    top = max(lanes, key=lanes.get)
    mult = B.H.COLLAPSE_LANES[min(2, min(top, 5 - top))]
    return 'x %s, lane %d (Collapse x%g per wall there)' % (num(x.get('x'), '%.2f'), top, mult)


def span(vals, fmt='%.0f'):
    """'a' or 'a-b' over the known values, 'n/a' without one."""
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return 'n/a'
    lo, hi = fmt % vals[0], fmt % vals[-1]
    return lo if lo == hi else '%s-%s' % (lo, hi)


def damage_checks(fights, label=None):
    """Table rows of every damage check (an other enemy of CHECK_HP or more that moved at you, boss.py `big`), one
    row per enemy name and fight: how many, what it needed per game second, what your build dealt to it (own_dps:
    before any Rosary; from 0.9137, older fights n/a), the shortfall, the revive's share and the worst verdict.
    label: a first column (the run, for --checks)."""
    rows = []
    order = ('failed', 'open', 'passed')
    for b in fights:
        groups = {}
        for o in (b.get('others') or {}).get('big') or ():
            if (o.get('maxhp') or 0) < CHECK_HP or still(o) or o.get('need') is None:
                continue
            groups.setdefault(o['name'], []).append(o)
        for name, os_ in groups.items():
            verdicts = [check_verdict(o, b.get('deaths')) for o in os_]
            rows.append('| %s%s | %s%s | %s | %s | %s | %s | %s | %s |' % (
                (label + ' | ') if label else '', b.get('stage'), name, ' x%d' % len(os_) if len(os_) > 1 else '',
                span(o['maxhp'] for o in os_), span(o['need'] for o in os_), span(o.get('own_dps') for o in os_),
                span(o.get('short') for o in os_), span(o.get('rosary_dealt') for o in os_),
                min(verdicts, key=order.index)))
    if not rows:
        return []
    head = '| %sstage | enemy | max HP | need/s | your build/s | short/s | by the revive | check |' % (
        'run | ' if label else '')
    return [head, '|' + '---|' * (head.count('|') - 1)] + rows


def boss_rows(fights):
    """One summary table row per boss fight: stage, boss, outcome, game s, boss HP lost, dealt/s, holy share and
    holy/s on the boss against the model's one-target holy/s (no boss bonuses in it). boss HP: the share of the last
    phase left, of its max HP, and the phases with their HP pool when it refilled (boss.py)."""
    out = ['| stage | boss | outcome | game s | boss HP | dealt/s | holy share | holy/s | model one target holy/s '
           '| boss model holy/s | Rosaries used |', '|---|---|---|---|---|---|---|---|---|---|---|']
    for b in fights:
        bosses = bosses_of(b)
        names = ', '.join(sorted({x.get('name') or '?' for x in bosses})) or 'not read'
        hp = boss_hp_text(b, bosses)
        secs, dealt, holy = b.get('secs') or 0, b.get('dealt') or 0, b.get('holy_dealt') or 0
        model = (b.get('model') or {}).get('single')
        boss_model = (b.get('model') or {}).get('boss')
        deaths = b.get('deaths')
        out.append('| %s | %s | %s | %.0f | %s | %.0f | %s | %s | %s | %s | %s |' % (
            b.get('stage'), names, b.get('outcome'), secs, hp, b.get('dps') or 0,
            '%.0f%%' % (100.0 * holy / dealt) if dealt else 'n/a', '%.0f' % (holy / secs) if secs else 'n/a',
            num(model, '%.0f'), num(boss_model, '%.0f'), 'n/a' if deaths is None else (
                '%d (at %s s)' % (len(deaths), ', '.join('%.0f' % d for d in deaths)) if deaths else '0')))
    return out


# The groups of the boss vs corridor table (game damage type names, crowd.DAMAGE_TYPES): what the gun fires is one
# group whatever typed it (BOSS_ROWS' 'shots'), holy is the holy hits the gun does not drive; the rest is 'other'.
VS_GROUPS = (('holy', ('Bash/Collapse', 'Cleanse', 'shadow')), ('shots', ('bullet', 'laser', 'echo', 'focus')),
             ('lightning', ('lightning',)), ('fire', ('fire',)), ('plague', ('plague',)))


def vs_split(by_name):
    """{group: HP} of a {type name: HP} (VS_GROUPS, 'other' for the rest)."""
    out = dict.fromkeys([g for g, _ in VS_GROUPS] + ['other'], 0.0)
    for name, v in by_name.items():
        g = next((g for g, types in VS_GROUPS if name in types), 'other')
        out[g] += v or 0.0
    return out


def fight_dealt(b):
    """A boss fight's HP lost: (boss, adds, {type name: HP} of both) from the record (boss.py by_type and the other
    enemies' by_name by_type; scenery is never in them)."""
    names = {}
    boss = 0.0
    for k, t in (b.get('by_type') or {}).items():
        names[damage_type_name(k)] = names.get(damage_type_name(k), 0.0) + (t.get('dealt') or 0.0)
        boss += t.get('dealt') or 0.0
    adds = 0.0
    for g in ((b.get('others') or {}).get('by_name') or {}).values():
        for k, v in (g.get('by_type') or {}).items():
            names[damage_type_name(k)] = names.get(damage_type_name(k), 0.0) + (v or 0.0)
            adds += v or 0.0
    return boss, adds, names


def boss_vs_corridor(records, events):
    """One row per boss fight: the damage you dealt per game second in the stage's level fights (crowd flow, and by
    group from the typed HP, 0.9134 on) against the boss fight's (the boss, and the boss with the other enemies of
    the fight), the ratio, and per group corridor/s -> fight/s. [dict(stage, corridor, supply, boss, fight, ratio,
    groups={g: (corridor/s or None, fight/s)}, outcome, deaths)]."""
    rows = stage_rows(records)
    stages = CR.summary(records)
    out = []
    for b in boss_fights(events):
        st = b.get('stage')
        r = rows.get(st) or {}
        secs = b.get('secs') or 0.0
        if not secs:
            continue
        boss, adds, names = fight_dealt(b)
        s = stages.get(st - 1 if isinstance(st, int) else None) or {}
        tsecs = s.get('type_secs') or 0.0
        corr = vs_split(s.get('types') or {}) if tsecs else None
        fight = vs_split(names)
        lvl = level_of_fight(b, records)
        out.append(dict(stage=st, level=lvl, name=boss_name(b, lvl),
                        corridor=r.get('dealt'), supply=r.get('supply'), boss=boss / secs,
                        fight=(boss + adds) / secs,
                        ratio=(boss + adds) / secs / r['dealt'] if r.get('dealt') else None,
                        groups={g: (corr[g] / tsecs if corr else None, fight[g] / secs) for g in fight},
                        outcome=b.get('outcome'), deaths=len(b.get('deaths') or ()), secs=secs))
    return out


def render_vs(rows, label=None):
    """The boss vs corridor table for boss_vs_corridor rows (label: a first column, the run, for --versus)."""
    if not rows:
        return []
    groups = [g for g, _ in VS_GROUPS] + ['other']
    head = ('| %sstage | boss (level) | corridor dealt/s | supply/s | boss fight dealt/s | on the boss/s '
            '| fight / corridor | %s | outcome |' % ('run | ' if label else '', ' | '.join(groups)))
    out = [head, '|' + '---|' * (head.count('|') - 1)]
    for r in rows:
        cells = []
        for g in groups:
            c, f = r['groups'][g]
            cells.append('-' if not f and not c else '%s -> %.0f' % (num(c, '%.0f'), f))
        out.append('| %s%s | %s | %s | %s | %.0f | %.0f | %s | %s | %s%s |' % (
            (label + ' | ') if label else '', r['stage'],
            '%s (%s)' % (r.get('name') or '?', C.level_name(r.get('level')) or '?'),
            num(r['corridor'], '%.0f'), num(r['supply'], '%.0f'),
            r['fight'], r['boss'], 'x%.2f' % r['ratio'] if r['ratio'] is not None else 'n/a', ' | '.join(cells),
            r['outcome'], ', %d Rosar%s' % (r['deaths'], 'y' if r['deaths'] == 1 else 'ies') if r['deaths'] else ''))
    return out


VS_NOTE = ('Damage you dealt per game second: the stage\'s level fights against its boss fight (the boss and the '
           'enemies it sends). The totals are HP lost, read every frame: they hold. The corridor is capped by what '
           'arrives (supply/s: you kill most of it), the boss fight is not, so x1.5 means the fight let your build '
           'deal 1.5 times what the corridor asked of it. Groups (corridor -> fight) come from each enemy\'s last-hit '
           'type: a damage-over-time tick or several hits in one frame take the last hit\'s type, so the split is '
           'rougher than the totals.')


SOURCES_TOP = 3                       # damage types named per stage in the sources table


def top_sources(records, events):
    """The damage sources table: per stage the SOURCES_TOP damage types that dealt the most in the level fights (crowd
    `types`, 0.9134 on) and in the boss fight (the boss and the enemies it sends), each with its share and per game
    second. [] when neither side has typed damage."""
    stages = {st + 1: s for st, s in CR.summary(records).items() if st is not None and s['types']}
    fights = {b.get('stage'): b for b in boss_fights(events) if b.get('secs')}
    if not stages and not fights:
        return []

    def cell(by_name, secs):
        total = sum(by_name.values())
        if not total or not secs:
            return 'n/a'
        top = sorted(by_name.items(), key=lambda kv: -kv[1])[:SOURCES_TOP]
        return ', '.join('**%s** %.0f%% (%.0f/s)' % (k, 100.0 * v / total, v / secs) if i == 0 else
                         '%s %.0f%% (%.0f/s)' % (k, 100.0 * v / total, v / secs) for i, (k, v) in enumerate(top))
    out = ['| stage | corridor (level fights) | boss fight (boss + adds) |', '|---|---|---|']
    for st in sorted(set(stages) | set(k for k in fights if isinstance(k, int))):
        s = stages.get(st)
        b = fights.get(st)
        out.append('| %s | %s | %s |' % (st, cell(dict(s['types']), s['type_secs']) if s else 'n/a',
                                         cell(fight_dealt(b)[2], b['secs']) if b else 'n/a'))
    return out


SOURCES_NOTE = ('Biggest damage sources by the game\'s damage type (HP lost to each, by the enemy\'s last hit). '
                'Bash/Collapse is one type; with Holy Laser the gun\'s shots are typed laser, Echo\'s repeats echo. '
                'A hit another type finishes counts as that type (late stages mask most Bash hits under lightning '
                'and echo: --crowd\'s Bash / scar line).')


def pooled_vs(files):
    """--versus: the boss vs corridor rows of every run file, then the median ratio per boss and stage. The level
    picks the boss (Anagni: Philip the Fair, Cluny: Hugh of Semur, ...) and the stage its HP, so a stage's fights
    pooled over runs that took other doors mix bosses: the medians are per (stage, boss), with the stage-wide one
    after them."""
    import statistics
    out, by_boss, by_stage = [], {}, {}
    for run, records, events in files:
        rows = boss_vs_corridor(records, events)
        mode = route(records, events)[0]
        table = render_vs(rows, label='%d%s' % (run.n, ' D' if mode == 'Descend' else ''))
        out += table if not out else table[2:]
        for r in rows:
            if r['ratio'] is not None:
                by_boss.setdefault((r['stage'], r['name']), []).append(r['ratio'])
                by_stage.setdefault(r['stage'], []).append(r['ratio'])
    if not out:
        return ['no boss fight with corridor flow in the run files']
    out = [VS_NOTE, 'Run column: D = a Descend run.', ''] + out
    out += ['', 'Median fight / corridor by stage and boss (like for like):',
            '| stage | boss | median | fights |', '|---|---|---|---|']
    out += ['| %s | %s | x%.2f | %d |' % (st, name, statistics.median(v), len(v))
            for (st, name), v in sorted(by_boss.items(), key=lambda kv: (kv[0][0] or 0, kv[0][1]))]
    out += ['', 'Median by stage, bosses mixed: ' + ', '.join(
        'stage %s x%.2f (%d fights)' % (st, statistics.median(v), len(v)) for st, v in sorted(by_stage.items()))]
    return out


def render_boss(run, events, records=()):
    """--boss: every boss fight of the run: the summary row, the boss fight vs corridor table, then per fight the
    damage by type, where the boss stood, the player's HP and the model's one-target parts."""
    fights = boss_fights(events)
    out = ['# Boss fights: ' + summary(run), '']
    if not fights:
        return '\n'.join(out + ['no boss fight recorded (boss records start with 0.9104)']) + '\n'
    out += boss_rows(fights)
    vs = render_vs(boss_vs_corridor(records, events))
    if vs:
        out += ['', '## Boss fight vs corridor', '', VS_NOTE, ''] + vs
    for b in fights:
        out += ['', '## Stage %s: %s, %s after %.0f game s (%s)' % (
            b.get('stage'), ', '.join(sorted({x.get('name') or '?' for x in bosses_of(b)})) or 'boss not read',
            b.get('outcome'), b.get('secs') or 0, b.get('end_state'))]
        for x in bosses_of(b):
            out.append('%s: %s -> %s of %s HP%s%s; stands at %s' % (
                x.get('name'), x.get('hp_start'), x.get('hp_end'), x.get('maxhp'), ' (gone)' if x.get('gone') else '',
                ', %s phases, HP pool %s' % (x['phases'], x.get('hp_pool')) if (x.get('phases') or 1) > 1 else '',
                boss_place(x)))
        dealt, secs = b.get('dealt') or 0, b.get('secs') or 0
        out.append('Player HP %s -> lowest %s' % (b.get('player_hp_start'), b.get('player_hp_min')))
        out += ['', '| damage type | dealt | share | per game s | frames | biggest frame |',
                '|---|---|---|---|---|---|']
        for k, t in (b.get('by_type') or {}).items():
            out.append('| %s | %.0f | %s | %s | %d | %.0f |' % (
                damage_type_name(k), t['dealt'], '%.0f%%' % (100.0 * t['dealt'] / dealt) if dealt else 'n/a',
                '%.0f' % (t['dealt'] / secs) if secs else 'n/a', t['frames'], t['biggest']))
        others = b.get('others') or {}
        if others.get('big'):
            out += ['', 'Biggest other enemies (need = max HP / the seconds it took to reach you; HP at reach = what '
                    'you had to absorb):', '',
                    '| enemy | max HP | came at s | ahead | speed | reached you at s | HP at reach | end | at s | dealt '
                    '| need/s | hit you (HP, from ahead) | hit by |', '|---|---|---|---|---|---|---|---|---|---|---|---|---|']
            for o in others['big']:
                out.append('| %s | %s | %s | %s | %s | %s | %s | %s | %s | %.0f | %s | %s | %s |' % (
                    o['name'], o['maxhp'], o['born'], num(o.get('ahead'), '%.1f'), num(o.get('speed'), '%.2f'),
                    num(o.get('reached_at'), '%.1f'), num(o.get('hp_at_reach'), '%.0f'), o['end'],
                    num(o.get('ended_at'), '%.1f'), o['dealt'],
                    ('stationary, broken in %s s' % num(o.get('broke_in'), '%.1f')) if still(o)
                    else num(o.get('need'), '%.0f'),
                    ('%.0f from %s' % (o['hit_you'], num(o.get('hit_from'), '%.1f'))) if o.get('hit_n') else '-',
                    ', '.join('%s %.0f' % (damage_type_name(k), v) for k, v in list(o['by_type'].items())[:3]) or '-'))
        if others.get('by_name'):
            out += ['', 'Other enemies by name: ' + '; '.join(
                '%s x%d (killed %d, reached you %d, max HP %s)' % (k, g['n'], g['killed'], g['reached'], g['maxhp'])
                for k, g in others['by_name'].items())]
        taken = b.get('taken') or {}
        if taken.get('by_source'):
            out += ['', '| your HP lost to | HP | hits | biggest |', '|---|---|---|---|']
            out += ['| %s | %d | %d | %d |' % (k, t['lost'], t['hits'], t['biggest'])
                    for k, t in taken['by_source'].items()]
            nn = taken['by_source'].get('nothing near') or {}
            if nn.get('wide') is not None and nn.get('lost'):
                out.append('"nothing near" with something in the 2x box: %d of %d HP (%.0f%%; nearest there: %s)' % (
                    nn['wide'], nn['lost'], 100.0 * nn['wide'] / nn['lost'],
                    ', '.join('%s %d' % kv for kv in (nn.get('wide_names') or {}).items()) or 'none'))
            if taken.get('biggest'):
                out.append('Biggest drops (game s: HP lost, left, your lane, near): ' + '; '.join(
                    '%s: -%s, %s, lane %s%s' % (d[0], d[1], d[2], d[3], ', ' + ' + '.join(d[4]) if d[4] else '')
                    for d in sorted(taken['biggest'], key=lambda d: -d[1])[:8]))
        if b.get('lanes'):
            out.append('Your lanes (game s): ' + ', '.join('%s: %.0f' % kv for kv in b['lanes'].items()))
        if b.get('jumps'):
            out.append('Boss HP jumps (set by the game, not counted as damage): ' + '; '.join(
                '%s s %s -> %s%s' % (j[0], j[1], j[2], jump_context(j)) for j in b['jumps']))
        if b.get('death_causes'):
            out.append('Deaths (your HP drops in the seconds before each Rosary; the biggest enemies alive): ' + '; '.join(
                'at %s s: %s%s' % (d['at'], ', '.join('-%s %s' % (h[1], ' + '.join(h[2]) or 'nothing near')
                                                      for h in d['hits']) or 'no drop seen',
                                   ' | alive: ' + ', '.join('%s %s/%s %s ahead' % (a[0], a[1], a[2], num(a[3], '%.1f'))
                                                            for a in d['alive']) if d.get('alive') else '')
                for d in b['death_causes']))
        checks = damage_checks([b])
        if checks:
            out += ['', 'Damage checks:', ''] + checks
        if b.get('scenery'):
            out.append('Scenery (off the track, not counted): ' + '; '.join(
                '%s x %s, %s HP, -%s' % (sc['name'], sc['x'], sc['maxhp'], sc['lost']) for sc in b['scenery']))
        m = b.get('model')
        if m:
            parts = ', '.join('%s %.0f' % (CR_PART.get(k, k), v) for k, v in (m.get('single_parts') or {}).items())
            out.append('Model at the start (no boss bonuses): one target holy %.0f/s (%s), gun %.0f/s; corridor crowd '
                       'holy %.0f/s' % (m.get('single') or 0, parts or '-', m.get('single_gun') or 0,
                                        m.get('crowd') or 0))
            out += boss_model_block(b)
    return '\n'.join(out) + '\n'


CR_PART = {'hammer': 'cleanse'}

# The rows of --boss's measured vs model table: game damage types summed into one row, and the model parts (holy.
# holy_dps parts, plus the gun) it is compared with. The game types what the gun fires by what fired it: 'bullet' for
# the gun, Holy Bullet and fervor bullets, 'laser' for every shot once Holy Laser turns them into lasers (run 20 stage
# 4: laser 10,786/s, bullet 11/s), 'echo' for Echo's repeats, 'focus' for Focus: one 'shots' row against every
# gun-driven part. 'shadow' joins it: the mirror repeats laser strikes (and Bash, Cleanse) at 33% each, and its copy,
# landing after the strike, is the boss's last hit in most frames (run 25 stages 5-6: shots 0.00 of the model with
# shadow apart, 0.98 / 1.05 with it); the model's parts already hold the shadow's copies. Lightning is not in the model
# (its row has no model value).
BOSS_ROWS = (('shots', ('bullet', 'laser', 'echo', 'focus', 'shadow'), ('bullet', 'fervor', 'gun', 'laser')),
             ('Bash/Collapse', ('Bash/Collapse',), ('bash', 'collapse')),
             ('Cleanse', ('Cleanse',), ('hammer',)),
             ('plague', ('plague',), ('plague',)),
             ('fire', ('fire',), ('fire',)),
             ('scar', ('scar',), ('scar',)),
             ('lightning (not modelled)', ('lightning',), ()))


def boss_model_rows(b):
    """The boss fight's measured damage per game second by type against the boss model (holy.holy_dps with ctx
    boss: one target, the boss fight's bonuses) per type: [type, measured/s, model/s or None, ratio or None, model
    parts]. None when the record has no boss model (records before 0.9112)."""
    m = b.get('model') or {}
    if m.get('boss') is None:
        return None
    secs = b.get('secs') or 0
    parts = dict(m.get('boss_parts') or {}, gun=m.get('boss_gun') or 0)
    dealt = {}
    for k, t in (b.get('by_type') or {}).items():
        name = damage_type_name(k)
        dealt[name] = dealt.get(name, 0.0) + (t.get('dealt') or 0.0)
    rows, used, typed = [], set(), set()
    for label, types, keys in BOSS_ROWS:
        got = sum(dealt.get(t, 0.0) for t in types)
        model = sum(parts.get(p, 0.0) for p in keys)
        typed.update(types)
        if not got and not model:
            continue
        used.update(keys)
        measured = got / secs if secs else 0.0
        rows.append([label + (' (%s)' % ' + '.join(t for t in types if dealt.get(t)) if len(types) > 1 else ''),
                     measured, model or None, measured / model if model else None,
                     ', '.join('%s %.0f' % (p, parts[p]) for p in keys if parts.get(p)) or '-'])
    for name in sorted(set(dealt) - typed):                        # types no row names: no model to compare
        rows.append([name, dealt[name] / secs if secs else 0.0, None, None, '-'])
    for p in sorted(set(parts) - used):                          # model parts no game type was read for
        if parts[p]:
            rows.append(['(no game type) ' + p, None, parts[p], None, p])
    return rows


def boss_model_block(b):
    """The --boss lines for boss_model_rows: a table, or a note that the record predates the boss model."""
    rows = boss_model_rows(b)
    if rows is None:
        return ['Boss model: not in this record (records before 0.9112).']
    out = ['', 'Measured vs boss model (per game s; the model is one target with the boss bonuses: holy cooldown '
           'x0.5, gun fire rate x3.5; the model counts the gun only as far as the parts say):', '',
           '| damage type | measured/s | boss model/s | measured / model | model parts |', '|---|---|---|---|---|']
    for name, measured, model, ratio, pts in rows:
        out.append('| %s | %s | %s | %s | %s |' % (
            name, num(measured, '%.0f'), num(model, '%.0f'), num(ratio, '%.2f'), pts))
    return out


def jump_context(j):
    """' (frame 0.17 game s at x5, hit plague, 1.0 s from a Rosary)' for a boss record's jump (boss.py, from 0.9111;
    older jumps have only time, from, to, name)."""
    if len(j) < 8:
        return ''
    bits = ['frame %s game s at x%g' % (j[4], j[5] or 1)]
    if j[6] is not None:
        bits.append('hit ' + damage_type_name(j[6]))
    if j[7] is not None:
        bits.append('%s s from a Rosary' % j[7])
    return ' (%s)' % ', '.join(bits)


def render_spikes(run, records, events):
    """--spikes: every rune / trinket gain of the run with the damage dealt per second before and after it."""
    head = ['# Power spikes: ' + summary(run),
            'Median dealt/s of up to %d combat segments before vs after each gain, same stage; spike from %+.0f%%, '
            'dip from %+.0f%%; model = what the advisor expected (holy + shots). When at most %.0f%% walked past on '
            'both sides dealt/s follows the arrivals, so the gain is read on enemy life (game seconds from arrival '
            'to death; supply-bound: no reading for runs before 0.9064, which lack it). dealt / arrived is the share '
            'of the arriving enemies\' HP dealt. Overlaps: other gains inside the window, mixed into the reading.'
            % (SPK.WINDOW, 100 * (SPK.SPIKE - 1), 100 * (SPK.DIP - 1), 100 * SPK.BOUND_PASSED), '']
    return '\n'.join(head + (SPK.render(SPK.power_changes(records, events)) or ['no rune or trinket gains'])) + '\n'


def default_logs():
    base = os.path.join(paths.ROOT, 'logs')
    return [p for p in (os.path.join(base, 'debug.txt.1'), os.path.join(base, 'debug.txt')) if os.path.exists(p)]


def option_text(o):
    """'Holy Gem +2.98 (+<1% holy: Collapse)': an option of a decisions row, its why and, when judge 'kept' took the
    run's share, 'over the run'."""
    why = ', '.join(w for w in (o.get('why'), 'over the run' if o.get('horizon') == 'run' else None) if w)
    return '%s %s%s' % (o['name'], num(o.get('value'), '%+.2f'), ' (%s)' % why if why else '')


def decision_reason(r):
    """Why a decision went to a free choice or the fallback: 'Under 1% for Holy; fallback: More armor', or ''."""
    if not r.get('either'):
        return ''
    return r['either'] + ('; fallback: ' + r['fallback'] if r.get('fallback') else '')


def load_catalog():
    """The game catalog for --find (data/catalog.json), or None without game data: --find then matches names only."""
    try:
        return C.Catalog()
    except (OSError, ValueError, KeyError):
        return None


def item_words(cat, iid):
    """What a player may call an item besides its name: its bonuses as the game words them ('% holy cooldown') and
    as their type split into words ('holy cooldown'), lower case."""
    it = cat.items.get(C.norm_id(iid)) if cat is not None and iid else None
    if not it:
        return ''
    words = []
    for b in it.get('bonuses') or ():
        t = b.get('type') or ''
        words += [cat.text.get(t, ''), re.sub('([A-Z])', r' \1', t)]
    return ' '.join(words).lower()


def find_decisions(rows, text, cat=None):
    """(the rows matching every word of `text`, the words no row has): a word matches the advised item, the reason,
    an option's name, its why, or what its bonuses do (item_words: 'holy cooldown' finds the Holy Gem). A word no
    row has at all ('reduction' in 'Holy Cooldown Reduction') is left out, so the player's own wording still finds
    the gate."""
    words = re.findall(r'\w+', (text or '').lower())
    hay = [' '.join([str(r.get('advised') or ''), decision_reason(r)] +
                    ['%s %s %s' % (o.get('name') or '', o.get('why') or '', item_words(cat, o.get('id')))
                     for o in r.get('options') or []]).lower() for r in rows]
    used = [w for w in words if any(w in h for h in hay)]
    ignored = [w for w in words if w not in used]
    if not used:
        return [], ignored
    return [r for r, h in zip(rows, hay) if all(w in h for w in used)], ignored


def render_table(name, rows, options=False):
    """One line per row of a digest table (digest.TABLES): the fields a review reads, nothing else."""
    out = []
    for r in rows:
        if name == 'decisions':
            opts = '; '.join(option_text(o) for o in r.get('options') or [])
            ctx = ' '.join('%s=%s' % (k, r[k]) for k in ('gold', 'marks', 'dice', 'gems') if r.get(k) is not None)
            reason = decision_reason(r)
            out.append('run %s #%s %s stage %s %s | advised: %s%s | reroll: %s | %s | outcome: %s%s' % (
                r['run'], r.get('seq'), r.get('t'), r.get('stage'), r.get('kind'), r.get('advised') or '-',
                ' (%s)' % reason if reason else '', 'yes' if r.get('reroll') else 'no', ctx or '-',
                r.get('outcome') or 'none seen', ' | options: ' + opts if options and opts else ''))
        elif name == 'stages':
            out.append('run %s stage %s | %.0fs | supply %s | dealt %s | model %s | level %s' % (
                r['run'], r['stage'], r['secs'], num(r.get('supply'), '%.0f'), num(r.get('dealt'), '%.0f'),
                num(r.get('model'), '%.0f'), r.get('level')))
        elif name == 'gains':
            out.append('run %s stage %s %s %s | dealt/s %s -> %s (%s) | model %s | %s%s' % (
                r['run'], r.get('stage'), r.get('t'), ' + '.join(r.get('names') or []), num(r.get('before'), '%.0f'),
                num(r.get('after'), '%.0f'), num(None if r.get('ratio') is None else 100 * (r['ratio'] - 1), '%+.0f%%'),
                num(None if r.get('model') is None else 100 * (r['model'] - 1), '%+.0f%%'), r.get('kind') or '-',
                ' | overlaps ' + ', '.join(r['overlaps']) if r.get('overlaps') else ''))
        elif name == 'bosses':
            out.append('run %s stage %s %s | %s | %.0fs | corridor %s/s | fight %s/s | fight/corridor %s | %s' % (
                r['run'], r.get('stage'), r.get('name'), r.get('level') or '-', r.get('secs') or 0,
                num(r.get('corridor'), '%.0f'), num(r.get('fight'), '%.0f'),
                num(r.get('ratio'), 'x%.2f'), r.get('outcome') or '-'))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="The mod's decisions in one run, out of the log.")
    ap.add_argument('--list', action='store_true', help='list the runs in the log')
    ap.add_argument('--run', type=int, help='the run number --list shows (default: the latest)')
    ap.add_argument('--raw', action='store_true', help="also the run's `run:` and items lines")
    ap.add_argument('--crowd', action='store_true', help='the crowd measurements of the run, per stage')
    ap.add_argument('--summary', action='store_true', help='a short digest for the review, with the watch checks')
    ap.add_argument('--spikes', action='store_true', help='every rune / trinket gain with the damage dealt per second '
                    'before and after it (power spikes)')
    ap.add_argument('--boss', action='store_true', help='the boss fights of the run: damage by type, the boss lanes, '
                    'the player HP, the model one-target numbers (run files from 0.9104)')
    ap.add_argument('--pool', action='store_true', help='every run that reached stage 6 together, re-priced with '
                    "today's model (run files only)")
    ap.add_argument('--build', metavar='ID', help="with --pool: only the runs of this game build ('current': the "
                    "installed one; the build ids are in the pool's Coverage table)")
    ap.add_argument('--target', choices=('holy', 'survival'), help='with --pool: only the runs the advice coached '
                    'for this build target (target.py; runs before 0.9193 are holy)')
    ap.add_argument('--checks', action='store_true', help='the damage checks of every boss fight in every run file '
                    '(big enemies that came at you: what they needed per second, what your build dealt)')
    ap.add_argument('--versus', action='store_true', help='every boss fight in every run file against its stage\'s '
                    'corridor: damage dealt per game second, by group')
    ap.add_argument('--log', action='append', metavar='PATH', help='a log file to read (repeatable)')
    ap.add_argument('--runs', metavar='DIR', help='the run files folder (default logs/runs)')
    ap.add_argument('--from-files', action='store_true', help='parse the run files, not their digests '
                    '(logs/digests, tools/digest.py): the same output, slower')
    ap.add_argument('--table', choices=('decisions', 'stages', 'gains', 'bosses'),
                    help='one row per decision / stage / rune or trinket gain / boss fight from the digests, one line '
                    'each (with --run N, --stage S, --kind K to filter): the condensed form for a review')
    ap.add_argument('--stage', type=int, help='with --table: only this stage (from 1)')
    ap.add_argument('--options', action='store_true', help='with --table decisions: the options and their values too')
    ap.add_argument('--kind', help='with --table decisions: only this kind (gate, rune_pick, shop, favor, ban)')
    ap.add_argument('--last', type=int, metavar='N', help='the newest N decisions of the run (default: the latest '
                    'run), with their options and reasons: "why did it pick X over Y?" mid-run')
    ap.add_argument('--find', metavar='TEXT', help="the run's decisions that mention TEXT (an item's name, its why or "
                    "what its bonuses do: 'holy cooldown' finds the Holy Gem), with their options and reasons")
    ap.add_argument('--watch', metavar='PATH', help='the watch list for --summary (default docs/WATCH.md)')
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors='replace')               # item names the console code page cannot show
    except (AttributeError, ValueError):
        pass
    watch = args.watch or os.path.join(paths.ROOT, 'docs', 'WATCH.md')
    runs_dir = args.runs or os.path.join(paths.ROOT, 'logs', 'runs')
    pick = args.last is not None or args.find is not None      # one decision: the latest run's, options shown
    if pick and not args.table:
        args.table, args.options = 'decisions', True
    if args.table:
        import digest as DG
        rows = DG.tables_rows(runs_dir, args.table)
        run = args.run if args.run is not None or not pick else max((r['run'] for r in rows), default=None)
        rows = [r for r in rows if (run is None or r['run'] == run)
                and (args.stage is None or r.get('stage') == args.stage)
                and (args.kind is None or r.get('kind') == args.kind)]
        if args.find is not None and args.table == 'decisions':
            rows, ignored = find_decisions(rows, args.find, load_catalog())
            if ignored:
                print('find: no decision mentions %s; left out' % ', '.join(repr(w) for w in ignored))
        if args.last is not None:
            rows = rows[-args.last:] if args.last > 0 else []
        sys.stdout.write('\n'.join(render_table(args.table, rows, args.options) or ['no rows']) + '\n')
        return 0
    if args.log:
        files = []
    elif args.from_files:
        files = load_runs(runs_dir)
    else:
        import digest as DG                                    # every report reads the cached run digests
        files = DG.load_runs_digest(runs_dir)
    if files:
        if args.list:
            for run, records, events in files:
                print(summary(run, records, events))
            return 0
        if args.checks:
            rows = []
            for run, _, events in files:
                rows += damage_checks(boss_fights(events), label=str(run.n))[0 if not rows else 2:]
            sys.stdout.write('\n'.join(rows or ['no damage checks in the run files']) + '\n')
            return 0
        if args.versus:
            sys.stdout.write('\n'.join(pooled_vs(files)) + '\n')
            return 0
        if args.pool:
            import pool as POOL
            sys.stdout.write('\n'.join(POOL.render(POOL.pooled(files, C.Catalog(), build=args.build,
                                                                target=args.target))) + '\n')
            return 0
        picked = files[-1] if args.run is None else next((f for f in files if f[0].n == args.run), None)
        if picked is None:
            print('no run %d (have %s)' % (args.run, ', '.join(str(f[0].n) for f in files)), file=sys.stderr)
            return 1
        run, records, events = picked
        if args.summary:
            others = [(f[0].n, stage_rows(f[1]), run_target(f[0])) for f in files if f is not picked]
            sys.stdout.write(render_summary(run, records, events, watch, others))
        elif args.spikes:
            sys.stdout.write(render_spikes(run, records, events))
        elif args.crowd:
            sys.stdout.write(render_crowd(run, records))
        elif args.boss:
            sys.stdout.write(render_boss(run, events, records))
        else:
            sys.stdout.write(render(run))
        return 0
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
    if args.summary:
        sys.stdout.write(render_summary(picked, crowd_for(entries, picked, runs), [], watch))
        return 0
    if args.crowd:
        sys.stdout.write(render_crowd(picked, crowd_for(entries, picked, runs)))
        return 0
    sys.stdout.write(render(picked, raw_for(entries, picked, runs) if args.raw else None, skipped))
    return 0


if __name__ == '__main__':
    sys.exit(main())
