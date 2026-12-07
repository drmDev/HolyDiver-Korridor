"""KORRIDOR build helper engine (no UI). Read-only: catalog.json + save file + rules.

Score model is a hand-tuned heuristic (see config/build_rules.json), not the game's real formula.
"""
import csv
import io
import json
import math
import re
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402
TEXT_COLUMN = 1                    # English column of the game's KORRIDOR Textual Content table


class Catalog:
    def __init__(self, root=ROOT, lang_col=TEXT_COLUMN):
        c = json.load(open(os.path.join(root, 'data', 'catalog.json'), encoding='utf-8'))
        self.items = {}
        for i in c['items']:
            self.items.setdefault(i['id'], i)
        self.shops = {s['shopName']: [x for x in s['offeredItems'] if x] for s in c['shops']}
        self.shop_slots = {s['shopName']: (s.get('tail') or [0, 0, 3])[2] or 3 for s in c['shops']}
        self.enums = c['enums']
        self.rules = json.load(open(os.path.join(root, 'config', 'build_rules.json'), encoding='utf-8'))
        ps = json.load(open(os.path.join(root, 'data', 'player_settings.json'), encoding='utf-8'))
        self.settings = {k: v['value'] for k, v in ps.items()}
        self.enemies = {k: v['baseHpPerStage'] for k, v in c.get('enemies', {}).items() if v['baseHpPerStage']}
        self.text = {}
        p = os.path.join(root, 'data', 'text_KORRIDOR_Textual_Content.csv')
        if os.path.exists(p):
            for row in csv.reader(io.StringIO(open(p, encoding='utf-8').read())):
                if len(row) > lang_col:
                    self.text[row[0]] = (row[lang_col] or row[1]).rstrip()
                    self.text.setdefault(row[0].lower(), self.text[row[0]])

    def name(self, iid):
        it = self.items.get(iid)
        if not it:
            return iid
        if it['typeName'] == 'rune':
            for k in ('RuneName_' + it['itemName'], 'RuneName_' + it['itemName'].replace(' ', '')):
                if k in self.text:
                    return self.text[k].strip()
        if it['typeName'] == 'gem':
            for k in ('GemName_' + iid.split('_', 1)[1].capitalize(), iid + '_name'):
                if k in self.text:
                    return self.text[k]
            return {'gem_armor': 'Armor gem', 'gem_damage': 'Damage gem', 'gem_regen': 'Regen gem',
                    'gem_reload': 'Fire rate gem', 'gem_holy': 'Holy gem'}.get(iid, iid)
        if it['typeName'] == 'trinket' and iid in self.text:
            return self.text[iid].strip()
        return it['itemName']

    def bonus_text(self, b):
        suf = self.text.get(b['type']) or self.text.get(b['type'].lower())
        a = b['amount']
        num = ('%+g' % a) if a != int(a) else ('%+d' % a)
        if suf is None:
            return '%s %s' % (b['type'], num)
        if not suf.startswith((' ', '%')):
            return suf          # a full phrase ("Revive once"), the number is not shown in game
        return num + suf


def bonus_family(rules, btype):
    for fam, keys in rules['families'].items():
        if any(btype.lower().startswith(k.lower()) or k.lower() in btype.lower() for k in keys):
            return fam
    return None


def item_families(cat, iid):
    it = cat.items.get(iid)
    if not it:
        return set()
    fams = {bonus_family(cat.rules, b['type']) for b in it['bonuses']}
    if it['requirementName'] == 'holy':
        fams.add('holy')
    if it['requirementName'] == 'blood':
        fams.add('blood')
    fams.discard(None)
    return fams


def norm_id(iid):
    """Live/save ids carry suffixes: 'rune_burst-permanent', 'trinket_armordamage-rome1'."""
    return iid.split('-', 1)[0] if iid else iid


def totals(cat, ids):
    s = defaultdict(float)
    for iid in ids:
        it = cat.items.get(iid)
        if it:
            for b in it['bonuses']:
                s[b['type']] += b['amount']
    return s


# Player.HasHoly() = HasHolyFervor() or HasHolyAttack(): the holy effect exists only if one of these is in the build
# (read from GameAssembly.dll). Without it every other holy bonus (cooldown, duration, holy gem buff...) does nothing.
HOLY_ON = {'holyFervorReloadSpeedMultiplier', 'holyRegen', 'holySideCannonsPairBonus', 'holyDamage', 'goldToHolyDamage',
           'holyPierce', 'holyBulletPierce', 'holyArmor', 'holyHammer', 'holyLaser', 'holyMovespeed', 'holyBulletDamage',
           'holyBashAmount', 'holyCollapseDamageMultiplier'}
# Player.HasBloodEffect(): bloodlust stacks start only with one of these
BLOOD_ON = {'bloodlustReloadSpeedMultiplier', 'bloodlustRegenMultiplier', 'bloodlustSideCannonsPairBonus',
            'bloodbileDamage', 'bloodbileDuration', 'bloodbileSlow', 'bloodbat'}
BLOOD_NEEDS = {'bloodlustDuration', 'bloodlustMaxStacks', 'bloodbatDamage', 'bloodlustRangeDamageMultiplier',
               'holyHammerSizeIsBloodlustSize'}


def has_holy(S):
    return any(S.get(t, 0) > 0 for t in HOLY_ON)


def has_blood(S):
    return any(S.get(t, 0) > 0 for t in BLOOD_ON)


