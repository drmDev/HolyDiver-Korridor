"""What should the player do? Every decision ranks options by one measure, holy.gain: how much an option raises the
holy damage per second of what you hold in an average level fight at your stage (holy.py's crowd model, capped at
the enemy HP the level sends; docs/ADVICE.md explains it in plain words). An option that adds nothing does
not help Holy. A row is a holy.gain dict (id, name, value, pct, grows, why, short) priced by `gain`: an option that
costs max HP helps only when its holy gain beats the HP it takes (HP_PRICE); shop rows add price and currency.

  gate             take the biggest gain; nothing helps or a tie: the fallback's pick, else no pick
  fallback         when Holy gives no answer: heal below 40% HP, Lightning with a holy effect, more gun damage,
                   more armor, more regen; never Aura or Portals
  rune gate reroll with dice, reroll when no offered rune helps; before Holy, a rune good for many holy builds
                   (keeper: +5% for 2+ of Bash, Bullet, Collapse, Cleanse, Fervor) is the pick and keeps the dice
  Damocles steer   early, holding Damocles with no permanent holy rune: Holy Bash first at gates, the permanent
                   pick, the rune wall and the panel's wants (steer)
  permanent pick   the biggest gain on what survives the boss
  rune wall        ban what does nothing for Holy, favor what adds +10% or more, leave the rest
  shop             three tiers bought in order while the purse pays (Holy gear, lifesavers, good gear); reroll while
                   the pool holds anything affordable; with plenty of dice, heavy hitters first, then the upgrade hunt
  cups             the gem with the biggest gain; none helps: the fallback's pick
  gem handover     the gem whose loss costs the least holy damage, then the one the fallback values least; at most
                   GEM_CAP of a type, never the last REGEN_KEEP Regen gems
  Turks deal       the best helping offer: a gem offer judged as the trade (net holy change, TURKS_SHARE or more), an
                   item ok when it adds more than the gems cost"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog as C  # noqa: E402
import holy  # noqa: E402
import survival  # noqa: E402
import target as TG  # noqa: E402


FAVOR_SHARE = 0.10                     # the rune wall favors a rune that adds this share of your holy damage or more
HP_PRICE = 2.0                         # an option that costs max HP must add this many times the share it takes
                                       # (Passion, -30% max HP: +60% holy or more), or it does not help: less max HP
                                       # is a real risk of dying, which the damage model does not see (was 1)
HP_CAP = 30                            # never advise an option that takes your max HP cost items past this many percent
                                       # in all (healthMultiplier): one nail, not two (2026-12-10: Iron Nail, then
                                       # True Nail advised: -50% max HP)
HURT_SHARE = 0.4                       # the fallback heals first below this share of max HP
REGEN_GEM_HEAL = 5                     # Player.GetItem: a regen gem heals 5 x Regen() at once (x2 with regenGemBuff)
NEVER = ('aura', 'portals')            # never a fallback pick: Aura slows bullets until they vanish, Portals fire from a
                                       # random lane (single target: about a quarter of the hits)
CHAINS = 'lightning'                   # Lightning chains every hit, holy hits too, to nearby enemies (not to the one hit)
FALLBACK_WORDS = ('Heal', 'Chains holy hits', 'More shot damage', 'More armor', 'More regen')
LESS_LOSS = (None, None, 'Other slows your shots', 'Other costs armor', 'Other costs regen')
# Survival's fallback: defense before shot damage (the measure already counts armor, regen and max HP, so this decides
# only between options that add none of them, or tie)
SURVIVAL_WORDS = ('Heal', 'More armor', 'More regen', 'More max HP', 'More shot damage')
SURVIVAL_LESS = (None, 'Other costs armor', 'Other costs regen', 'Other costs max HP', 'Other slows your shots')


def measure(ctx):
    """The calculator ctx's target ranks by (target.py): holy (holy damage per second) or survival (defense x the
    damage armor and regen deal). Both give score-like totals, gain rows, held / words / describe."""
    return survival if TG.survival(ctx) else holy


def _score(cat, ids, ctx):
    """The measure's total for ids (holy_dps for Holy, survival.score for Survival)."""
    return survival.score(cat, ids, ctx) if TG.survival(ctx) else holy.holy_dps(cat, ids, ctx)


def gain(cat, ids, ctx, option):
    """measure(ctx).gain (holy.gain for Holy), priced: an option that lowers your max HP (Passion, Hystery, the nails: healthMultiplier) helps
    only when its holy gain share is at least HP_PRICE x the share of max HP it takes. Then its words say both
    ('+35% holy, -30% HP'); otherwise its value is 0 ('Not worth -30% HP'; raw_value keeps what it would add)."""
    return _price(cat, ids, ctx, measure(ctx).gain(cat, ids, ctx, option))


def _price(cat, ids, ctx, row):
    """advice.gain's max HP price on a holy.gain row (see gain). Survival's score already counts max HP (defense),
    so there only the HP_CAP applies."""
    if row['kind'] is None:
        return row
    M = measure(ctx)
    before = holy.vitals(cat, ids, ctx)['hp']
    after = holy.vitals(cat, list(ids or ()) + [row['id']], ctx)['hp']
    cost = 1 - after / before if before > 0 and after < before else 0.0
    if cost <= 0 or row['value'] <= holy.HELPS:  # no gain: its words stay 'Nothing for Bash'
        return row
    if M is survival and C.totals(cat, [C.norm_id(i) for i in list(ids or ()) + [row['id']]])['healthMultiplier'] >= -HP_CAP:
        return row
    row = dict(row, hp_cost=cost, raw_value=row['value'])
    lost = '-%d%% HP' % round(cost * 100)
    total = -C.totals(cat, [C.norm_id(i) for i in list(ids or ()) + [row['id']]])['healthMultiplier']
    if total > HP_CAP:                          # past the cap in all: never, whatever it adds
        words = 'Too much max HP lost (-%d%%)' % round(total)
        row.update(value=0.0, short=words, why='%s (%s)' % (words, M.pct_words(row['pct'])) if row['pct'] is not None
                   else words)
    elif row['pct'] is not None and row['pct'] >= HP_PRICE * cost:
        row.update(short='%s, %s' % (row['short'], lost), why='%s, %s' % (row['why'], lost))
    else:
        worth = M.pct_words(row['pct']) if row['pct'] is not None else ''
        row.update(value=0.0, short='Not worth ' + lost,
                   why='Not worth %s%s' % (lost, ' (%s)' % worth if worth else ''))
    return row


PICK_SHARE = 0.01                      # a green Holy pick adds at least this share of your holy damage (or starts Holy):
                                       # gates, rerolls, the permanent pick, cups, shop Holy gear, Turks, the panel's
                                       # wants. Less is inside the model's error (2026-12-10: a Fire Rate Gem at +0.02%
                                       # showed green); the fallback chooses instead


def helps(row):
    """It adds anything at all (the rune wall keeps such a rune: only one that adds nothing is banned)."""
    return row['value'] > holy.HELPS


def worth(row):
    """Worth a green Holy pick: it starts Holy, or adds PICK_SHARE (1%) or more of your holy damage."""
    return helps(row) and (row.get('pct') is None or row['pct'] >= PICK_SHARE)


def takes(ctx, row):
    """A gate's or the cups' pick: worth it (worth), or in a Survival run anything that helps at all. Survival's
    alternatives at a gem gate mostly add nothing (a Damage or Fire Rate gem), and a small gain beats the fallback's
    shot damage: 2026-12-11, run 28 stage 3, Holy Gem at +<1% survival (it feeds Holy Bash: 3 Holy Bash, Damocles)
    lost to the Damage and Fire Rate gems four times ('Under 1% for survival; fallback: More shot damage')."""
    return worth(row) or (TG.survival(ctx) and helps(row))


def last_stage(ctx):
    """True on the run's last stage: no later stage for a die, a floor rune or a permanent pick to serve."""
    return int((ctx or {}).get('stage') or 0) >= holy.STAGES - 1


def is_rune(cat, iid):
    return C.item_kind(cat, C.norm_id(iid)) == 'rune'


def all_runes(cat, exclude=()):
    """Every rune id of the catalog, but those in `exclude`."""
    return [i for i, it in cat.items.items() if it.get('typeName') == 'rune' and i not in exclude]


def never(cat, iid):
    """Aura or Portals (NEVER): never a fallback pick, a keeper or good gear."""
    T = C.totals(cat, [C.norm_id(iid)])
    return any(T[t] > 0 for t in NEVER)


