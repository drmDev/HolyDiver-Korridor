"""The Holy calculator: holy damage per second of what you hold in an average level fight, from the game's own
formulas (docs/FORMULAS.md, Holy section, read from GameAssembly.dll) and the crowds measured by the crowd sampler
(CROWD, per stage). Every piece of advice is what an option adds to it (`gain`). Base numbers come from PlayerSettings
(cat.settings), bonuses from catalog.totals.

Crowd model (the default; ctx 'single' gives the old single-target number, logged beside it for comparison):
  each hit lands on the enemies it reaches at the stage (CROWD), capped softly at their HP (no credit for overkill;
  HP spread around the stage's mean, see _crowd_parts.land); Bash: the enemies within 15 in the lanes its width reaches (BASH_LANES, all 6 nearly with the Bash Gem);
  Bullet: its lives (Pierce() + 3 + HolyBulletPierce()) in your lane up to the bullet bound (47 ahead, bound_reach); Collapse: every enemy in each
  lane up to that bound (OpponentsManager.HolyCollapseDamage hits validOpponentsForBullets, no other range check), x
  the lane's falloff; Cleanse: the enemies within HolyHammerSize(); Laser: your lane within 30; the gun in fervor:
  1 + pierce in your lane up to the bullet bound. Lightning chains every non-shadow hit to
  that many more enemies (up to the enemies ahead within 30). Bloodlust stacks from the measured deaths near you.
  Fire and Plague: every holy hit (Bash, Collapse, Cleanse), laser strike and gun bullet adds a stack of 6 ticks to
  each enemy it hits, each of its lightning bounces a stack of 3 (OpponentBehavior.HandleNonBulletDamage /
  HandleBulletDamage); counted as the extra damage those ticks land on the same enemies under the same soft cap (parts 'fire', 'plague'). In fervor only the stacks beyond
  those the gun leaves outside it count: the laser's whole lane, or the faster bullets.
  The boss fight is left out: it is a small part of a run.

Two kinds of holy effect share one cooldown (Player.StartHoly fires them all):
  per activation (Bash, Bullet, Collapse): casts = 1 / HolyCooldown()
  while fervor is on (Cleanse, Laser, what fervor adds to the gun): uptime = min(1, duration / cooldown)
Echo repeats every hit (x (1 + echo)); the shadow repeats Bash, Cleanse and Laser hits (x (1 + shadow)).

Left out on purpose:
  - the boss fight's bonuses unless ctx gives 'boss' (BOSS_COOLDOWN, BOSS_FIRE_RATE below); the fire and plague
    tick speed (2x in a boss fight) moves when a stack ticks, not how much it deals in all;
  - Epiphany's cooldown division; its +4000 Cleanse damage per level counts only when ctx gives 'epiphany';
  - temporary buffs, bloodlust stacks, holy charges (no item gives holyCharges);
  - Cleanse's manager on/off flag (HolyHammerManager, assumed on);
  - single target only (ctx 'single'): Cleanse's radius, the laser beam's line, Bullet's pierce;
  - portal shots, Bloodshots' cannons (bloodlust only), and side cannons outside fervor (the gun is not holy; they
    count in the `gun` figure, one enemy per half bullet);
    in fervor every side cannon's bullet, or its laser in a laser fervor, counts (side_angles: an angled beam
    reaches your lane's count over the length it stays on the track);
  - Focus on holy hits (the game only reaches it on a hit that already killed): it counts on gun bullets only;
  - Fire and Plague from echo and shadow hits (1 tick), Plague's spread (PlagueRange 2.5) and the Fire Gem's early
    burst; none of them in the single-target number. The lightning bounces' stacks (3 ticks, BOLT_TICKS) count
    from 0.9162.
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
# The boss fight (MainManager.bossT > 0, docs/FORMULAS.md Holy and Fire rate): HolyCooldown x bossBonusHolyCooldownReduction
# 0.5 before its floors, ReloadSpeed x bossBonusFireRate 3.5 (the gun's shots and the laser's strikes). Only ctx
# 'boss' counts them: the advice never does (it leaves the boss out); boss.py asks for the boss model beside it.
BOSS_COOLDOWN = 0.5
BOSS_FIRE_RATE = 3.5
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
# the parts that are a holy source of their own (fire, plague and scar ride on their hits): the heading names the
# biggest ('Holy Laser')
SOURCE_PARTS = ('bash', 'bullet', 'collapse', 'hammer', 'laser', 'fervor')
HELPS = 1e-9                           # an option helps when it adds more than this (holy damage per second)

# Level combat per stage (0..5), measured by the crowd sampler (`run_report --crowd`), the mean of two full runs
# (2026-12-08; the second build killed faster, so its crowds were thinner and its deaths near you more frequent):
# ahead15 / ahead30 = enemies ahead within 15 / 30 on every lane, lane30 = in your lane (+-0.6) within 30,
# near4/5/6 = within that distance of you, hp = their mean HP, deaths = deaths within 3.2 of you per second (the
# mean of the two runs of 2026-12-08/09; the first table counted despawns too and was 3 to 15 times higher).
# supply = the max HP of the enemies arriving per game second (the sampler's flow; run 3 of 2026-12-08, its wall-time
# segments re-timed by the logged game speed, x1.1 to x2.6), averaged with run 1 of 2026-12-09 (a Descend run: the
# level, not only the stage, sets what arrives: stage 5 was 6000 / 14910): no build deals more than the stage sends.
# Supply by level and stage: enemies arrive at a rate the level sets (Inab 3.2 / 2.9 per s at stages 2 and 5, Toulouse
# 5.7 / 6.3 at stages 1 and 5) with the max HP the stage sets. supply = LEVEL_RATE[level] x ARRIVE_HP[stage]; an
# unknown level (Marseille, or a stage not reached yet) keeps the stage's mean CROWD supply. Two runs of 2026-12-08/09.
# 2026-12-11 refit to the 13 runs that reached stage 6 (run_report --pool, 'Supply by stage and level'): the level sets
# the arrival rate AND the enemy mix: a dense level sends lighter enemies (Marseille 6.0 / s at 0.68x the HP each,
# Cluny 3.2 / s at 1.32x). supply = LEVEL_RATE x ARRIVE_HP[stage] x LEVEL_HP; fitted as HP each = ARRIVE_HP[stage] x
# LEVEL_HP[level] (weighted by arrivals), LEVEL_HP averaging 1 over stages 1-5 and Sorbonne (stage 6 only) at 1. The
# old stage-only table put stage 2 Cluny at 65% of what arrived and Toulouse at 134%.
LEVEL_RATE = {0: 3.79, 1: 3.23, 2: 4.91, 3: 6.04, 4: 3.64, 5: 5.77}     # catalog.LEVELS order, enemies per game s
LEVEL_HP = {0: 1.033, 1: 1.32, 2: 0.948, 3: 0.675, 4: 0.888, 5: 1.0}  # the level's HP per enemy over the stage's
# ARRIVE_HP stages 3-5 refit 2026-12-10 to the pooled HP per arriving enemy of the 7 runs that reached stage 6
# (run_report --pool: 594, 1484, 2628; were 752, 1755, 2219, which put stage 4 at 112% of what arrived in run 16).
ARRIVE_HP = (101.0, 294.0, 688.0, 1273.0, 2290.0, 5033.0)      # max HP per arriving enemy, by stage (x LEVEL_HP)
BLOODLUST_SEEN = 0.15                  # bloodlust was on at most this share of the time with it held (10-15%, three
                                       # stages of two runs), well under what the deaths near you predict: the mean
                                       # stacks are capped softly at it (bloodlust_stacks)
CROWD = (
    dict(ahead15=19.09, ahead30=44.94, lane30=7.03, near4=3.17, near5=5.03, near6=7.14, hp=98.0, deaths=0.63,
         supply=358.0),
    dict(ahead15=14.63, ahead30=35.73, lane30=5.87, near4=2.13, near5=3.38, near6=4.77, hp=292.0, deaths=0.545,
         supply=918.0),
    dict(ahead15=11.59, ahead30=30.62, lane30=4.96, near4=1.35, near5=2.29, near6=3.26, hp=554.0, deaths=0.185,
         supply=1508.0),
    dict(ahead15=15.61, ahead30=40.18, lane30=6.21, near4=0.96, near5=1.85, near6=3.09, hp=1084.0, deaths=0.095,
         supply=6470.0),
    dict(ahead15=8.39, ahead30=25.13, lane30=4.05, near4=0.56, near5=0.99, near6=1.44, hp=2046.0, deaths=0.11,
         supply=10455.0),
    dict(ahead15=9.48, ahead30=31.28, lane30=4.44, near4=0.88, near5=1.43, near6=2.12, hp=5436.0, deaths=0.125,
         supply=33790.0),
)
# Holy Collapse and bullets reach past 30: OpponentsManager.HolyCollapseDamage hits validOpponentsForBullets, which
# RefreshLists fills with the active enemies at world z 2.1 .. PlayerSettings.bulletBound 50; the player stands at
# z 2.85 (read live 2026-12-10), so -0.75 .. 47.15 from you. The crowd counts ahead30 and past30 (further than 30
# ahead, to the spawn edge near 57): PAST30 = past30 / ahead30 by stage, pooled over the five runs that reached stage 6
# (2026-12-08..09); BOUND_SHARE = the share of past30 inside 47, measured by the crowd sampler (bound / past30) in
# two runs, eight stages, all 0.54 .. 0.65 (runs 13 and 15, 2026-12-10; two live looks had guessed 0.9). A crowd
# row's past30 = ahead30 x PAST30; bound_reach scales a 30-unit count to the bullet bound.
PAST30 = (1.36, 1.43, 2.36, 2.8, 3.25, 3.8)
BOUND_SHARE = 0.62
for _row, _r in zip(CROWD, PAST30):
    _row['past30'] = round(_row['ahead30'] * _r, 2)
# Tried and dropped 2026-12-11: Holy Collapse on the measured bound (the crowd sampler's 'bound', mean of 12 runs:
# 50, 43, 42, 36, 31, 39 by stage) in place of ahead30 x bound_reach (83, 67, 75, 110, 76, 105). Pooled (15 runs):
# Bash/Collapse burn 0.62 / 0.67 / 0.43 -> 0.94 / 0.92 / 0.68 at stages 4-6, but 1.27 / 1.25 -> 1.74 / 1.87 at
# stages 2-3; the Holy Collapse gain only +10% -> +13% (measured +38%); Holy Laser turned 'model high'. The count is
# not what keeps the Collapse gain low (docs/WATCH.md, 'Collapse and bullets reach the bullet bound').
STAGES = len(CROWD)                    # LevelSettings.levels: 6 stages in a run
LANES = 6
# PlayerEffects.SingleHolyBash hits an enemy when |dx| < holyBashWidth (1.2, x3 with WiderHolyBash) + its size x
# SpawnSlotSize (7.5 / 6 = 1.25) / 2. With the lanes 1.25 apart that is your lane and one each side (2 at a wall),
# 16 lanes over the 6 places you can stand; wider: 3 each side, 30 over 6. As a share of the enemies ahead.
BASH_LANES = 16.0 / 36.0
BASH_LANES_WIDE = 30.0 / 36.0
HOLY_BULLET_LIVES = 3                  # BulletBehavior.Setup: a bullet has Pierce() + 1 lives, the Holy Bullet 2 more
                                       # + HolyBulletPierce(): it hits Pierce() + 3 + HolyBulletPierce() imps
# A pierce life reaches fewer enemies than one: an enemy bigger than a plain imp costs a bullet two lives. Enemies of
# your lane per life spent (crowd lanebound / lane_cost) by stage, runs 18 and 25 (run 16 stage 6 only: 0.59); the
# Holy Bullet's reach is its lives x this (1 on one target).
LIFE_REACH = (0.74, 0.69, 0.60, 0.59, 0.58, 0.60)
for _row, _r in zip(CROWD, LIFE_REACH):
    _row['life'] = _r
# Player.HolyHammerSize() = 3.2 x (0.5 + 0.5 x T(holyHammerSize)): 3.2 with one Cleanse, 4.8 with two (a flag and
# a x3 on another manager are assumed off). PlayerEffects.HolyHammerUpdate hits an enemy within that distance of you
# (OpponentBehavior.InHolyHammerRange) and less than HolyHammerSize() + 3 ahead.
HAMMER_SIZE = 3.2
BLOODLUST_DURATION = 1.2               # Player.BloodlustDuration base
BLOODLUST_RANGE = 3.2                  # Player.BloodlustRange: baseBloodlustRange; HolyHammerSize() with Cleanse Gem
# OpponentBehavior.TryAddFire / TryAddPlague(n): a stack of n ticks, only while FireDamage() / PlagueDamage() > 0.
# n = 6 for holyBash (Bash, Collapse), holyHammer (Cleanse) and main-cannon laser hits (3 from side cannons).
# OpponentHealth.FireUpdate: every 0.4375 s each stack deals FireDamage() = T(fire) (+ a Brabançon Imp's short boost,
# none in a normal fight) x DamageMultiplier(); PlagueUpdate: every 0.875 s, PlagueDamage() = T(plague) x
# DamageMultiplier(). Both tick twice as fast with Epiphany on or in the boss fight (not counted).
DOT_TICKS = 6
SIDE_TICKS = 3                         # a side cannon's bullet or laser strike: a stack of 3 ticks
BOLT_TICKS = 3                         # a lightning bounce (DamageType lightning 4): TryAddFire(3), TryAddPlague(3)
# Side cannons (PlayerWeapon.RefreshSideCannons): SideCannonsPairAmount() pairs = round(T(sideCannonsPairAmount)) +
# round(T(holySideCannonsPairBonus)) while holy is on (the Laser Gem); pair k is turned +-k x step, step =
# SideCannonSpread() / SIDE_STEP_DIV[pairs - 1], SideCannonSpread() = max(0, 66 + T(sideCannonsSpread)) degrees.
# A side bullet does round(Damage() x 0.5) (Player.SideCannonDamage); in a laser fervor every cannon strikes its own
# laser for the full Damage() + T(holyLaser) (PlayerLaser.Strike: fromSide changes only the stacks).
SIDE_SPREAD = 66.0
SIDE_STEP_DIV = (4.0, 6.0, 9.96, 14.24)
HALF_TRACK = 3.75                      # half the track's width (7.5 / 2): an angled beam leaves it this far across
LASER_LENGTH = 30                      # the laser beam's reach, assumed (crowd lane30 counts within 30)
# Scar (OpponentBehavior.TryScar, docs/FORMULAS.md): each hit adds points to the enemy's counter while you hold Scar,
# and every SCAR_PROC x ScarActivationMultiplier() points it takes ScarDamage(). Points per hit: a holy Bash, Cleanse
# or Collapse hit 16, a gun bullet or laser strike 4, a side cannon's 2. The calculator counts what the holy hits and
# the fervor's extra bullets or strikes add (part 'scar'), and the scar on every bullet in `gun`; lightning, fire,
# plague, echo and shadow hits (1-2 points) are left out.
SCAR_PROC = 16
SCAR_HOLY, SCAR_SHOT, SCAR_SIDE = 16, 4, 2
BLOOD_EFFECTS = ('bloodlustReloadSpeedMultiplier', 'bloodlustRegenMultiplier', 'bloodlustSideCannonsPairBonus',
                 'bloodbat', 'bloodbileDamage')     # Player.HasBloodEffect: any starts the stacks
# Eye of Saint X (priestsGive2Gems_X): a priest of that gem type drops two gems (OpponentBehavior_Priest.DoubleGem).
# Priests of each type killed per stage, measured (every stage of one run and the last of another, 2026-12-08).
EYES = {'priestsGive2Gems_Holy': 'gem_holy', 'priestsGive2Gems_Armor': 'gem_armor',
        'priestsGive2Gems_Damage': 'gem_damage', 'priestsGive2Gems_Regen': 'gem_regen',
        'priestsGive2Gems_Reload': 'gem_reload'}
PRIESTS_PER_STAGE = {'gem_holy': 4.4, 'gem_armor': 4.4, 'gem_damage': 4.4, 'gem_regen': 4.4, 'gem_reload': 4.0}


# The single-target number (ctx single: the log's 'one target' column and the formula tests): the same model with one
# enemy, straight ahead in your lane, every hit reaching it, no HP cap (hp None), no chain room, no deaths near you
# (no bloodlust), no supply cap. Angled side cannons miss it.
SINGLE = dict(ahead15=1.0, ahead30=1.0, lane30=1.0, near4=1.0, near5=1.0, near6=1.0, hp=None, deaths=0.0,
              supply=None, one=True)


def context(stage=0, gold=0, marks=0, teeth=0, level=None, hp=None, permanent=(), epiphany=0, single=False,
            boss=False, target='holy'):
    """The run context (ctx) every holy, advice and catalog function reads, built in this one place:
      stage      the stage you are on, from 0 (the run lines show it from 1)
      gold, marks, teeth   the purses
      level      the level you are in: it sets how many enemies arrive (LEVEL_RATE) and how tough they are
                 (LEVEL_HP); None = the stage's mean
      hp         current HP: the [full HP] bonuses count only at max HP; None = unknown (counted as full)
      permanent  the runes kept past the boss ('rune_x-permanent'), which outlast the floor
      epiphany   Epiphany levels (its Cleanse damage counts only when given)
      single     True = the single-target number (SINGLE) instead of the crowd model
      boss       True = the boss fight's bonuses (BOSS_COOLDOWN, BOSS_FIRE_RATE); off for the advice
      target     the build the advice coaches (target.py): 'holy' or 'survival'; holy_dps ignores it
    holy_dps is cached per catalog on (ids, these fields)."""
    return dict(stage=stage or 0, gold=gold or 0, marks=marks or 0, teeth=teeth or 0, level=level, hp=hp,
                permanent=frozenset(permanent or ()), epiphany=epiphany or 0, single=bool(single),
                boss=bool(boss), target=target or 'holy')


def run_context(run, target='holy'):
    """(item ids, ctx) of the live run state (live.Live.state): the ids normalised, ctx from its purses, stage, level
    and HP, the runes kept past the boss read from their '-permanent' suffix; target: the build the advice coaches."""
    raw = [i for i in run.get('items') or [] if i]
    ctx = context(stage=run.get('stage'), gold=run.get('gold'), marks=run.get('marks'), teeth=run.get('teeth'),
                  level=run.get('level'), hp=run.get('hp') or None,      # 0 = not read: unknown, not 'dying'
                  permanent=(C.norm_id(i) for i in raw if i.endswith('-permanent')), target=target)
    return [C.norm_id(i) for i in raw], ctx


def crowd_at(ctx):
    """The CROWD row for ctx's stage (clamped to the measured stages); SINGLE for the single-target number."""
    if (ctx or {}).get('single'):
        return SINGLE
    st = max(0, min(STAGES - 1, int((ctx or {}).get('stage') or 0)))
    level = (ctx or {}).get('level')
    rate = LEVEL_RATE.get(level)
    if rate is None:
        return CROWD[st]
    hp = LEVEL_HP.get(level, 1.0)                    # the level's enemies: lighter or heavier than the stage's mean
    return dict(CROWD[st], supply=rate * ARRIVE_HP[st] * hp, hp=CROWD[st]['hp'] * hp)


