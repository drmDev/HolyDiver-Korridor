"""Pooled review: what every full run says together (run_report --pool).

One run is noisy: a thin stage, a lucky shelf, a pick made at x8 speed. A model change should rest on what the runs
say together, so this module pools every run file that reached the last stage (FULL_STAGE) and prints:

  1. coverage: each run's versions, its game build (gamebuild.of_run: a balance patch changes what the runs measure,
     so `build` pools one build's runs alone) and which measures its file holds (the holy / gun split and the enemy life came
     later than the arrivals, the burn and the level, so older runs pool only the measures they have);
  2. the supply: arrived HP per game second by stage and by part of the stage (segments 0-9, 10-19, 20+), enemies per
     second and HP per enemy, and the same by level, against the model's tables (holy.CROWD, LEVEL_RATE, ARRIVE_HP);
  3. the model against the supply and the burn, with the model of TODAY re-priced over every old run: the build held
     at each crowd segment is replayed from the run file's `items` records (gained / lost by name, a `held` baseline
     from 0.9081 on) and priced by holy.holy_dps at the segment's stage and level, so runs played under older models
     compare like for like. The replay is checked against each decision's logged runes and trinkets (`owned`);
  4. every rune / trinket gain pooled by name: the measured change in damage dealt per second (spikes.power_changes:
     single-name gains with no other gain in their window) against today's model of the same gain (holy + gun damage
     per second, _power, with the item over without it, at that moment), with a verdict once enough gains are
     readable (MIN_READABLE); a gain the model misses ('model low' / 'model high') is split by stage, with the
     model's load on the supply before it (gain_stages: potential / supply, where holy.supply_cap flattens it).

Reuse: pooled(files, cat[, build]) gives the numbers, render(pooled) the text; run_report --pool prints it."""
import collections
import datetime as _dt
import statistics

import catalog as C
import gamebuild as GB
import holy as H
import spikes as SPK
import survival as SV

FULL_STAGE = 6                   # a run pools when its decisions reached this stage (from 1)
BURN_PARTS = ('fire', 'plague', 'scar', 'bash', 'lightning')     # the stage burn rows (run_report --pool, '## Burn')
DOT_BURN = ('fire', 'plague')                          # measured from the DoT ticks; the others from `types`
BURN_TYPES = {'scar': 'scar', 'bash': 'Bash/Collapse', 'lightning': 'lightning'}  # crowd.DAMAGE_TYPES names


def _burn_model(dps, part):
    """The model's per-second part for a burn row, as the game types it: bash = Bash + Collapse (both holyBash hits)
    without their lightning bounces, which the game types lightning; lightning = the bounces of every holy part
    (holy_dps 'bolts'; the gun's bounces outside fervor are not in the holy model)."""
    parts, bolts = dps['parts'], dps.get('bolts') or {}
    if part == 'bash':
        return sum(parts.get(k, 0) - bolts.get(k, 0) for k in ('bash', 'collapse'))
    if part == 'lightning':
        return sum(bolts.values())
    return parts.get(part, 0)


PARTS = ((0, 10, 'early'), (10, 20, 'mid'), (20, None, 'late'))   # parts of a stage, by segment number
MIN_SECS = 20.0                  # game seconds a cell needs before its rate is shown
MIN_READABLE = 3                 # readable gains a rune needs for a verdict
AGREE = 0.15                     # measured and model within this (as change, e.g. +30% vs +40%) agree


def _time(ts):
    try:
        return _dt.datetime.strptime(ts or '', SPK.TS)
    except ValueError:
        return None


def full_runs(files, stage=FULL_STAGE):
    """The (Run, records, events) of run_report.load_runs that reached `stage` (from 1)."""
    return [f for f in files if f[0].stage_max >= stage]


def name_index(cat):
    """{lower-case display name: item id} for every catalog item (the run files log items by name)."""
    return {(cat.name(i) or '').lower(): i for i in cat.items}


