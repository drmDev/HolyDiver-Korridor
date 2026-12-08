"""What should the player do? Every decision here comes from one measure, archetypes.build_value (0-100, None = no
advice): gates, rune gate rerolls, the rune wall and page seller (bans and favors), the shop, the cups, the Turks deal
and the gems handed to vendors. A choice with nothing for the build gets no advice. Settings: config/archetypes.json
(`shop`, `reroll`, `risky`, `wall`)."""
import math
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import archetypes as A  # noqa: E402
import catalog as C  # noqa: E402

RUNE_GATES_PER_FLOOR = 6           # segments 4, 9, 14, 20, 25, 30 in the logs


def _rank(rows):
    """Best value first; rows without a value (no advice) last."""
    return sorted(rows, key=lambda r: -(r['value'] if r['value'] is not None else -1e9))


def gate_choice(cat, ids, ctx, options):
    """Rank a gate's options by build value, best first; an option with no value counts as 0 here, so a neutral
    option beats a rune that works against the build (its why then says what it avoids). rows[0] says what to do:
    'pick' True for a clear winner, else 'either': why it is a free choice (a tie, or nothing for the build)."""
    cfg = A.config()
    eff = lambda r: r['value'] if r['value'] is not None else 0.0       # noqa: E731
    rows = sorted((A.build_value(cat, ids, ctx, o, cfg=cfg) for o in options), key=lambda r: -eff(r))
    if not rows:
        return rows
    top, second = rows[0], (rows[1] if len(rows) > 1 else None)
    clear = second is None or eff(top) > eff(second)
    if clear and top['value'] is None and second is not None:       # the other one hurts the build
        top['why'] = 'avoid %s: %s' % (second['name'], second['why'].split('. Next:')[0])
        top['short'] = 'Avoid %s' % second['name']
    top['pick'] = clear and (top['value'] is not None or second is not None)
    if not top['pick']:
        t = eff(top)
        top['either'] = ('neither feeds your build' if all(r['value'] is None for r in rows) else
                         'both serve your build equally' if t > 0 else
                         'both work against your build' if t < 0 else 'neither shapes your build yet')
    return rows


# ---------------------------------------------------------------------------------------------------
# Rune pool (R.RandomItemIDsFromPool): unlocked (or not unlockable), not banned, requirement met
# (holy needs a holy effect, blood needs a blood effect), rare runes pass an extra random roll.
# A rune gate shows 2 different runes from the pool.
# ---------------------------------------------------------------------------------------------------
def rune_pool(cat, ids, unlocked=(), banned=()):
    """{rune id: draw weight} of the runes a gate can show now."""
    S = C.totals(cat, ids)
    has_holy, has_blood = C.has_holy(S), C.has_blood(S)        # Player.HasHoly() / HasBloodEffect()
    pool = {}
    for iid, it in cat.items.items():
        if it['typeName'] != 'rune' or iid in banned:
            continue
        if it['unlockable'] and iid not in unlocked:
            continue
        if it['requirementName'] == 'holy' and not has_holy or it['requirementName'] == 'blood' and not has_blood:
            continue
        pool[iid] = 0.5 if it['rare'] else 1.0
    return pool


def gate_pairs(pool):
    """(probability, a, b) of every ordered pair one rune gate can show: 2 different runes from the weighted pool."""
    ids = list(pool)
    tot = sum(pool.values())
    for a in ids:
        rest = tot - pool[a]
        for b in ids:
            if b != a and rest > 0:
                yield pool[a] / tot * pool[b] / rest, a, b


def expected_gate_best(values, pool):
    """E[max(value)] of one rune gate = 2 different runes drawn from the weighted pool."""
    if len(pool) < 2:
        return max((values.get(i, 0) for i in pool), default=0)
    return sum(p * max(values.get(a, 0), values.get(b, 0)) for p, a, b in gate_pairs(pool))


def rune_plan(cat, ids, ctx, pool=None, banned=(), favored=()):
    """Rank runes for the NEXT floor on what persists (gems, trinkets, permanent runes): rows of build_value with
    'banned' / 'favored' flags."""
    pool = pool or [i for i, it in cat.items.items() if it['typeName'] == 'rune']
    rows = A.rank_runes(cat, ids, ctx, pool, next_floor=True)
    for r in rows:
        r['banned'] = r['id'] in banned
        r['favored'] = r['id'] in favored
    return rows