def level_supply(stage, level):
    """The enemy max HP a known level sends per game second at `stage` (from 0): LEVEL_RATE x ARRIVE_HP x LEVEL_HP;
    None for a level without a rate."""
    rate = LEVEL_RATE.get(level)
    if rate is None or not 0 <= stage < STAGES:
        return None
    return rate * ARRIVE_HP[stage] * LEVEL_HP.get(level, 1.0)


def bound_reach(crowd):
    """How many times a count within 30 ahead the enemies within the bullet bound (47 ahead) are: 1 + BOUND_SHARE x
    past30 / ahead30; 1 with no past30 (one target, an old crowd row)."""
    ahead = crowd.get('ahead30') or 0
    return 1.0 + BOUND_SHARE * (crowd.get('past30') or 0) / ahead if ahead > 0 else 1.0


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
    p = 0.0 if hp is None else 1 - math.exp(-dmg / hp) if hp > 0 else 1.0     # no HP (one target): no kills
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


def beam_n(crowd, angle):
    """Enemies a line turned `angle` degrees reaches (a side laser, or a side bullet's path): your lane's count over the
    length it stays on the track; none of the one target straight ahead."""
    if crowd.get('one'):
        return 0.0
    s = math.sin(math.radians(angle))
    return crowd['lane30'] * (min(LASER_LENGTH, HALF_TRACK / s) / LASER_LENGTH if s > 1e-6 else 1.0)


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
    cap = BLOODLUST_SEEN * top                 # softly capped at what was seen in play (more range still adds)
    return cap * (1 - math.exp(-out / cap))