def holy_uptime(S, P):
    """Share of the time holy fervor is on (0 without a holy effect), from the game's code:
    HolyCooldown() = baseHolyCooldown 14 / (1 + holyCooldown/100) (shorter in Epiphany, x0.5 in a boss fight,
    never below HolyFervorDuration()), HolyFervorDuration() = baseHolyDuration 3 * (1 + holyFervorDuration/100).
    The cooldown runs while fervor lasts (that is why it is kept at or above the duration): uptime = duration /
    cooldown, at most 1."""
    if not has_holy(S):
        return 0.0
    dur = P.get('baseHolyDuration', 3.0) * (1 + S.get('holyFervorDuration', 0) / 100)
    cd = P.get('baseHolyCooldown', 14.0) / (1 + S.get('holyCooldown', 0) / 100)
    return min(1.0, dur / max(cd, dur, 1e-6))


def dead_bonuses(S):
    """Bonus types that do nothing in this build: holy extras without a holy effect, bloodlust extras without one."""
    dead = set()
    if not has_holy(S):
        dead |= {t for t in S if ('holy' in t.lower() and t not in HOLY_ON)}
    if not has_blood(S):
        dead |= BLOOD_NEEDS
    return dead


def stats(cat, ids, ctx):
    """Player stats with the formulas read from GameAssembly.dll (see docs/FORMULAS.md).

    Conditional bonuses ("at full HP") are weighted by R['fullHPUptime']; holy damage counts for the share of time
    holy fervor is on (holy_uptime); the other temporary holy/bloodlust effects are left to the special-effects score.
    """
    R = cat.rules
    P = cat.settings
    S = totals(cat, ids)
    gold_k = ctx.get('gold', 0) / 1000.0            # goldTo*: per 1000 gold (Player.*Per1000Gold)
    up = R.get('fullHPUptime', 0.5)
    rint = lambda x: int(math.floor(x + 0.5))       # noqa: E731  Mathf.RoundToInt (close enough)
    # Armor() = round((armor + gold/1000*goldToArmor) * (1 + armorMultiplier/100))
    armor = rint((S['armor'] + S['goldToArmor'] * gold_k) * (1 + S['armorMultiplier'] / 100))
    # Damage() = round((base + baseDamage + round(weight/10*weightDamage) + round(Armor/perArmor)) * DamageMultiplier
    #                  + gold/1000*goldToDamage), at least 1
    weight = max(0.0, S['weight'])                   # Weight() = max(0, weight)
    flat = P['baseDamage'] + S['baseDamage'] + rint(weight / 10 * S['weightDamage'])
    if S['baseDamagePerArmor'] > 0:
        flat += rint(armor / S['baseDamagePerArmor'])
    # DamageMultiplier() = 1 + (damageMultiplier + [HP full] maxHPDamageMultiplier) / 100
    mult = 1 + (S['damageMultiplier'] + up * S['maxHPDamageMultiplier']) / 100
    # Damage() adds HolyDamage() to every bullet while holy fervor is on; HolyDamage() = holyDamage
    # + gold/1000*goldToHolyDamage. Counted at its average: times the share of time fervor is on (holy_uptime)
    holy_up = holy_uptime(S, P)
    holy_dmg = (S['holyDamage'] + S['goldToHolyDamage'] * gold_k) * holy_up
    dmg = max(1, rint(flat * mult + S['goldToDamage'] * gold_k + holy_dmg))
    # WeightDivider() = 1 + weight/100 ; it divides FIRE RATE
    wdiv = 1 + weight / 100
    # ReloadSpeedMultiplier() = 1 + (fireRate + gold/1000*goldToFireRate + [HP full] maxHPFireRateMultiplier)/100
    rsm = 1 + (S['fireRate'] + S['goldToFireRate'] * gold_k + up * S['maxHPFireRateMultiplier']) / 100
    # Bloodlust: an enemy dying within BloodlustRange() (3.2) of you starts a stack lasting
    # 1.2s * (1 + bloodlustDuration/100); each stack adds bloodlustReloadSpeedMultiplier% fire rate.
    # Uptime = 1 - exp(-rate_of_kills_in_range * duration) (Poisson), kill rate measured in recordings.
    bl_dur = P['baseBloodlustDuration'] * (1 + S['bloodlustDuration'] / 100)
    bl_up = 1 - math.exp(-R.get('bloodlustKillsInRange', 0.8) * bl_dur) if S['bloodlustReloadSpeedMultiplier'] > 0 else 0
    rsm += bl_up * S['bloodlustReloadSpeedMultiplier'] / 100
    # ReloadSpeed() = baseReloadSpeed * RSM * (1 + fireRateMultiplier/100) / WeightDivider
    reload_speed = P['baseReloadSpeed'] * max(rsm, 0.05) * (1 + S['fireRateMultiplier'] / 100) / wdiv
    rate = reload_speed / P['baseReloadTime']        # shots per second = 1 / ReloadTime()
    shots = 1 + rint(S['burst'])                     # Burst() = round(burst)
    pairs = int(S['sideCannonsPairAmount'])
    cannons = 1 + 2 * pairs * P['baseSideCannonMultiplier']   # each side cannon: Damage * 0.5
    pierce = 1 + R['pierceValue'] * S['pierce']      # pierce: no damage loss (PierceDamage() = 1)
    # Enemy mix at this floor (OpponentConfig.baseHpPerStage, mix weights in rules). Bullets needed per kill is
    # a step function (ceil), averaged over the HP the enemy still has when you shoot it.
    stage = ctx.get('stage', 0) or 0
    mix = []
    for name, w in R['enemyMix'].items():
        tab = cat.enemies.get(name)
        if tab:
            mix.append((name, w, tab[min(stage, len(tab) - 1)]))
    wsum = sum(w for _, w, _ in mix) or 1
    fr = [0.55 + 0.45 * k / 7 for k in range(8)]
    bullets_per_kill = sum(w * sum(math.ceil(e * f / dmg) for f in fr) / len(fr) for _, w, e in mix) / wsum
    ehp = sum(w * e for _, w, e in mix) / wsum
    kills = rate * shots * cannons * pierce / bullets_per_kill        # kills per second, straight line
    offense = dmg * rate * shots * cannons * pierce
    # MaxHP() = (baseHP + maxHPPerLevel*(stage+1) + HPPerMark*marks + teeth*10) * max(1e-5, 1 + healthMultiplier/100)
    hp_per_mark = max(1, P['baseHPPerMark'] + S['hpPerMark'])
    hp = (P['baseHP'] + S['maxHPPerLevel'] * (ctx.get('stage', 0) + 1) + hp_per_mark * ctx.get('marks', 0)
          + 10 * ctx.get('teeth', 0)) * max(1e-5, 1 + S['healthMultiplier'] / 100)
    # Regen() = max(0, baseRegen + regen + gold/1000*goldToRegen) * (1 + regenMultiplier/100) / (1 + regenSlow/100)
    regen = max(0.0, P['baseRegen'] + S['regen'] + S['goldToRegen'] * gold_k) \
        * (1 + S['regenMultiplier'] / 100) / (1 + S['regenSlow'] / 100)
    # Body kills: an enemy that reaches you deals (its HP left - Armor()) and dies (HandlePlayerCollision,
    # TakeDamage). HP left is taken as uniform in [0, enemy HP]: expected loss per contact
    # L = (E - A)^2 / (2E) for A < E, else 0. Small armor barely helps; armor close to E makes contacts free.
    # Tougher enemies reach you with more HP left: the share that arrives alive falls with your kill speed
    # (time to kill vs their walk time, R['approachTime'] seconds).
    a = max(armor, 0)
    loss = 0.0
    for name, w, e in mix:
        ttk = sum(math.ceil(e * f / dmg) for f in fr) / len(fr) / max(rate * shots * pierce, 1e-6)
        left = min(1.0, ttk / R['approachTime'])            # average HP share still on it at contact
        hit_e = e * left * 2                                  # uniform [0, 2*mean] -> top of the range
        l_e = (hit_e - a) ** 2 / (2 * hit_e) if a < hit_e else 0.0
        loss += w / wsum * max(l_e, R['minContactLoss'] * e)
    hit = ehp
    red = 0.0
    body = (hp * R['hpBufferShare'] + regen * 60) / max(loss, 1e-6)   # body kills you can afford per minute
    defense = body
    # Speed() = baseSpeed * (1 + moveSpeed/100) / (1 + (WeightDivider-1)*weightSpeedDividerFactor)
    speed = P['baseSpeed'] * (1 + S['moveSpeed'] / 100)
    if S['weightDoesntAffectMovement'] <= 0:
        speed /= 1 + (wdiv - 1) * P['weightSpeedDividerFactor']
    special = 0.0
    dead = dead_bonuses(S)
    for t, v in S.items():
        w = R['special'].get(t)
        if w and t not in dead:
            if t in R['gemBuffTarget']:
                v *= Counter(ids).get(R['gemBuffTarget'][t], 0)
            if t in R.get('scaleBy', {}):              # e.g. holy cooldown: worth more with every Holy Bash it fires
                v *= 1 + max(0.0, S.get(R['scaleBy'][t], 0))
            special += w * v
    return dict(S=S, damage=dmg, mult=mult, rate=rate, shots=shots, cannons=cannons, pierce=pierce,
                offense=offense, hp=hp, regen=regen, armor=armor, reduction=red, defense=defense,
                speed=speed, weight=S['weight'], wdiv=wdiv, hit=hit, special=special,
                ehp=ehp, kills=kills, bullets_per_kill=bullets_per_kill, loss=loss, body=body,
                bl_uptime=bl_up, bl_duration=bl_dur)