def held_timeline(events, cat):
    """([(time, Counter of ids held after it)] in order, Counter of unknown names): the build replayed from the
    `items` records. A `held` record (0.9081 on: the inventory at a start or F5) replaces what was replayed; `gained`
    and `lost` change it. Before 0.9081 the inventory at an F5 was not logged: the replay assumes nothing changed
    during the reload."""
    idx = name_index(cat)
    held, unknown, out = collections.Counter(), collections.Counter(), []
    for e in events:
        if e.get('type') != 'items':
            continue
        t = _time(e.get('t'))
        if t is None:
            continue
        if 'held' in e:
            held = collections.Counter()
        for key, sign in (('held', 1), ('gained', 1), ('lost', -1)):
            for name, n in (e.get(key) or {}).items():
                iid = idx.get((name or '').lower())
                if iid is None:
                    unknown[name] += 1
                    continue
                held[iid] += sign * n
        held = +held
        out.append((t, collections.Counter(held)))
    return out, unknown


def _at(series, t):
    """The last value of [(time, value)] at or before t (None before the first)."""
    v = None
    for ts, x in series:
        if ts > t:
            break
        v = x
    return v


def _power(dps):
    """What a gain's measured change (all damage dealt) is set against: holy damage per second plus the gun's outside
    fervor (holy_dps 'gun'), as the spikes table's model (the evaluator's holy + shots). Holy alone left out what
    Lightning's bounces add to the gun (x2 with one bounce): the pool read Lightning 'model low', +32% vs +12%."""
    return dps['total'] + dps['gun']


def _ids(counter):
    return [i for i, n in (counter or {}).items() for _ in range(n)]


class Replay:
    """One run re-priced with today's model: the build at any moment and its holy damage per second."""

    def __init__(self, cat, run, records, events):
        self.cat = cat
        self.timeline, self.unknown = held_timeline(events, cat)
        self.money = sorted(((_time(d.get('_full')), d) for d in run.decisions if _time(d.get('_full'))),
                            key=lambda x: x[0])
        self.hp = sorted(((_time(e.get('t')), e.get('hp')) for e in events
                          if e.get('type') == 'run' and _time(e.get('t')) and e.get('hp')), key=lambda x: x[0])
        self.records = records

    def ctx(self, t, stage, level):
        d = _at(self.money, t) or {}
        return H.context(stage=stage, gold=d.get('gold'), marks=d.get('marks'), level=level, hp=_at(self.hp, t))

    def held(self, t):
        return _at(self.timeline, t) or collections.Counter()

    def dps(self, held, t, stage, level):
        return H.holy_dps(self.cat, _ids(held), self.ctx(t, stage, level))

    def _kept(self, held):
        return collections.Counter({i: c for i, c in held.items() if C.item_kind(self.cat, i) in ('rune', 'trinket')})

    def check(self, run):
        """(matching, compared): decisions whose logged runes and trinkets (`owned`, names with ' (permanent)' and
        ' xN') equal the replayed build at that moment or a second before (a gate's decision and the rune it gave are
        often logged in the same second, the decision first)."""
        idx = name_index(self.cat)
        same = n = 0
        for t, d in self.money:
            if d.get('owned') is None:
                continue
            logged = collections.Counter()
            for s in d['owned']:
                name, _, k = s.rpartition(' x')
                name, k = (name, int(k)) if k.isdigit() and name else (s, 1)
                logged[idx.get(name.replace(' (permanent)', '').lower(), name)] += k
            n += 1
            same += any(self._kept(self.held(when)) == logged for when in (t, t - _dt.timedelta(seconds=1)))
        return same, n


def _segs(records):
    return [r for r in records if r.get('secs') and (r.get('flow') or {}).get('arrived') is not None]


def _part(seg):
    for lo, hi, name in PARTS:
        if seg >= lo and (hi is None or seg < hi):
            return name


def _rate(segs, key='arrived_hp'):
    secs = sum(r['secs'] for r in segs)
    return sum(r['flow'].get(key) or 0 for r in segs) / secs if secs >= MIN_SECS else None