def eye_gems(cat, iid, ctx):
    """The gems an Eye of Saint X adds over the rest of the run: [gem id] x priests of its type per stage x the
    stages left (half the current one), counted from ctx 'eye_stage' when given (the stage you buy it on, while
    advice.run_gain prices it at the stages ahead), else ctx's stage. [] for any other item."""
    T = C.totals(cat, [iid])
    ctx = ctx or {}
    for bonus, gem in EYES.items():
        if T[bonus] > 0 and gem in cat.items:
            st = ctx.get('eye_stage', ctx.get('stage')) or 0
            left = max(0.0, STAGES - st - 0.5)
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


def ctx_key(ctx, gold_step=None):
    """What holy_dps reads from ctx besides the items and full HP, as a hashable key: every cache of advice built on
    it keys on this (holy_dps, advice's reroll pair cache, the overlay's memos), so none goes stale when one of them
    changes. gold_step: gold rounded down to that step (the gold bonuses grow per 1000 gold), for a memo that would
    otherwise re-plan at every coin."""
    ctx = ctx or {}
    gold = ctx.get('gold', 0) or 0
    if gold_step:
        gold = gold // gold_step * gold_step
    return (ctx.get('stage') or 0, gold, ctx.get('marks', 0) or 0, ctx.get('teeth', 0) or 0,
            ctx.get('epiphany', 0) or 0, bool(ctx.get('single')), bool(ctx.get('boss')), ctx.get('level'),
            ctx.get('target') or 'holy')