# Rerolling a rune gate (LevelManager.TryRerollGate -> SegmentGate.SetupRune): the gate is cleared and gets 2 fresh
# runes from R.RandomItemIDsFromPool, the same draw as a new gate. Costs one reroll die (GameSave.rerolls), which a
# later gate or shop could use too: the fresh gate has to beat the better rune here by a margin that grows as dice
# run out (config/archetypes.json "reroll").
def gate_reroll(cat, ids, ctx, offered, dice, unlocked=(), banned=()):
    """Is rerolling this rune gate better than taking the better rune? None unless it is a gate of 2 runes and you
    have a die; else a dict: reroll (bool), best (row of the better rune here), expected (average best of a fresh
    gate), margin, p_better (chance a fresh gate beats the best here), hope (names of the best pool runes), why."""
    if not dice or dice <= 0 or len(offered) != 2 or any(C.item_kind(cat, o) != 'rune' for o in offered):
        return None
    cfg = A.config()
    pool = rune_pool(cat, ids, unlocked, banned)
    rows = {r['id']: r for r in A.rank_runes(cat, ids, ctx, list(dict.fromkeys(list(pool) + list(offered))))}
    values = {i: rows[i]['value'] for i in pool if rows.get(i) and rows[i]['value'] is not None}
    pool = {i: wt for i, wt in pool.items() if i in values}
    here = [rows[o] for o in offered if rows.get(o) and rows[o]['value'] is not None]
    if len(here) < 2 or len(pool) < 2:
        return None
    best = max(here, key=lambda r: r['value'])
    expected = expected_gate_best(values, pool)
    p_better = sum(p for p, a, b in gate_pairs(pool) if max(values[a], values[b]) > best['value'])
    margins = cfg['reroll']['margin']
    margin = margins[min(int(dice), len(margins)) - 1]
    risky = cfg.get('risky') or {}
    bad = [r for r in here if r['id'] in risky.get('runes', ()) and (r['fit'] or 0) < 0]
    if bad:                                          # a -30% max HP rune on the gate: one real option left
        margin *= risky.get('reroll_margin_factor', 0.5)
    hope = [C.title(cat.name(i)) for i in sorted(pool, key=lambda i: -values[i]) if values[i] > 0][:2]   # what helps
    if all((r['fit'] or 0) < 0 for r in here):
        why = 'both runes work against your build'
    elif bad:
        why = '%s cuts max HP by 30%%, %s is a weak pick' % (bad[0]['name'], best['name'])
    else:
        why = 'best here is %s: %s' % (best['name'], best['why'].split('. Next:')[0])
    # Goliath (general keep_committed) is taken whenever it is the best here: only a core rune of your build beats
    # it, never the hope of one on a fresh gate (more core runes in the pool raise that hope, not survival's worth)
    keep = bool((cfg['general'].get(best['id']) or {}).get('keep_committed'))
    if keep:
        why += '; %s is always taken over a reroll' % best['name']
    return dict(reroll=not keep and expected - best['value'] >= margin, best=best, expected=expected, margin=margin,
                p_better=p_better, hope=hope, why=why, dice=int(dice))


def ban_advice(cat, ids, ctx, unlocked=(), banned=(), candidates=None, gates=RUNE_GATES_PER_FLOOR):
    """For each rune you could ban: how much the expected value of next floor's rune gates rises (a rune that dilutes
    the build or is a trap right now is worth banning). (rows best ban first, expected gate value now)."""
    keep = A.persistent(cat, ids, ctx)
    pool = rune_pool(cat, keep, unlocked, banned)
    rows = {r['id']: r for r in A.rank_runes(cat, ids, ctx, list(pool), next_floor=True)}
    values = {i: max(0.0, rows[i]['value'] or 0) for i in pool}
    base = expected_gate_best(values, pool)
    out = []
    for c in candidates or list(pool):
        if c not in pool:
            continue
        p2 = {k: v for k, v in pool.items() if k != c}
        gain = (expected_gate_best(values, p2) - base) * gates
        out.append(dict(id=c, name=C.title(cat.name(c)), value=values.get(c, 0), ban_gain=gain, pool=len(pool)))
    out.sort(key=lambda r: -r['ban_gain'])
    return out, base


# ---------------------------------------------------------------------------------------------------
# Shop, cups, Turks deal, gems for vendors
# ---------------------------------------------------------------------------------------------------
def shop_config():
    return A.config()['shop']


def wall_config():
    """Rune wall and page seller settings (config "wall"): max_favor, favor_min."""
    return A.config()['wall']


def favor_min(cat, ids, ctx):
    """The least a rune is worth to be favored on the wall or at the page seller: wall.favor_min, and wall.committed_min
    once the run is committed to a build (favoring only makes a page show up more: a committed build wants its own
    runes and the holy ones, not whatever adds a little damage). Judged on what persists, one floor later."""
    w = wall_config()
    return w['committed_min'] if A.Build(cat, ids, ctx, next_floor=True).lead else w['favor_min']


def _offer(cat, ids, ctx, iid, cfg):
    """build_value row plus price and currency for a shop item."""
    it = cat.items.get(iid) or {}
    return dict(A.build_value(cat, ids, ctx, iid, cfg=cfg), price=it.get('price') or 0,
                currency=it.get('currencyName') or 'gold')


