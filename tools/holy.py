"""The Holy calculator: single-target holy damage per second of what you hold, from the game's own formulas
(docs/FORMULAS.md, Holy section, read from GameAssembly.dll). Every piece of advice is what an option adds to it
(`gain`). No weights, no config: base numbers come from PlayerSettings (cat.settings), bonuses from catalog.totals.

Two kinds of holy effect share one cooldown (Player.StartHoly fires them all):
  per activation (Bash, Bullet, Collapse): casts = 1 / HolyCooldown()
  while fervor is on (Cleanse, Laser, what fervor adds to the gun): uptime = min(1, duration / cooldown)
Echo repeats every hit (x (1 + echo)); the shadow repeats Bash, Cleanse and Laser hits (x (1 + shadow)).

Left out on purpose:
  - the boss fight's cooldown halving (bossBonusHolyCooldownReduction): it speeds up every effect alike;
  - Epiphany's cooldown division; its +4000 Cleanse damage per level counts only when ctx gives 'epiphany';
  - temporary buffs, bloodlust stacks, holy charges (no item gives holyCharges);
  - Cleanse's manager on/off flag (HolyHammerManager, assumed on);
  - area: Cleanse's radius, the laser beam's line, Bullet's pierce (one target);
  - side cannons, burst and portal shots (the main cannon only)."""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog as C  # noqa: E402

DEFAULTS = dict(baseHolyCooldown=14.0, baseHolyDuration=3.0, baseDamage=6, baseReloadTime=0.2, baseHP=600,
                baseHPPerMark=10)
MIN_COOLDOWN = 0.5                     # Player.HolyCooldown: maxss 0.5
COLLAPSE_LANES = (1.0, 0.5, 0.25)      # LevelManager.HolyCollapseCoroutine: walls in, x1, x0.5, x0.25
COLLAPSE_LANES_LESS = (1.0, 0.75, 0.5)  # with HolyCollapseHasLessReduction
HAMMER_PER_EPIPHANY = 4000             # Player.HolyHammerDamage
BASH_ARMOR = 3                         # Player.HolyBashDamage = Armor() * 3

# every bonus type holy_dps reads (selfcheck warns when the catalog no longer has one)
BONUS_TYPES = ('holyCooldown', 'holyFervorDuration', 'holyDamage', 'goldToHolyDamage', 'holyBashAmount',
               'holyBulletDamage', 'holyCollapseDamageMultiplier', 'holyCollapseLessReduction', 'holyHammer',
               'holyLaser', 'holyFervorReloadSpeedMultiplier', 'holyWeight', 'echoDamage', 'shadowDamageMultiplier',
               'baseDamage', 'damageMultiplier', 'maxHPDamageMultiplier', 'weight', 'weightDamage',
               'baseDamagePerArmor', 'goldToDamage', 'fireRate', 'goldToFireRate', 'fireRateMultiplier',
               'maxHPFireRateMultiplier', 'armor', 'armorMultiplier', 'goldToArmor', 'maxHPPerLevel',
               'healthMultiplier', 'hpPerMark')

# 'hammer' is Holy Cleanse: the game's code calls it holy hammer (rune_holyhammer, holyHammer); the words use its
# in-game name
PARTS = ('bash', 'bullet', 'collapse', 'hammer', 'laser', 'fervor')
PART_WORDS = {'bash': 'Bash', 'bullet': 'Bullet', 'collapse': 'Collapse', 'hammer': 'Cleanse', 'laser': 'Laser',
              'fervor': 'Fervor'}
HELPS = 1e-9                           # an option helps when it adds more than this (holy damage per second)


def _known(cat, ids):
    """Catalog ids only, live suffixes dropped ('rune_holybash-permanent')."""
    out = []
    for i in ids or ():
        n = C.norm_id(i)
        if n in cat.items:
            out.append(n)
    return out


def _settings(cat):
    return dict(DEFAULTS, **(getattr(cat, 'settings', None) or {}))


