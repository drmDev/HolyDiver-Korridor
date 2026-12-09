"""The Holy calculator: holy damage per second of what you hold in an average level fight, from the game's own
formulas (docs/FORMULAS.md, Holy section, read from GameAssembly.dll) and the crowds measured by the crowd sampler
(CROWD, per stage). Every piece of advice is what an option adds to it (`gain`). Base numbers come from PlayerSettings
(cat.settings), bonuses from catalog.totals.

Crowd model (the default; ctx 'single' gives the old single-target number, logged beside it for comparison):
  each hit lands on the enemies it reaches at the stage (CROWD), capped softly at their HP (no credit for overkill;
  HP spread around the stage's mean, see _crowd_parts.land); Bash: the enemies within 15 in the lanes its width reaches (BASH_LANES, all 6 nearly with the Bash Gem);
  Bullet: 1 + its pierce in your lane; Collapse: every enemy in each lane (no range check in
  OpponentsManager.HolyCollapseDamage), x the lane's falloff; Cleanse: the enemies within HolyHammerSize();
  Laser: your lane within 30; the gun in fervor: 1 + pierce in your lane. Lightning chains every non-shadow hit to
  that many more enemies (up to the enemies ahead within 30). Bloodlust stacks from the measured deaths near you.
  Fire and Plague: every holy hit (Bash, Collapse, Cleanse), laser strike and gun bullet adds a stack of 6 ticks to
  each enemy it hits (OpponentBehavior.HandleNonBulletDamage / HandleBulletDamage); counted as the extra damage those
  ticks land on the same enemies under the same soft cap (parts 'fire', 'plague'). In fervor only the stacks beyond
  those the gun leaves outside it count: the laser's whole lane, or the faster bullets.
  The boss fight is left out: it is a small part of a run.

Two kinds of holy effect share one cooldown (Player.StartHoly fires them all):
  per activation (Bash, Bullet, Collapse): casts = 1 / HolyCooldown()
  while fervor is on (Cleanse, Laser, what fervor adds to the gun): uptime = min(1, duration / cooldown)
Echo repeats every hit (x (1 + echo)); the shadow repeats Bash, Cleanse and Laser hits (x (1 + shadow)).

Left out on purpose:
  - the boss fight's cooldown halving (bossBonusHolyCooldownReduction): it speeds up every effect alike;
  - Epiphany's cooldown division; its +4000 Cleanse damage per level counts only when ctx gives 'epiphany';
  - temporary buffs, bloodlust stacks, holy charges (no item gives holyCharges);
  - Cleanse's manager on/off flag (HolyHammerManager, assumed on);
  - single target only (ctx 'single'): Cleanse's radius, the laser beam's line, Bullet's pierce;
  - portal shots, Bloodshots' cannons (bloodlust only), and side cannons outside fervor (the gun is not holy);
    in fervor every side cannon's bullet, or its laser in a laser fervor, counts (side_angles: an angled beam
    reaches your lane's count over the length it stays on the track);
  - Focus on holy hits (the game only reaches it on a hit that already killed): it counts on gun bullets only;
  - Fire and Plague from lightning bounces, echo and shadow hits (1 to 3 ticks), Plague's spread (PlagueRange 2.5)
    and the Fire Gem's early burst; none of them in the single-target number.
Burst counts in the gun's bullets per second (the burst delay adds to the reload: PlayerWeapon.FireUpdate)."""
import math
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog as C  # noqa: E402

DEFAULTS = dict(baseHolyCooldown=14.0, baseHolyDuration=3.0, baseDamage=6, baseReloadTime=0.2, baseHP=600,
                baseHPPerMark=10, baseRegen=12.0, baseBurstDelay=0.066)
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
               'healthMultiplier', 'hpPerMark', 'burst', 'focus', 'pierce', 'holyBulletPierce', 'widerHolyBash',
               'holyHammerSize', 'lightning', 'lightingBouncesDamageMultiplierBonus', 'bloodlustReloadSpeedMultiplier',
               'bloodlustDuration', 'bloodlustMaxStacks', 'bloodlustRegenMultiplier', 'bloodlustSideCannonsPairBonus',
               'bloodbat', 'bloodbileDamage', 'holyHammerSizeIsBloodlustSize', 'priestsGive2Gems_Holy',
               'priestsGive2Gems_Armor',
               'priestsGive2Gems_Damage', 'priestsGive2Gems_Regen', 'priestsGive2Gems_Reload', 'fire', 'plague',
               'sideCannonsPairAmount', 'holySideCannonsPairBonus', 'sideCannonsSpread', 'scarDamage',
               'scarDamageMultiplier', 'scarActivationMultiplier')