def score(cat, ids, ctx):
    W = cat.rules['weights']
    st = stats(cat, ids, ctx)
    sc = (W['offense'] * math.log(st['kills']) + W['defense'] * math.log(st['defense'])
          + W['mobility'] * math.log(max(st['speed'], 0.2)) + W['special'] * st['special'] / 10)
    return sc, st


def after_purchase(cat, ctx, iid):
    """ctx after paying for iid: goldTo* bonuses scale with the gold you still hold, so a gold purchase you can
    afford is compared with its price already spent. Marks are left alone (they are not spent on HP-per-mark)."""
    it = cat.items[iid]
    price = it['price'] or 0
    if it['currencyName'] == 'gold' and 0 < price <= ctx.get('gold', 0):
        return dict(ctx, gold=ctx['gold'] - price)
    return ctx


def rate_offer(cat, ids, ctx, iid, base=None, pay=False):
    """Score delta for adding iid to the build, with reasons. pay=True: it is bought (price leaves the purse)."""
    R = cat.rules
    if base is None:
        base = score(cat, ids, ctx)[0]
    new, st = score(cat, list(ids) + [iid], after_purchase(cat, ctx, iid) if pay else ctx)
    delta = new - base
    reasons = []
    it = cat.items[iid]
    owned = Counter(ids)
    ar = it['associatedRune']
    if ar and ar != iid:
        if ar in owned:
            delta += 0.6
            reasons.append('boosts your rune "%s"' % cat.name(ar))
        else:
            delta -= 0.4
            reasons.append('no rune "%s"' % cat.name(ar))
    S = totals(cat, ids)
    dead_after = dead_bonuses(totals(cat, list(ids) + [iid]))
    useless = [b for b in it['bonuses'] if b['type'] in dead_after]
    if useless:
        kind = 'holy' if any('holy' in b['type'].lower() for b in useless) else 'blood'
        reasons.append('does nothing without a %s effect: %s' % (kind, ', '.join(cat.bonus_text(b) for b in useless)))
    if any(b['type'] in R['special'] and b['type'] not in dead_after for b in it['bonuses']):
        reasons.append('special effect: rough value')
    for b in it['bonuses']:
        need = R['needs'].get(b['type'])
        if need:
            if S.get(need, 0) > 0:
                reasons.append('works with your "%s"' % (cat.text.get(need, need).strip()))
            else:
                delta -= 0.15
                reasons.append('needs "%s"' % (cat.text.get(need, need).strip()))
    fam_bonus = 0
    S_after = totals(cat, list(ids) + [iid])
    for f in item_families(cat, iid):
        if (f == 'holy' and not has_holy(S_after)) or (f == 'blood' and not has_blood(S_after)):
            continue                                  # a branch without its effect is no branch at all
        n = sum(c for i, c in owned.items() if f in item_families(cat, i))
        if n:
            fam_bonus += R['weights']['family'] * min(n, 4)
            reasons.append('%s (%d in the build)' % (R['familyNames'].get(f, f), n))
    delta += fam_bonus
    price = it['price'] or 0
    gold_eq = price * (R.get('markGoldValue', 60) if it['currencyName'] == 'marks' else 1)
    return dict(id=iid, name=cat.name(iid), delta=delta * 100, price=price, currency=it['currencyName'],
                per1000=(delta * 100 / gold_eq * 1000) if gold_eq else None, reasons=reasons,
                bonuses=[cat.bonus_text(b) for b in it['bonuses']], rare=it['rare'])


