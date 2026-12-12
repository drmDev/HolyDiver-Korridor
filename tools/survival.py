"""The Survival calculator: what the advice ranks options by when the target is 'survival' (target.py). Same interface
as the parts of holy.py the advice reads (score ~ holy_dps, gain, held, words, pct_words, describe, PART_WORDS,
SOURCE_PARTS, HELPS), so advice.measure(ctx) can hand either module to the same decisions.

The measure, equal shares for defense and the damage that comes from defense (docs/superpowers/specs/
2026-12-11-survival-target-design.md):

  defense = (MaxHP + WINDOW x healed) / taken         seconds you last under the stage's hits; healed = the regen
                                                        that heals what the hits take (beyond it regen is wasted)
  taken   = hits per second x E[max(0, hit - Armor)]    an enemy that reaches you deals its remaining HP - Armor()
                                                        (docs/FORMULAS.md); hit sizes exponential with the stage's
                                                        mean (HITS): E = mean x e^(-Armor / mean)
  damage  = Holy Bash + Damocles + Revenge / Avenge + the armor part of the gun's base damage (baseDamagePerArmor)
            Bash under the supply cap on its own, the gun's part = the armor's damage points x DamageMultiplier x
            the shots (holy_dps gun_armor): no other damage source lowers either, so a damage option never reads
            below zero (run 29)
  total   = defense x (1 + damage / (DMG_REF x the stage's supply))

A product, so each side's share counts the same: +10% defense and +10% damage rank alike (for small changes); the
reference lets the first armor-damage source count before you hold one. Plain damage (damage gems, fire rate,
Passion) adds nothing. HITS is a prior until the hit logs (crowd.py 'hits') are pooled: see docs/WATCH.md."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog as C  # noqa: E402
import holy  # noqa: E402

HELPS = holy.HELPS
STAGES = holy.STAGES
WINDOW = 30.0                          # game seconds of regen weighed against the hits (a level fight's stretch, about a
                                       # boss fight's length: 42.7 game s in run 26's stage-2 fight)
DMG_REF = 0.10                         # the reference damage: this share of the HP the stage sends per second. Below it
                                       # the first armor-damage source still counts (+100% at the reference)
# The hits that reach you, by stage (from 0): (hits per game second, mean HP of one before armor). An enemy that
# touches you deals its remaining HP and takes as much back as melee (OpponentBehavior.HandlePlayerCollision), so the
# crowd's melee type is the contact hits. PRIOR, 2026-12-11: the pooled melee kills per game second and melee HP per
# kill of the 6 runs that logged it (run_report --pool's segments: 1,141-3,373 game s per stage, 540 at stage 6).
# Holy builds killed most of what came; a Survival build kills less, so the rate is likely low. crowd.py logs the
# hits (HP drops) from 0.9193: replace from --pool.
HITS = ((0.195, 120.0), (0.251, 231.0), (0.260, 459.0), (0.215, 999.0), (0.197, 886.0), (0.135, 2864.0))
DAMOCLES_BASE = 0.40                   # PlayerSettings.baseDamoclesMultiplier: each armored hit adds 0.4 x min(hit,
                                       # Armor()) to every sword (Player.TakeDamage -> AddDamoclesDamage)
REVENGE_NEAR = 'near5'                 # Revenge hits every enemy at world z 2..revengeRange (8: ~5 ahead of you at z
                                       # 2.85): the crowd's count within 5
PARTS = ('defense', 'bash', 'damocles', 'revenge', 'armor_gun')
DAMAGE_PARTS = PARTS[1:]
SOURCE_PARTS = DAMAGE_PARTS
PART_WORDS = {'defense': 'Defense', 'bash': 'Bash', 'damocles': 'Damocles', 'revenge': 'Revenge',
              'armor_gun': 'Armor shots'}
NAME = 'Survival'


def hits_at(ctx):
    """(hits per game second, mean remaining HP of a hit) for ctx's stage, clamped to the table; a known level scales
    the rate by its arrivals over the stage's mean and the size by its HP factor (holy.LEVEL_RATE, LEVEL_HP)."""
    st = max(0, min(STAGES - 1, int((ctx or {}).get('stage') or 0)))
    rate, size = HITS[st]
    level = (ctx or {}).get('level')
    if level in holy.LEVEL_RATE:
        mean_rate = sum(holy.LEVEL_RATE.values()) / len(holy.LEVEL_RATE)
        rate *= holy.LEVEL_RATE[level] / mean_rate
        size *= holy.LEVEL_HP.get(level, 1.0)
    return rate, size


def supply_at(ctx):
    """The enemy HP the stage sends per game second (holy's crowd model, the level's when known)."""
    return holy.crowd_at(dict(ctx or {}, single=False)).get('supply') or 1.0


def taken(armor, rate, size):
    """HP per second the hits deal through `armor`: rate x E[max(0, hit - armor)], hits exponential with mean size."""
    return rate * size * math.exp(-max(0.0, armor) / size) if size > 0 else 0.0