# 'hammer' is Holy Cleanse: the game's code calls it holy hammer (rune_holyhammer, holyHammer); the words use its
# in-game name
PARTS = ('bash', 'bullet', 'collapse', 'hammer', 'laser', 'fervor', 'fire', 'plague', 'scar')
PART_WORDS = {'bash': 'Bash', 'bullet': 'Bullet', 'collapse': 'Collapse', 'hammer': 'Cleanse', 'laser': 'Laser',
              'fervor': 'Fervor', 'fire': 'Fire', 'plague': 'Plague', 'scar': 'Scar'}
HELPS = 1e-9                           # an option helps when it adds more than this (holy damage per second)

# Level combat per stage (0..5), measured by the crowd sampler (`run_report --crowd`), the mean of two full runs
# (2026-12-08; the second build killed faster, so its crowds were thinner and its deaths near you more frequent):
# ahead15 / ahead30 = enemies ahead within 15 / 30 on every lane, lane30 = in your lane (+-0.6) within 30,
# near4/5/6 = within that distance of you, hp = their mean HP, deaths = deaths within 3.2 of you per second
# (stage 0: the second run only). Deaths count enemies that walked past and despawned too: an upper bound.
# supply = the max HP of the enemies arriving per game second (the sampler's flow; run 3 of 2026-12-08, its wall-time
# segments re-timed by the logged game speed, x1.1 to x2.6), averaged with run 1 of 2026-12-09 (a Descend run: the
# level, not only the stage, sets what arrives: stage 5 was 6000 / 14910): no build deals more than the stage sends.
CROWD = (
    dict(ahead15=19.09, ahead30=44.94, lane30=7.03, near4=3.17, near5=5.03, near6=7.14, hp=98.0, deaths=2.65,
         supply=358.0),
    dict(ahead15=14.63, ahead30=35.73, lane30=5.87, near4=2.13, near5=3.38, near6=4.77, hp=292.0, deaths=1.87,
         supply=918.0),
    dict(ahead15=11.59, ahead30=30.62, lane30=4.96, near4=1.35, near5=2.29, near6=3.26, hp=554.0, deaths=1.44,
         supply=1508.0),
    dict(ahead15=15.61, ahead30=40.18, lane30=6.21, near4=0.96, near5=1.85, near6=3.09, hp=1084.0, deaths=1.73,
         supply=6470.0),
    dict(ahead15=8.39, ahead30=25.13, lane30=4.05, near4=0.56, near5=0.99, near6=1.44, hp=2046.0, deaths=1.15,
         supply=10455.0),
    dict(ahead15=9.48, ahead30=31.28, lane30=4.44, near4=0.88, near5=1.43, near6=2.12, hp=5436.0, deaths=1.65,
         supply=33790.0),
)
STAGES = len(CROWD)                    # LevelSettings.levels: 6 stages in a run
LANES = 6
# PlayerEffects.SingleHolyBash hits an enemy when |dx| < holyBashWidth (1.2, x3 with WiderHolyBash) + its size x
# SpawnSlotSize (7.5 / 6 = 1.25) / 2. With the lanes 1.25 apart that is your lane and one each side (2 at a wall),
# 16 lanes over the 6 places you can stand; wider: 3 each side, 30 over 6. As a share of the enemies ahead.
BASH_LANES = 16.0 / 36.0
BASH_LANES_WIDE = 30.0 / 36.0
HOLY_BULLET_PIERCE = 3                 # Holy Bullet pierce = Pierce() + 3 + HolyBulletPierce()
# Player.HolyHammerSize() = 3.2 x (0.5 + 0.5 x T(holyHammerSize)): 3.2 with one Cleanse, 4.8 with two (a flag and
# a x3 on another manager are assumed off). PlayerEffects.HolyHammerUpdate hits an enemy within that distance of you
# (OpponentBehavior.InHolyHammerRange) and less than HolyHammerSize() + 3 ahead.
HAMMER_SIZE = 3.2
BLOODLUST_DURATION = 1.2               # Player.BloodlustDuration base
BLOODLUST_RANGE = 3.2                  # Player.BloodlustRange: baseBloodlustRange; HolyHammerSize() with Cleanse Gem
# OpponentBehavior.TryAddFire / TryAddPlague(n): a stack of n ticks, only while FireDamage() / PlagueDamage() > 0.
# n = 6 for holyBash (Bash, Collapse), holyHammer (Cleanse) and main-cannon laser hits (3 from side cannons).
# OpponentHealth.FireUpdate: every 0.4375 s each stack deals FireDamage() = T(fire) (+ modifiers not identified,
# taken as none) x DamageMultiplier(); PlagueUpdate: every 0.875 s, PlagueDamage() = T(plague) x DamageMultiplier().
DOT_TICKS = 6
SIDE_TICKS = 3                         # a side cannon's bullet or laser strike: a stack of 3 ticks
# Side cannons (PlayerWeapon.RefreshSideCannons): SideCannonsPairAmount() pairs = round(T(sideCannonsPairAmount)) +
# round(T(holySideCannonsPairBonus)) while holy is on (the Laser Gem); pair k is turned +-k x step, step =
# SideCannonSpread() / SIDE_STEP_DIV[pairs - 1], SideCannonSpread() = max(0, 66 + T(sideCannonsSpread)) degrees.
# A side bullet does round(Damage() x 0.5) (Player.SideCannonDamage); in a laser fervor every cannon strikes its own
# laser for the full Damage() + T(holyLaser) (PlayerLaser.Strike: fromSide changes only the stacks).
SIDE_SPREAD = 66.0
SIDE_STEP_DIV = (4.0, 6.0, 9.96, 14.24)
HALF_TRACK = 3.75                      # half the track's width (7.5 / 2): an angled beam leaves it this far across
LASER_LENGTH = 30                      # the laser beam's reach, assumed (crowd lane30 counts within 30)
FIRE_TICK = 0.4375
# Scar (OpponentBehavior.TryScar, docs/FORMULAS.md): each hit adds points to the enemy's counter while you hold Scar,
# and every SCAR_PROC x ScarActivationMultiplier() points it takes ScarDamage(). Points per hit: a holy Bash, Cleanse
# or Collapse hit 16, a gun bullet or laser strike 4, a side cannon's 2. The calculator counts what the holy hits and
# the fervor's extra bullets or strikes add (part 'scar'), and the scar on every bullet in `gun`; lightning, fire,
# plague, echo and shadow hits (1-2 points) are left out.
SCAR_PROC = 16
SCAR_HOLY, SCAR_SHOT, SCAR_SIDE = 16, 4, 2
PLAGUE_TICK = 0.875
BLOOD_EFFECTS = ('bloodlustReloadSpeedMultiplier', 'bloodlustRegenMultiplier', 'bloodlustSideCannonsPairBonus',
                 'bloodbat', 'bloodbileDamage')     # Player.HasBloodEffect: any starts the stacks