def pooled(files, cat, build=None, target=None):
    """Everything render() prints, as numbers (see the module doc). files: run_report.load_runs output. build: only
    the runs of this game build ('current': the installed one, gamebuild.current); target: only the runs the advice
    coached for this build target ('holy' / 'survival': a Survival run measures other things)."""
    runs = full_runs(files)
    if target:
        runs = [f for f in runs if target in (getattr(f[0], 'targets', None) or ['holy'])]
    labels = {run.n: GB.of_run(run) for run, _, _ in runs}
    if build == 'current':
        fp = GB.current()
        build = fp['id'] if fp else 'unknown'
    out = dict(runs=[], supply={}, levels={}, stage_levels={}, model={}, burn={}, gains={}, build=build, hits={},
               target=target,
               builds=dict(collections.Counter(labels.values())))
    if build:
        runs = [f for f in runs if labels[f[0].n] == build]
    reps = []
    for run, records, events in runs:
        rep = Replay(cat, run, records, events)
        same, n = rep.check(run)
        segs = _segs(records)
        flows = [r['flow'] for r in segs]
        mode = next((('Descend' if e.get('descending') else 'Play') for e in events
                     if e.get('type') == 'run' and e.get('level') is not None), None)
        out['runs'].append(dict(n=run.n, mode=mode, versions=sorted({v for _, _, v in run.versions if v}), build=labels[run.n],
                                split=any('holy_dealt' in f for f in flows), life=any('lived' in f for f in flows),
                                level=sum(1 for r in segs if r.get('level') is not None) / max(len(segs), 1),
                                replay=(same, n), unknown=dict(rep.unknown)))
        reps.append((run, records, events, rep, segs))
    all_segs = [(i, r) for i, (_, _, _, _, segs) in enumerate(reps) for r in segs]
    for st in range(H.STAGES):
        row = dict(parts={}, table=H.CROWD[st]['supply'], hp_table=H.ARRIVE_HP[st])
        for _, _, name in PARTS + ((None, None, 'whole'),):
            pick = [(i, r) for i, r in all_segs
                    if r['stage'] == st and (name == 'whole' or _part(r['segment']) == name)]
            per = [_rate([r for i, r in pick if i == k]) for k in range(len(reps))]
            row['parts'][name] = dict(hp=_rate([r for _, r in pick]), per=per)
        cell = [r for _, r in all_segs if r['stage'] == st]
        arrived = sum(r['flow']['arrived'] for r in cell)
        row['rate'] = _rate(cell, 'arrived')
        row['hp_each'] = sum(r['flow']['arrived_hp'] or 0 for r in cell) / arrived if arrived else None
        out['supply'][st] = row
        # the hits that reached you (crowd 'hits', from 0.9193): against survival.HITS, the Survival prior
        logged = [r for r in cell if r.get('hits')]
        secs = sum(r['secs'] for r in logged)
        if secs > 0:
            n = sum(r['hits'].get('n', 0) for r in logged)
            out['hits'][st] = dict(secs=secs, rate=n / secs, size=sum(r['hits'].get('pre', 0) for r in logged) / n
                                   if n else None, lost=sum(r['hits'].get('lost', 0) for r in logged) / secs,
                                   armor=sum(r['hits'].get('armor', 0) for r in logged) / n if n else None,
                                   prior=SV.HITS[st])
    for lvl in sorted({r.get('level') for _, r in all_segs if r.get('level') is not None}):
        cell = [r for _, r in all_segs if r.get('level') == lvl]
        out['levels'][lvl] = dict(parts={name: _rate([r for r in cell if _part(r['segment']) == name], 'arrived')
                                         for _, _, name in PARTS},
                                  whole=_rate(cell, 'arrived'), secs=sum(r['secs'] for r in cell),
                                  table=H.LEVEL_RATE.get(lvl))
    # the same by stage and level: the level sets the arrival rate and the enemy mix (so the HP each), the stage the
    # HP scale; the model's supply for a known level is holy.level_supply (LEVEL_RATE x ARRIVE_HP x LEVEL_HP)
    for st, lvl in sorted({(r['stage'], r.get('level')) for _, r in all_segs if r.get('level') is not None}):
        cell = [(i, r) for i, r in all_segs if r['stage'] == st and r.get('level') == lvl]
        segs = [r for _, r in cell]
        arrived = sum(r['flow']['arrived'] for r in segs)
        out['stage_levels'][(st, lvl)] = dict(
            hp=_rate(segs), rate=_rate(segs, 'arrived'), secs=sum(r['secs'] for r in segs),
            hp_each=sum(r['flow']['arrived_hp'] or 0 for r in segs) / arrived if arrived else None,
            model=H.level_supply(st, lvl), hp_model=H.ARRIVE_HP[st] * H.LEVEL_HP.get(lvl, 1.0)
            if 0 <= st < H.STAGES else None,
            runs=sorted({reps[i][0].n for i, _ in cell}))
    # 3. today's model over every segment, against the supply and the burn
    for run, records, events, rep, segs in reps:
        for r in segs:
            t = _time(r.get('_t'))
            if t is None:
                continue
            res = rep.dps(rep.held(t), t, r['stage'], r.get('level'))
            r['_now'] = res
    for st in range(H.STAGES):
        per = []
        for run, _, _, _, segs in reps:
            cell = [r for r in segs if r['stage'] == st and '_now' in r]
            secs = sum(r['secs'] for r in cell)
            if secs < MIN_SECS:
                per.append(None)
                continue
            supply = sum(r['flow']['arrived_hp'] or 0 for r in cell) / secs
            now = sum(r['_now']['total'] * r['secs'] for r in cell) / secs
            logged = [r for r in cell if r.get('_model')]
            then = sum(r['_model']['total'] * r['secs'] for r in logged) / secs if logged else None
            per.append(dict(supply=supply, now=now, then=then))
        out['model'][st] = per
        for part in BURN_PARTS:
            # fire / plague: the DoT ticks' measured rate; scar and bash: HP lost to the typed hits (types, from 0.9134:
            # Bash/Collapse is holyBash, the model's bash + collapse; typed by the last hit, see crowd.py 'obs')
            pick = [(k, r) for k, (*_, segs) in enumerate(reps) for r in segs
                    if r['stage'] == st and '_now' in r and _burn_model(r['_now'], part)
                    and (part in DOT_BURN or r.get('types') is not None)]
            cell = [r for _, r in pick]
            secs = sum(r['secs'] for r in cell)
            if len(cell) >= 3 and secs >= MIN_SECS:
                if part in DOT_BURN:
                    meas = sum((r.get('dots') or {}).get(part + '_dps', 0) * r['secs'] for r in cell) / secs
                else:
                    meas = sum((r.get('types') or {}).get(BURN_TYPES[part], 0) for r in cell) / secs
                mod = sum(_burn_model(r['_now'], part) * r['secs'] for r in cell) / secs
                out['burn'][(part, st)] = dict(measured=meas, model=mod, segs=len(cell),
                                               runs=len({k for k, _ in pick}))
    # 4. gains by name: measured against today's model of the same gain
    idx = name_index(cat)
    gains = collections.defaultdict(list)
    for run, records, events, rep, _ in reps:
        for c in SPK.power_changes(records, events):
            if len(c['names']) != 1 or c['overlaps'] or c['ratio'] is None or c['stage'] is None:
                continue
            t = _time(c['t'])
            iid = idx.get(c['names'][0].lower())
            after = rep.held(t)
            model = load = None
            if iid and after.get(iid):
                before = after.copy()
                before[iid] -= 1
                st, lvl = c['stage'] - 1, next((r.get('level') for r in records if r.get('stage') == c['stage'] - 1
                                                and r.get('level') is not None), None)
                bd = rep.dps(+before, t, st, lvl)
                b, a = _power(bd), _power(rep.dps(after, t, st, lvl))
                model = a / b if b > 0 else None
                supply = (bd.get('crowd') or {}).get('supply')
                load = bd['potential'] / supply if supply else None
            gains[c['names'][0]].append(dict(c, now_model=model, load=load, run=run.n))
    for name, cs in gains.items():
        readable = [c['ratio'] for c in cs if c['kind'] not in SPK.UNREAD]
        models = [c['now_model'] for c in cs if c['now_model']]
        meas = statistics.median(readable) if readable else None
        mod = statistics.median(models) if models else None
        if len(readable) < MIN_READABLE or meas is None:
            verdict = 'too few'
        elif mod is None:
            verdict = 'not priced'
        elif abs(meas - mod) <= AGREE:
            verdict = 'agrees'
        else:
            verdict = 'model low' if meas > mod else 'model high'
        out['gains'][name] = dict(n=len(cs), runs=len({c['run'] for c in cs}), readable=len(readable),
                                  measured=meas, measured_all=statistics.median(c['ratio'] for c in cs),
                                  model=mod, verdict=verdict, stages=gain_stages(cs))
    return out