def _stat_deltas(cat, ids, ctx, iid):
    """What taking `iid` adds to (gun damage per second, armor, regen, max HP), each rounded to 6 places."""
    after = list(ids) + [iid]
    base_v, new_v = holy.vitals(cat, ids, ctx), holy.vitals(cat, after, ctx)
    gun = holy.holy_dps(cat, after, ctx)['gun'] - holy.holy_dps(cat, ids, ctx)['gun']
    return (round(gun, 6), round(new_v['armor'] - base_v['armor'], 6), round(new_v['regen'] - base_v['regen'], 6),
            round(new_v['hp'] - base_v['hp'], 6))


def stages_ahead(ctx):
    """The stages a pick made now serves: the next one to the last (a permanent rune or a wall page is chosen between
    stages, with GameSave.currentStage still on the one just finished); the last stage itself at the end."""
    st = int((ctx or {}).get('stage') or 0)
    return list(range(min(st + 1, holy.STAGES - 1), holy.STAGES))


def at_stage(ctx, stage):
    """ctx at another stage; the level is known only for the stage you are on (the route picks the next ones)."""
    now = (ctx or {}).get('stage') or 0
    c = dict(ctx or {}, stage=stage)
    c.setdefault('eye_stage', now)          # an Eye's gems are counted from the stage you are on (holy.eye_gems)
    if stage != now:
        c.pop('level', None)
    return c


def run_gain(cat, ids, ctx, option):
    """gain for something you keep for the rest of the run (the permanent rune, a wall page), judged on what you keep
    past the boss (persistent: floor runes go) and averaged over the stages ahead (stages_ahead), then priced. A hit
    that overkills the stage just finished can still pay on the tougher stages to come. stages = the stages
    averaged."""
    ids = persistent(cat, ids, ctx)
    M = measure(ctx)
    rows = [M.gain(cat, ids, at_stage(ctx, s), option) for s in stages_ahead(ctx)]
    first = rows[0]
    if first['kind'] is None:
        return first

    def mean(key):
        vals = [r.get(key) for r in rows]
        return sum(vals) / len(vals) if all(v is not None for v in vals) else None
    row = dict(first, value=mean('value'), before=mean('before'), after=mean('after'), stages=stages_ahead(ctx))
    if 'single' in first:
        row['single'] = mean('single')
    row['grows'] = [w for w in M.PART_WORDS.values() if any(w in r['grows'] for r in rows)]
    row['pct'] = row['value'] / row['before'] if row['before'] > holy.HELPS else None
    if row['value'] > holy.HELPS:
        row['short'], row['why'] = M.words(row['value'], row['pct'], row['grows'], [], [])
    return _price(cat, ids, ctx, row)


def judge(cat, ids, ctx, option, horizon='now'):
    """The one measure every decision ranks by: gain ('now': this stage, on everything you hold) or run_gain ('run':
    what you keep, over the stages ahead); 'kept': the better share of the two, for a gem or gear taken mid-stage (it
    serves this stage with your floor runes, and the stages ahead with what you keep)."""
    if horizon == 'kept':
        now, run = gain(cat, ids, ctx, option), run_gain(cat, ids, ctx, option)
        if run['kind'] is None or (run.get('pct') or 0) <= (now.get('pct') or 0) or not now.get('before'):
            return now
        # the run's share, priced on today's holy damage, so the options of one gate rank on one scale
        return dict(run, value=run['pct'] * now['before'], before=now['before'],
                    after=now['before'] * (1 + run['pct']), horizon='run')
    return (run_gain if horizon == 'run' else gain)(cat, ids, ctx, option)


def loss(cat, ids, ctx, items, stages=None):
    """Holy damage per second lost without `items` (each removed once, when held), averaged over `stages` (default:
    ctx's own stage). The other side of gain: a held rune's share, the cost of handing over gems."""
    rest = list(ids)
    for i in items:
        if i in rest:
            rest.remove(i)
    stages = stages or [(ctx or {}).get('stage') or 0]
    vals = [_score(cat, ids, at_stage(ctx, s))['total']
            - _score(cat, rest, at_stage(ctx, s))['total'] for s in stages]
    return sum(vals) / len(vals)


def share_of(cat, ids, ctx, iid, stages=None):
    """The share of the holy damage `iid` gives in ids (1 - holy without it / holy with it, negative when it hurts),
    averaged over `stages` that have holy damage; None when none has."""
    vals = []
    for s in stages or [(ctx or {}).get('stage') or 0]:
        c = at_stage(ctx, s)
        total = _score(cat, ids, c)['total']
        if total > holy.HELPS:
            vals.append(loss(cat, ids, c, [iid]) / total)
    return sum(vals) / len(vals) if vals else None


def _ranked(cat, ids, ctx, options, over_run=False):
    """judge rows, best first; unknown ids last. over_run: averaged over the stages ahead (run_gain); 'kept': the
    better of now and over the run (judge)."""
    rows = [judge(cat, ids, ctx, o, 'kept' if over_run == 'kept' else 'run' if over_run else 'now') for o in options]
    return sorted(rows, key=lambda r: (r['kind'] is None, -r['value']))


def persistent(cat, ids, ctx):
    """What survives the boss: everything but floor runes (permanent runes stay)."""
    perm = set(ctx.get('permanent') or ())
    return [i for i in ids if not is_rune(cat, i) or i in perm]


def kept_for_run(cat, options):
    """True when no option is a rune: what the gate gives (gems, gear) stays for the run."""
    return not any(is_rune(cat, o) for o in options)


def gate_choice(cat, ids, ctx, options):
    """A gate's options, best first. rows[0]['pick']: a clear winner that helps; else rows[0]['either'] says why it
    is a free choice: 'No Holy option' (nothing helps) or 'Same for Holy' (a tie). A gate with no rune (gems, gear)
    is judged on the better of now and over the run (judge 'kept'): a gem stays, and one that adds little now while
    the stage's supply caps the holy damage pays on the tougher stages (2026-12-11: a Holy Gem at +0.4% now, +1.7% over the run,
    lost to a Regen Gem twice)."""
    rows = _ranked(cat, ids, ctx, options, over_run='kept' if kept_for_run(cat, options) else False)
    if not rows:
        return rows
    steered = _steer_rows(cat, ids, ctx, rows)
    if steered:
        return steered
    top = rows[0]
    clear = len(rows) == 1 or top['value'] > rows[1]['value'] + holy.HELPS
    top['pick'] = takes(ctx, top) and clear
    if not worth(top) and measure(ctx) is holy and not holy.held(cat, ids, ctx):   # no Holy yet: a rune good for many holy builds
        keep = [(k, r) for r in rows if r['kind'] is not None for k in [keeper(cat, ids, ctx, r['id'])] if k]
        if keep:
            k, r = max(keep, key=lambda kr: (len(kr[0]['builds']), kr[0]['score']))
            rows.remove(r)
            rows.insert(0, dict(r, pick=True, keeper=k['builds'], short=k['short'], why=k['why']))
            return rows
    if not top['pick']:
        name = measure(ctx) is holy and 'Holy' or 'survival'
        top['either'] = ('No %s option' % name if not helps(top) else 'Under 1%% for %s' % name
                         if not takes(ctx, top) else 'Same for %s' % name)
        tied = [r['id'] for r in rows if r['kind'] is not None
                and (not takes(ctx, top) or r['value'] >= top['value'] - holy.HELPS)]   # all under 1%: all alike
        top['fallback'] = fallback(cat, ids, ctx, tied)
    return rows


def pickup_heal(cat, ids, ctx, iid):
    """HP taking `iid` heals at once (docs/FORMULAS.md, Healing on pickup): a regen gem 5 x Regen() (with the gem;
    x2 with regenGemBuff), more max HP heals by the increase (healthMultiplier scales current HP instead). 0 when
    ctx has no current HP."""
    hp = (ctx or {}).get('hp')
    if hp is None:
        return 0.0
    before, after = holy.vitals(cat, ids, ctx), holy.vitals(cat, list(ids) + [iid], ctx)
    S, T = C.totals(cat, [C.norm_id(iid)]), C.totals(cat, ids)
    heal = 0.0
    if C.item_kind(cat, C.norm_id(iid)) == 'gem' and S['regen'] > 0:
        heal = REGEN_GEM_HEAL * after['regen'] * (2 if T['regenGemBuff'] > 0 else 1)
    if S['healthMultiplier']:
        heal += hp * (after['hp'] / before['hp'] - 1) if before['hp'] > 0 else 0.0
    else:
        heal += max(0.0, after['hp'] - before['hp'])
    return max(0.0, min(heal, after['hp'] - hp))


def hurt(cat, ids, ctx):
    """Below HURT_SHARE of max HP (False when ctx has no current HP): the fallback heals first."""
    hp = (ctx or {}).get('hp')
    top = holy.vitals(cat, ids, ctx)['hp']
    return hp is not None and top > 0 and hp < HURT_SHARE * top