# Eye of Saint X (priestsGive2Gems_X): a priest of that gem type drops two gems (OpponentBehavior_Priest.DoubleGem).
# Priests of each type killed per stage, measured (every stage of one run and the last of another, 2026-12-08).
EYES = {'priestsGive2Gems_Holy': 'gem_holy', 'priestsGive2Gems_Armor': 'gem_armor',
        'priestsGive2Gems_Damage': 'gem_damage', 'priestsGive2Gems_Regen': 'gem_regen',
        'priestsGive2Gems_Reload': 'gem_reload'}
PRIESTS_PER_STAGE = {'gem_holy': 4.4, 'gem_armor': 4.4, 'gem_damage': 4.4, 'gem_regen': 4.4, 'gem_reload': 4.0}


def crowd_at(ctx):
    """The CROWD row for ctx's stage (clamped to the measured stages); None for the single-target number."""
    if (ctx or {}).get('single'):
        return None
    st = (ctx or {}).get('stage') or 0
    return CROWD[max(0, min(STAGES - 1, int(st)))]


def supply_cap(potential, supply):
    """What a build delivers when it could deal `potential` per second but the stage sends `supply` HP per second:
    supply x (1 - e^(-potential / supply)). Close to potential while it is small, never past the supply."""
    if not supply or potential <= 0:
        return potential
    return supply * (1 - math.exp(-potential / supply))


def near(crowd, r):
    """Enemies within r of you: the measured near4/5/6, scaled by area outside them."""
    if r <= 4:
        return crowd['near4'] * (r / 4.0) ** 2
    if r <= 5:
        return crowd['near4'] + (crowd['near5'] - crowd['near4']) * (r - 4)
    if r <= 6:
        return crowd['near5'] + (crowd['near6'] - crowd['near5']) * (r - 5)
    return crowd['near6'] * (r / 6.0) ** 2


