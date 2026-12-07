"""What a build is, and what an item is worth to it (config/archetypes.json). Every piece of advice (advice.py)
decides from build_value.

A rune is worth what it does for a build direction: a core rune is a pivot into an archetype (more so once the build
is committed to it), a support rune helps an archetype the build leans toward, a few general-purpose runes keep an
uncommitted build flexible, and anything else dilutes a committed build. Rules from the archetypes apply on top:
prerequisites (Shadow wants Portal, Destroyer wants the Liver of Saint Claire), timing (no Portal on the first floor, Aura
fades later) and wave clear vs boss damage balance.

Build value, on one 0-100 scale: a rune is fit x 100 (negative = against the build); a trinket or gem that is build
gear is worth `gear` (a gem a little less the later it comes in the archetype's gems list); anything else is None,
and the advice says nothing about it. Only the reason text is shown to the player, never the number.

Gate runes are lost after the boss: for the next floor (permanent pick, bans) only what persists counts: gems,
trinkets and permanent runes (ctx['permanent'], from the '-permanent' id suffix).
"""
import json
import logging
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402
import catalog as C  # noqa: E402

log = logging.getLogger('runes')
CFG_PATH = os.path.join(ROOT, 'config', 'archetypes.json')
_cfg = None
_logged = set()


def config(path=None):
    """config/archetypes.json, read once (F5 reloads the mod, and with it this file)."""
    global _cfg
    if path:
        return json.load(open(path, encoding='utf-8'))
    if _cfg is None:
        _cfg = json.load(open(CFG_PATH, encoding='utf-8'))
        log.info('runes: %d archetypes from %s (%s)', len(_cfg['archetypes']), CFG_PATH,
                 ', '.join(a['name'] for a in _cfg['archetypes'].values()))
    return _cfg


def persistent(cat, ids, ctx):
    """What survives the boss: everything but floor runes (permanent runes stay)."""
    perm = set(ctx.get('permanent') or ())
    return [i for i in ids if (cat.items.get(i) or {}).get('typeName') != 'rune' or i in perm]


def commitment(cat, ids, ctx, cfg=None):
    """{archetype key: how committed the build is}. Core runes count 1 when permanent, 0.5 when only for this floor;
    support runes and the archetype's trinkets count less. Returns (scores, leading key or None)."""
    cfg = cfg or config()
    c = cfg['commit']
    perm = Counter(i for i in ids if i in set(ctx.get('permanent') or ()))
    have = Counter(ids)
    out = {}
    for key, a in cfg['archetypes'].items():
        s = 0.0
        for r in a['core']:
            p = min(perm.get(r, 0), have.get(r, 0))
            s += p * c['permanent_core'] + (have.get(r, 0) - p) * c['floor_core']
        s += sum(have.get(r, 0) for r in a.get('support', ())) * c['support']
        s += sum(have.get(t, 0) for t in a.get('trinkets', ())) * c['trinket']
        out[key] = round(s, 3)
    lead = max(out, key=out.get) if out else None
    return out, (lead if lead and out[lead] >= c['threshold'] else None)


def _balance(ids, cfg):
    have = Counter(ids)
    wave = sum(have.get(r, 0) for r in cfg['wave_clear'])
    boss = sum(have.get(r, 0) for r in cfg['boss_damage'])
    return wave, boss


def fit(cat, ids, ctx, rune, cfg=None, commit=None):
    """(fit in about -0.5..1, reason text, archetype key or None) of adding `rune` to the build."""
    return _fit(cat, ids, ctx, rune, cfg, commit)[:3]


def short_name(a):
    """An archetype's one-word name for the gate ('Elemental' for Elemental spread): config "short", else its name."""
    return a.get('short') or a['name']