def _fallback_key(cat, ids, ctx, iid, hurt, chains):
    """What `iid` adds, rule by rule (FALLBACK_WORDS order): heal on pickup (only when hurt), Lightning (only with a
    holy effect), gun damage per second, armor, regen. Survival (SURVIVAL_WORDS): heal, armor, regen, max HP, gun."""
    if TG.survival(ctx):
        gun, armor, regen, hp = _stat_deltas(cat, ids, ctx, iid)
        return (round(pickup_heal(cat, ids, ctx, iid), 6) if hurt else 0.0, armor, regen, hp, gun)
    return (round(pickup_heal(cat, ids, ctx, iid), 6) if hurt else 0.0,
            1.0 if chains and C.totals(cat, [C.norm_id(iid)])[CHAINS] > 0 else 0.0) \
        + _stat_deltas(cat, ids, ctx, iid)[:3]


def fallback(cat, ids, ctx, options):
    """When Holy gives no answer (nothing helps, or a tie): dict(id, name, why) or None (still a free choice).
    The rules, in order, each only when the ones before it tie: below HURT_SHARE of max HP the biggest heal on
    pickup ('Heal'); Lightning while you have a holy effect ('Chains holy hits'); the most gun damage per second
    ('More shot damage', or 'Other slows your shots' when it adds none and the other costs some); then armor, then regen.
    Never Aura or Portals (NEVER), nor an option that costs max HP: beside one, the other option wins
    ('Skip Portals'); unknown ids are left out."""
    ctx = ctx or {}
    known = [C.norm_id(o) for o in dict.fromkeys(options) if C.norm_id(o) in cat.items]
    skip = [o for o in known if never(cat, o) or C.totals(cat, [o])['healthMultiplier'] < 0]   # nor a max HP cost
    fine = [o for o in known if o not in skip]
    if not fine or len(set(known)) < 2:
        return None
    name = lambda i: C.title(cat.name(i))                                     # noqa: E731
    if len(fine) == 1:
        return dict(id=fine[0], name=name(fine[0]), why='Skip ' + name(skip[0]), rule='never')
    low, chains = hurt(cat, ids, ctx), not TG.survival(ctx) and bool(holy.held(cat, ids, ctx))
    keyed = sorted(((_fallback_key(cat, ids, ctx, o, low, chains), o) for o in fine), reverse=True)
    (top, best), (second, _) = keyed[0], keyed[1]
    if top == second:
        return None
    rule = next(i for i in range(len(top)) if top[i] != second[i])
    rules, less = (SURVIVAL_WORDS, SURVIVAL_LESS) if TG.survival(ctx) else (FALLBACK_WORDS, LESS_LOSS)
    why = rules[rule] if top[rule] > 0 else less[rule]
    return dict(id=best, name=name(best), why=why, rule=rules[rule])


REROLL_WORTH = 0.10                    # holding Holy, a die is spent only when a fresh pair is expected to add this
                                       # share of your holy damage (see reroll_worth)
REROLL_PLENTY = 3                      # with this many dice or more, a pair that helps nothing is rerolled whatever a
                                       # fresh pair is expected to add: the worth test only guards the last couple
FLOOR_WEIGHT = 0.25                    # a floor rune serves only the rest of this stage: it vanishes at the boss unless
                                       # you pick it as the permanent rune (counted in full, as run_gain, for that)
_pair_cache = {}


def _row_share(row):
    """What a gain row adds as a share of the holy damage before it; 1 when it starts Holy, 0 when it adds nothing."""
    if row['kind'] is None or row['value'] <= holy.HELPS:
        return 0.0
    return row['value'] / row['before'] if row['before'] > holy.HELPS else 1.0


def reroll_worth(cat, ids, ctx, pool=None):
    """What a fresh pair of runes is expected to be worth, as a share of your holy damage. Floor runes vanish at the
    boss; only the permanent pick (one of the floor runes you hold, judged over the stages ahead on what persists)
    stays. So a rune counts for what it adds this stage, x FLOOR_WEIGHT, plus what it adds to the run as a permanent
    pick beyond the best one you already hold (run_gain). The last stage has no pick after it: its floor runes count
    in full. The pair's worth is the mean of the better of two random runes of `pool` (default: every rune of the
    catalog you do not hold; the gate's real pool is not known)."""
    ctx = ctx or {}
    last = last_stage(ctx)
    key = (tuple(sorted(ids)), tuple(sorted(ctx.get('permanent') or ())), holy.ctx_key(ctx),
           bool(ctx.get('hp') is not None and ctx['hp'] >= holy.vitals(cat, ids, ctx)['hp']),
           id(cat.items), tuple(pool) if pool is not None else None)
    if key not in _pair_cache:
        if len(_pair_cache) >= holy.DPS_CACHE_MAX:
            _pair_cache.clear()
        keep = persistent(cat, ids, ctx)
        floor = [i for i in ids if i not in keep and is_rune(cat, i)]
        held_best = max([_row_share(run_gain(cat, ids, ctx, c)) for c in floor] or [0.0])
        runes = pool if pool is not None else all_runes(cat, exclude=ids)
        values = []
        for r in runes:
            use = _row_share(gain(cat, ids, ctx, r))
            up = 0.0 if last else max(0.0, _row_share(run_gain(cat, ids, ctx, r)) - held_best)
            values.append((1.0 if last else FLOOR_WEIGHT) * use + up)
        values.sort()
        n = len(values)
        # the better of two draws without replacement: the rank-i value wins in (i - 1) of the C(n, 2) pairs
        _pair_cache[key] = sum(v * i for i, v in enumerate(values)) / (n * (n - 1) / 2) if n > 1 else 0.0
    return _pair_cache[key]


def gate_reroll(cat, ids, ctx, offered, dice):
    """For a rune gate while you have dice: dict(reroll, best, dice, why, expected); reroll when no offered rune
    helps and, before you hold Holy, none is good for many holy builds (keeper). Once you hold Holy a die is worth
    spending only while a fresh pair is expected to be worth REROLL_WORTH of your holy damage (`expected`,
    reroll_worth: floor runes vanish at the boss, so mostly what a better permanent pick would add): with a full
    build the best pair is mostly a duplicate for +1%, and the dice are better kept. With REROLL_PLENTY (3) dice or
    more, or on the last stage (a die has no later use there), a pair that does not help is always rerolled. None
    for any other gate or without dice."""
    if not dice or dice <= 0 or len(offered) != 2 or any(C.item_kind(cat, C.norm_id(o)) != 'rune' for o in offered):
        return None
    best = gate_choice(cat, ids, ctx, offered)[0]
    reroll = not worth(best) and not best.get('keeper')
    expected, why = None, best['why']
    if reroll and measure(ctx).held(cat, ids, ctx) and not last_stage(ctx) and dice < REROLL_PLENTY:   # last: spend the die
        expected = reroll_worth(cat, ids, ctx)
        if expected < REROLL_WORTH:
            reroll, why = False, '%s; a new pair adds ~%d%%, keep the dice' % (why, round(100 * expected))
    return dict(reroll=reroll, best=best, dice=int(dice), why=why, expected=expected)


def rank_runes(cat, ids, ctx, options):
    """The permanent pick after a boss: options best first, judged on what survives the boss over the stages it
    serves (run_gain); Holy Bash first while steer says so."""
    rows = _ranked(cat, ids, ctx, options, over_run=True)
    return _steer_rows(cat, ids, ctx, rows) or rows


def holy_kit(cat):
    """Every rune in the catalog that starts a holy effect on its own (Player.HasHoly): the widest Holy build."""
    return [i for i in all_runes(cat) if C.has_holy(C.totals(cat, [i]))]


HOLY_HITS = ('bash', 'bullet', 'collapse', 'hammer')   # the holy hits; laser and fervor ride the gun
DOTS = ('fire', 'plague', 'scar')                      # what the holy hits leave on top (and laser strikes)


def hit_kit(cat):
    """holy_kit without the runes that only ride the gun (Laser, Fervor): their parts, and the fire and plague
    their strikes leave, grow with every gun rune, so nothing would ever be banned."""
    return [i for i in holy_kit(cat)
            if any(holy.holy_dps(cat, [i], dict(stage=0))['parts'][k] > holy.HELPS for k in HOLY_HITS)]


KEEPER_SHARE = 0.05                    # a rune counts for a holy build when it adds this share to its holy damage
KEEPER_BUILDS = 2                      # before Holy, a rune that does so for this many builds keeps the dice


def holy_builds(cat):
    """The holy builds a rune is judged against before you hold Holy: (word, rune) for every rune of holy_kit. The
    word is its holy hit ('Bash'); Laser and Fervor ride the gun during fervor and are one build, 'Fervor' (almost any gun rune helps
    both, so counting them apart would pass a pure gun rune)."""
    hits = set(hit_kit(cat))
    out = []
    for k in holy_kit(cat):
        word = 'Fervor'
        if k in hits:
            parts = holy.holy_dps(cat, [k], dict(stage=0))['parts']
            word = next((holy.PART_WORDS[p] for p in HOLY_HITS if parts[p] > holy.HELPS), 'Holy')
        out.append((word, k))
    return out