def offer_rows(cat, ids, ctx, shelf):
    """One row per shelf item (build value, reason, price, currency): what the shop plan weighs, for the decision log."""
    cfg = A.config()
    return [_offer(cat, ids, ctx, i, cfg) for i in shelf]


def _buy(rows, purse, cfg):
    """The rows worth buying (build value >= shop.worth_min), best first, while the purse pays: (bought, purse left).
    Real build gear (shop.sell_min or more) is bought on credit up to shop.sell_reach gold in all: the player sells
    teeth and gems for the rest. Such a row gets 'sell': True and leaves the gold purse below 0."""
    purse, out = dict(purse), []
    for r in _rank([r for r in rows if r['value'] is not None and r['value'] >= cfg['worth_min']]):
        cur = 'marks' if r['currency'] == 'marks' else 'gold'
        reach = cfg['sell_reach'] if cur == 'gold' and r['value'] >= cfg['sell_min'] else 0
        if r['price'] <= purse[cur] + reach:
            r['sell'] = r['price'] > purse[cur]
            purse[cur] -= r['price']
            out.append(r)
    return out, purse


def shop_plan(cat, ids, ctx, shelf, pool, k, dice, only_one=False):
    """The plan for one shop shelf: buy every affordable item with a build value of shop.worth_min or more, best
    first. Real build gear (shop.sell_min or more) up to shop.sell_reach gold short is still suggested: the row says
    'sell' and the player sells teeth and gems for the rest. Then, with dice, reroll when build gear the purse still pays for is in the shop's pool (not owned, not on
    this shelf) and your dice give shop.build_chance or more of seeing it on a fresh shelf of k items. A rich purse
    (shop.rich_gold or more left after buying) rolls whatever the odds: one die is enough, unless the pool is known
    and holds no build gear at all. With no build chosen yet (Open) gear has no value, so a rich purse rolls too (to
    find a build's gear), and with the pool unread it rolls blind. only_one: the shop sells one item per visit
    (CatacombsInteractionManager_Shop.onlyOneChoice): only the best buy is planned. Never a reroll with
    shop.reroll_min_gold or less of real gold left after the buys (a reroll would only show gear you cannot pay).
    dict(buys=[rows], reroll, hunt (build name), hope (gear names), p_build (per reroll), p_hunt (with all dice),
    dice, why)."""
    cfg, acfg = shop_config(), A.config()
    buys, purse = _buy([_offer(cat, ids, ctx, i, acfg) for i in shelf],
                       dict(gold=ctx.get('gold', 0) or 0, marks=ctx.get('marks', 0) or 0), cfg)
    if only_one and len(buys) > 1:                   # one item per visit: the best one, the purse keeps the rest
        purse['gold'] += sum(r['price'] for r in buys[1:] if r['currency'] != 'marks')
        purse['marks'] += sum(r['price'] for r in buys[1:] if r['currency'] == 'marks')
        buys = buys[:1]
    real_gold = purse['gold']                        # gold left after the buys (< 0: sell teeth and gems)
    selling = ' (sell teeth and gems for the rest)' if any(r.get('sell') for r in buys) else ''
    out = dict(buys=buys, reroll=False, hunt=None, hope=[], p_build=0.0, p_hunt=0.0, dice=int(dice or 0), why='')
    if real_gold <= cfg['reroll_min_gold']:          # a reroll would show gear the purse cannot pay: never
        out['why'] = (('buy the build gear here%s' % selling if buys else 'no build gear here') +
                      ('; no reroll: %d gold left' % real_gold if dice else ''))
        return out
    owned = set(ids) | {r['id'] for r in buys}
    pool = [i for i in dict.fromkeys(pool or ()) if i in cat.items and i not in owned]
    n, k = len(pool), max(1, int(k or 3))
    rich = real_gold >= cfg['rich_gold']                # banked gold, not what selling would raise
    # no build chosen yet (Open): gear has no build value, so nothing in the pool can be hunted by value. A rich
    # purse rolls then anyway, to find a build's gear; once a build is chosen the pool must hold some for it.
    nothing_chosen = A.describe(cat, ids, ctx)['state'] == 'open'
    # buy what is worth buying first, then roll when the purse that is left is still rich (real_gold is after the buys:
    # the Hand of Saint Maurice for 1750 out of 4491, 2 dice: buy, then roll). With one die the rich rule waits
    # (shop.rich_min_dice): a single die rolls only on the odds (build_chance).
    rich_roll = rich and (dice or 0) >= cfg['rich_min_dice']
    if rich_roll and (n < k or nothing_chosen):                 # unread pool, or no build yet
        why = '%d gold banked%s: roll for build gear' % (real_gold, ', no build chosen yet' if nothing_chosen else '')
        out.update(reroll=True, why=why)
        return out
    if not dice or dice <= 0 or n < k:
        out['why'] = 'buy the build gear here' if buys else 'no build gear here'
        return out
    after = dict(ctx, gold=purse['gold'], marks=purse['marks'])
    gear = _rank([r for r in (_offer(cat, list(ids) + [b['id'] for b in buys], after, i, acfg)
                              for i in pool if i not in shelf)
                  if r['value'] is not None and r['value'] >= cfg['worth_min']
                  and r['price'] <= purse['marks' if r['currency'] == 'marks' else 'gold']])
    if not gear:
        out['why'] = 'no build gear left to hunt in this shop'
        return out
    p_build = 1 - math.comb(n - len(gear), k) / math.comb(n, k)
    p_hunt = 1 - (1 - p_build) ** int(dice)          # every die is another fresh shelf
    out.update(hunt=gear[0]['build'] or gear[0].get('short') or 'build', hope=[r['name'] for r in gear[:2]], p_build=p_build, p_hunt=p_hunt,
               reroll=rich_roll or p_hunt >= cfg['build_chance'])
    out['why'] = ('Looking for %s gear: %s (%.0f%% chance with %d %s%s)' % (
        out['hunt'], ', '.join(out['hope']), p_hunt * 100, dice, 'die' if dice == 1 else 'dice',
        ', %d gold banked' % real_gold if rich and p_hunt < cfg['build_chance'] else '')
        if out['reroll'] else 'keep the dice: %.0f%% chance of %s gear' % (p_hunt * 100, out['hunt']))
    return out