def _fit(cat, ids, ctx, rune, cfg=None, commit=None):
    """fit() plus a short label for the gate: the build's short name ('Holy'), 'Off-build', 'Trap'..."""
    cfg = cfg or config()
    V = cfg['value']
    risky = cfg.get('risky') or {}
    if rune in risky.get('runes', ()):                 # -30% max HP: against any build
        return risky.get('value', -0.6), 'cuts max HP by 30%: a trap for any build', None, 'Trap'
    scores, lead = commit or commitment(cat, ids, ctx, cfg)
    stage = ctx.get('stage', 0) or 0
    have = Counter(ids)
    cands = []                                         # (value, reason, archetype, short label)
    for key, a in cfg['archetypes'].items():
        rule = (a.get('rules') or {}).get(rune, {})
        if rune in a['core']:
            v = V['core'] * a['evidence']
            why, short = 'pivot into %s (core rune)' % a['name'], short_name(a)
            if rule.get('needs_any') and not any(have.get(x) for x in rule['needs_any']):
                v *= rule['without']
                why = rule.get('without_why', why)
            if rule.get('fade_per_stage'):
                f = max(rule.get('min', 0.0), 1.0 - rule['fade_per_stage'] * stage)
                if f < 1.0:
                    v *= f
                    why += '; ' + rule.get('fade_why', 'weaker later')
            if stage < rule.get('not_before_stage', 0):
                v = rule['early']
                why, short = rule.get('early_why', 'too early'), 'Too early'
            elif lead == key:
                v += V['committed_core']
                why = 'stacks your %s build (core)' % a['name']
            elif not lead and v > 0 and scores.get(key, 0) >= cfg['commit']['lean']:
                v += V.get('lean_core', 0.0)              # you have some of it already: above a survival pick
                why = 'builds on your %s runes (core)' % a['name']
            elif lead and v > 0:
                v *= V['pivot_away']
                why += ', away from your %s build' % cfg['archetypes'][lead]['name']
            cands.append((v, why + '. Next: ' + a['next'], key, short))
        elif rune in a.get('support', ()) and scores.get(key, 0) >= cfg['commit']['lean']:
            share = min(scores[key], 2.0) / 2.0
            v = V['support_min'] + (V['support_max'] - V['support_min']) * share
            v -= 0.01 * a['support'].index(rune)      # list order breaks ties (one value point per place), as for gems
            cands.append((v, 'supports your %s build' % a['name'], key, short_name(a)))
    g = cfg['general'].get(rune)
    if isinstance(g, dict):
        v = g['value']
        if g.get('fade_per_stage'):
            v = max(g.get('min', 0.0), v - g['fade_per_stage'] * stage)
        if g.get('max_useful') is not None and have.get(rune, 0) >= g['max_useful']:
            v = 0.05
        why = g['why'] if g.get('short') else 'flexible pick: ' + g['why']
        if lead and not g.get('keep_committed'):         # survival (Goliath) matters to every build
            v *= V['committed_general']
        cands.append((v, why, None, g.get('short', 'Flexible')))
    if cands:
        v, why, key, short = max(cands, key=lambda x: x[0])
    elif lead:
        v, why, key = V['off_build'], 'off-build: dilutes your %s build' % cfg['archetypes'][lead]['name'], None
        short = 'Off-build'
    else:
        v, why, key, short = 0.0, 'no build direction', None, 'No build'
    wave, boss = _balance(ids, cfg)                    # wave clear and boss damage are separate problems
    if rune in cfg['boss_damage'] and wave - boss >= V['balance_gap']:
        v += V['balance_bonus']
        why += '; adds the boss damage the build lacks'
    elif rune in cfg['wave_clear'] and boss - wave >= V['balance_gap']:
        v += V['balance_bonus']
        why += '; adds the wave clear the build lacks'
    if rune == 'rune_holycollapse' and not boss:
        why += ' (no boss damage yet: it barely hurts bosses)'
    v, why = _weight_cost(cat, rune, cfg, scores, lead, v, why)
    return v, why, key, short