def keeper(cat, ids, ctx, option):
    """Before you hold Holy: is `option` a rune good for many holy builds? dict(builds, score, short, why) when it
    adds KEEPER_SHARE (+5%) or more to the holy damage of KEEPER_BUILDS (2) or more holy builds (holy_builds: you
    plus that build's holy rune, priced by gain); score = the sum of those shares. A build of several runes counts
    only when the rune helps every one of them: 'Fervor' needs both Holy Laser and Holy Fervor (Pierce's damage grows
    Fervor's gun but its weight slows the laser). None for a holy rune, a non-rune, Aura or Portals (NEVER), or a rune
    for fewer builds (Giant: Collapse only)."""
    iid = C.norm_id(option)
    if C.item_kind(cat, iid) != 'rune' or C.has_holy(C.totals(cat, [iid])) or never(cat, iid):
        return None
    builds = holy_builds(cat)
    passed, score = {}, {}
    for word, k in builds:
        row = gain(cat, list(ids) + [k], ctx, iid)
        ok = helps(row) and row['pct'] is not None and row['pct'] >= KEEPER_SHARE
        passed[word] = passed.get(word, True) and ok
        score[word] = score.get(word, 0.0) + (row['pct'] if ok else 0.0)
    words = [w for w in passed if passed[w]]
    score = sum(score[w] for w in words)
    if len(words) < KEEPER_BUILDS:
        return None
    short = 'For any Holy' if len(words) == len({w for w, _ in builds}) else 'For ' + ', '.join(words[:2])
    return dict(builds=words, score=score, short=short, why='For %s (no Holy yet)' % ', '.join(words))


STEER_STAGES = 2                       # 'early': the first two stages (and the permanent pick after their bosses)
STEER = (('rune_damocles', 'rune_holybash', 'Damocles'),)   # (held rune, the holy rune it steers to, its word)


def steer(cat, ids, ctx):
    """The holy rune an early held rune steers toward, as (rune, word), else None. Damocles: its armor feeds Holy
    Bash fully and its stored damage (40% of what armor mitigates, docs/RUNES.md) is not in the model, which on its
    own preferred Collapse or Bullet at stages 1-3 (2026-12-10). Only while the build is not set: before stage
    STEER_STAGES, with no permanent holy rune (a floor holy rune goes at the boss, so it does not set the build)."""
    if int((ctx or {}).get('stage') or 0) >= STEER_STAGES or TG.survival(ctx):
        return None
    held = set(ids or ())
    perm = set((ctx or {}).get('permanent') or ())
    if any(C.has_holy(C.totals(cat, [p])) for p in perm if p in cat.items):
        return None
    for have, rune, word in STEER:
        if have in held and rune in cat.items:
            return rune, word
    return None


def _steer_rows(cat, ids, ctx, rows):
    """rows with the steered holy rune (steer) moved first as the pick when it is offered and helps, else None."""
    s = steer(cat, ids, ctx)
    row = next((r for r in rows if s and r['id'] == s[0] and helps(r)), None)
    if row is None:
        return None
    rows = [r for r in rows if r is not row]
    why = '%s: go %s' % (s[1], C.title(cat.name(s[0])))
    if rows and rows[0]['kind'] is not None and rows[0]['value'] > row['value']:
        why += ' (%s %.0f vs %.0f holy/s now)' % (rows[0]['name'], rows[0]['value'], row['value'])
    return [dict(row, pick=True, steer=s[1], short='%s: %s' % (s[1], C.title(cat.name(s[0]))), why=why)] + rows


# The build plan on the info panel, a view of what the evaluator sees (for tuning it while playing): once Holy Bullet
# is the permanent pick, its numbers and the runes that grow it with their gain now and over the run. Every cast flags
# one shot and every bullet of it carries the +800 (docs/FORMULAS.md, Holy Bullet), so the runes are more bullets in
# the shot (Burst), more hits (Lightning) and repeats of the hit (Echo, Shadow); fire rate and flat damage (the
# Damage gem, Strength: the gun's own bullet) add nothing. More casts (holy cooldown) and another holy rune always
# help, so they are not listed.
BULLET_RUNES = ('rune_lightning', 'rune_burst', 'rune_echo', 'rune_shadow')   # Pierce left out: one bullet
                                       # already reaches most lanes, and its weight drags the gun
# Holy Fervor: while fervor is on (its share of the time: duration / cooldown) the gun fires +300% faster and every
# bullet carries the holy damage, so its runes are the gun runes that grow those bullets: the stacks each bullet
# leaves (Fire, Plague), more damage per bullet (Destroyer, Focus), more enemies per bullet (Pierce) and more bullets
# (Burst). Lightning, Echo and Shadow help too but less (+60% and under with Holy Fervor alone, 2026-12-09).
FERVOR_RUNES = ('rune_fire', 'rune_plague', 'rune_destroyer', 'rune_focus', 'rune_pierce', 'rune_burst')
PLANS = (('rune_holybullet', 'Holy Bullet', 'bullet', BULLET_RUNES),     # (rune, title, its holy part, its runes)
         ('rune_holyfervor', 'Holy Fervor', 'fervor', FERVOR_RUNES))


def build_plan(cat, ids, ctx):
    """With Holy Bullet or Holy Fervor as a permanent rune (PLANS; both: the one whose holy part is bigger), what
    the evaluator sees: dict(title, holy = holy damage per second, gun = the gun's (holy_dps), interval = seconds
    between casts, note = one more line for the panel or None, levers = [dict(id, name, now, run, helps)]: each of the
    plan's runes the catalog knows, its gain share now (gain: what a gate judges) and over the stages ahead on what
    you keep (run_gain: the wall and the permanent pick), best over the run first) and the plan's own numbers. Holy
    Bullet: hit = what each bullet of the flagged shot adds, hp = the stage's mean enemy HP, hits = enemies one bullet
    reaches in your lane. Holy Fervor: uptime = the share of the time fervor is on, shots_on / shots_off = the gun's
    bullets per second in fervor and outside it. None for any other build."""
    perm = set((ctx or {}).get('permanent') or ())
    mine = [p for p in PLANS if p[0] in perm] if not TG.survival(ctx) else []
    if not mine:
        return None
    dps = holy.holy_dps(cat, ids, ctx)
    rune, title, part, runes = max(mine, key=lambda p: dps['parts'][p[2]])
    crowd = holy.crowd_at(ctx) or {}
    levers = []
    for rid in runes:
        if rid not in cat.items:
            continue
        now, run = gain(cat, ids, ctx, rid), run_gain(cat, ids, ctx, rid)
        levers.append(dict(id=rid, name=C.title(cat.name(rid)), now=now['pct'] or 0.0, run=run['pct'] or 0.0,
                           helps=worth(now) or worth(run)))
    levers.sort(key=lambda lv: -lv['run'])
    plan = dict(title=title, part=part, holy=dps['total'], gun=dps['gun'], interval=dps['cooldown'], levers=levers,
                note=None)
    if rune == 'rune_holybullet':
        lane = crowd.get('lane30')
        plan.update(hit=dps['bullet']['hit'], hp=crowd.get('hp'),
                    hits=min(dps['bullet']['reach'], lane) if lane is not None else None)
    else:
        on, off = dps['shots']['on'], dps['shots']['off']
        plan.update(uptime=dps['uptime'], shots_on=on, shots_off=off,
                    note='Fervor %d%% · %s vs %s shots/s' % (round(100 * dps['uptime']), '%.3g' % on, '%.3g' % off))
    return plan


WANTS = 3                              # without a plan, the panel lists this many runes the advisor wants next

# What each Holy build looks for: the icons beside its name on the info panel (LOOKS_SHOWN at most), keyed by the
# heading's holy part (holy.describe 'top', or a plan's part). A key is a stat ('armor', 'hp': never ticked off) or
# a rune id without 'rune_' (dropped once you hold that rune, the next one moves up). Picked from run_gain on a start
# of that one holy rune plus 11 gems at stage 3, other holy runes left out (another holy source always helps),
# 2026-12-10: Bash = Armor x 3 (Armor Gem +19%, Damocles +86% is armor), Lightning +99%, Echo +46%, Shadow +30%;
# Bullet: Burst +115%, Lightning, Echo, Shadow; Collapse: max HP (Goliath +178%), Scar +157%, Lightning, Fire;
# Cleanse: Lightning +99%, Echo, Shadow; Laser: Fire +254%, Plague, Destroyer, Scar; Fervor: Fire +296%, Destroyer,
# Plague, Pierce. Lightning and Scar also gained in the pooled runs (run_report --pool: +29% each, 'agrees').
LOOKS_FOR = {
    'bash': ('armor', 'lightning', 'echo', 'shadow'),
    'bullet': ('burst', 'lightning', 'echo', 'shadow'),
    'collapse': ('hp', 'scar', 'lightning', 'fire'),
    'hammer': ('lightning', 'echo', 'shadow'),
    'laser': ('fire', 'plague', 'destroyer', 'scar'),
    'fervor': ('fire', 'destroyer', 'plague', 'pierce'),
}
LOOK_STATS = ('armor', 'hp')
LOOKS_SHOWN = 3