def hammer_size(T):
    """Player.HolyHammerSize(): Cleanse's radius."""
    return HAMMER_SIZE * (0.5 + 0.5 * T['holyHammerSize'])


def volley_hits(dmg, hp, reach, bullets, lane):
    """Enemies each of `bullets` bullets hits, fired one after another down your lane (a shot and its Burst repeats,
    0.066 / ReloadSpeed() s apart: no new enemy walks in): each hits the first `reach` living enemies of the `lane`
    there. A hit of dmg kills with p = 1 - e^(-dmg / hp) (HP spread exponentially, as in land); the dead leave room
    for the next bullet to hit those behind. A survivor's HP left is spread like a fresh enemy's (memoryless), so
    every hit lands the same hp x p and a list of hits is all the land cap needs."""
    p = 1 - math.exp(-dmg / hp) if hp > 0 else 1.0
    alive, out = max(0.0, lane), []
    for _ in range(bullets):
        n = min(reach, alive)
        out.append(n)
        alive -= n * p
    return out


def side_angles(T, pairs):
    """The side cannons' angles in degrees from straight ahead, each pair's both sides: [16.5, 16.5] for one pair."""
    if pairs <= 0:
        return []
    step = max(0.0, SIDE_SPREAD + T['sideCannonsSpread']) / SIDE_STEP_DIV[min(pairs, len(SIDE_STEP_DIV)) - 1]
    return [k * step for k in range(1, pairs + 1) for _ in (0, 1)]


def bloodlust_stacks(T, crowd):
    """Mean bloodlust stacks from the deaths near you: stacks last BloodlustDuration(), each death adds one up to
    the max (round(bloodlustMaxStacks) + 1, all refreshed at max). Mean = sum over k of P(at least k deaths in one
    duration), deaths Poisson. Deaths count within BloodlustRange(); with the Cleanse Gem that is Cleanse's radius,
    the deaths scaled by the enemies near you. 0 without a blood effect or a crowd."""
    if not crowd or not any(T[t] > 0 for t in BLOOD_EFFECTS):
        return 0.0
    lam = crowd['deaths'] * BLOODLUST_DURATION * max(0.0, 1 + T['bloodlustDuration'] / 100.0)
    if T['holyHammerSizeIsBloodlustSize'] > 0:
        lam *= near(crowd, hammer_size(T)) / near(crowd, BLOODLUST_RANGE)
    top = max(1, round(T['bloodlustMaxStacks']) + 1)
    term, below, out = math.exp(-lam), 0.0, 0.0
    for k in range(top):                       # P(N >= k+1) = 1 - P(N <= k)
        below += term
        out += max(0.0, 1 - below)
        term *= lam / (k + 1)
    return out


def eye_gems(cat, iid, ctx):
    """The gems an Eye of Saint X adds over the rest of the run: [gem id] x priests of its type per stage x the
    stages left (half the current one). [] for any other item."""
    T = C.totals(cat, [iid])
    for bonus, gem in EYES.items():
        if T[bonus] > 0 and gem in cat.items:
            left = max(0.0, STAGES - ((ctx or {}).get('stage') or 0) - 0.5)
            return [gem] * int(round(PRIESTS_PER_STAGE.get(gem, 0) * left))
    return []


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


def vitals(cat, ids, ctx):
    """catalog.vitals (max HP, armor, regen) with the base numbers filled in where cat.settings lacks them."""
    return C.vitals(types.SimpleNamespace(items=cat.items, settings=_settings(cat)), _known(cat, ids), ctx or {})