def choose(cat, ids, ctx, options):
    """Rank free choices (gate gems, runes): best first. Unknown ids are kept with delta None."""
    base = score(cat, ids, ctx)[0]
    rows = []
    for iid in options:
        if iid in cat.items:
            r = rate_offer(cat, ids, ctx, iid, base)
            r['stats'] = stat_change(cat, ids, ctx, iid)
        else:
            r = dict(id=iid, name=iid, delta=None, bonuses=[], reasons=['not in the catalog'], stats='')
        rows.append(r)
    rows.sort(key=lambda r: -(r['delta'] if r['delta'] is not None else -1e9))
    return rows


def need_text(cat, ids, ctx):
    """What the build lacks most right now, as a short phrase for the panel's STATS row ('Damage & fire rate'):
    compare +10% kill speed vs +10% body capacity in score terms."""
    W = cat.rules['weights']
    s = stats(cat, ids, ctx)
    off_gain = W['offense'] * math.log(1.1)
    def_gain = W['defense'] * math.log(1.1)
    # a weak side counts more: below ~1 kill/s or ~30 body kills/min the run starts to stall
    off_need = off_gain * max(1.0, 1.0 / max(s['kills'], 0.05))
    def_need = def_gain * max(1.0, 30.0 / max(s['body'], 0.5))
    if s['wdiv'] >= 2:
        return 'Less weight (fire rate ÷%.1f)' % s['wdiv']
    if off_need > def_need * 1.2:
        return 'Damage & fire rate'
    if def_need > off_need * 1.2:
        return 'Regen%s' % (' & armor' if s['armor'] > s['ehp'] * 0.5 else '')
    return 'Balanced: take the best'


def stat_change(cat, ids, ctx, iid, pay=False):
    """Short text: how the main stats change if iid is taken (pay=True: bought, its price spent)."""
    a = stats(cat, ids, ctx)
    b = stats(cat, list(ids) + [iid], after_purchase(cat, ctx, iid) if pay else ctx)
    parts = []
    for key, label, fmt in (('damage', 'damage', '%d'), ('rate', 'shots/s', '%.2f'), ('shots', 'bullets', '%d'),
                            ('cannons', 'cannons', '%.0f'), ('hp', 'HP', '%.0f'), ('regen', 'regen', '%.1f'),
                            ('armor', 'armor', '%d'), ('speed', 'speed', '%.2f'),
                            ('body', 'body/min', '%.0f')):
        if abs(b[key] - a[key]) > 1e-6:
            parts.append('%s %s→%s' % (label, fmt % a[key], fmt % b[key]))
    for key, label in (('offense', 'offense'), ('defense', 'survival')):
        if a[key] and abs(b[key] / a[key] - 1) > 0.001:
            parts.append('%s %+.1f%%' % (label, (b[key] / a[key] - 1) * 100))
    return ', '.join(parts)


def rank_shop(cat, ids, ctx, offer_ids):
    base = score(cat, ids, ctx)[0]
    rows = [rate_offer(cat, ids, ctx, i, base, pay=True) for i in offer_ids if i in cat.items]
    gold, marks = ctx.get('gold', 0), ctx.get('marks', 0)
    for r in rows:
        have = marks if r['currency'] == 'marks' else gold
        r['affordable'] = r['price'] <= have
    rows.sort(key=lambda r: (-(r['per1000'] if r['per1000'] is not None else r['delta']), -r['delta']))
    return rows