def healed(regen, hurt):
    """The regen that heals what the hits take, per second: regen beyond the damage is wasted at max HP
    (GainHP clamps), smoothly: hurt x (1 - e^(-regen / hurt)), since the hits come in bursts, not as a stream."""
    return hurt * (1.0 - math.exp(-regen / hurt)) if hurt > 0 else 0.0


def mitigated(armor, rate, size):
    """HP per second `armor` takes off the hits: rate x E[min(hit, armor)]."""
    return rate * size * (1.0 - math.exp(-max(0.0, armor) / size)) if size > 0 else 0.0


def damocles_dps(T, armor, rate, size):
    """Damocles' damage per second (docs/RUNES.md, read 2026-12-11): each armored hit adds (0.4 + damoclesMultiplier
    / 100) x min(hit, Armor()) to every sword (DamoclesSwords = round(damoclesAmount)); a sword strikes its target (the
    biggest enemy 3-44 ahead) once, no DamageMultiplier. Its cap (the target's HP - Armor()) is left out: the stack
    grows slower than it."""
    swords = round(T['damoclesAmount'])
    if swords <= 0:
        return 0.0
    return swords * (DAMOCLES_BASE + T['damoclesMultiplier'] / 100.0) * mitigated(armor, rate, size)


def revenge_dps(T, hurt, crowd):
    """Revenge and Avenge damage per second (read 2026-12-11): every hit that costs HP deals T(revenge)% of the HP
    lost (both runes give 40 and both read the sum; no DamageMultiplier) to every enemy in Revenge's range (crowd
    REVENGE_NEAR) and to one enemy in Avenge's (the biggest, never the one that hit you)."""
    if T['revenge'] <= 0:
        return 0.0
    targets = (crowd.get(REVENGE_NEAR, 0.0) if T['revengeRange'] > 0 else 0.0) + (1.0 if T['avengeRange'] > 0 else 0.0)
    return T['revenge'] / 100.0 * hurt * targets


BAT_BITES = 3.0                        # Bloodbat: bites a second once a bat is on its enemy (every 0.33 s)
BAT_FLY = 0.33                         # the flight in before the first bite
BAT_MAX_BITES = 11                     # a bat leaves once it has drained more than 10 bites' worth


def bat_heal(T, crowd, stage, dm):
    """Bloodbat's heal per game second (docs/RUNES.md, Bloodbat): every death within bloodlust range sends a bat that
    bites BloodbatDamage x (stage + 1) x DamageMultiplier() three times a second while bloodlust lasts, and the bats
    bring it all back as healing when bloodlust ends. Deaths Poisson at crowd 'deaths' per second, each adding a stack
    of BloodlustDuration(): a bat keeps biting for the rest of that bloodlust, (e^(rate x duration) - 1) / rate on
    average (the busy period), at most BAT_MAX_BITES bites. The bites' damage itself is not counted."""
    rate = (crowd or {}).get('deaths') or 0.0
    if T['bloodbat'] <= 0 or rate <= 0:
        return 0.0
    duration = holy.BLOODLUST_DURATION * max(0.0, 1 + T['bloodlustDuration'] / 100.0)
    life = math.expm1(rate * duration) / rate
    bites = min(BAT_MAX_BITES, max(0.0, BAT_BITES * (life - BAT_FLY)))
    return rate * bites * round(T['bloodbatDamage']) * (stage + 1) * dm


_cache = {}
CACHE_MAX = 20000


def score(cat, ids, ctx):
    """dict(total, parts, raw_parts, defense, taken, hp, armor, regen, bats, healed, damage, ref, hits) of `ids` at
    ctx's stage (see the module doc). parts: {PARTS} (defense in seconds, the damage parts per second); bats = the
    Bloodbat heal per second, healed = the heal that counts (regen + bats, capped by what the hits take)."""
    ctx = ctx or {}
    known = holy._known(cat, ids)
    key = (tuple(sorted(known)), holy.ctx_key(ctx), ctx.get('hp') is not None, id(cat.items), len(cat.items))
    res = _cache.get(key)
    if res is None:
        if len(_cache) >= CACHE_MAX:
            _cache.clear()
        res = _cache[key] = _score(cat, known, ctx)
    return dict(res, parts=dict(res['parts']), raw_parts=dict(res['raw_parts']))