def holy_dps(cat, ids, ctx):
    """dict(total, parts={bash, bullet, collapse, hammer, laser, fervor}, cooldown, uptime, casts, echo, shadow, gun):
    single-target holy damage per second of `ids`. Each part already carries its shadow and echo factors, so the
    total is the sum of the parts. gun = the main gun's damage per second outside fervor (Damage() x shots per
    second), for advice.fallback when nothing helps Holy. bullet = dict(hit, reach): what each bullet of a Holy
    Bullet shot adds and how many enemies it pierces to (the panel's evaluator view). shots = dict(on, off): the main
    gun's bullets per second in fervor and outside it."""
    ctx = ctx or {}
    ids = _known(cat, ids)
    P = _settings(cat)
    T = C.totals(cat, ids)
    gold_k = (ctx.get('gold', 0) or 0) / 1000.0
    vit = vitals(cat, ids, ctx)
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
    # Player.ScarDamage / ScarActivationMultiplier: what one scar point is worth on average (the counter carries over)
    scar_hit = round(T['scarDamage'] * (1 + T['scarDamageMultiplier'] / 100.0) * dm) if T['scarDamage'] > 0 else 0
    scar_point = scar_hit / (SCAR_PROC * (1 + T['scarActivationMultiplier'] / 100.0))

    def damage(fervors):
        """Player.Damage() with `fervors` active fervor timers (0 or 1)."""
        weight = max(0.0, T['weight'])
        base = P['baseDamage'] + T['baseDamage'] + round(weight / 10.0 * T['weightDamage'])
        if T['baseDamagePerArmor'] > 0:
            base += round(vit['armor'] / T['baseDamagePerArmor'])
        return max(1, round(base * dm + gold_k * T['goldToDamage'] + holy_dmg * fervors))

    burst = max(0, round(T['burst']))                                  # Player.Burst
    focus = round(T['focus'] * dm) if T['focus'] > 0 else 0           # Player.FocusDamage, per bullet on the front enemy

    crowd = crowd_at(ctx)
    # Lightning chains every hit, the gun's bullets too (docs/RUNES.md): in a crowd each bounce adds a hit at
    # x chain_mult per bounce; the single-target number stays plain
    chain = 1.0
    if crowd and T['lightning'] >= 1:
        mult = 1 + T['lightingBouncesDamageMultiplierBonus'] / 100.0
        chain += sum(mult ** k for k in range(1, int(T['lightning']) + 1))
    stacks = bloodlust_stacks(T, crowd)                                # 0 for the single-target number

    def shots(fervors):
        """Main-gun bullets per second with `fervors` active fervor timers: each cycle is one shot plus Burst()
        repeats, ReloadTime() + Burst() x BurstDelay() long (both are base / ReloadSpeed()). The mean bloodlust
        stacks add T(bloodlustReloadSpeedMultiplier) each to the additive sum, beside Holy Fervor's
        (Player.ReloadSpeedMultiplier)."""
        weight = max(0.0, T['weight'])
        divider = 1 + (weight + T['holyWeight'] * fervors) / 100.0
        mult = 1 + (T['fireRate'] + gold_k * T['goldToFireRate'] + T['holyFervorReloadSpeedMultiplier'] * fervors
                    + T['bloodlustReloadSpeedMultiplier'] * stacks
                    + (T['maxHPFireRateMultiplier'] if full else 0)) / 100.0
        speed = mult * (1 + T['fireRateMultiplier'] / 100.0) / divider
        return speed * (1 + burst) / (P['baseReloadTime'] + P['baseBurstDelay'] * burst)

    lanes = COLLAPSE_LANES_LESS if T['holyCollapseLessReduction'] > 0 else COLLAPSE_LANES
    # Holy Bullet's numbers for the panel's evaluator view: what each bullet of the flagged shot adds, how many
    # enemies one bullet reaches (Pierce() + 3 + HolyBulletPierce())
    bullet = dict(hit=round(holy_dmg + T['holyBulletDamage'] * dm) if T['holyBulletDamage'] > 0 else 0,
                  reach=1 + max(0.0, T['pierce']) + HOLY_BULLET_PIERCE + T['holyBulletPierce'])
    if crowd:
        parts = _crowd_parts(T, P, crowd, vit, dm, holy_dmg, hammer_dmg, fervor_on, casts, uptime, echo, shadow,
                             burst, focus, damage, shots, lanes, scar_point)
        raw, potential = parts, sum(parts.values())
        total = supply_cap(potential, crowd.get('supply'))         # the stage's HP runs out: every part scaled alike
        if potential > 0:
            parts = {k: v * total / potential for k, v in raw.items()}
        return dict(total=total, potential=potential, parts=parts, raw_parts=raw, cooldown=cooldown, uptime=uptime, casts=casts,
                    echo=echo, shadow=shadow, gun=(damage(0) + focus + SCAR_SHOT * scar_point) * shots(0) * chain,
                    crowd=crowd, stacks=stacks,
                    bullet=bullet, shots=dict(on=shots(1), off=shots(0)))
    parts = dict.fromkeys(PARTS, 0.0)
    parts['bash'] = round(T['holyBashAmount']) * vit['armor'] * BASH_ARMOR * casts * (1 + shadow)
    if T['holyBulletDamage'] > 0:
        # SpendHolyBullet flags the next shot: every bullet (or laser strike) of it, burst repeats included, adds
        # HolyBulletDamage() on top of its own damage; the shadow's copies add x ShadowDamageMultiplier
        parts['bullet'] = round(holy_dmg + T['holyBulletDamage'] * dm) * (1 + burst) * casts * (1 + shadow)
    parts['collapse'] = (round(T['holyCollapseDamageMultiplier'] / 100.0 * vit['hp'] * dm) * sum(lanes) / len(lanes)
                         * casts)
    parts['hammer'] = hammer_dmg * dm * uptime * (1 + shadow)          # one hit a second while fervor is on
    if fervor_on:
        # lasers replace the gun's bullets in fervor: each strike is Damage() + T(holyLaser), the bullet was Damage()
        # plus Focus; a laser strike gets no Focus (OpponentBehavior.HandleLaserDamage)
        laser_on = T['holyLaser'] > 0
        parts['laser'] = T['holyLaser'] * shots(1) * uptime * (1 + shadow)
        parts['fervor'] = max(0.0, (damage(1) + (0 if laser_on else focus)) * shots(1)
                              - (damage(0) + focus) * shots(0)) * uptime
    if scar_point > 0:                       # holy hits per second x 16 points, the fervor's extra shots x 4
        holy_hits = (round(T['holyBashAmount']) * casts + (casts if T['holyCollapseDamageMultiplier'] > 0 else 0)
                     + (uptime if hammer_dmg > 0 else 0))
        extra_shots = max(0.0, shots(1) - shots(0)) * uptime if fervor_on else 0.0
        parts['scar'] = scar_point * (SCAR_HOLY * holy_hits + SCAR_SHOT * extra_shots)
    parts = {k: v * (1 + echo) for k, v in parts.items()}
    return dict(total=sum(parts.values()), parts=parts, raw_parts=parts, cooldown=cooldown, uptime=uptime, casts=casts, echo=echo,
                shadow=shadow, gun=(damage(0) + focus + SCAR_SHOT * scar_point) * shots(0), bullet=bullet,
                shots=dict(on=shots(1), off=shots(0)))