def looks_for(part, ids):
    """The info panel's icon keys for a build whose biggest holy part is `part` (LOOKS_FOR): its stat and runes in
    order, runes you already hold left out, LOOKS_SHOWN at most; [] for an unknown part."""
    held = set(ids or ())
    keys = [k for k in LOOKS_FOR.get(part, ()) if k in LOOK_STATS or 'rune_' + k not in held]
    return keys[:LOOKS_SHOWN]


def evaluate(cat, ids, ctx):
    """The info panel's evaluator view, for tuning: dict(
      title  = the plan's title (build_plan: 'Holy Fervor') while its part is your biggest holy source now
               (holy.SOURCE_PARTS), else None: the heading then names that source (holy.describe: 'Holy Collapse'),
               so it can change within a stage (2026-12-10: a permanent Holy Bullet at 10% of the holy damage named
               the panel while a floor Holy Collapse dealt 77%); the plan's levers and note still show,
      holy   = holy damage per second, shots = your own shots' damage per second (holy_dps 'gun'),
      parts  = [(word, holy per second)] of each holy part that adds, biggest first ('Laser', 'Fire'...),
      held   = [dict(id, name, now, run)] for each rune you hold: its share of the holy damage now (share_of) and,
               averaged over the stages ahead on what you keep, over the run (None for a floor rune: it goes at the
               boss); best over the run first, then floor runes by now,
      wants  = what the advisor steers toward, runes you do not hold that help: the plan's runes (levers) with a
               plan, else the WANTS with the biggest gain over the run (run_gain): [dict(id, name, now, run, helps)],
      note   = the plan's own line or None, plan = build_plan's dict or None).
    None without holy damage."""
    M = measure(ctx)
    dps = _score(cat, ids, ctx)
    if M is holy and dps['total'] <= holy.HELPS:
        return None
    plan = build_plan(cat, ids, ctx)
    keep = persistent(cat, ids, ctx)
    held = []
    for rid in dict.fromkeys(i for i in ids if C.item_kind(cat, i) == 'rune'):
        run = None
        if rid in keep:
            run = share_of(cat, keep, ctx, rid, stages_ahead(ctx)) or 0.0
        held.append(dict(id=rid, name=C.title(cat.name(rid)), now=share_of(cat, ids, ctx, rid) or 0.0, run=run))
    held.sort(key=lambda h: (h['run'] if h['run'] is not None else -1, h['now']), reverse=True)
    mine = set(ids)
    if plan:
        wants = [lv for lv in plan['levers'] if lv['id'] not in mine and lv['helps']]
    else:
        rows = []
        for rid in all_runes(cat, exclude=mine):
            run = run_gain(cat, ids, ctx, rid)
            if worth(run):
                rows.append(dict(id=rid, name=C.title(cat.name(rid)), now=gain(cat, ids, ctx, rid)['pct'] or 0.0,
                                 run=run['pct'] or 0.0, helps=True))
        wants = sorted(rows, key=lambda w: -w['run'])
        s = steer(cat, ids, ctx)
        first = [w for w in wants if s and w['id'] == s[0]]
        wants = (first + [w for w in wants if w not in first])[:WANTS]
    if M is survival:
        for h in held:                           # each rune's share of the seconds you last and of the damage
            h.update(survival.split(cat, ids, ctx, h['id']))
        parts = sorted(((survival.PART_WORDS[p], dps['parts'][p]) for p in survival.DAMAGE_PARTS
                        if dps['parts'][p] > holy.HELPS), key=lambda pv: -pv[1])
        return dict(title=None, holy=dps['damage'], shots=holy.holy_dps(cat, ids, ctx)['gun'], parts=parts,
                    held=held, wants=wants, note='Lasts %.0fs · armor %d · regen %.0f/s' % (
                        dps['defense'], dps['armor'], dps['regen']), plan=None, survival=dps)
    parts = sorted(((holy.PART_WORDS[p], v) for p, v in dps['parts'].items() if v > holy.HELPS),
                   key=lambda pv: -pv[1])
    top = max(holy.SOURCE_PARTS, key=lambda k: dps['parts'][k])
    return dict(title=plan['title'] if plan and plan['part'] == top else None, holy=dps['total'], shots=dps['gun'],
                parts=parts,
                held=held, wants=wants, note=plan['note'] if plan else None, plan=plan)


def wall_marks(cat, ids, ctx, pool):
    """{rune id: dict(mark, row)} for every page of a rune wall or page seller. A ban lasts the run, so 'ban' only a
    rune that adds nothing to what you hold, nor to a holy hit (HOLY_HITS: Bash, Bullet, Collapse, Cleanse) of the
    widest Holy build (hit_kit), nor to the fire and plague stacks those hits leave: it does nothing for Holy. The
    laser and what fervor adds to the gun do not count there: they grow with every gun rune, so nothing would ever
    be banned; once you hold Laser or Fervor, a gun rune helps what you hold and is kept. A rune left for the widest
    build says which hit it is for ('For Collapse'; 'For holy hits' for Fire and Plague). Lightning (CHAINS) is
    never banned: it chains holy hits to the crowd around the target.
    'favor' one that adds FAVOR_SHARE (+10%) or more to the holy damage of what you keep past the boss (a new holy
    rune counts: they all fire on the one trigger), 'leave' the rest (a smaller gain, or no holy damage yet to
    compare with) and any rune the catalog does not know."""
    wide = None
    out = {}
    s = steer(cat, ids, ctx)
    for i in pool:
        row = run_gain(cat, ids, ctx, i)
        if row['kind'] is None:
            mark = 'leave'
        elif s and row['id'] == s[0] and helps(row):
            mark = 'favor'                       # the early steer (Damocles: Holy Bash)
            row = dict(row, steer=s[1], short='%s: %s' % (s[1], C.title(cat.name(s[0]))),
                       why='%s: go %s (%s)' % (s[1], C.title(cat.name(s[0])), row['why']))
        elif helps(row):
            mark = 'favor' if row['pct'] is not None and row['pct'] >= FAVOR_SHARE else 'leave'
        elif (row.get('raw_value') or 0) > holy.HELPS:
            mark = 'leave'                       # it helps, just not enough for its max HP cost yet: may pay later
        elif TG.survival(ctx):
            mark = 'ban'                         # Survival: nothing for defense nor the damage it deals
        elif C.totals(cat, [row['id']])[CHAINS] > 0:
            mark = 'leave'                       # no single-target damage, but it chains every holy hit in a crowd
            row = dict(row, why='Chains holy hits', short='Chains holy hits')
        else:
            if wide is None:
                wide = list(ids) + hit_kit(cat)
                wide_dps = holy.holy_dps(cat, wide, ctx)['raw_parts']        # before the supply cap
            more = holy.holy_dps(cat, wide + [row['id']], ctx)['raw_parts']
            grows = [holy.PART_WORDS[k] for k in HOLY_HITS if more[k] > wide_dps[k] + holy.HELPS]
            stacks = any(more[k] > wide_dps[k] + holy.HELPS for k in DOTS)
            mark = 'leave' if grows or stacks else 'ban'
            if grows or stacks:                  # nothing for you now, but for a holy rune you may still take
                words = 'For ' + ', '.join(grows[:2]) if grows else 'For holy hits'
                row = dict(row, why='%s (%s now)' % (words, row['why']), short=words)
        out[row['id']] = dict(mark=mark, row=row)
    return out


PAGE_ACTS = ('ban', 'favor')          # a page worth paying for: one you will ban or favor once it is shown