def _score(cat, ids, ctx):
    T = C.totals(cat, ids)
    vit = C.vitals(cat, ids, ctx)
    rate, size = hits_at(ctx)
    hurt = taken(vit['armor'], rate, size)
    crowd = holy.crowd_at(dict(ctx, single=False))
    regen = vit['regen']
    if T['bloodlustRegenMultiplier'] > 0:          # Player regen x (1 + T(bloodlustRegenMultiplier)/100 x stacks)
        regen *= 1 + T['bloodlustRegenMultiplier'] / 100.0 * holy.bloodlust_stacks(T, crowd)
    dm = 1 + T['damageMultiplier'] / 100.0
    bats = bat_heal(T, crowd, max(0, min(STAGES - 1, int(ctx.get('stage') or 0))), dm)
    heal = healed(regen + bats, hurt)
    defense = (vit['hp'] + WINDOW * heal) / max(hurt, 1e-6)
    dps = holy.holy_dps(cat, ids, dict(ctx, target='holy'))
    # Bash under the supply cap on its own: another holy source's potential must not take Bash's share (run 29 priced
    # Holy Collapse, Laser and Plague 'Hurts Bash'; pooled, each raises the damage dealt)
    bash = holy.supply_cap(dps['raw_parts']['bash'], (dps.get('crowd') or {}).get('supply'))
    parts = dict(defense=defense, bash=bash, damocles=damocles_dps(T, vit['armor'], rate, size),
                 revenge=revenge_dps(T, hurt, crowd), armor_gun=dps.get('gun_armor', 0.0))
    damage = sum(parts[k] for k in DAMAGE_PARTS)
    ref = DMG_REF * supply_at(ctx)
    total = defense * (1.0 + damage / ref)
    return dict(total=total, parts=parts, raw_parts=dict(parts), defense=defense, taken=hurt, hp=vit['hp'],
                armor=vit['armor'], regen=regen, bats=bats, healed=heal, damage=damage, ref=ref, hits=(rate, size))


def split(cat, ids, ctx, iid):
    """What one held `iid` gives, apart: dict(defense, damage) = 1 - without / with of the seconds you last and of
    the damage the build deals (survival's damage parts); damage None when the build deals none."""
    rest = list(ids)
    if iid in rest:
        rest.remove(iid)
    w, r = score(cat, ids, ctx), score(cat, rest, ctx)
    return dict(defense=1.0 - r['defense'] / w['defense'] if w['defense'] > 0 else None,
                damage=1.0 - r['damage'] / w['damage'] if w['damage'] > HELPS else None)


def pct_words(pct):
    """'+12% survival'; under 1%: '+<1% survival'."""
    return '+<1% survival' if pct < 0.01 else '+%d%% survival' % round(pct * 100)


def held(cat, ids, ctx, d=None):
    """The words of the armor-damage sources you have (damage parts above 0): ['Bash', 'Damocles']."""
    parts = (d or score(cat, ids, ctx))['parts']
    return [PART_WORDS[k] for k in DAMAGE_PARTS if parts[k] > HELPS]


def nothing_for(words):
    return 'Nothing for survival'


def words(value, pct, grows, shrinks, have):
    """(short, why): '+12% survival' (why: '+12% survival: Defense, Bash'), 'Hurts Defense', 'Nothing for survival'."""
    if value > HELPS:
        short = pct_words(pct) if pct is not None else 'Helps survival'
        return short, short + (': ' + ', '.join(grows) if grows else '')
    if value < -HELPS:
        short = 'Hurts ' + (', '.join(shrinks[:2]) or 'survival')
        return short, short
    return nothing_for(have), nothing_for(have)


def gain(cat, ids, ctx, option):
    """What taking `option` adds to the survival score: holy.gain's row shape (id, name, kind, value, pct, before,
    after, grows, why, short)."""
    iid = C.norm_id(option)
    kind = C.item_kind(cat, iid)
    name = C.title(cat.name(iid)) if kind else iid
    base = score(cat, ids, ctx)
    row = dict(id=iid, name=name, kind=kind, value=0.0, pct=None, before=base['total'], after=base['total'],
               grows=[], why='not in the catalog', short='')
    if kind is None:
        return row
    after = score(cat, list(ids or ()) + [iid] + holy.eye_gems(cat, iid, ctx), ctx)
    value = after['total'] - base['total']
    b, a = base['parts'], after['parts']
    grows = [PART_WORDS[k] for k in PARTS if a[k] > b[k] * (1 + 1e-9) + HELPS]
    shrinks = [PART_WORDS[k] for k in PARTS if a[k] < b[k] * (1 - 1e-9) - HELPS]
    pct = value / base['total'] if base['total'] > HELPS else None
    short, why = words(value, pct, grows, shrinks, held(cat, ids, ctx, base))
    row.update(value=value, pct=pct, after=after['total'], grows=grows, why=why, short=short)
    return row


def describe(cat, ids, ctx):
    """The info panel's heading: dict(state 'survival', name, top, words, total). name: 'Survival' plus the biggest
    armor-damage source ('Survival: Damocles'); top: that part's key, None with none."""
    d = score(cat, ids, ctx)
    have = held(cat, ids, ctx, d)
    top = max(DAMAGE_PARTS, key=lambda k: d['parts'][k]) if have else None
    name = NAME + (': ' + PART_WORDS[top] if top else '')
    return dict(state='survival', name=name, top=top, words=have, total=d['total'])