def _weight_cost(cat, rune, cfg, scores, lead, v, why):
    """Weight divides fire rate (docs/FORMULAS.md: ReloadSpeed / (1 + weight/100)), so a build whose archetype
    "cuts" weight (Status: burn and plague scale with hits) pays for a heavy rune it did not ask for: value minus
    weight_cost per +100 weight. Its own core and support runes are exempt (their weight is the price of the build,
    already weighed in their place on the list). Applies to the committed archetype, or the one the build leans
    toward."""
    key = lead
    if not key and scores:
        lean = max(scores, key=scores.get)
        key = lean if scores[lean] >= cfg['commit']['lean'] else None
    a = cfg['archetypes'].get(key) if key else None
    if not a or 'weight' not in a.get('cuts', ()) or rune in a['core'] or rune in a.get('support', ()):
        return v, why
    weight = sum(b['amount'] for b in (cat.items.get(rune) or {}).get('bonuses', ()) if b['type'] == 'weight')
    if weight <= 0:
        return v, why
    v -= cfg['value'].get('weight_cost', 0.0) * weight / 100.0
    return v, why + '; +%g weight: fire rate ÷%.2g' % (weight, 1 + weight / 100.0)


def build_value(cat, ids, ctx, iid, next_floor=False, cfg=None, commit=None):
    """What `iid` is worth to the build: dict(id, name, value, why, short, archetype, build, fit); `short` is a
    word or two for the gate (the build's short name, 'Off-build', 'Trap'), '' when there is nothing to say.

    value is 0-100, None = nothing to say (not build gear, unknown id); build = the name of what it feeds (an
    archetype, or an owned rune whose extension it is). next_floor=True: judged on what persists, one floor later
    (the permanent pick after the boss, bans for the next floor)."""
    cfg = cfg or config()
    build = persistent(cat, ids, ctx) if next_floor else list(ids)
    c = dict(ctx, stage=(ctx.get('stage', 0) or 0) + 1) if next_floor else ctx
    kind = C.item_kind(cat, iid)
    row = dict(id=iid, name=cat.name(iid) if kind else iid, value=None, why='', short='', archetype=None, build=None,
               fit=None)
    if kind is None:
        row['why'] = 'not in the catalog'
    elif kind == 'rune':
        f, why, key, short = _fit(cat, build, c, iid, cfg, commit or commitment(cat, build, c, cfg))
        row.update(value=f * 100, why=why, short=short, archetype=key, fit=f,
                   build=cfg['archetypes'][key]['name'] if key else None)
    else:
        key = build_archetype(cat, build, c, cfg)
        a = cfg['archetypes'][key] if key else None
        gems = list(a.get('gems', ())) if a else []
        if kind == 'gem' and iid in gems:
            row.update(value=cfg['gear'] - gems.index(iid), why='feeds your %s build' % a['name'], archetype=key,
                       build=a['name'], short=short_name(a))
        else:
            serves = build_items(cat, build, c, [iid], cfg).get(iid)
            if serves:
                row.update(value=cfg['gear'], why='feeds your %s build' % serves, build=serves,
                           short=short_name(a) if a and serves == a['name'] else serves,
                           archetype=key if a and serves == a['name'] else None)
    return row


def rank_runes(cat, ids, ctx, options, next_floor=False):
    """Rank rune options by build value, best first (rows of build_value; unknown ids last, value None)."""
    cfg = config()
    build = persistent(cat, ids, ctx) if next_floor else list(ids)
    c = dict(ctx, stage=(ctx.get('stage', 0) or 0) + 1) if next_floor else ctx
    commit = commitment(cat, build, c, cfg)
    rows = [build_value(cat, build, c, o, cfg=cfg, commit=commit) for o in options]
    rows.sort(key=lambda r: -(r['value'] if r['value'] is not None else -1e9))
    _log_ranking(commit, rows, next_floor, c.get('stage', 0))
    return rows