DPS_CACHE_MAX = 20000                   # holy_dps results kept per catalog (cleared when full)


def holy_dps(cat, ids, ctx):
    """_holy_dps, cached per catalog on everything it reads: the items (sorted), the stage, the level, gold, marks,
    teeth, epiphany, single, boss and whether you are at full HP. The advice asks the same few builds hundreds of
    times per decision (every option, every stage ahead). Each call gets its own copy of the top dict and the parts."""
    ctx = ctx or {}
    known = _known(cat, ids)
    hp = ctx.get('hp')
    full = hp is not None and hp >= vitals(cat, known, ctx)['hp']
    key = (tuple(sorted(known)), ctx_key(ctx), full, id(cat.items), len(cat.items))
    cache = getattr(cat, '_holy_dps_cache', None)
    if cache is None:
        cache = {}
        try:
            cat._holy_dps_cache = cache
        except AttributeError:               # a catalog that takes no attributes: no cache
            pass
    res = cache.get(key)
    if res is None:
        if len(cache) >= DPS_CACHE_MAX:
            cache.clear()
        res = cache[key] = _holy_dps(cat, known, ctx)
    return dict(res, parts=dict(res['parts']), raw_parts=dict(res['raw_parts']), bolts=dict(res['bolts']))


def _holy_dps(cat, ids, ctx):
    """dict(total, potential, parts={PARTS}, raw_parts, bolts, cooldown, uptime, casts, echo, shadow, gun, crowd, stacks,
    bullet, shots): holy damage per second of `ids` in ctx's fight (the crowd model, or one target with ctx single).
    raw_parts / potential are before the supply cap; parts and total after it (every part scaled alike). Each part
    already carries its shadow and echo factors, so the total is the sum of the parts. bolts = the lightning bounces
    inside each part (after the cap): the game types them lightning, not the hit's type, so a measured Bash/Collapse
    compares with bash + collapse minus their bolts, the measured lightning with the sum of the bolts (pool.py). gun = the main gun's damage
    per second outside fervor (Damage() x shots per
    second), for advice.fallback when nothing helps Holy; gun_armor = the part of it the armor's damage points deal
    (baseDamagePerArmor), for survival.py. bullet = dict(hit, reach): what each bullet of a Holy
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
    if ctx.get('boss'):
        cooldown *= BOSS_COOLDOWN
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

    # the damage points armor adds to Damage() (baseDamagePerArmor): survival.py's armor part of the gun
    armor_points = round(vit['armor'] / T['baseDamagePerArmor']) if T['baseDamagePerArmor'] > 0 else 0

    def damage(fervors):
        """Player.Damage() with `fervors` active fervor timers (0 or 1)."""
        weight = max(0.0, T['weight'])
        base = P['baseDamage'] + T['baseDamage'] + round(weight / 10.0 * T['weightDamage'])
        base += armor_points
        return max(1, round(base * dm + gold_k * T['goldToDamage'] + holy_dmg * fervors))

    burst = max(0, round(T['burst']))                                  # Player.Burst
    focus = round(T['focus'] * dm) if T['focus'] > 0 else 0           # Player.FocusDamage, per bullet on the front enemy

    crowd = crowd_at(ctx)
    # Lightning chains every hit, the gun's bullets too (docs/RUNES.md): in a crowd each bounce adds a hit at
    # x chain_mult per bounce; the single-target number stays plain
    chain = 1.0
    if not crowd.get('one') and T['lightning'] >= 1:
        mult = 1 + T['lightingBouncesDamageMultiplierBonus'] / 100.0
        chain += sum(mult ** k for k in range(1, int(T['lightning']) + 1))
    stacks = bloodlust_stacks(T, crowd)                                # 0 for the single-target number (no deaths)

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
        speed = mult * (1 + T['fireRateMultiplier'] / 100.0) / divider * (BOSS_FIRE_RATE if ctx.get('boss') else 1.0)
        return speed * (1 + burst) / (P['baseReloadTime'] + P['baseBurstDelay'] * burst)

    lanes = COLLAPSE_LANES_LESS if T['holyCollapseLessReduction'] > 0 else COLLAPSE_LANES
    # Holy Bullet's numbers for the panel's evaluator view: what each bullet of the flagged shot adds, how many
    # enemies one bullet reaches (its lives: Pierce() + 3 + HolyBulletPierce())
    bullet = dict(hit=round(holy_dmg + T['holyBulletDamage'] * dm) if T['holyBulletDamage'] > 0 else 0,
                  reach=(max(0.0, T['pierce']) + HOLY_BULLET_LIVES + T['holyBulletPierce']) * crowd.get('life', 1.0))
    raw, bolt_share = _crowd_parts(T, P, crowd, vit, dm, holy_dmg, hammer_dmg, fervor_on, casts, uptime, echo,
                                   shadow, burst, focus, damage, shots, lanes, scar_point)
    potential = sum(raw.values())
    total = supply_cap(potential, crowd.get('supply'))             # the stage's HP runs out: every part scaled alike
    parts = {k: v * total / potential for k, v in raw.items()} if potential > 0 else dict(raw)
    bolts = {k: v * bolt_share[k] for k, v in parts.items()}       # the lightning in each part (typed lightning)
    # the gun outside fervor: the main bullet, and each side cannon's half bullet on the first enemy its line meets
    # (beam_n, at most one; angled bullets miss the one target). Run 25: Spread measured +21% pooled (19 readable /
    # 10 runs) against +1% when the gun left its side cannons out.
    side = (round(damage(0) * 0.5) + SCAR_SIDE * scar_point) * sum(
        min(1.0, beam_n(crowd, a)) for a in side_angles(T, max(0, round(T['sideCannonsPairAmount']))))
    return dict(total=total, potential=potential, parts=parts, raw_parts=raw, bolts=bolts, cooldown=cooldown,
                uptime=uptime,
                casts=casts, echo=echo, shadow=shadow,
                gun=(damage(0) + focus + SCAR_SHOT * scar_point + side) * shots(0) * chain,
                gun_armor=armor_points * dm * shots(0) * chain,
                crowd=crowd, stacks=stacks, bullet=bullet, shots=dict(on=shots(1), off=shots(0)))


class Hit:
    """One kind of hit in a fight: `dmg` on each of `n` enemies, `rate` times a second, x `own` on those enemies (the
    shadow's copies land there too, `dmg` x (1 + shadow)). A hit leaves a stack of `ticks` fire / plague ticks (6;
    3 from a side cannon; 0 for none) and adds `points` scar points (16 for a holy hit, 4 a gun bullet or laser
    strike, 2 a side cannon's); `count` hits of it land per event for the stacks and the scar (Bash: one event of
    every Bash hit's damage)."""
    __slots__ = ('dmg', 'n', 'rate', 'own', 'ticks', 'points', 'count')

    def __init__(self, dmg, n, rate, own=1.0, ticks=DOT_TICKS, points=SCAR_HOLY, count=1):
        self.dmg, self.n, self.rate, self.own = dmg, n, rate, own
        self.ticks, self.points, self.count = ticks, points, count


def _crowd_parts(T, P, crowd, vit, dm, holy_dmg, hammer_dmg, fervor_on, casts, uptime, echo, shadow, burst, focus,
                 damage, shots, lanes, scar_point=0.0):
    """The parts in an average level fight at crowd's stage (see the module doc). Every holy source is a list of Hits
    (minus the hits it replaces: the laser's beams replace the gun's bullets in fervor); one loop turns each into its
    part, the fire and plague its hits leave and the scar they add. Each part includes its echo and shadow; every hit
    is capped softly at the enemies' HP (land). scar_point: what one scar point is worth (0 without Scar)."""
    hp = crowd['hp']
    bounces = max(0, int(T['lightning']))
    chain_mult = 1 + T['lightingBouncesDamageMultiplierBonus'] / 100.0
    fire_hit = DOT_TICKS * T['fire'] * dm if T['fire'] > 0 else 0.0          # one stack's damage
    plague_hit = DOT_TICKS * T['plague'] * dm if T['plague'] > 0 else 0.0

    def land(dmg, n):
        """dmg (its echo included) landed on each of n enemies, capped at their HP: what one enemy takes from one
        event (a cast's every Bash hit, a second of Cleanse) counts once, so damage past the kill adds nothing.
        Enemy HP varies a lot around the mean (an imp, a troll), so the cap is soft: the expected min(dmg, HP) with
        HP spread exponentially around the mean, hp x (1 - e^(-dmg / hp)). No HP (one target): no cap."""
        if dmg <= 0 or n <= 0:
            return 0.0
        if not hp:
            return dmg * (1 + echo) * n
        return hp * (1 - math.exp(-dmg * (1 + echo) / hp)) * n

    def strike(h, bolts=False):
        """One event of h on its n enemies plus its lightning: each bounce reaches n more enemies (as many as are
        left ahead within 30) at x chain_mult per bounce. Shadow hits do not chain (OpponentsManager.ChainLightning
        skips type 17). bolts: the lightning bounces only (the game types them lightning, not the hit's type)."""
        out, room = 0.0 if bolts else land(h.dmg * h.own, h.n), crowd['ahead30'] - h.n
        for k in range(1, bounces + 1):
            m = max(0.0, min(h.n, room))
            room -= m
            out += land(h.dmg * chain_mult ** k, m)
        return out

    def dot(h):
        """What the stacks of h's hits land on top of the hits, under the same soft cap (fire and plague together),
        and the stacks of its lightning bounces on the enemies they reach (BOLT_TICKS each, on top of the bounce's
        own damage, as strike counts them). A hit that leaves no stack of its own (ticks 0: the Holy Bullet, whose
        bullet and bounces leave theirs anyway) leaves none from its bounces either."""
        both = (fire_hit + plague_hit) * h.ticks / DOT_TICKS
        if both <= 0 or h.n <= 0 or h.rate <= 0:
            return 0.0
        direct = h.dmg * h.own
        out = land(direct + both, h.n) - land(direct, h.n)
        bolt, room = (fire_hit + plague_hit) * BOLT_TICKS / DOT_TICKS, crowd['ahead30'] - h.n
        for k in range(1, bounces + 1):
            m = max(0.0, min(h.n, room))
            room -= m
            d = h.dmg * chain_mult ** k
            out += land(d + bolt, m) - land(d, m)
        return out * h.rate * h.count

    def scar_of(h):
        """What h's scar points add on top of its hits (soft cap)."""
        if scar_point <= 0 or h.n <= 0 or h.rate <= 0 or h.points <= 0:
            return 0.0
        direct = h.dmg * h.own
        return (land(direct + h.points * scar_point, h.n) - land(direct, h.n)) * h.rate * h.count

    parts = dict.fromkeys(PARTS, 0.0)
    extra = dict(dot=0.0, scar=0.0)
    bolt_share = dict.fromkeys(PARTS, 0.0)     # the share of each part its lightning bounces deal

    def dealt(hits, bolts=False):
        return sum(strike(h, bolts) * h.rate for h in hits)

    def share_bolts(part, hits):
        """Note the share of `hits`' damage their lightning bounces deal, for `part`."""
        whole = dealt(hits)
        if bounces and whole > 0:
            bolt_share[part] = dealt(hits, True) / whole

    def extras(hits, base=()):
        """The stacks and scar of `hits` over those of the hits they replace (never below 0)."""
        extra['dot'] += max(0.0, sum(dot(h) for h in hits) - sum(dot(h) for h in base))
        extra['scar'] += max(0.0, sum(scar_of(h) for h in hits) - sum(scar_of(h) for h in base))

    def source(part, hits, replaced=()):
        """Add a holy source: its part = its hits minus the hits it replaces (never below 0), and its extras."""
        parts[part] += max(0.0, dealt(hits) - dealt(replaced))
        share_bolts(part, hits)
        extras(hits, replaced)

    lane = crowd['lane30']
    far = bound_reach(crowd)
    bullet_lane = lane * far                         # a bullet flies to the bullet bound (47 ahead), not 30
    pierce = max(0.0, T['pierce'])
    shot_n = min(1 + pierce, bullet_lane)                            # a gun bullet: the front enemy + its pierce
    own = 1 + shadow
    one = crowd.get('one')                                           # one target: every hit reaches it
    amount = round(T['holyBashAmount'])
    if amount > 0:
        bash_n = 1.0 if one else crowd['ahead15'] * (BASH_LANES_WIDE if T['widerHolyBash'] > 0 else BASH_LANES)
        source('bash', [Hit(amount * vit['armor'] * BASH_ARMOR, bash_n, casts, own, count=amount)])
    if T['holyBulletDamage'] > 0:
        add = round(holy_dmg + T['holyBulletDamage'] * dm)
        # every bullet of the flagged shot (the shot and each Burst repeat) carries it, each its own hit: a repeat
        # reaches the enemies behind those the earlier bullets killed (volley_hits), not the dead again
        reach = (pierce + HOLY_BULLET_LIVES + T['holyBulletPierce']) * crowd.get('life', 1.0)
        hits = volley_hits(add * own * (1 + echo), hp, reach, 1 + burst, bullet_lane)
        source('bullet', [Hit(add, n, casts, own, ticks=0, points=0) for n in hits])
    collapse = round(T['holyCollapseDamageMultiplier'] / 100.0 * vit['hp'] * dm)
    if collapse > 0:                                                 # both walls in, a share of the lanes each
        # every enemy of the lane inside the bullet bound (47 ahead), not only those within 30 (bound_reach)
        source('collapse', [Hit(collapse * m, crowd['ahead30'] * far / LANES, casts * 2) for m in lanes])
    if hammer_dmg > 0:
        source('hammer', [Hit(hammer_dmg * dm, 1.0 if one else near(crowd, hammer_size(T)), uptime, own)])
    if fervor_on:
        pairs_off = max(0, round(T['sideCannonsPairAmount']))
        pairs_on = pairs_off + max(0, round(T['holySideCannonsPairBonus']))     # the Laser Gem: while holy is on
        on, off = side_angles(T, pairs_on), side_angles(T, pairs_off)

        def volley(fervors, angles, rate):
            """One shot's bullets, `rate` shots a second: the main one (its Focus on the front enemy) and each side
            cannon's half bullet, as many enemies as it pierces along its line."""
            d, side = damage(fervors) + focus, round(damage(fervors) * 0.5)
            return [Hit(d, shot_n, rate, own, points=SCAR_SHOT)] + [
                Hit(side, min(1 + pierce, beam_n(crowd, a)), rate, own, ticks=SIDE_TICKS, points=SCAR_SIDE) for a in angles]

        bullets_on, bullets_off = volley(1, on, shots(1) * uptime), volley(0, off, shots(0) * uptime)
        if T['holyLaser'] > 0:
            # lasers replace the bullets in fervor: every cannon's beam, no Focus (OpponentBehavior.HandleLaserDamage);
            # gun bullets leave stacks and scar too (HandleBulletDamage), so the laser's are counted over those of the
            # bullets it replaces, and the fervor part is only the faster bullets' damage
            beam = damage(1) + T['holyLaser']
            beams = [Hit(beam, lane, shots(1) * uptime, own, points=SCAR_SHOT)] + [
                Hit(beam, beam_n(crowd, a), shots(1) * uptime, own, ticks=SIDE_TICKS, points=SCAR_SIDE) for a in on]
            # what fervor adds in all: the beams over the bullets outside fervor (a laser strike loses Focus, so with
            # Focus that can be nothing); the laser's share is the beams over the faster bullets, the rest is fervor's
            beams_dealt = dealt(beams)
            total = max(0.0, beams_dealt - dealt(bullets_off))
            laser = min(total, max(0.0, beams_dealt - dealt(bullets_on)))
            parts['laser'] += laser
            parts['fervor'] += total - laser
            share_bolts('laser', beams)
            share_bolts('fervor', beams)
            extras(beams, bullets_off)
        else:
            source('fervor', bullets_on, replaced=bullets_off)
    both = fire_hit + plague_hit
    if both > 0:                                                     # the stacks, split by their damage
        parts['fire'] = extra['dot'] * fire_hit / both
        parts['plague'] = extra['dot'] * plague_hit / both
    parts['scar'] = extra['scar']
    return parts, bolt_share


def pct_words(pct):
    """'+12% holy'; a gain under 1% says '+<1% holy', never '+0%' (it does help, a little), nor '+1%' for 0.8% (run 25:
    the why read '+1% holy' beside the pick's 'Under 1% for Holy', advice.PICK_SHARE)."""
    return '+<1% holy' if pct < 0.01 else '+%d%% holy' % round(pct * 100)


def held(cat, ids, ctx, dps=None):
    """The words of the holy effects you have (parts above 0), in PART_WORDS order: ['Bash', 'Laser']."""
    parts = (dps or holy_dps(cat, ids, ctx))['parts']
    return [PART_WORDS[k] for k in PARTS if parts[k] > HELPS]


def words(value, pct, grows, shrinks, have):
    """(short, why) for a gain of `value` (pct of the holy damage before, None with none yet): 'Starts Holy',
    '+45% holy' (why adds what grows: '+45% holy: Bash'), 'Hurts Laser' (a loss, with what shrinks), else
    'Nothing for Bash' (have: the words of the holy effects you hold)."""
    if value > HELPS:
        short = 'Starts Holy' if pct is None else pct_words(pct)
        return short, short + (': ' + ', '.join(grows) if grows and pct is not None else '')
    if value < -HELPS:
        short = 'Hurts ' + (', '.join(shrinks[:2]) or 'Holy')
        return short, short
    short = nothing_for(have)
    return short, short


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
    shrinks = [PART_WORDS[k] for k in PARTS if a_raw[k] < b_raw[k] - HELPS]   # weight slows the gun, so the laser
    pct = value / base['total'] if base['total'] > HELPS else None
    short, why = words(value, pct, grows, shrinks, held(cat, ids, ctx, base))
    row.update(value=value, pct=pct, after=after['total'], grows=grows, why=why, short=short)
    return row


def describe(cat, ids, ctx):
    """The info panel's heading: dict(state 'holy' | 'none', name, words, total). name: 'Holy ' and the biggest holy
    source part (SOURCE_PARTS: 'Holy Laser', 'Holy Collapse'), 'Holy' when only stacks deal holy damage, 'No Holy';
    top: that part's key ('laser'), None with no source part."""
    d = holy_dps(cat, ids, ctx)
    words = held(cat, ids, ctx, d)
    name, top = 'No Holy', None
    if words:
        top = max(SOURCE_PARTS, key=lambda k: d['parts'][k])
        if d['parts'][top] > HELPS:
            name = 'Holy ' + PART_WORDS[top]
        else:
            name, top = 'Holy', None
    return dict(state='holy' if words else 'none', name=name, top=top, words=words, total=d['total'])