SHOP_DEFAULTS = {'build_item_bonus': 20, 'reroll_margin': [25, 15, 8], 'build_chance': 0.35, 'min_value_per_1000': 6, 'rich_items': 2}


def shop_config():
    import archetypes as A
    return dict(SHOP_DEFAULTS, **(A.config().get('shop') or {}))


def worth_buying(row, cfg=None, gold=None):
    """A shop row worth its price: affordable, a positive gain, and a build item or at least min_value_per_1000
    value per 1000 gold (marks items skip the gold test). A weak item at a high price is never the advice:
    keeping the gold, or a reroll die, does more. Except when rich: while `gold` pays for the item and rich_items
    more like it, any positive gain is worth it (the value already counts the gold spent, e.g. goldToHolyDamage).
    The bar alone told a player with 8000 gold and 4 dice that a +6 item for 2000 gold was not worth buying, so no
    fresh shop was ever worth a die. An item that costs max HP (row 'hp_cost', the nails: -10% to -30% max HP) is
    worth it only as build gear: the stats model starred a Lead Nail (+20% execute, -20% max HP) for a Holy build
    with nothing to gain from it."""
    cfg = cfg or shop_config()
    if not row['affordable'] or row['value'] <= 0:
        return False
    if row.get('hp_cost') and not row['build']:
        return False
    if row['build'] or row['currency'] == 'marks' or row['vper1000'] is None:
        return True
    if gold is not None and gold >= (cfg['rich_items'] + 1) * row['price']:
        return True
    return row['vper1000'] >= cfg['min_value_per_1000']


def shop_rows(cat, ids, ctx, offer_ids):
    """rank_shop rows plus 'build' (the archetype the item brings online, archetypes.build_items, or None) and
    'value' = stats gain + build_item_bonus for build items; 'vper1000' = value per 1000 gold; 'hp_cost' = the
    max HP percent the item takes (0 for most)."""
    import archetypes as A
    cfg = shop_config()
    rows = rank_shop(cat, ids, ctx, offer_ids)
    build = A.build_items(cat, ids, ctx, [r['id'] for r in rows])
    for r in rows:
        r['build'] = build.get(r['id'])
        r['hp_cost'] = -sum(b['amount'] for b in cat.items[r['id']].get('bonuses') or ()
                            if b['type'] == 'healthMultiplier' and b['amount'] < 0)
        r['value'] = r['delta'] + (cfg['build_item_bonus'] if r['build'] else 0)
        r['vper1000'] = r['value'] * r['per1000'] / r['delta'] if r['per1000'] and r['delta'] else r['per1000']
        r['worth'] = worth_buying(r, cfg, gold=ctx.get('gold', 0) or 0)
    return rows


