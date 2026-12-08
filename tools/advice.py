"""What should the player do? Every decision ranks options by one measure, holy.gain: how much an option raises the
single-target holy damage per second of what you hold right now (docs/FORMULAS.md). An option that adds nothing does
not help Holy. A row is a holy.gain dict (id, name, value, pct, grows, why, short); shop rows add price and currency.

  gate             take the biggest gain; nothing helps: no pick ('No Holy option')
  rune gate reroll with dice, reroll when no offered rune helps
  permanent pick   the biggest gain on what survives the boss
  rune wall        ban what does nothing for Holy, favor what adds +10% or more, leave the rest
  shop             buy what helps, best first, while the purse pays; reroll for helping gear the pool still holds
  cups             the gem with the biggest gain
  gem handover     the gem whose loss costs the least holy damage
  Turks deal       the best helping offer; ok when it adds more than the gems cost"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog as C  # noqa: E402
import holy  # noqa: E402


FAVOR_SHARE = 0.10                     # the rune wall favors a rune that adds this share of your holy damage or more


def helps(row):
    return row['value'] > holy.HELPS


def _ranked(cat, ids, ctx, options):
    """holy.gain rows, best first; unknown ids last."""
    rows = [holy.gain(cat, ids, ctx, o) for o in options]
    return sorted(rows, key=lambda r: (r['kind'] is None, -r['value']))


def persistent(cat, ids, ctx):
    """What survives the boss: everything but floor runes (permanent runes stay)."""
    perm = set(ctx.get('permanent') or ())
    return [i for i in ids if (cat.items.get(C.norm_id(i)) or {}).get('typeName') != 'rune' or i in perm
            or C.norm_id(i) in perm]


def gate_choice(cat, ids, ctx, options):
    """A gate's options, best first. rows[0]['pick']: a clear winner that helps; else rows[0]['either'] says why it
    is a free choice: 'No Holy option' (nothing helps) or 'Same for Holy' (a tie)."""
    rows = _ranked(cat, ids, ctx, options)
    if not rows:
        return rows
    top = rows[0]
    clear = len(rows) == 1 or top['value'] > rows[1]['value'] + holy.HELPS
    top['pick'] = helps(top) and clear
    if not top['pick']:
        top['either'] = 'No Holy option' if not helps(top) else 'Same for Holy'
    return rows


def gate_reroll(cat, ids, ctx, offered, dice):
    """For a rune gate while you have dice: dict(reroll, best, dice, why); reroll when no offered rune helps.
    None for any other gate or without dice."""
    if not dice or dice <= 0 or len(offered) != 2 or any(C.item_kind(cat, C.norm_id(o)) != 'rune' for o in offered):
        return None
    best = _ranked(cat, ids, ctx, offered)[0]
    return dict(reroll=not helps(best), best=best, dice=int(dice), why=best['why'])


def rank_runes(cat, ids, ctx, options):
    """The permanent pick after a boss: options best first, judged on what survives the boss."""
    return _ranked(cat, persistent(cat, ids, ctx), ctx, options)


def holy_kit(cat):
    """Every rune in the catalog that starts a holy effect on its own (Player.HasHoly): the widest Holy build."""
    return [i for i, it in cat.items.items() if it.get('typeName') == 'rune' and C.has_holy(C.totals(cat, [i]))]


def wall_marks(cat, ids, ctx, pool):
    """{rune id: dict(mark, row)} for every page of a rune wall or page seller. A ban lasts the run, so 'ban' only a
    rune that adds nothing to what you hold nor to a holy effect of the widest Holy build (holy_kit; what fervor
    adds to the gun does not count there, or every damage rune would help): it does nothing for Holy.
    'favor' one that adds FAVOR_SHARE (+10%) or more to the holy damage of what you keep past the boss (a new holy
    rune counts: they all fire on the one trigger), 'leave' the rest (a smaller gain, or no holy damage yet to
    compare with) and any rune the catalog does not know."""
    keep = persistent(cat, ids, ctx)
    wide = None
    out = {}
    for i in pool:
        row = holy.gain(cat, keep, ctx, i)
        if row['kind'] is None:
            mark = 'leave'
        elif helps(row):
            mark = 'favor' if row['pct'] is not None and row['pct'] >= FAVOR_SHARE else 'leave'
        else:
            if wide is None:
                wide = list(ids) + holy_kit(cat)
                wide_dps = holy.holy_dps(cat, wide, ctx)['parts']
            more = holy.holy_dps(cat, wide + [row['id']], ctx)['parts']
            mark = 'leave' if any(more[k] > wide_dps[k] + holy.HELPS for k in holy.PARTS if k != 'fervor') else 'ban'
        out[row['id']] = dict(mark=mark, row=row)
    return out


def _offer(cat, ids, ctx, iid):
    it = cat.items.get(C.norm_id(iid)) or {}
    return dict(holy.gain(cat, ids, ctx, iid), price=it.get('price') or 0,
                currency='marks' if it.get('currencyName') == 'marks' else 'gold')


def offer_rows(cat, ids, ctx, shelf):
    """One row per shelf item (holy.gain plus price and currency), for the decision log."""
    return [_offer(cat, ids, ctx, i) for i in shelf]


def shop_plan(cat, ids, ctx, shelf, pool, dice, only_one=False):
    """dict(buys, reroll, dice, hope, why) for one shop shelf: buy every item that helps, best first, while the purse
    pays (only_one: the shop sells one item per visit, the best buy only). With dice, reroll when the shop's pool (not
    owned, not on the shelf, not bought) holds an item that still helps after the buys and the purse can pay for."""
    purse = dict(gold=ctx.get('gold', 0) or 0, marks=ctx.get('marks', 0) or 0)
    buys = []
    for r in sorted((r for r in offer_rows(cat, ids, ctx, shelf) if helps(r)), key=lambda r: -r['value']):
        if r['price'] <= purse[r['currency']]:
            purse[r['currency']] -= r['price']
            buys.append(r)
            if only_one:
                break
    out = dict(buys=buys, reroll=False, dice=int(dice or 0), hope=[],
               why='Holy gear here' if buys else 'No Holy gear here')
    if not dice or dice <= 0:
        return out
    owned = set(ids) | set(shelf) | {r['id'] for r in buys}
    after = list(ids) + [r['id'] for r in buys]
    gear = sorted((r for r in (_offer(cat, after, ctx, i) for i in dict.fromkeys(pool or ())
                               if i in cat.items and i not in owned)
                   if helps(r) and r['price'] <= purse[r['currency']]), key=lambda r: -r['value'])
    if gear:
        out.update(reroll=True, hope=[r['name'] for r in gear[:2]],
                   why='Looking for Holy gear: ' + ', '.join(r['name'] for r in gear[:2]))
    return out


def gem_loss(cat, ids, ctx, gem, n=1):
    """Holy damage per second lost by handing over n gems of `gem`."""
    rest = list(ids)
    for _ in range(n):
        if gem in rest:
            rest.remove(gem)
    return holy.holy_dps(cat, ids, ctx)['total'] - holy.holy_dps(cat, rest, ctx)['total']


def pick_gem(cat, ids, ctx, gems):
    """The cups game: the gem with the biggest gain, None when none of them helps."""
    rows = [r for r in _ranked(cat, ids, ctx, sorted(set(gems))) if helps(r)]
    return rows[0]['id'] if rows else None


def gems_to_hand_over(cat, ids, ctx, count):
    """The one gem type to hand a vendor that wants `count` gems: a pile big enough first, then the gem whose loss
    costs the least holy damage, then the bigger pile. None when you hold no gems."""
    have = Counter(i for i in ids if C.item_kind(cat, i) == 'gem')
    if not have:
        return None
    return min(have, key=lambda g: (have[g] < count, gem_loss(cat, ids, ctx, g), -have[g]))


def turks_deal(cat, ids, ctx, offers, gem, need):
    """The Turks deal (an item for `need` gems of one kind): dict(pick=the best offer that helps, ok=it adds more
    than the gems cost), None when no offer helps or you hold too few of the gem."""
    if not gem or Counter(ids)[gem] < need:
        return None
    rows = [r for r in _ranked(cat, ids, ctx, offers) if helps(r) and r['kind'] != 'gem']
    if not rows:
        return None
    return dict(pick=rows[0], ok=rows[0]['value'] > gem_loss(cat, ids, ctx, gem, need))