def _crowd_parts(T, P, crowd, vit, dm, holy_dmg, hammer_dmg, fervor_on, casts, uptime, echo, shadow, burst, focus,
                 damage, shots, lanes, scar_point=0.0):
    """The parts in an average level fight at crowd's stage (see the module doc). Each part includes its echo and
    shadow; every hit is capped softly at the enemies' HP (land). scar_point: what one scar point is worth (0 without
    Scar)."""
    hp = crowd['hp']
    bounces = max(0, int(T['lightning']))
    chain_mult = 1 + T['lightingBouncesDamageMultiplierBonus'] / 100.0

    def land(dmg, n):
        """dmg (its echo included) landed on each of n enemies, capped at their HP: what one enemy takes from one
        event (a cast's every Bash hit, a second of Cleanse) counts once, so damage past the kill adds nothing.
        Enemy HP varies a lot around the mean (an imp, a troll), so the cap is soft: the expected min(dmg, HP) with
        HP spread exponentially around the mean, hp x (1 - e^(-dmg / hp))."""
        if dmg <= 0 or n <= 0:
            return 0.0
        return hp * (1 - math.exp(-dmg * (1 + echo) / hp)) * n

    def strike(dmg, n, own=1.0):
        """One event of dmg per enemy on n enemies (x own on them: the shadow's copies land there too) plus its
        lightning: each bounce reaches n more enemies (as many as are left ahead within 30) at x chain_mult per
        bounce. Shadow hits do not chain (OpponentsManager.ChainLightning skips type 17)."""
        out, room = land(dmg * own, n), crowd['ahead30'] - n
        for k in range(1, bounces + 1):
            m = max(0.0, min(n, room))
            room -= m
            out += land(dmg * chain_mult ** k, m)
        return out

    def with_shadow(dmg, n):
        return strike(dmg, n, 1 + shadow)

    fire_hit = DOT_TICKS * T['fire'] * dm if T['fire'] > 0 else 0.0          # one stack's damage
    plague_hit = DOT_TICKS * T['plague'] * dm if T['plague'] > 0 else 0.0
    dot = dict(fire=0.0, plague=0.0)

    def dot_of(direct, n, rate, ticks=DOT_TICKS):
        """rate x what the stacks (of `ticks` ticks) of one hit of `direct` on n enemies land on top of the hit,
        under the same soft cap (fire and plague together)."""
        both = (fire_hit + plague_hit) * ticks / DOT_TICKS
        if both <= 0 or n <= 0 or rate <= 0:
            return 0.0
        return (land(direct + both, n) - land(direct, n)) * rate

    scar = [0.0]

    def scar_of(direct, n, rate, points):
        """rate x what `points` scar points per hit of `direct` on n enemies add on top of the hit (soft cap)."""
        if scar_point <= 0 or n <= 0 or rate <= 0:
            return 0.0
        return (land(direct + points * scar_point, n) - land(direct, n)) * rate

    def stacks(extra):
        """Credit `extra` (from dot_of) to fire and plague, split by their damage."""
        both = fire_hit + plague_hit
        if both > 0 and extra > 0:
            dot['fire'] += extra * fire_hit / both
            dot['plague'] += extra * plague_hit / both

    lane = crowd['lane30']
    pierce = max(0.0, T['pierce'])
    shot_n = min(1 + pierce, lane)                                   # a gun bullet: the front enemy + its pierce
    parts = dict.fromkeys(PARTS, 0.0)
    bash_n = crowd['ahead15'] * (BASH_LANES_WIDE if T['widerHolyBash'] > 0 else BASH_LANES)
    bash = round(T['holyBashAmount']) * vit['armor'] * BASH_ARMOR
    parts['bash'] = casts * with_shadow(bash, bash_n)
    if round(T['holyBashAmount']) > 0:
        stacks(dot_of(bash * (1 + shadow), bash_n, casts * round(T['holyBashAmount'])))
        scar[0] += scar_of(bash * (1 + shadow), bash_n, casts * round(T['holyBashAmount']), SCAR_HOLY)
    if T['holyBulletDamage'] > 0:
        extra = round(holy_dmg + T['holyBulletDamage'] * dm)
        # every bullet of the flagged shot (the shot and each Burst repeat) carries it, each its own hit: a repeat
        # reaches the enemies behind those the earlier bullets killed (volley_hits), not the dead again
        reach = 1 + pierce + HOLY_BULLET_PIERCE + T['holyBulletPierce']
        hits = volley_hits(extra * (1 + shadow) * (1 + echo), hp, reach, 1 + burst, lane)
        parts['bullet'] = casts * sum(with_shadow(extra, n) for n in hits)
    collapse = round(T['holyCollapseDamageMultiplier'] / 100.0 * vit['hp'] * dm)
    if collapse > 0:
        per_lane = crowd['ahead30'] / LANES
        parts['collapse'] = casts * 2 * sum(strike(collapse * m, per_lane) for m in lanes)   # both walls in
        for m in lanes:
            stacks(dot_of(collapse * m, per_lane, casts * 2))
            scar[0] += scar_of(collapse * m, per_lane, casts * 2, SCAR_HOLY)
    if hammer_dmg > 0:
        parts['hammer'] = uptime * with_shadow(hammer_dmg * dm, near(crowd, hammer_size(T)))
        stacks(dot_of(hammer_dmg * dm * (1 + shadow), near(crowd, hammer_size(T)), uptime))
        scar[0] += scar_of(hammer_dmg * dm * (1 + shadow), near(crowd, hammer_size(T)), uptime, SCAR_HOLY)
    if fervor_on:
        pairs_off = max(0, round(T['sideCannonsPairAmount']))
        pairs_on = pairs_off + max(0, round(T['holySideCannonsPairBonus']))     # the Laser Gem: while holy is on
        on, off = side_angles(T, pairs_on), side_angles(T, pairs_off)

        def beam_n(angle):
            """Enemies an angled beam reaches: your lane's count over the length it stays on the track."""
            s = math.sin(math.radians(angle))
            return lane * (min(LASER_LENGTH, HALF_TRACK / s) / LASER_LENGTH if s > 1e-6 else 1.0)

        def volley(fervors, angles):
            """One shot's bullets: the main one (its Focus on the front enemy) and each side cannon's half bullet,
            as many enemies as it pierces along its line; and their stacks (6 ticks, 3 from the sides)."""
            d, side = damage(fervors) + focus, round(damage(fervors) * 0.5)
            hit = with_shadow(d, shot_n) + sum(with_shadow(side, min(1 + pierce, beam_n(a))) for a in angles)
            return hit, (d * (1 + shadow), shot_n), [(side * (1 + shadow), min(1 + pierce, beam_n(a))) for a in angles]

        b_on, main_on, sides_on = volley(1, on)
        b_off, main_off, sides_off = volley(0, off)
        bullets_on, bullets_off = shots(1) * b_on, shots(0) * b_off

        def volley_dot(main, sides, rate):
            return dot_of(*main, rate) + sum(dot_of(d, n, rate, SIDE_TICKS) for d, n in sides)

        def volley_scar(main, sides, rate):
            return scar_of(*main, rate, SCAR_SHOT) + sum(scar_of(d, n, rate, SCAR_SIDE) for d, n in sides)
        scar_off = volley_scar(main_off, sides_off, shots(0) * uptime)   # the bullets fervor replaces had their scar

        # gun bullets leave stacks too (HandleBulletDamage), so what holy adds is the stacks of the strikes or the
        # faster fervor bullets over those of the bullets they replace
        gun_off = volley_dot(main_off, sides_off, shots(0) * uptime)
        if T['holyLaser'] > 0:                   # lasers replace the bullets: every cannon's beam, no Focus
            beam_hit = damage(1) + T['holyLaser']
            lasers_on = shots(1) * (with_shadow(beam_hit, lane) + sum(with_shadow(beam_hit, beam_n(a)) for a in on))
            parts['laser'] = max(0.0, lasers_on - bullets_on) * uptime
            stacks(volley_dot((beam_hit * (1 + shadow), lane), [(beam_hit * (1 + shadow), beam_n(a)) for a in on],
                              shots(1) * uptime) - gun_off)
            scar[0] += max(0.0, volley_scar((beam_hit * (1 + shadow), lane),
                                            [(beam_hit * (1 + shadow), beam_n(a)) for a in on], shots(1) * uptime)
                           - scar_off)
        else:
            stacks(volley_dot(main_on, sides_on, shots(1) * uptime) - gun_off)
            scar[0] += max(0.0, volley_scar(main_on, sides_on, shots(1) * uptime) - scar_off)
        parts['fervor'] = max(0.0, bullets_on - bullets_off) * uptime
    parts.update(dot)
    parts['scar'] = scar[0]
    return parts