def _median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def gain_stages(cs):
    """One gain's readable changes split by stage (from 1): {stage: dict(n, runs, measured, model, load)}, load = the
    model's potential before the gain over the stage's supply (holy.supply_cap flattens a gain from about 1 on), so a
    'model low' verdict shows where it is measured and whether the cap is what holds the model's gain down."""
    out = {}
    for st in sorted({c['stage'] for c in cs}):
        rs = [c for c in cs if c['stage'] == st and c['kind'] not in SPK.UNREAD]
        if rs:
            out[st] = dict(n=len(rs), runs=len({c['run'] for c in rs}), measured=_median(c['ratio'] for c in rs),
                           model=_median(c['now_model'] for c in rs), load=_median(c.get('load') for c in rs))
    return out


def _pct(x):
    return 'n/a' if x is None else '%+.0f%%' % (100 * (x - 1))


def _num(x, fmt='%.0f'):
    return 'n/a' if x is None else fmt % x


def _builds(counts):
    """'earlier x13, c8ad38b273 x1'"""
    return ', '.join('%s x%d' % (b, n) for b, n in sorted(counts.items(), key=lambda kv: -kv[1])) or 'none'


def render(p):
    """The pooled tables as markdown-ish text (lines)."""
    builds = p.get('builds') or {}
    if not p['runs']:
        return ['No run of game build %s reached stage %d yet: nothing to pool (builds: %s).' % (
            p['build'], FULL_STAGE, _builds(builds)) if p.get('build') else
            'No run reached stage %d yet: nothing to pool.' % FULL_STAGE]
    ns = [r['n'] for r in p['runs']]
    out = ['# Pooled: %d runs that reached stage %d (runs %s)%s%s' % (
        len(ns), FULL_STAGE, ', '.join(map(str, ns)), ', game build %s only' % p['build'] if p.get('build') else '',
        ', %s runs only' % p['target'] if p.get('target') else '')]
    if len(builds) > 1 and not p.get('build'):
        out.append('Game builds mixed: %s. A balance patch changes what the runs measure: --build current pools '
                   "the installed build's runs alone." % _builds(builds))
    out += ['', '## Coverage (what each run file holds)',
            '| run | mode | versions | game build | level | holy / gun split | enemy life | build replay (decisions '
            'matching) |', '|---|---|---|---|---|---|---|---|']
    for r in p['runs']:
        same, n = r['replay']
        out.append('| %d | %s | %s | %s | %.0f%% | %s | %s | %s%s |' % (
            r['n'], r.get('mode') or '?', '%s-%s' % (r['versions'][0], r['versions'][-1]) if r['versions'] else 'n/a', r.get('build', '?'),
            100 * r['level'],
            'yes' if r['split'] else 'no', 'yes' if r['life'] else 'no',
            '%d / %d' % (same, n) if n else 'n/a',
            '; unknown names: ' + ', '.join(sorted(r['unknown'])) if r['unknown'] else ''))
    out += ['', '## Supply: arrived HP per game second (pooled; each run in brackets, - = under %.0f s; by stage '
            'number only, every level mixed: the model\'s fallback table. Like for like: by stage and level below)'
            % MIN_SECS,
            '| stage | early (seg 0-9) | mid (10-19) | late (20+) | whole | table | enemies/s | HP each (table) |',
            '|---|---|---|---|---|---|---|---|']
    for st, row in sorted(p['supply'].items()):
        cells = ['%s [%s]' % (_num(c['hp']), ' '.join(_num(x) if x is not None else '-' for x in c['per']))
                 for c in (row['parts'][n] for _, _, n in PARTS)]
        out.append('| %d | %s | %s | %.0f | %s | %s (%.0f) |' % (
            st + 1, ' | '.join(cells), _num(row['parts']['whole']['hp']), row['table'], _num(row['rate'], '%.2f'),
            _num(row['hp_each']), row['hp_table']))
    if p['levels']:
        out += ['', '## Enemies per game second by level',
                '| level | early | mid | late | whole | game s | table (LEVEL_RATE) |', '|---|---|---|---|---|---|---|']
        for lvl, row in p['levels'].items():
            out.append('| %s | %.0f | %s |' % (
                ' | '.join([C.level_name(lvl) or str(lvl)] + [_num(row['parts'][n], '%.2f') for _, _, n in PARTS]
                           + [_num(row['whole'], '%.2f')]), row['secs'], _num(row['table'], '%.2f')))
    if p.get('stage_levels'):
        out += ['', '## Supply by stage and level (like for like: the level sets the arrivals and the enemy mix)',
                'model = LEVEL_RATE x ARRIVE_HP[stage] x LEVEL_HP (holy.level_supply), what the advice uses when it '
                'knows the level; - = under '
                '%.0f s.' % MIN_SECS,
                '| stage | level | arrived HP/s | model | measured / model | enemies/s | HP each (model) | game s '
                '| runs |', '|---|---|---|---|---|---|---|---|---|']
        for (st, lvl), row in sorted(p['stage_levels'].items()):
            out.append('| %d | %s | %s | %s | %s | %s | %s (%.0f) | %.0f | %s |' % (
                st + 1, C.level_name(lvl), _num(row['hp']), _num(row['model']),
                '%.0f%%' % (100 * row['hp'] / row['model']) if row['hp'] and row['model'] else 'n/a',
                _num(row['rate'], '%.2f'), _num(row['hp_each']), row['hp_model'] or 0,
                row['secs'], ' '.join(map(str, row['runs']))))
    out += ['', "## Today's model (re-priced over every run) / measured supply, by stage (each run against its own "
            "supply, the model priced at each segment's level)",
            '| stage | ' + ' | '.join('run %d' % n for n in ns) + ' | over 100% | logged model then (pooled) |',
            '|---|' + '---|' * (len(ns) + 2)]
    for st, per in sorted(p['model'].items()):
        shares = [x['now'] / x['supply'] if x and x['supply'] else None for x in per]
        then = [x['then'] / x['supply'] for x in per if x and x['supply'] and x['then'] is not None]
        out.append('| %d | %s | %d of %d | %s |' % (
            st + 1, ' | '.join('%.0f%%' % (100 * s) if s is not None else '-' for s in shares),
            sum(1 for s in shares if s and s > 1), sum(1 for s in shares if s is not None),
            '%.0f%%' % (100 * statistics.median(then)) if then else 'n/a'))
    if p['burn']:
        out += ['', "## Burn: measured vs today's model (game seconds where the model has the part)",
                '| part | stage | measured/s | model/s | measured / model | segments | runs |', '|---|---|---|---|---|---|---|']
        for (part, st), b in sorted(p['burn'].items()):
            out.append('| %s | %d | %.0f | %.0f | %.2f | %d | %d |' % (
                part, st + 1, b['measured'], b['model'], b['measured'] / b['model'] if b['model'] else 0, b['segs'],
                b['runs']))
    out += ['', "## Gains pooled (dealt/s before -> after, single gains with no other in their window; model = today's)",
            "Readable: not 'supply-bound' or 'follows the arrivals'. Verdict needs %d readable; agree = within %d points."
            % (MIN_READABLE, round(100 * AGREE)),
            '| gain | n (runs) | readable | measured (readable) | measured (all) | model | verdict |',
            '|---|---|---|---|---|---|---|']
    for name, g in sorted(p['gains'].items(), key=lambda kv: (-kv[1]['readable'], -kv[1]['n'], kv[0])):
        out.append('| %s | %d (%d) | %d | %s | %s | %s | %s |' % (
            name, g['n'], g['runs'], g['readable'], _pct(g['measured']), _pct(g['measured_all']), _pct(g['model']),
            g['verdict']))
    split = [(name, g) for name, g in sorted(p['gains'].items()) if g['verdict'] in ('model low', 'model high')]
    if split:
        out += ['', "## Gains the model misses, by stage (readable gains only; load = the model's potential before the "
                'gain / the supply: the supply cap flattens a gain from about 1)',
                '| gain | stage | readable (runs) | measured | model | load |', '|---|---|---|---|---|---|']
        for name, g in split:
            for st, r in sorted((g.get('stages') or {}).items()):
                out.append('| %s | %d | %d (%d) | %s | %s | %s |' % (
                    name, st, r['n'], r['runs'], _pct(r['measured']), _pct(r['model']), _num(r['load'], '%.2f')))
    if p.get('hits'):
        out += ['', '## Hits that reached you (crowd hits, from 0.9193) vs the Survival prior (survival.HITS)',
                'A hit = your HP fell in a frame; its size before armor = the drop + your Armor().',
                '| stage | game s | hits/s | prior | HP each before armor | prior | HP lost/s | armor |',
                '|---|---|---|---|---|---|---|---|']
        for st, h in sorted(p['hits'].items()):
            out.append('| %d | %.0f | %.3f | %.3f | %s | %.0f | %.1f | %s |' % (
                st + 1, h['secs'], h['rate'], h['prior'][0], '%.0f' % h['size'] if h['size'] else '-', h['prior'][1],
                h['lost'], '%.0f' % h['armor'] if h['armor'] is not None else '-'))
    return out