def holy_dps(cat, ids, ctx):
    """dict(total, parts={bash, bullet, collapse, hammer, laser, fervor}, cooldown, uptime, casts, echo, shadow):
    single-target holy damage per second of `ids`. Each part already carries its shadow and echo factors, so the
    total is the sum of the parts."""
    ctx = ctx or {}
    ids = _known(cat, ids)
    P = _settings(cat)
    T = C.totals(cat, ids)
    gold_k = (ctx.get('gold', 0) or 0) / 1000.0
    vit = C.vitals(types.SimpleNamespace(items=cat.items, settings=P), ids, ctx)
    hp = ctx.get('hp')
    full = hp is not None and hp >= vit['hp']                           # the [full HP] bonuses
    holy_dmg = T['holyDamage'] + gold_k * T['goldToHolyDamage']        # Player.HolyDamage
    epiphany = ctx.get('epiphany', 0) or 0
    hammer_dmg = (T['holyHammer'] + HAMMER_PER_EPIPHANY * epiphany) if T['holyHammer'] > 0 else 0.0
    # Player.HasHolyFervor: a fervor timer starts on each activation
    fervor_on = any(T[t] > 0 for t in C.HOLY_FERVOR) or holy_dmg > 0 or hammer_dmg > 0
    duration = P['baseHolyDuration'] * (1 + T['holyFervorDuration'] / 100.0)
    cooldown = P['baseHolyCooldown'] / (1 + T['holyCooldown'] / 100.0)
    if fervor_on:
        cooldown = max(cooldown, duration)                             # never below the fervor's length
    cooldown = max(MIN_COOLDOWN, cooldown)
    casts = 1.0 / cooldown
    uptime = min(1.0, duration / cooldown) if fervor_on else 0.0
    echo = T['echoDamage'] / 100.0
    shadow = T['shadowDamageMultiplier'] / 100.0
    dm = 1 + (T['damageMultiplier'] + (T['maxHPDamageMultiplier'] if full else 0)) / 100.0

    def damage(fervors):
        """Player.Damage() with `fervors` active fervor timers (0 or 1)."""
        weight = max(0.0, T['weight'])
        base = P['baseDamage'] + T['baseDamage'] + round(weight / 10.0 * T['weightDamage'])
        if T['baseDamagePerArmor'] > 0:
            base += round(vit['armor'] / T['baseDamagePerArmor'])
        return max(1, round(base * dm + gold_k * T['goldToDamage'] + holy_dmg * fervors))

    def shots(fervors):
        """Main-gun shots per second: 1 / ReloadTime() with `fervors` active fervor timers."""
        weight = max(0.0, T['weight'])
        divider = 1 + (weight + T['holyWeight'] * fervors) / 100.0
        mult = 1 + (T['fireRate'] + gold_k * T['goldToFireRate'] + T['holyFervorReloadSpeedMultiplier'] * fervors
                    + (T['maxHPFireRateMultiplier'] if full else 0)) / 100.0
        return mult * (1 + T['fireRateMultiplier'] / 100.0) / divider / P['baseReloadTime']

    lanes = COLLAPSE_LANES_LESS if T['holyCollapseLessReduction'] > 0 else COLLAPSE_LANES
    parts = dict.fromkeys(PARTS, 0.0)
    parts['bash'] = round(T['holyBashAmount']) * vit['armor'] * BASH_ARMOR * casts * (1 + shadow)
    if T['holyBulletDamage'] > 0:
        parts['bullet'] = round(holy_dmg + T['holyBulletDamage'] * dm) * casts
    parts['collapse'] = (round(T['holyCollapseDamageMultiplier'] / 100.0 * vit['hp'] * dm) * sum(lanes) / len(lanes)
                         * casts)
    parts['hammer'] = hammer_dmg * dm * uptime * (1 + shadow)          # one hit a second while fervor is on
    if fervor_on:
        # lasers replace the gun's bullets in fervor: each strike is Damage() + T(holyLaser), the bullet was Damage()
        parts['laser'] = T['holyLaser'] * shots(1) * uptime * (1 + shadow)
        parts['fervor'] = max(0.0, damage(1) * shots(1) - damage(0) * shots(0)) * uptime
    parts = {k: v * (1 + echo) for k, v in parts.items()}
    return dict(total=sum(parts.values()), parts=parts, cooldown=cooldown, uptime=uptime, casts=casts, echo=echo,
                shadow=shadow)


def held(cat, ids, ctx, dps=None):
    """The words of the holy effects you have (parts above 0), in PART_WORDS order: ['Bash', 'Laser']."""
    parts = (dps or holy_dps(cat, ids, ctx))['parts']
    return [PART_WORDS[k] for k in PARTS if parts[k] > HELPS]


def nothing_for(words):
    """'Nothing for Holy' with no holy effect, else 'Nothing for Bash, Laser' (two at most)."""
    return 'Nothing for ' + (', '.join(words[:2]) if words else 'Holy')


def gain(cat, ids, ctx, option):
    """What taking `option` adds to your holy damage per second: dict(id, name, kind, value, pct, before, after,
    grows, why, short). value = after - before; pct = value / before (None with no holy damage yet); grows = the words
    of the holy effects you already have that get bigger. short / why are the few words shown on the overlay and
    written to the log: 'Starts Holy', '+45% holy' (why adds what grows: '+45% holy: Bash'), 'Nothing for Bash'."""
    iid = C.norm_id(option)
    kind = C.item_kind(cat, iid)
    name = C.title(cat.name(iid)) if kind else iid
    base = holy_dps(cat, ids, ctx)
    row = dict(id=iid, name=name, kind=kind, value=0.0, pct=None, before=base['total'], after=base['total'],
               grows=[], why='not in the catalog', short='')
    if kind is None:
        return row
    after = holy_dps(cat, list(ids or ()) + [iid], ctx)
    value = after['total'] - base['total']
    grows = [PART_WORDS[k] for k in PARTS if base['parts'][k] > HELPS and after['parts'][k] > base['parts'][k] + HELPS]
    pct = value / base['total'] if base['total'] > HELPS else None
    if value > HELPS:
        short = 'Starts Holy' if pct is None else '+%d%% holy' % round(pct * 100)
        why = short + (': ' + ', '.join(grows) if grows and pct is not None else '')
    else:
        short = why = nothing_for(held(cat, ids, ctx, base))
    row.update(value=value, pct=pct, after=after['total'], grows=grows, why=why, short=short)
    return row


def describe(cat, ids, ctx):
    """The info panel's heading: dict(state 'holy' | 'none', name 'Holy' | 'No Holy', words, total)."""
    d = holy_dps(cat, ids, ctx)
    words = held(cat, ids, ctx, d)
    return dict(state='holy' if words else 'none', name='Holy' if words else 'No Holy', words=words, total=d['total'])