def pct_words(pct):
    """'+12% holy'; a gain under half a percent says '+<1% holy', never '+0%' (it does help, a little)."""
    return '+<1% holy' if round(pct * 100) < 1 else '+%d%% holy' % round(pct * 100)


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
    written to the log: 'Starts Holy', '+45% holy' (why adds what grows: '+45% holy: Bash'), 'Nothing for Bash',
    'Hurts Laser' (a loss)."""
    iid = C.norm_id(option)
    kind = C.item_kind(cat, iid)
    name = C.title(cat.name(iid)) if kind else iid
    base = holy_dps(cat, ids, ctx)
    row = dict(id=iid, name=name, kind=kind, value=0.0, pct=None, before=base['total'], after=base['total'],
               grows=[], why='not in the catalog', short='')
    if kind is None:
        return row
    after = holy_dps(cat, list(ids or ()) + [iid] + eye_gems(cat, iid, ctx), ctx)
    value = after['total'] - base['total']
    if not (ctx or {}).get('single'):            # the old single-target value, for the log only
        row['single'] = gain(cat, ids, dict(ctx or {}, single=True), option)['value']
    # which parts it grows or shrinks, before the supply cap (the cap scales every part alike, so a laser boost would
    # read as a loss for Bash)
    b_raw, a_raw = base['raw_parts'], after['raw_parts']
    grows = [PART_WORDS[k] for k in PARTS if b_raw[k] > HELPS and a_raw[k] > b_raw[k] + HELPS]
    pct = value / base['total'] if base['total'] > HELPS else None
    if value > HELPS:
        short = 'Starts Holy' if pct is None else pct_words(pct)
        why = short + (': ' + ', '.join(grows) if grows and pct is not None else '')
    elif value < -HELPS:                         # it costs holy damage (weight slows the gun, so the laser): say where
        shrinks = [PART_WORDS[k] for k in PARTS if a_raw[k] < b_raw[k] - HELPS]
        short = why = 'Hurts ' + (', '.join(shrinks[:2]) or 'Holy')
    else:
        short = why = nothing_for(held(cat, ids, ctx, base))
    row.update(value=value, pct=pct, after=after['total'], grows=grows, why=why, short=short)
    return row


def describe(cat, ids, ctx):
    """The info panel's heading: dict(state 'holy' | 'none', name 'Holy' | 'No Holy', words, total)."""
    d = holy_dps(cat, ids, ctx)
    words = held(cat, ids, ctx, d)
    return dict(state='holy' if words else 'none', name='Holy' if words else 'No Holy', words=words, total=d['total'])