def page_payments(acts, paid, gold, price, limit=None):
    """How many pages to pay the page seller for (CatacombsDeal_BanPages: each payment uncovers the next page in the
    seller's order, WaitThenReveal: page i shows once dealCount > i; the ban or favor is free once it shows).
    acts: each page's verdict in that order ('ban', 'favor', 'skip', or 'done' for one already banned or favored);
    paid: payments made (dealCount); limit: the payments the seller takes (maxDeals). Pay up to the last page you will
    ban or favor (the pages before it must be paid through), as far as the gold goes: the pages come before the shelf.
    dict(need: payments to reach every such page, afford: those the gold pays for, cost: afford x price, targets: the
    pages (indexes) those payments show to act on, missed: the ones the gold does not reach). A seller with limit 1
    shows every page for its one payment."""
    if limit == 1:
        # a seller that takes one payment shows every page with it (WaitThenReveal: maxDeals <= 1 uncovers them all;
        # 2026-12-11, a 500 g seller with Haste and Hystery: one payment, both pages)
        want = [i for i, a in enumerate(acts) if a in PAGE_ACTS] if not paid else []
        afford = 1 if want and (gold or 0) >= (price or 0) else 0
        return dict(need=1 if want else 0, afford=afford, cost=afford * (price or 0),
                    targets=want if afford else [], missed=[] if afford else want)
    n = len(acts) if not limit or limit <= 0 else min(len(acts), limit)
    paid = max(0, min(int(paid or 0), n))
    want = [i for i in range(paid, n) if acts[i] in PAGE_ACTS]
    need = want[-1] + 1 - paid if want else 0
    can = int((gold or 0) // price) if price and price > 0 else need
    # short of gold: pay only as far as the last page to act on that the gold reaches (a payment that shows only
    # skip pages is wasted)
    afford = max([i + 1 - paid for i in want if i + 1 - paid <= can], default=0)
    reach = paid + afford
    return dict(need=need, afford=afford, cost=afford * (price or 0), targets=[i for i in want if i < reach],
                missed=[i for i in want if i >= reach])


def _offer(cat, ids, ctx, iid):
    """A shop row: run_gain (gear stays for the run: judged on what you keep over the stages ahead, as the rune
    wall) plus price and currency."""
    it = cat.items.get(C.norm_id(iid)) or {}
    return dict(run_gain(cat, ids, ctx, iid), price=it.get('price') or 0,
                currency='marks' if it.get('currencyName') == 'marks' else 'gold')


def offer_rows(cat, ids, ctx, shelf):
    """One row per shelf item (run_gain plus price and currency), for the plan and the decision log."""
    return [_offer(cat, ids, ctx, i) for i in shelf]


# Shops whose shelf is never rerolled: the imp shop sells imps (Sketches, Depictions) and three gems; a reroll there
# shows more imps, so the shelf says 'done' once its buys are made (2026-12-10). The Turks' shop (constantinople): its
# two shelf items stay for the visit, a reroll only deals new gems for the Turks' trade (2026-12-11, in-game).
NO_REROLL_SHOPS = ('mercs', 'constantinople')

# The shop's three tiers, bought in this order while the purse pays (2026-12-10: the game is hard, and leaving a shop
# with thousands of gold and dice wastes them). 'holy': adds holy damage (green). 'life': a lifesaver, by bonus type
# in this order: an extra life (Rosary), no damage from hazard zones (Bust of Saint Francis), no stun or slow (Bust of
# Saint Louis). 'good': a trinket or gem that makes you shoot harder or last longer (more gun damage per second,
# armor, regen, max HP or move speed), with no max HP cost, no weight and no holy loss. Life and good are gold.
LIFESAVERS = (('revive', 'Extra life'), ('cantTakeDamageZone', 'No hazard damage'),
              ('cantBeStunnedOrSlowed', 'No stun or slow'))
STACKS = ('revive',)                   # a lifesaver that is worth a second copy (the others do nothing twice)
GOOD_WORDS = ('More shot damage', 'More armor', 'More regen', 'More max HP', 'Faster')
GOOD_KINDS = ('trinket', 'gem')
TIERS = ('holy', 'life', 'good')
SHOP_HOLY_MIN = PICK_SHARE             # Holy gear adds at least this share of your holy damage; less is judged as good gear
SHOP_DICE_KEEP = 1                     # before the last stage, with no holy effect yet, the shelf leaves this many dice
                                       # for a rune gate (a gate reroll is how Holy starts)


SURVIVAL_GOOD_WORDS = ('More armor', 'More regen', 'More max HP', 'Faster', 'More shot damage')


def _good_key(cat, ids, ctx, iid):
    """What a 'good' item adds, in GOOD_WORDS order: gun damage per second, armor, regen, max HP, move speed;
    Survival (SURVIVAL_GOOD_WORDS): armor, regen, max HP, move speed, gun damage."""
    gun, armor, regen, hp = _stat_deltas(cat, ids, ctx, iid)
    speed = round(C.totals(cat, [iid])['moveSpeed'], 6)
    return (armor, regen, hp, speed, gun) if TG.survival(ctx) else (gun, armor, regen, hp, speed)


def shop_tier(cat, ids, ctx, row):
    """The shop row with its tier: 'holy' (it helps Holy), 'life' or 'good' (see TIERS) with a rank (lower first) and
    few words of why ('Extra life', 'More shot damage'), else tier None. Holy gear must add SHOP_HOLY_MIN of your holy
    damage (or start Holy): below that it is judged as good gear, which takes nothing with a downside (Lute, +<1% holy
    for its -8 damage, was bought as Holy gear on 2026-12-10)."""
    if worth(row):
        return dict(row, tier='holy', rank=(0,))
    iid = row['id']
    it = cat.items.get(iid) or {}
    if not it or row['value'] < -holy.HELPS:                       # unknown, or it costs holy damage
        return dict(row, tier=None)
    mine, held = C.totals(cat, [iid]), C.totals(cat, ids)
    for n, (bonus, words) in enumerate(LIFESAVERS):
        if mine[bonus] > 0 and (bonus in STACKS or held[bonus] <= 0):
            return dict(row, tier='life', rank=(n,), why=words, short=words)
    if (it.get('typeName') not in GOOD_KINDS or mine['weight'] > 0 or never(cat, iid)
            or any(b['amount'] < 0 and b['type'] != 'weight' for b in it.get('bonuses') or ())):   # a downside
        return dict(row, tier=None)
    key = _good_key(cat, ids, ctx, iid)
    if not any(v > 0 for v in key) or any(v < 0 for v in key):
        return dict(row, tier=None)
    words = (SURVIVAL_GOOD_WORDS if TG.survival(ctx) else GOOD_WORDS)[next(i for i, v in enumerate(key) if v > 0)]
    return dict(row, tier='good', rank=tuple(-v for v in key), why=words, short=words)


TOOTH_GOLD = 10                        # gold per tooth: the shop's TryOfferTeeth sells every tooth at once for teeth x 10
                                       # gold (GainGold) and takes teeth x 10 max HP (the 'sell for 300g' at 30 teeth)
GEM_GOLD = 100                         # a gem sells for 100 gold in a shop, one at a time (the gem row's 'sell for 100g';
                                       # the catalog's sellPrice, this when it has none)


def gem_gold(cat, gem):
    """What one `gem` sells for: its catalog sellPrice, else GEM_GOLD."""
    return (cat.items.get(gem) or {}).get('sellPrice') or GEM_GOLD


def spare_gems(cat, ids, ctx):
    """((gem, n, gold each), ...) the gems you can sell for nothing: those whose sale (all n of the type) costs the
    target nothing now nor over the run (loss: the damage gems in a Survival run, most of them in a Bash build). Regen
    gems keep REGEN_KEEP (they keep you alive, which Holy does not see). Cheapest to lose first: the bigger pile."""
    have = Counter(i for i in ids if C.item_kind(cat, i) == 'gem')
    keep = persistent(cat, ids, ctx)
    out = []
    for g, n in have.items():
        if g == 'gem_regen' and not TG.survival(ctx):
            n = max(0, n - REGEN_KEEP)
        if n <= 0:
            continue
        if loss(cat, ids, ctx, [g] * n) > holy.HELPS or loss(cat, keep, ctx, [g] * n, stages_ahead(ctx)) > holy.HELPS:
            continue
        out.append((g, n, gem_gold(cat, g)))
    return tuple(sorted(out, key=lambda t: (-t[1], t[0])))


def with_spares(cat, ids, ctx):
    """ctx with `spare_gems` (spare_gems) set, so spendable and selling count the gems; kept when already set."""
    ctx = ctx or {}
    return ctx if 'spare_gems' in ctx else dict(ctx, spare_gems=spare_gems(cat, ids, ctx))


def spendable(ctx):
    """The gold a shelf plan may spend: the purse, the spare gems (ctx 'spare_gems', with_spares: gems that add
    nothing, 100 g each) and the teeth (sold all at once, TOOTH_GOLD each), at every stage: the user's call,
    2026-12-11 (teeth were stage 5 on). Stage 2, Survival: 1,781 gold, 30 teeth, 36 gems, Loaded Die at 2,000 went
    unbought. The teeth's max HP is not priced against the buy."""
    ctx = ctx or {}
    gems = sum(n * each for _, n, each in ctx.get('spare_gems') or ())
    return (ctx.get('gold', 0) or 0) + gems + (ctx.get('teeth', 0) or 0) * TOOTH_GOLD


def selling(ctx, cost):
    """What to sell before paying `cost` gold the purse alone does not cover: dict(gems=[(gem, n)], teeth=bool).
    The spare gems first, one at a time (they cost nothing), then the teeth (they cost max HP); nothing when the
    purse pays."""
    ctx = ctx or {}
    short = cost - (ctx.get('gold', 0) or 0)
    gems = []
    for g, n, each in ctx.get('spare_gems') or ():
        if short <= 0:
            break
        take = min(n, -(-short // each))
        gems.append((g, int(take)))
        short -= take * each
    return dict(gems=gems, teeth=short > 0 and bool(ctx.get('teeth')))


def sell_teeth(ctx, cost):
    """True when `cost` gold needs the teeth sold too (the purse and the spare gems do not pay it)."""
    return selling(ctx, cost)['teeth']


def gem_word(cat, gem):
    """'Damage' for gem_damage: the gem's name without ' Gem'."""
    import re
    return re.sub(r'\s+gem$', '', C.title(cat.name(gem)), flags=re.I)


def sell_words(cat, sell):
    """'sell 3 Damage, 1 Fire Rate gems, then the teeth' for a selling() dict; '' when nothing is sold."""
    parts = []
    if sell.get('gems'):
        parts.append('sell %s gem%s' % (', '.join('%d %s' % (n, gem_word(cat, g)) for g, n in sell['gems']),
                                        's' if sum(n for _, n in sell['gems']) > 1 else ''))
    if sell.get('teeth'):
        parts.append('then the teeth' if parts else 'sell the teeth')
    return ', '.join(parts)


SHOP_DICE_PLENTY = 2                   # with this many dice or more a shelf hunts the heavy hitters first: it buys and
                                       # rerolls for heavy items only (heavy) while the pool still holds one; the last
                                       # die's shelf buys the rest. Was 5: 2026-12-11, stage 5 with 4 dice and 10,124
                                       # gold, the advice bought +3-4% items and zero-holy gear (Eye of Saint Eloi 3,200,
                                       # Loaded Die, Ribcage) with the gold the rerolls then needed for Eucharist +21%,
                                       # Candelabra +9%, Foot +9%, Lightning Gem +9%
HEAVY_SHARE = 0.05                     # a heavy hitter: Holy gear adding this share of your holy damage or more (or
                                       # starting Holy), or a lifesaver


def heavy(row):
    """A shop row worth spending gold on before an okay buy while dice are plenty (SHOP_DICE_PLENTY): a lifesaver, or
    Holy gear that starts Holy or adds HEAVY_SHARE or more."""
    return row.get('tier') == 'life' or (row.get('tier') == 'holy'
                                         and (row.get('pct') is None or row['pct'] >= HEAVY_SHARE))


def shop_plan(cat, ids, ctx, shelf, pool, dice, only_one=False, shop=None):
    """dict(buys, reroll, dice, hope, why) for one shop shelf, in tiers (TIERS): Holy gear first, then the
    lifesavers, then good gear, each while the purse pays (only_one: the shop sells one item per visit, the best buy
    only). Each buy row carries its tier. When the purse cannot pay for every Holy item, best means most gain per coin:
    the gold left over buys what a reroll finds (stage 6: a Collapse Gem at 2500 for +6% beat a Bust at 3000 for +7%,
    and both did not fit). With dice, reroll when the shop's pool (not owned, not on the shelf, not bought) holds an
    item of any tier that the purse can still pay for after the buys; before the last stage with no holy effect yet,
    SHOP_DICE_KEEP dice stay for a rune gate. shop: the shop's name (catalog 'shops'); one of NO_REROLL_SHOPS never
    rerolls. With SHOP_DICE_PLENTY dice or more, the heavy hitters come first: while the pool still holds a heavy item
    (heavy) the purse can pay for, the shelf buys only heavy items and rerolls for heavy ones, keeping the gold from
    okay buys; once the pool holds none, the usual plan buys the rest. When that plan leaves no gold for a reroll, the
    upgrade hunt (also SHOP_DICE_PLENTY): the worst buys wait while the pool holds an item that ranks above them
    (better_than) and the purse without them can pay for it (stage 6, 2695 gold: Drums +2% before Orange Horse)."""
    ctx = with_spares(cat, ids, ctx)
    rows = [shop_tier(cat, ids, ctx, r) for r in offer_rows(cat, ids, ctx, shelf)]
    if dice and dice >= SHOP_DICE_PLENTY and shop not in NO_REROLL_SHOPS:
        hunt = _shelf(cat, ids, ctx, shelf, pool, dice, only_one, shop, [r for r in rows if heavy(r)], heavy)
        if hunt['reroll']:
            skipped = [r['name'] for r in rows if r['tier'] and not heavy(r)]
            hunt['why'] = 'Plenty of dice (%d): heavy hitters first%s; %s' % (
                dice, ' (skipped %s)' % ', '.join(skipped) if skipped else '', hunt['why'])
            return hunt
    plan = _shelf(cat, ids, ctx, shelf, pool, dice, only_one, shop, rows, None)
    if dice and dice >= SHOP_DICE_PLENTY and shop not in NO_REROLL_SHOPS and not plan['reroll']:
        buys = plan['buys']
        for k in range(len(buys) - 1, -1, -1):          # drop the worst buys first, as few as finds a target
            dropped = buys[k]
            up = _shelf(cat, ids, ctx, shelf, pool, dice, only_one, shop, buys[:k],
                        lambda r, d=dropped: better_than(r, d))
            if up['reroll']:
                up['why'] = 'Plenty of dice (%d): rerolling for better (skipped %s); %s' % (
                    dice, ', '.join(r['name'] for r in buys[k:]), up['why'])
                return up
    return plan


def shop_rank(row):
    """Sort key of a tiered shop row, best first: tier (TIERS), then holy gain within Holy gear, then the tier's rank."""
    return (TIERS.index(row['tier']), -row['value'] if row['tier'] == 'holy' else 0, row['rank'])


def better_than(row, other):
    """True when the tiered shop row ranks above `other` (shop_rank)."""
    return shop_rank(row) < shop_rank(other)


def _shelf(cat, ids, ctx, shelf, pool, dice, only_one, shop, rows, want):
    """shop_plan for the shelf rows given (tiered); want(row) narrows the reroll targets (None: every tier)."""
    purse = dict(gold=spendable(ctx), marks=ctx.get('marks', 0) or 0)
    holy_rows = [r for r in rows if r['tier'] == 'holy']
    need = {}
    for r in holy_rows:
        need[r['currency']] = need.get(r['currency'], 0) + r['price']
    tight = not only_one and any(n > purse.get(c, 0) for c, n in need.items())
    order = sorted(holy_rows, key=(lambda r: -r['value'] / max(1, r['price'])) if tight else (lambda r: -r['value']))
    order += sorted((r for r in rows if r['tier'] in ('life', 'good')), key=lambda r: (TIERS.index(r['tier']), r['rank']))
    buys = []
    for r in order:
        if r['price'] <= purse[r['currency']]:
            purse[r['currency']] -= r['price']
            buys.append(r)
            if only_one:
                break
    why = ('Survival gear here' if TG.survival(ctx) else 'Holy gear here') if holy_rows and any(r['tier'] == 'holy' for r in buys) else (
        'Good gear here' if buys else 'Nothing to buy here')
    sold = selling(ctx, sum(r['price'] for r in buys if r['currency'] == 'gold'))
    if sold['gems'] or sold['teeth']:
        why += '; ' + sell_words(cat, sold)
    out = dict(buys=buys, reroll=False, dice=int(dice or 0), hope=[], why=why, sell_teeth=sold['teeth'],
               sell_gems=sold['gems'])
    if not dice or dice <= 0 or shop in NO_REROLL_SHOPS:
        return out
    after = list(ids) + [r['id'] for r in buys]
    if not last_stage(ctx) and measure(ctx) is holy and not holy.held(cat, after, ctx) and dice <= SHOP_DICE_KEEP:
        out['why'] = why + '; keeping %d die for a rune gate' % SHOP_DICE_KEEP
        return out
    owned = set(ids) | set(shelf) | {r['id'] for r in buys}
    left = [i for i in dict.fromkeys(pool or ()) if i in cat.items and i not in owned]
    gear = [r for r in (shop_tier(cat, after, ctx, _offer(cat, after, ctx, i)) for i in left)
            if r['tier'] and r['price'] <= purse[r['currency']] and (want is None or want(r))]
    gear.sort(key=shop_rank)
    if gear:
        out.update(reroll=True, hope=[r['name'] for r in gear[:2]],
                   why='Looking for: ' + ', '.join(r['name'] for r in gear[:2]))
    return out


def gem_loss(cat, ids, ctx, gem, n=1):
    """Holy damage per second lost by handing over n gems of `gem`."""
    return loss(cat, ids, ctx, [gem] * n)


def pick_gem(cat, ids, ctx, gems):
    """The cups game: the gem with the biggest gain; when none of them helps, the fallback's pick (None when it has
    none either). Judged as a gem gate (judge 'kept'): the gem stays."""
    rows = [r for r in _ranked(cat, ids, ctx, sorted(set(gems)), over_run='kept') if takes(ctx, r)]
    if rows:
        return rows[0]['id']
    fb = fallback(cat, ids, ctx, sorted(set(gems)))
    return fb['id'] if fb else None


def aim_for(cat, ids, ctx):
    """Before you hold a holy effect, the holy runes a gem's worth is judged with: the steered rune (steer: Damocles
    -> Holy Bash), else every holy hit's rune (hit_kit, as the rune wall's bans). [] once you hold Holy."""
    if TG.survival(ctx) or holy.held(cat, ids, ctx):
        return []
    s = steer(cat, ids, ctx)
    return [s[0]] if s else hit_kit(cat)


GEM_CAP = 3                             # the gem handover takes at most this many of one gem type
REGEN_KEEP = 10                        # Regen adds no holy damage, but you take damage in corridors and boss fights: keep
                                       # this many (a handover or a Turks trade never takes the last ones)


def gems_to_give(cat, ids, ctx, count, cap=GEM_CAP):
    """The gems to hand a vendor that wants `count`: [(gem id, n)] in the order first picked, None when you hold no
    gems. One gem at a time, the one whose loss now costs the least holy damage (then the one the fallback values
    least: gun damage, armor, regen; then the bigger pile), at most `cap` of one type while another type is left:
    regen adds no holy damage but keeps you alive, so the cost is spread ('3 Regen, 1 Fire Rate, 1 Damage').
    Before you hold a holy effect every loss is 0, so the loss is judged with the build you are heading to (aim_for:
    the steered rune, else the holy hits' runes), or the Holy and Armor gems go first."""
    rest = list(ids)
    have = Counter(i for i in rest if C.item_kind(cat, i) == 'gem')
    if not have:
        return None
    aim = aim_for(cat, ids, ctx)
    taken = Counter()
    for _ in range(min(count, sum(have.values()))):
        left = [g for g in have if have[g] > taken[g]]
        under = [g for g in left if taken[g] < cap] or left
        keep = [g for g in under if not (g == 'gem_regen' and have[g] - taken[g] <= REGEN_KEEP)]
        under = keep or under
        g = min(under, key=lambda g: (round(gem_loss(cat, rest + aim, ctx, g), 6),
                                      _fallback_key(cat, rest, ctx, g, False, False), -(have[g] - taken[g])))
        rest.remove(g)
        taken[g] += 1
    order = list(dict.fromkeys(g for g in taken))
    return [(g, taken[g]) for g in order]


TURKS_GEMS = 3                         # a Turks offer that is gems gives this many of its kind (the shelf shows x3)
TURKS_SHARE = PICK_SHARE               # a gem-for-gems trade must add this share of your holy damage (run: +4.2 on ~8,000
                                       # was 0.05%, inside the model's error)


def run_total(cat, ids, ctx):
    """Holy damage per second of what you keep past the boss (persistent), averaged over the stages ahead: the
    base run_gain judges against."""
    keep = persistent(cat, ids, ctx)
    vals = [_score(cat, keep, at_stage(ctx, s))['total'] for s in stages_ahead(ctx)]
    return sum(vals) / len(vals)


def _without(ids, gem, n):
    rest = list(ids)
    for _ in range(n):
        rest.remove(gem)
    return rest


def gem_trade(cat, ids, ctx, offer, gem, need, receive=TURKS_GEMS):
    """Holy damage per second a gem-for-gems Turks offer adds over the run (run_total): you give `need` gems of `gem`
    and get `receive` of `offer`, both in one. 0 when the trade changes nothing."""
    after = _without(ids, gem, need) + [offer] * receive
    return run_total(cat, after, ctx) - run_total(cat, ids, ctx)


def turks_deal(cat, ids, ctx, offers, gem, need, receive=None):
    """The Turks deal (`need` gems of one kind for one offer): dict(pick=the best offer that helps, ok=it adds more
    than the gems cost), None when no offer helps or you hold too few of the gem. An offer that is gems is judged as
    the trade (gem_trade: the gems it gives, net of the gems you give); an item as what it adds, against the gems.
    Both over the run (run_gain, run_total), as the shop: what you get stays for the run."""
    if not gem or Counter(ids)[gem] < need:
        return None
    if gem == 'gem_regen' and Counter(ids)[gem] - need < REGEN_KEEP:     # keep the Regen you need to take hits
        return None
    rows = []
    base = run_total(cat, ids, ctx)
    for o in dict.fromkeys(offers):                    # each offer once: the same gem on three displays is one offer
        if C.item_kind(cat, o) == 'gem':
            value = gem_trade(cat, ids, ctx, o, gem, need, receive or TURKS_GEMS)
            if value < TURKS_SHARE * base:              # too small to count: a trade needs a real share of holy
                continue
            rows.append(dict(id=o, kind='gem', value=value, short='+%s holy/s net' % round(value, 1),
                             why='gems for gems', trade=True))
        else:
            r = judge(cat, ids, ctx, o, 'run')
            if r['kind'] is not None and worth(r) and r['kind'] != 'gem':
                rows.append(dict(r, trade=False))
    rows.sort(key=lambda r: -r['value'])
    if not rows or not worth(rows[0]):
        return None
    pick = rows[0]
    if pick['trade']:
        return dict(pick=pick, ok=True)
    cost = run_total(cat, ids, ctx) - run_total(cat, _without(ids, gem, need), ctx)
    return dict(pick=pick, ok=pick['value'] > cost)


TURKS_DRAW = ('gem_damage', 'gem_reload', 'gem_regen', 'gem_armor', 'gem_holy')   # the gems a Turks deal draws from
TURKS_DICE_KEEP = 2                    # before the last stage a Turks reroll leaves this many dice: the next shop and the
                                       # rune gates want them too (2026-12-11: a shop came right after the Turks')
TURKS_REROLL_SHARE = 2 * PICK_SHARE    # a reroll's expected trade must beat the deal now by this share of the run's total


def turks_value(cat, ids, ctx, offers, gem, need, receive=None, received=()):
    """What one Turks deal is worth taking now: the best offer's value when it is ok (turks_deal), else 0. A gem
    received in this shop visit is never traded back (esp_shop.turks_offer): 0."""
    if gem in received:
        return 0.0
    found = turks_deal(cat, ids, ctx, offers, gem, need, receive)
    return found['pick']['value'] if found and found['ok'] else 0.0


def turks_reroll(cat, ids, ctx, deals, dice, received=()):
    """Reroll the Turks' deals for a better trade? deals: [dict(gem=asked gem, need=, receive=, value=what taking it
    now is worth, 0 for a skip)]. A reroll (CatacombsDeal_Turks.Reroll, read from the game's code 2026-12-11) draws the
    asked gem again (SetPrice: any of TURKS_DRAW but the ones already asked in this shop, so never the current one) and
    then the offered gem (SetOffers: any but the asked one). The expected deal is the mean over those draws of what
    each is worth (a skip: 0); reroll when it beats the deals now by TURKS_REROLL_SHARE of the run's total. Rounded,
    not all in: before the last stage it keeps TURKS_DICE_KEEP dice for the shops and gates ahead, so with 3 dice it
    rolls once. dict(reroll, now, expect, keep, why)."""
    keep = 0 if last_stage(ctx) else TURKS_DICE_KEEP
    gems = [g for g in TURKS_DRAW if g in cat.items]
    now = sum(d['value'] for d in deals)
    expect = 0.0
    for d in deals:
        draws = [(a, o) for a in gems if a != d['gem'] for o in gems if o != a]
        if not draws:
            expect += d['value']
            continue
        expect += sum(turks_value(cat, ids, ctx, [o], a, d['need'], d.get('receive'), received)
                      for a, o in draws) / len(draws)
    base = run_total(cat, ids, ctx)
    better = expect - now >= TURKS_REROLL_SHARE * base and expect > holy.HELPS
    if dice <= keep:
        why = 'Keep the dice for later' if better and dice else ''
        return dict(reroll=False, now=now, expect=expect, keep=keep, why=why)
    why = 'A better trade is likely' if better else ''
    return dict(reroll=better, now=now, expect=expect, keep=keep, why=why)