def shop_reroll(cat, ids, ctx, shelf, pool, k, dice):
    """Is a fresh shop (k items drawn from `pool`, the shop's offeredItems) better than buying from `shelf`?
    None without dice or a pool; else a dict: reroll, best (shelf row to buy, or None), expected (average best value
    of a fresh shop), margin, p_build (chance one fresh shop has an affordable build item), p_hunt (chance within
    all your dice), hope (names of those items), buy_first (the best item here is worth buying and the gold left
    still pays for the build items hoped for), why. Reroll when the expected gain beats the margin for the dice
    left, or when no affordable build item is on the shelf and your dice give build_chance or more of finding one.
    Items you own already are left out of the pool. A shelf item not worth its price (worth_buying) counts as
    nothing here: a die costs no gold."""
    if not dice or dice <= 0 or not pool:
        return None
    cfg = shop_config()
    owned = set(ids)
    pool = [i for i in dict.fromkeys(pool) if i in cat.items and i not in owned]
    n, k = len(pool), max(1, int(k or 3))
    if n < k:
        return None
    rows = {r['id']: r for r in shop_rows(cat, ids, ctx, list(dict.fromkeys(pool + list(shelf))))}
    worth = lambda r: r['value'] if r['worth'] else 0.0
    here = [rows[i] for i in shelf if i in rows]
    best = max(here, key=worth, default=None)
    best_v = worth(best) if best else 0.0
    vals = sorted((worth(rows[i]) for i in pool), reverse=True)
    expected = sum(v * math.comb(n - 1 - i, k - 1) for i, v in enumerate(vals)) / math.comb(n, k)
    margins = cfg['reroll_margin']
    margin = margins[min(int(dice), len(margins)) - 1]
    build = [i for i in pool if rows[i]['build'] and rows[i]['affordable']]
    p_build = 1 - math.comb(n - len(build), k) / math.comb(n, k) if build else 0.0
    p_hunt = 1 - (1 - p_build) ** int(dice)              # every die is another fresh shop
    have_build = any(r['build'] and r['affordable'] and r['value'] > 0 for r in here)
    top_build = sorted(build, key=lambda i: -rows[i]['value'])
    hope = [rows[i]['name'] for i in top_build[:2]]
    gold_pool = sorted(rows[i]['price'] for i in pool if rows[i]['currency'] != 'marks')
    median = gold_pool[len(gold_pool) // 2] if gold_pool else 0
    rich = bool(median) and (ctx.get('gold', 0) or 0) >= cfg['rich_items'] * median
    # hunt only when the odds-weighted gear beats the best sure item here: a 40% shot at a build item once kept the
    # gold back from a Bash Gem worth 73 on the shelf
    hunt_value = p_hunt * max((rows[i]['value'] for i in top_build[:1]), default=0.0)
    if build and not have_build and p_hunt >= cfg['build_chance'] and hunt_value > best_v:
        why = 'Looking for %s gear: %s (%.0f%% chance with %d %s)' % (
            rows[build[0]]['build'], ', '.join(hope), p_hunt * 100, dice, 'die' if dice == 1 else 'dice')
        reroll = True
    elif rich and best_v <= 0 and expected > 0:
        reroll = True
        why = 'Nothing here is worth it and your gold buys %d+ items: roll for better' % int(
            (ctx.get('gold', 0) or 0) // median) + ('; %s gear: %s' % (rows[build[0]]['build'], ', '.join(hope))
                                                    if build and not have_build else '')
    else:
        reroll = expected - best_v >= margin
        why = ('A new shop is likely better' if reroll else          # the reason must match the decision (logs)
               'Best here (%.0f) is within %.0f of a fresh shop (%.0f avg): keep the die' % (best_v, margin, expected))
        why += ('; %s gear: %s' % (rows[build[0]]['build'], ', '.join(hope)) if build and not have_build else '')
    after = None if reroll else _reroll_after_buys(cat, ids, ctx, here, pool, k, margin, cfg)
    if after:
        reroll, why = True, after['why']
    buy = best if best and best_v > 0 else None
    # before a reroll, keep the gold the hoped-for build items cost; buy what is worth it with the rest
    need = max((rows[i]['price'] for i in top_build[:2] if rows[i]['currency'] != 'marks'), default=0) if reroll else 0
    buys = after['buys'] if after else shop_buys(here, ctx, reserve=need)
    hunt = rows[build[0]]['build'] if build and not have_build else None     # the archetype whose gear is hoped for
    return dict(reroll=reroll, best=buy, buys=buys, expected=expected, best_value=best_v, margin=margin,
                p_build=p_build, p_hunt=p_hunt, hope=hope, hunt=hunt, rich=rich and best_v <= 0,
                buy_first=bool(reroll and buys), why=why, dice=int(dice), after=bool(after))


def _reroll_after_buys(cat, ids, ctx, here, pool, k, margin, cfg):
    """Buy, THEN roll: after the shelf's planned buys (shop_buys) with the purse that is left, is a fresh shop worth
    a die over what stays on the shelf? A die costs no gold, so buying the best item and rolling again is not
    either / or; shop_reroll alone compares a fresh shop with the item the plan buys, which said 'Done here' with
    4 dice and 8000 gold once the build item was bought. Only while still rich after the buys (rich_items x the
    pool's median price): dice carry over, so a thin purse keeps them. dict(buys, expected, why) or None."""
    buys = shop_buys(here, ctx)
    if not buys:
        return None
    bought = {r['id'] for r in buys}
    spent = lambda cur: sum(r['price'] for r in buys if (r['currency'] == 'marks') == (cur == 'marks'))  # noqa: E731
    c2 = dict(ctx, gold=(ctx.get('gold', 0) or 0) - spent('gold'), marks=(ctx.get('marks', 0) or 0) - spent('marks'))
    pool2 = [i for i in pool if i not in bought]
    left = [r['id'] for r in here if r['id'] not in bought]
    n = len(pool2)
    if n < k:
        return None
    rows = {r['id']: r for r in shop_rows(cat, list(ids) + sorted(bought), c2, list(dict.fromkeys(pool2 + left)))}
    worth = lambda r: r['value'] if r['worth'] else 0.0                                                  # noqa: E731
    left_v = max((worth(rows[i]) for i in left if i in rows), default=0.0)
    vals = sorted((worth(rows[i]) for i in pool2), reverse=True)
    expected = sum(v * math.comb(n - 1 - i, k - 1) for i, v in enumerate(vals)) / math.comb(n, k)
    prices = sorted(rows[i]['price'] for i in pool2 if rows[i]['currency'] != 'marks')
    median = prices[len(prices) // 2] if prices else 0
    rich = bool(median) and c2['gold'] >= cfg['rich_items'] * median
    if not rich or not (expected - left_v >= margin or (left_v <= 0 < expected)):
        return None
    return dict(buys=buys, expected=expected,
                why='Buy %s, then roll again: %d gold left buys more than this shelf' % (
                    ', '.join(r['name'] for r in buys), c2['gold']))


def shop_buys(rows, ctx, reserve=0):
    """Every item on the shelf worth buying (worth_buying), build items first then by value per gold, as long as
    the purse pays for it and `reserve` gold stays (kept for the build items a reroll hunts for). The whole list
    is the plan for the shelf, so the advice does not change item by item as you buy."""
    gold, marks = ctx.get('gold', 0) or 0, ctx.get('marks', 0) or 0
    out = []
    for r in sorted((r for r in rows if r.get('worth')), key=lambda r: (not r['build'], -(r['vper1000'] or 0))):
        if r['currency'] == 'marks':
            if r['price'] <= marks:
                marks -= r['price']
                out.append(r)
        elif gold - r['price'] >= reserve:
            gold -= r['price']
            out.append(r)
    return out


# ---------------------------------------------------------------------------------------------------
# Choices that look ahead (gates, gem sacrifice in shops, rune ban/favor)
# ---------------------------------------------------------------------------------------------------
SEGMENTS_PER_FLOOR = 32


def gem_of_bonus(cat, btype):
    """The gem a bonus multiplies: a gem buff (rules gemBuffTarget, e.g. holyGemBuff -> gem_holy) or a priest
    double drop (priestsGive2Gems_Holy -> gem_holy); None for any other bonus."""
    target = (getattr(cat, 'rules', None) or {}).get('gemBuffTarget', {})
    if btype in target:
        return target[btype]
    if btype.startswith('priestsGive2Gems_'):
        return 'gem_' + btype.split('_', 1)[1].lower()
    return None


def item_kind(cat, iid):
    it = cat.items.get(iid)
    return it['typeName'] if it else None


def gate_choice(cat, ids, ctx, options, segment=0, next_options=None):
    """Rank gate options looking ahead: gems stay for the whole run, floor runes are lost after the boss.

    gem value  = (1-f) * delta(this floor) + f * delta(next floor),  f = rules.gemFutureWeight
    rune value = archetype ranking value (archetypes.rank_runes: 70% build fit, 30% stats) * share of the floor
                 still ahead (+ boss fight); the row's 'why' says which build it serves
    """
    import archetypes as A
    f = cat.rules.get('gemFutureWeight', 0.6)
    # one rule with the shop and the vendor: a gem the build's archetype relies on (its "gems", e.g. Holy gems for
    # the Holy build) gets the same build_item_bonus as a build item in a shop
    acfg = A.config()
    lead = A.build_archetype(cat, ids, ctx, acfg)
    keep = set(acfg['archetypes'][lead].get('gems', ())) if lead else set()
    gem_bonus = dict(SHOP_DEFAULTS, **(acfg.get('shop') or {}))['build_item_bonus']
    stage = ctx.get('stage', 0) or 0
    nxt = dict(ctx, stage=stage + 1)
    now_rows = {r['id']: r for r in choose(cat, ids, ctx, options)}
    next_rows = {r['id']: r for r in choose(cat, ids, nxt, options)}
    left = max(0.15, 1 - (segment or 0) / SEGMENTS_PER_FLOOR)
    runes = [o for o in options if item_kind(cat, o) == 'rune' and o in now_rows]
    rune_rows = {r['id']: r for r in A.rank_runes(cat, ids, ctx, runes, stats_rows=now_rows)} if runes else {}
    out = []
    for iid in options:
        r = dict(now_rows.get(iid) or dict(id=iid, name=iid, delta=None, bonuses=[], reasons=[], stats=''))
        if r['delta'] is None:
            out.append(r)
            continue
        kind = item_kind(cat, iid)
        if kind == 'rune':
            rr = rune_rows[iid]
            r['value'] = rr['value'] * (left + 0.25)           # + boss fight on this floor
            r['why'], r['archetype'], r['fit'] = rr['why'], rr['archetype'], rr['fit']
            r['horizon'] = 'until the floor ends (%.0f%% left)' % (left * 100)
        else:
            r['value'] = (1 - f) * r['delta'] + f * next_rows[iid]['delta']
            r['horizon'] = 'for the rest of the run (floor %d: %+.0f)' % (stage + 2, next_rows[iid]['delta'])
            if iid in keep:
                r['value'] += gem_bonus
                r['why'] = 'feeds your %s build' % acfg['archetypes'][lead]['name']
        out.append(r)
    # look one gate ahead (the game shows two gates): an option is worth its own value plus the best
    # follow-up it makes possible on the next gate (e.g. a rune now and its gem on the next gate)
    if next_options and all(o in cat.items for o in next_options):
        for r in out:
            if r.get('value') is None:
                continue
            nxt_rows = gate_choice(cat, ids + [r['id']], ctx, next_options, segment=(segment or 0) + 1)
            follow = nxt_rows[0] if nxt_rows and nxt_rows[0].get('value') is not None else None
            if follow:
                r['follow'] = follow['name']
                r['value_now'] = r['value']
                r['value'] = r['value'] + 0.5 * follow['value']
    out.sort(key=lambda r: -(r.get('value') if r.get('value') is not None else -1e9))
    return out


def gems_to_give(cat, ids, ctx, count):
    """The whole hand-over for a vendor that wants `count` gems: [(gem id, how many)], cheapest loss first. Picks one
    gem at a time, each judged on the build without the ones already chosen (so the mix can be 3 + 2, not 5 of one)."""
    work, picked = list(ids), {}
    for _ in range(count):
        rows = gem_to_give(cat, work, ctx, amount=1)
        if not rows:
            break
        gem = rows[0]['id']
        work.remove(gem)
        picked[gem] = picked.get(gem, 0) + 1
    return list(picked.items())


GEM_TIE = 1.1                      # gem losses within 10% count as equal (gem_to_give)


def gem_to_give(cat, ids, ctx, amount=1, candidates=None):
    """Shop offerings cost gems: which gem type hurts least to give away (judged on the next floor). Gems the build's
    archetype relies on (archetypes.build_gems, e.g. Holy gems for the Holy build) come after all the others,
    whatever their score: rows carry 'protected'."""
    import archetypes as A
    keep = A.build_gems(cat, ids, ctx)
    nxt = dict(ctx, stage=(ctx.get('stage', 0) or 0) + 1)
    base = score(cat, ids, nxt)[0]
    have = Counter(ids)
    out = []
    for gem in candidates or [i for i in have if item_kind(cat, i) == 'gem']:
        if have.get(gem, 0) < amount:
            continue
        rest = list(ids)
        for _ in range(amount):
            rest.remove(gem)
        loss = (base - score(cat, rest, nxt)[0]) * 100
        txt = stat_change(cat, rest, nxt, gem)          # "a→b" = without → with; show as losing it
        txt = re.sub(r'(\S+)→(\S+)', lambda m: '%s→%s' % (m.group(2), m.group(1)), txt)
        txt = re.sub(r'([+-])(\d+\.\d+%)', lambda m: ('-' if m.group(1) == '+' else '+') + m.group(2), txt)
        out.append(dict(id=gem, name=cat.name(gem), have=have[gem], loss=loss, stats=txt, protected=gem in keep))
    out.sort(key=lambda r: (r['protected'], r['loss']))
    # near tie (within GEM_TIE of the cheapest): give from the bigger pile, keep the small ones
    if out:
        tied = [r for r in out if r['protected'] == out[0]['protected'] and r['loss'] <= out[0]['loss'] * GEM_TIE + 0.5]
        pick = max(tied, key=lambda r: r['have'])
        out.remove(pick)
        out.insert(0, pick)
    return out


def rune_plan(cat, ids, ctx, pool=None, banned=(), favored=()):
    """Rank runes for the NEXT floor with the items that persist (gems, trinkets, permanent runes), by build
    archetype (archetypes.rank_runes): rows carry 'value' (ranking) and 'why' (the text shown).

    Ban the runes that would hurt or barely help (they would otherwise take gate slots),
    favor the ones that help most.
    """
    import archetypes as A
    pool = pool or [i for i, it in cat.items.items() if it['typeName'] == 'rune']
    rows = A.rank_runes(cat, ids, ctx, pool, next_floor=True)
    for r in rows:
        r['banned'] = r['id'] in banned
        r['favored'] = r['id'] in favored
    return rows


# ---------------------------------------------------------------------------------------------------
# Rune pool (R.RandomItemIDsFromPool): unlocked (or not unlockable), not banned, requirement met
# (holy needs a holy effect, blood needs a blood effect), rare runes pass an extra random roll.
# A rune gate shows 2 different runes from the pool.
# ---------------------------------------------------------------------------------------------------
RUNE_GATES_PER_FLOOR = 6          # segments 4, 9, 14, 20, 25, 30 in the logs


def rune_pool(cat, ids, unlocked=(), banned=()):
    S = totals(cat, ids)
    has_holy = any(k.startswith('holy') and v > 0 for k, v in S.items())
    has_blood = any(k.startswith(('bloodlust', 'bloodbile', 'bloodbat')) and v > 0 for k, v in S.items())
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


# Rerolling a rune gate (LevelManager.TryRerollGate -> SegmentGate.SetupRune): the gate is cleared and gets 2 fresh
# runes from R.RandomItemIDsFromPool, the same draw as a new gate. Costs one reroll die (GameSave.rerolls), which a
# later gate or shop could use too: the fresh gate has to beat the better rune here by a margin that grows as dice
# run out (config/archetypes.json "reroll").
REROLL_DEFAULTS = {'margin': [25, 15, 8]}


def gate_reroll(cat, ids, ctx, offered, dice, unlocked=(), banned=()):
    """Is rerolling this rune gate better than taking the better rune? None unless it is a gate of 2 runes and you
    have a die; else a dict: reroll (bool), best (row of the better rune here), expected (average best of a fresh
    gate), margin, p_better (chance a fresh gate beats the best here), hope (names of the best pool runes), why."""
    import archetypes as A
    if not dice or dice <= 0 or len(offered) != 2 or any(item_kind(cat, o) != 'rune' for o in offered):
        return None
    pool = rune_pool(cat, ids, unlocked, banned)
    opts = list(dict.fromkeys(list(pool) + list(offered)))
    rows = {r['id']: r for r in A.rank_runes(cat, ids, ctx, opts)}
    values = {i: rows[i]['value'] for i in pool if rows.get(i) and rows[i]['value'] is not None}
    pool = {i: wt for i, wt in pool.items() if i in values}
    here = [rows[o] for o in offered if rows.get(o) and rows[o]['value'] is not None]
    if len(here) < 2 or len(pool) < 2:
        return None
    best = max(here, key=lambda r: r['value'])
    expected = expected_gate_best(values, pool)
    p_better = sum(p for p, a, b in gate_pairs(pool) if max(values[a], values[b]) > best['value'])
    margins = (A.config().get('reroll') or REROLL_DEFAULTS).get('margin') or REROLL_DEFAULTS['margin']
    margin = margins[min(int(dice), len(margins)) - 1]
    risky = A.config().get('risky') or {}
    bad = [r for r in here if r['id'] in risky.get('runes', ()) and (r['fit'] or 0) < 0]
    if bad:                                          # a -30% max HP rune on the gate: one real option left
        margin *= risky.get('reroll_margin_factor', 0.5)
    hope = [cat.name(i) for i in sorted(pool, key=lambda i: -values[i])[:2]]
    if all((r['fit'] or 0) < 0 for r in here):
        why = 'both runes work against your build'
    elif bad:
        why = '%s cuts max HP by 30%%, %s is a weak pick' % (bad[0]['name'], best['name'])
    else:
        why = 'best here is %s: %s' % (best['name'], best['why'].split('. Next:')[0])
    return dict(reroll=expected - best['value'] >= margin, best=best, expected=expected, margin=margin,
                p_better=p_better, hope=hope, why=why, dice=int(dice))


def ban_advice(cat, ids, ctx, unlocked=(), banned=(), candidates=None, gates=RUNE_GATES_PER_FLOOR):
    """For each rune you could ban: how much the expected value of next floor's rune gates rises (rune values from
    the archetype ranking, so a rune that dilutes the build or is a trap right now is worth banning)."""
    import archetypes as A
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
        out.append(dict(id=c, name=cat.name(c), value=values.get(c, 0), ban_gain=gain, pool=len(pool)))
    out.sort(key=lambda r: -r['ban_gain'])
    return out, base