def kept_gems(cat, ids, ctx):
    """The gems the build wants, best first: its own list, then the damage or fire rate gem that gives more damage
    per second now (archetypes.offense_split) when the list names only one of them, and the armor or regen gem you
    lack more (survival_split)."""
    b = A.Build(cat, ids, ctx)
    keep = list(b.strategy.gems) if b.strategy else []
    split = A.offense_split(b)
    if split and split['better'] not in keep:
        keep.append(split['better'])
    split = A.survival_split(b)
    if split and split['better'] not in keep:
        keep.append(split['better'])
    return keep


def gems_to_hand_over(cat, ids, ctx, count):
    """The one gem type to hand a vendor that wants `count` gems: one you hold enough of first (the plan is kept for
    the whole visit, so it must be payable), never the build's own gems while others cover it, then the gems listed in config spare_gems (Armor), then the biggest pile; with only build gems left, the one last in the archetype's gems
    list. None when you hold no gems."""
    have = Counter(i for i in ids if C.item_kind(cat, i) == 'gem')
    if not have:
        return None
    keep = kept_gems(cat, ids, ctx)
    spare = A.config().get('spare_gems') or []          # least useful first: given away before a bigger pile

    def rank(g):
        return -keep.index(g) if g in keep else spare.index(g) if g in spare else len(spare)
    return min(have, key=lambda g: (have[g] < count, g in keep, rank(g), -have[g]))


def pick_alternative(rows):
    """The permanent rune pick's second choice: the best row (rows best first, archetypes.rank_runes) of ANOTHER
    build, when both are build runes and it is within pick.alt_margin of the best. Early in an open run two
    directions are both good (Holy Bullet or Plague) and the gap between them is the archetypes' evidence, not the
    run: name both rather than pretend one is clearly right. None when the best is no build's rune (Echo, Goliath),
    or nothing of another build comes close (a committed or leaning build: other builds' runes score far lower)."""
    valued = [r for r in rows if r.get('value') is not None]
    best = valued[0] if valued else None
    if not best or not best.get('archetype'):
        return None
    margin = A.config()['pick']['alt_margin']
    alt = next((r for r in valued if r.get('archetype') and r['archetype'] != best['archetype']), None)
    return alt if alt and alt['value'] > 0 and best['value'] - alt['value'] <= margin else None


def pick_gem(cat, ids, ctx, gems):
    """The cups game: the build gem worth most among `gems`, None when none of them is a build gem."""
    rows = [r for r in gate_choice(cat, ids, ctx, sorted(set(gems))) if r['value'] is not None]
    return rows[0]['id'] if rows else None


def turks_deal(cat, ids, ctx, offers, gem, need):
    """The Turks deal (an item for `need` gems of one kind): dict(pick=best offer worth shop.worth_min or more,
    ok=the gems asked are not the build's own), or None when no offer is worth it or you hold too few of the gem."""
    if not gem or Counter(ids)[gem] < need:
        return None
    worth = shop_config()['worth_min']
    rows = [r for r in gate_choice(cat, ids, ctx, offers)
            if r['value'] is not None and r['value'] >= worth and C.item_kind(cat, r['id']) != 'gem']
    if not rows:
        return None
    return dict(pick=rows[0], ok=gem not in set(kept_gems(cat, ids, ctx)))