def build_archetype(cat, ids, ctx, cfg):
    """Key of the committed archetype or, while none is, the one the build leans toward; None."""
    scores, lead = commitment(cat, ids, ctx, cfg)
    if not lead:
        lean = max(scores, key=scores.get) if scores else None
        lead = lean if lean and scores[lean] >= cfg['commit']['lean'] else None
    return lead


def build_items(cat, ids, ctx, item_ids, cfg=None):
    """{item id: archetype name} for the items among item_ids that bring the build's archetype online: its
    trinkets, the extension trinket of one of its core runes (associatedRune), an item with one of its
    bonuses (config "bonuses", e.g. holy cooldown for the Holy build), or an item that multiplies one of its
    gems (config "gems": a gem buff, or priests dropping two, e.g. the Eye of Saint Foy's Holy gems for the Holy
    build; it was rated as a flat special effect and skipped for a reroll). Also, whatever archetype leads: the
    extension trinket of a rune you own (e.g. the Bash Gem with a permanent Holy Bash in another build),
    named after that rune: it was skipped for "build gear" of the lead archetype before."""
    cfg = cfg or config()
    key = build_archetype(cat, ids, ctx, cfg)
    a = cfg['archetypes'][key] if key else None
    owned = set(ids)
    out = {}
    for i in item_ids:
        it = cat.items.get(i) or {}
        rune = it.get('associatedRune')
        if a and (i in a.get('trinkets', ()) or rune in a['core']
                  or any(b['amount'] > 0 and (b['type'] in a.get('bonuses', ())
                                              or C.gem_of_bonus(cat, b['type']) in a.get('gems', ()))
                         or b['amount'] < 0 and b['type'] in a.get('cuts', ()) and not _cuts_hp(it)
                         for b in it.get('bonuses', ()))):
            out[i] = a['name']
        elif rune and rune != i and rune in owned:
            out[i] = cat.name(rune)
    return out


def _cuts_hp(it):
    """The item costs max HP (Glass Nail: -50 weight, -20% max HP): a trade like the risky runes, not gear."""
    return any(b['type'] == 'healthMultiplier' and b['amount'] < 0 for b in it.get('bonuses', ()))


def build_gems(cat, ids, ctx, cfg=None):
    """Gem ids the build's archetype relies on (its "gems" in config/archetypes.json), for the committed archetype
    or, while none is, the one the build leans toward. Vendors get these last (advice.gems_to_hand_over)."""
    cfg = cfg or config()
    lead = build_archetype(cat, ids, ctx, cfg)
    return set(cfg['archetypes'][lead].get('gems', ())) if lead else set()


def _cap(text):
    return text[:1].upper() + text[1:]


def describe(cat, ids, ctx):
    """The build direction for the info panel, as it changes over a run:
      open       nothing chosen yet: which builds make sense now, named by their short name and ranked by their best
                 core rune's fit (so timing and prerequisites count), and the flexible picks until one shows up;
      leaning    one archetype ahead but not committed: the core runes that commit it (core_label), then what follows;
      committed  a permanent core rune: what to seek, the main risk, and how deep in it you are (1-3).
    Returns dict(state, name, strength, rows=[(label, text, dim)], seek, stats): rows are short phrases separated
    by ' · ' (the demon's news and the log); seek (runes, seek_runes) and stats (stat_items) are the panel's
    single words (panel_word). Open leaves seek and stats empty: the panel says just 'Open'."""
    cfg = config()
    scores, lead = commitment(cat, ids, ctx, cfg)
    if lead:
        a = cfg['archetypes'][lead]
        s = scores[lead]
        return dict(state='committed', name=short_name(a), strength=1 if s < 2 else 2 if s < 3 else 3,
                    rows=[('Seek', _phrases(a['next']), False), ('Risk', _cap(a['risk']), True)],
                    seek=_words(cat, seek_runes(cat, a), a), stats=_words(cat, stat_items(cat, a), a))
    lean = max(scores, key=scores.get) if scores else None
    if lean and scores[lean] >= cfg['commit']['lean']:
        a = cfg['archetypes'][lean]
        have = set(ids)
        return dict(state='leaning', name=short_name(a), strength=0,
                    rows=[('Commit', a.get('core_label') or ' · '.join(cat.name(r) for r in a['core']), False),
                          ('Then', _phrases(a['next']), False)],
                    seek=_words(cat, [r for r in a['core'] if r in cat.items and r not in have] or seek_runes(cat, a), a),
                    stats=_words(cat, stat_items(cat, a), a))
    best = {}                                          # build -> its best core rune's fit now
    for a in cfg['archetypes'].values():               # the build's best core rune's fit now (timing counts)
        for r in a['core']:
            if r in cat.items:
                f = fit(cat, ids, ctx, r, cfg, (scores, lead))[0]
                if f > best.get(short_name(a), -1e9):
                    best[short_name(a)] = f
    good = [b for b in sorted(best, key=lambda b: -best[b]) if best[b] > 0][:4]
    general = [r for r in cfg['general'] if r in cat.items][:2]
    rows = [('Pivot', ' · '.join(good), False)] if good else []        # builds, not runes: one Holy build
    rows.append(('Until', ' · '.join(cat.name(r) for r in general), False))
    # the panel says just 'Open' until a build is chosen: no seek words, no stats (the rows are for the demon's line)
    return dict(state='open', name='Open build', strength=0, rows=rows, seek=[], stats=[])


def seek_runes(cat, a):
    """Rune ids the panel shows for an archetype, best first: the runes its "next" names (matched by their game
    name, 'more Holy Bash' -> Holy Bash), else its core runes ('Holy runes' names none)."""
    by_name = {cat.name(i).lower(): i for i, it in cat.items.items() if it.get('typeName') == 'rune'}
    out = []
    for p in a['next'].split(','):
        p = p.strip().lower()
        p = p[5:] if p.startswith('more ') else p
        if p in by_name and by_name[p] not in out:
            out.append(by_name[p])
    return out or [r for r in a['core'] if r in cat.items]


def stat_items(cat, a):
    """What the panel shows as the archetype's stat priorities, best first: its gems, then 'less_weight' when it
    cuts weight. At most two."""
    out = [g for g in a.get('gems', ()) if g in cat.items]
    if 'weight' in a.get('cuts', ()):
        out.append('less_weight')
    return out[:2]


def panel_word(cat, iid, heading=''):
    """The word the panel uses for an item: a rune's game name, without 'Holy ' under the Holy heading ('Bash'),
    a gem's stat ('Fire rate'), '−Weight' for less weight."""
    if iid == 'less_weight':
        return '−Weight'
    name = cat.name(iid)
    if C.item_kind(cat, iid) == 'gem':
        return name[:-4] if name.lower().endswith(' gem') else name
    return name[5:] if heading == 'Holy' and name.startswith('Holy ') and len(name) > 5 else name


def _words(cat, iids, a=None):
    """The panel's words for ids, in order, each word once (the panel never shows the same name twice)."""
    words = []
    for i in iids:
        w = panel_word(cat, i, short_name(a) if a else '')
        if w not in words:
            words.append(w)
    return words


def _phrases(text):
    """'more Holy Bash, armor, Holy CDR' -> 'More Holy Bash · Armor · Holy CDR'."""
    return ' · '.join(_cap(p.strip()) for p in text.split(',') if p.strip())


def _log_ranking(commit, rows, next_floor, stage):
    scores, lead = commit
    key = (tuple(r['id'] for r in rows), lead, next_floor, stage)
    if key in _logged or len(rows) > 6:              # whole-pool rankings (ban math) are not logged one by one
        return
    if len(_logged) > 500:
        _logged.clear()
    _logged.add(key)
    log.info('runes: %s, %s floor %d -> %s', ('build %s' % lead) if lead else 'no build committed',
             'next' if next_floor else 'this', stage + 1,
             '; '.join('%s: %s (value %.0f)' % (r['name'], r['why'], r['value'])
                       for r in rows if r['value'] is not None))
