# KORRIDOR formulas (read from GameAssembly.dll)

The mod's advice is the Holy calculator (`tools/holy.py`): the Holy section below, with `Damage()`, `ReloadTime()`,
`MaxHP()` and `Armor()` (`catalog.vitals`, also behind the danger marks and the HP ring). The rest is kept as a
reference to the game's rules. `docs/RUNES.md` is the per-rune index: what each rune and gem does, and what was
read from the code.

Source: the machine code of the `Player` class methods (IL2CPP -> x64), disassembler `tools\il2cpp_code.py`.
`T(x)` = `Player.TotalAmountFromBonusType(x)`, the sum of bonus `x` over all items.
Base numbers come from `PlayerSettings` (`data\player_settings.json`).
Run state (`GameSave` in memory): `currentStage` +0x1c, `hp` +0x20, `gold` +0x24, `marks` +0x2c.

## Damage
```
Damage() = max(1, round( (baseDamage 6 + T(baseDamage) + round(Weight/10 * T(weightDamage))
                           + [T(baseDamagePerArmor) > 0] round(Armor() / T(baseDamagePerArmor)))
                         * DamageMultiplier()
                         + gold/1000 * T(goldToDamage)
                         + HolyDamage() * count(activeHolyFervors) ))      (fervor timers, not holy runes: 0 or 1)
DamageMultiplier() = 1 + (T(damageMultiplier) + [full HP] T(maxHPDamageMultiplier)) / 100
SideCannonDamage() = Damage() * 0.5        (each side cannon)
PierceDamage() = 1                          (pierce does not reduce damage)
Burst() = round(T(burst))                   (extra bullets per burst)
```

Bullet hits: pierce, size and overkill (BulletBehavior.Setup / HitUpdate, Player.Pierce / BulletSize /
BulletOverkill, OpponentsManager.NewOpponentGroup, read 2026-12-10):
```
lives        a bullet starts with Pierce() + 1 lives. Pierce() = basePierce 0 + round(T(pierce)) + 1 per active
             fireAndCombust mercenary effect (Brabançon Imp) + round(T(holyPierce)) while a holy fervor is on (no
             item gives holyPierce). The Holy Bullet adds 2 + HolyBulletPierce() (= round(T(holyBulletPierce))): it
             hits Pierce() + 3 + HolyBulletPierce() imps. Side cannons use SideCannonPierce(), the Silver Bullet its own.
a hit        each frame the bullet takes the enemies of its trajectory group (below) still alive and not yet hit,
             finds the nearest one ahead, and hits every one within 0.15 behind it at once: a row of enemies at the
             same depth across the bullet's width costs the bullet lives only once.
lives spent  after a hit: -1, and -1 more if any enemy hit was not a plain imp (OpponentConfig.type != imp:
             grunts, priests, trolls, golden / mark / boss imps): "larger opponents resist 1 pierce". At 0 lives
             the bullet is pooled. The boss, an enemy that blocksBullets or absorbsBullet stops it whatever its
             lives; an enemy that blocksDamage stops it and takes nothing. Damage never drops with pierce.
overkill     BulletOverkill() = T(bulletOverkill) > 0 (trinket_extensiondestroyer, the Destroyer Gem): when the
             bullet runs out of lives and its damage is above the HP the last enemy had, it carries on with 1 life
             and damage - that HP (scaled down to match), and again at its next stop, until the damage is spent.
size         BulletSize() = baseBulletSize 0.48 + T(bulletSize) + random(-r, r) (r = T(randomBulletSize)); Setup
             adds Damage() x 0.013 up to 50 damage, 0.65 + (Damage() - 50) x 0.013/15 above, and caps the total
             at 4 (a Holy Bullet: +0.7, cap 6; Aura multiplies it). A 6-damage bullet is 0.56.
width        NewOpponentGroup: an enemy is in the bullet's group when |its x - the trajectory's x| < size x 0.13 +
             the enemy's own bulletRange_width (and along z within bulletRange_length). So the bullet's own half
             width is 0.13 x size: 0.07 for a starting bullet, 0.21 with Destroyer (size 1.6), 0.52 at the cap.
```
Destroyer (baseDamage +50, damageMultiplier +20%, bulletSize +0.5, weight 160): a ~3x wider, very heavy bullet
whose damage mostly overkills imps; its gem turns that overkill into more hits along the lane.

## Holy
```
HolyDamage()        = T(holyDamage) + gold/1000 * T(goldToHolyDamage)
                      (added to Damage() once per active fervor timer, so only while a fervor is on)
HolyFervorDuration() = baseHolyDuration 3 * (1 + T(holyFervorDuration)/100)
HolyCooldown()      = baseHolyCooldown 14 / (1 + T(holyCooldown)/100)
                      [/ epiphanyHolyCooldownReductionPerStage[epiphany level] in Epiphany] [* bossBonusHolyCooldownReduction 0.5
                      in a boss fight], never below HolyFervorDuration() when HasHolyFervor(), never below 0.5 s
MaxHolyCharges()    = round(T(holyCharges)) + 1        (no item in the current catalog gives holyCharges)
```

### One trigger for every holy rune

Names: **Hammer is Holy Cleanse.** The game's code calls the rune holy hammer (`rune_holyhammer`, bonus
`holyHammer`, `HolyHammerDamage()`); in game it is shown as Holy Cleanse, and the overlay says Cleanse.
`HolyCooldownUpdate` counts one shared cooldown down (static `Player.holyCooldownT -= Time.deltaTime`, game
seconds left); at 0 it adds a charge (`holyCharges`, static +0xc) and,
once the charges reach 1 + holyCharges bonus, holds the timer at 0. `StartHoly` (from `HolyUpdate` on the
holy key / auto-holy, and from Revive) spends a charge, restarts the cooldown and fires everything at once:
```
[HasHolyFervor()]       activeHolyFervors.Add(HolyFervorDuration())   a timer; HolyUpdate counts each down and drops it at 0
[HolyBulletDamage() > 0] holyBullets += 1                              one charged bullet per activation, whatever the copies
[HolyBashAmount() > 0]   PlayerEffects.HolyBash coroutine
[HolyCollapseDamage() > 0] LevelManager.HolyCollapse
```
`HolyEffectOn()` = `activeHolyFervors` is non-empty. The holy runes never multiply each other: each computes its own
damage. What they share is the trigger, so every holy cooldown item speeds up every holy rune you hold.

`HasHolyFervor()` (a fervor timer starts) = any of: `T(holyFervorReloadSpeedMultiplier)`, `T(holyRegen)`,
`HolySideCannonsPairAmount()`, `HolyDamage()`, `HolyPierce()`, `T(holyArmor)`, `HolyHammerDamage()`, `HolyLaserStrikes()`,
`HolyMovespeedMultiplier()` > 0. Not Bash, Bullet or Collapse: a build of only those has no fervor, so fervor duration
does nothing for it and its cooldown has no fervor floor.
`HasHolyAttack()` = `T(holyBulletDamage)`, `T(holyHammer)`, `round(T(holyBashAmount))` or `HolyCollapseDamage()` > 0.

Two kinds of holy effect follow:
* **Per activation** (Bash, Bullet, Collapse): fire once per cast, so their rate is `1 / HolyCooldown()`.
* **While fervor is on** (Laser, Hammer, Holy Fervor's fire rate, holy damage/regen/armor/move speed): uptime is
  `min(1, HolyFervorDuration() / HolyCooldown())`, since the cooldown runs while fervor lasts.
With a fervor, once the cooldown reaches its floor (= duration), more duration also lengthens the cooldown: the
per-activation effects then fire less often.

### Holy damage sources (each is a separate source of damage, read from Player / PlayerWeapon / PlayerEffects)
```
Holy Laser    while fervor: PlayerWeapon.Fire, when HolyEffectOn() and HolyLaserStrikes() = T(holyLaser) > 0, calls
              PlayerLaser.Strike on every laser of PlayerWeapon.lasers (one per cannon: the main cannon and each side
              cannon, set up beside them in RefreshSideCannons), again per portal extra bullet, and on the shadow's
              lasers, and then SKIPS PlayerCannon.Fire: during fervor the lasers REPLACE the gun's bullets.
              Each strike's damage = Damage() + T(holyLaser) (PlayerLaser.damage, read in Strike); the beam hits every
              enemy along it (hitOpponents). Single target, the laser adds T(holyLaser) per shot over the bullet it
              replaces: a copy adds +1 damage per shot. Its real worth is the beam (every enemy in the line, instantly).
              Burst: Player.Burst runs after the shot and later Fire calls repeat it (lasers included).
Holy Bullet   per activation: SpendHolyBullet flags the next shot (PlayerWeapon +0x55, cleared only when a new shot
              starts, not on burst repeats). Every bullet of that shot adds HolyBulletDamage() =
              round(HolyDamage() + T(holyBulletDamage) * DamageMultiplier()) to its own damage (BulletBehavior.Setup):
              the main cannon, each burst repeat, portal repeats, side cannons (SideCannonHolyBulletDamage) and the
              shadow's copies (x ShadowDamageMultiplier). During a laser fervor each laser strike of that shot adds it
              instead (PlayerLaser.Strike). Rune: 800 damage, pierce 2; it has Pierce() + 3 + HolyBulletPierce() lives (Bullet hits, above): that many imps,
              a larger enemy costs 2. The calculator scales the lives by holy.LIFE_REACH (enemies of your lane per
              life spent, crowd lanebound / lane_cost: 0.74 / 0.69 / 0.60 / 0.59 / 0.58 / 0.60 by stage, runs 18 and
              25; 1 on one target).
              Copies: linear. The calculator counts the main cannon x (1 + Burst()) x (1 + shadow); in a crowd each
              bullet of the shot is its own hit down your lane (holy.volley_hits): a Burst repeat, 0.066 /
              ReloadSpeed() s later, hits the first Pierce() + 3 + HolyBulletPierce() enemies still alive, so where
              the first bullet killed, the repeat reaches those behind; on survivors it lands on the same enemies.
Holy Bash     per activation: HolyBashAmount() = round(T(holyBashAmount)) hits (PlayerEffects.SingleHolyBash: every
              enemy within holyBashRange 15 ahead with |dx| < holyBashWidth 1.2 (x3 with WiderHolyBash, the Bash Gem)
              + its size x R.SpawnSlotSize() / 2; SpawnSlotSize = track width / lanes, 7.5 / 6 = 1.25 measured), each HolyBashDamage() = Armor() * 3 (x ShadowDamageMultiplier
              for shadow copies). Not x DamageMultiplier. The rune also gives +30 armor, +30% armor multiplier, so copies
              grow faster than linear (hits x armor).
Holy Collapse per activation: OpponentsManager.HolyCollapseDamage(row, mult) = HolyCollapseDamage() * mult per row,
              HolyCollapseDamage() = round(T(holyCollapseDamageMultiplier)/100 * MaxHP() * DamageMultiplier())
              (rune: 4% of max HP, +200 max HP per level). LevelManager.HolyCollapseCoroutine hits the 6 lanes from
              the walls in, 0.1 s apart: lanes 0 and 5 (at the walls) x1, lanes 1 and 4 x0.5, lanes 2 and 3 x0.25;
              with HolyCollapseHasLessReduction (trinket_extensionholycollapse) x1, x0.75, x0.5.
              Passed as damage type holyBash (9). A lane's hit reaches every enemy with that slotID in
              OpponentsManager.validOpponentsForBullets (+0x30; read 2026-12-10), which RefreshLists fills from
              activeOpponents with world z 2.1 .. PlayerSettings.bulletBound 50 (and under the boss bullet bound when
              set); the player stands at z 2.85, so from 0.75 behind to 47.15 ahead (holy.bound_reach, crowd 'bound').
Holy Hammer   while fervor: PlayerEffects.HolyHammerUpdate ticks a timer and about once a second hits every enemy within
              HolyHammerSize() of the player (OpponentBehavior.InHolyHammerRange: 3D distance; an enemy of type 7
              always counts) and less than HolyHammerSize() + 3 ahead, for HolyHammerDamage() (x ShadowDamageMultiplier
              for shadow copies, measured from the shadow),
              HolyHammerSize() = 3.2 x (0.5 + 0.5 x (T(holyHammerSize) + 0.7 if a manager flag)) x 3 under another
              manager condition (both assumed off): 3.2 with one Cleanse, 4.8 with two (read 2026-12-08),
              HolyHammerDamage() = (T(holyHammer) + 4000 * epiphany level) * DamageMultiplier()
              (rune: 800, size +1; 0 when a flag on its manager is off). Copies: linear.
```
Echo and Shadow on holy damage:
```
Echo    EchoDamageMultiplier() = T(echoDamage)/100 (rune: 50). OpponentBehavior applies it in HandleBulletCollision,
        HandleBulletDamage, HandleLaserDamage and HandleNonBulletDamage (every type but echo itself, DamageType 14):
        a delayed repeat of EchoDamageMultiplier x the damage. So x1.5 on every holy rune: Bash, Collapse, Hammer,
        Laser, Bullet. trinket_extensionecho: echoSpeedMultiplier 100 (a shorter delay, not more damage).
Shadow  ShadowDamageMultiplier() = T(shadowDamageMultiplier)/100 (rune: 33). The mirror image repeats holy hits from its
        own position: SingleHolyBash and DealHolyHammerDamage hit for damage x ShadowDamageMultiplier as DamageType
        shadow (17); Laser strikes on shadow copies of shots. So about x1.33 on Bash, Hammer and Laser (Holy Bullet:
        shadow copies bullets, not checked for the charged holy bullet), nothing on Collapse.
```
DamageType enum: bullet 0, melee 1, revenge 2, fire 3, lightning 4, laser 5, bile 6, scar 7, holyHammer 8, holyBash 9,
plague 10, focus 11, damocles 12, troll 13, echo 14, gold 15, bloodbat 16, shadow 17.

The other holy bonuses in the catalog (read 2026-12-08):
```
widerHolyBash   trinket_extensionholybash: a wider bash lane (PlayerEffects.SingleHolyBash, WiderHolyBash): area only,
                no single-target damage: counted 0.
shadowHasArmor  trinket_extensionshadow: Player.ShadowHasArmor() = T(shadowHasArmor); no holy damage effect: counted 0.
holyArmor       HolyArmorMultiplier() = T(holyArmor)/100; no catalog item gives it: counted 0.
holyPierce, holyBulletPierce, holyMovespeed: pierce and movement, no single-target damage: counted 0.
holyWeight      in WeightDivider() while a fervor is on: part of the fervor fire rate (the gun and lasers).
```

### Lightning, Aura and Portals with Holy (read 2026-12-08)
```
Lightning  LightningBounces() = int T(lightning). OpponentsManager.ChainLightning(target, damage, bounces) runs on every
           bullet hit (the Holy Bullet too), every laser strike, and in HandleNonBulletDamage for DamageType 8 (Cleanse)
           and 9 (Bash, Collapse); not for shadow (17), echo (14) or lightning (4) hits. No chance roll. Each bounce
           picks a random live enemy not hit yet, never the first target, within 4.2 in x and z of the last link, and
           deals the full damage of the triggering hit as lightning (4). trinket_extensionlightning: x (1 + T/100) per
           bounce, compounding. Single target: 0 (the first target is excluded); in a crowd it multiplies every holy
           hit. Weight 25.
Aura       Every bullet (Holy Bullet included): hit size (AuraMultiplier + 1) / 2 (AuraMultiplier = 1 + 1/2 + .. + 1/n),
           speed / auraReduction, auraReduction grows by dt * AuraMultiplier * 12 a second (8 with AuraTravelsFurther),
           pooled past 30: reach about 11 units at bullet speed 40 (about 17 with the extension); enemies beyond
           22 - 2 * Aura are ignored. Pierce +3 (adds to Holy Bullet pierce; never the same enemy twice). Lasers: not
           read. Single target: 0, and a far target can be out of reach. Weight 30.
Portals    Every bullet and every laser strike (holy laser and Holy Bullet included) leaves from a random portal
           (PlayerCannon.Fire, PlayerLaser.Strike). The rune itself gives fireRateMultiplier 50 and no extra shots;
           PortalExtraBullets() (trinket_extensionportals) repeats the whole volley or laser pass, each from a new
           random lane. Single target in one lane of six: about 1.5/6 = 0.25x the hits (0.5x with the extension).
```
advice.fallback never picks Aura or Portals; the rune wall never bans Lightning.

DamageMultiplier scales Bullet, Collapse, Hammer and (through Damage()) Laser, not Bash. HolyDamage scales the gun,
Laser and Bullet, only while a fervor is on.

Holy items in the current catalog: `gem_holy` +3% holy cooldown; cooldown trinkets +12..60%; duration trinkets
+5..15%; `trinket_holyregen` holyRegen 200; extensions: Bullet +2 pierce, Collapse less falloff, Fervor +30 holy damage,
Hammer size = bloodlust size, Laser +1 holy side-cannon pair; `trinket_goldtoholydamage` +2 holy damage per 1000 gold.

## Fire rate
```
Weight()        = max(0, T(weight))
WeightDivider() = 1 + (Weight + [holy active] T(holyWeight)) / 100
ReloadSpeedMultiplier() = 1 + ( T(fireRate) + gold/1000 * T(goldToFireRate)
                              + [holy] T(holyFervorReloadSpeedMultiplier) * active holy
                              + [bloodlust] T(bloodlustReloadSpeedMultiplier) * stacks
                              + [full HP] T(maxHPFireRateMultiplier) + temporary buffs ) / 100
ReloadSpeed() = 1 * ReloadSpeedMultiplier() * (1 + T(fireRateMultiplier)/100) / WeightDivider()
                * [tutorial 1.3] * [boss fight 3.5]
ReloadTime()  = 0.2 / ReloadSpeed()         (shots per second = 1 / ReloadTime)
```
Burst (PlayerWeapon.FireUpdate / Fire, read 2026-12-08):
```
Burst()      = round(T(burst))
BurstDelay() = baseBurstDelay 0.066 / ReloadSpeed()
```
One timer: a shot waits ReloadTime(), then Burst() repeats each wait BurstDelay(); the next shot waits for the
repeats (they add to the cycle, never cut off). Bullets per second = (1 + Burst()) * ReloadSpeed() /
(0.2 + 0.066 * Burst()): the Burst rune (2) gives x1.81 before its weight 80. Every repeat is a full Fire(): every
cannon, portal repeats, shadow copies, the same damage; the Holy Bullet flag carries to the repeats; in a laser
fervor each repeat strikes every laser again. (Below one frame per ReloadTime() a frame can fire twice: ignored.)

Focus (Player.FocusDamage, OpponentsManager.PickFocusTarget, OpponentBehavior, read 2026-12-08):
```
FocusDamage() = round(T(focus) * DamageMultiplier())        (rune_focus: 15; copies add)
```
Every frame the focus target is the opponent in your weapon lane (slotID == PlayerMovement.CurrentWeaponSlot; wide
enemies count where they overlap it) with the lowest z: the front one. Every bullet that hits it with damage > 0
(HandleBulletDamage: main cannon, burst and portal repeats, side cannons, the Holy Bullet) adds a hit of
FocusDamage() as DamageType focus (11); Echo repeats it. Laser strikes do not (HandleLaserDamage). Every other damage
type reaches Focus only on a hit that already killed the enemy (HP <= 0), so Bash, Collapse and Cleanse gain nothing,
whatever the game text says ("triggers on all sources of damage"). The calculator adds FocusDamage() to gun bullets,
not to laser strikes.

Spread, Radius, Noise (read 2026-12-08; side cannons in the calculator's fervor parts, and outside fervor in its
`gun` figure: each half bullet on the first enemy its line meets, none on one target):
```
side cannons SideCannonsPairAmount() = round(T(sideCannonsPairAmount)) + HolySideCannonsPairAmount() while
             HolyEffectOn() (round(T(holySideCannonsPairBonus)): the Laser Gem, +1 pair in holy) + bloodlust pairs.
             PlayerWeapon.RefreshSideCannons turns pair k by +-k x SideCannonSpread() / (4, 6, 9.96, 14.24).
lasers       PlayerLaser.Strike(fromSide): damage = Damage() + T(holyLaser) for every cannon's laser, side ones too;
             fromSide only halves the fire / plague stack (3 ticks). An angled beam leaves the 7.5-wide track
             after about 3.75 / sin(angle) (12.7 at 16.5 deg): the calculator counts your lane's enemies over that
             length.
Radius       GunRadius() = PlayerSettings.gunRadius 0.08 + a term in T(gunSpread) and ReloadSpeed(): the bullet's
             radius (also its look, PlayerDisplay). Read only by PlayerCannon.Fire.
Noise        BulletNoise(): a random angle per bullet from T(bulletNoise) and ReloadSpeed(). Read only by
             PlayerCannon.Fire. PlayerWeapon.Fire skips PlayerCannon.Fire in a laser fervor, so for lasers both
             runes are their fire rate only (+75% / +80%).
```

Fire and Plague (OpponentBehavior.HandleNonBulletDamage, HandleBulletDamage, TryAddFire / TryAddPlague,
OpponentHealth.FireUpdate / PlagueUpdate, read 2026-12-08; Player.FireDamage / FireCombusts / PlagueHeals /
PlagueRange and Player.DamageZoneUpdate read 2026-12-10; in the calculator's crowd model as parts fire / plague):
```
who applies  HandleNonBulletDamage(type, damage, fromSide) switches on the DamageType:
               laser (5)                 TryScar, TryAddFire(n), TryAddPlague(n); n = 6, or 3 when fromSide
               holyHammer (8), holyBash (9)  TryScar, TryAddFire(6), TryAddPlague(6), then the lightning chain
               bile, focus, echo, bloodbat, shadow (6, 11, 14, 16, 17)  TryScar, TryAddFire(1), TryAddPlague(1)
               revenge, lightning (2, 4) TryScar, TryAddFire(3), TryAddPlague(3)
               fire (3)                  TryScar only (fire does not feed itself); plague (10): TryScar, PlagueHeals
               damocles, troll, gold     nothing
             Collapse passes holyBash (OpponentsManager.HolyCollapseDamage -> HandleNonBulletDamage): 6 ticks.
             Gun bullets (HandleBulletDamage): a stack of 6 ticks each (3 from side cannons) while FireDamage() /
             PlagueDamage() > 0, so lasers add stacks only over the bullets they replace (whole lane vs 1 + pierce).
stacks       TryAddFire(n) does nothing unless FireDamage() > 0; else it appends n (ticks left) to the enemy's fire
             list (OpponentHealth +0x58). No cap seen: every hit adds a stack. Plague alike (list +0x68).
fire tick    every 0.4375 s, twice as fast (0.21875 s) while Epiphany is on (Player.epiphanyT > 0) or in the
             boss fight (MainManager.bossT > 0): each stack deals FireDamage() and loses a tick; the sum x
             DamageMultiplier() is dealt as DamageType fire. FireDamage() = T(fire) (rune_fire 4) + the power of
             every active fireAndCombust mercenary effect (Player.mercenaryEffects, FX_MercenaryEffect.effect 4:
             killing a Brabançon Imp, "strong fire damage for a short while"); none in a normal fight. So one
             laser strike = 6 ticks x 4 = 24 x DamageMultiplier() over 2.6 s. Echo repeats fire ticks (type 3).
fire gem     FireCombusts() = T(fireCombusts) > 0 (trinket_extensionfire) or a fireAndCombust mercenary effect.
             Then, before each tick: pending = sum over stacks of round(ticks left x FireDamage() x
             DamageMultiplier()); when pending >= the enemy's HP it is dealt at once as fire (the enemy dies
             without waiting for the ticks).
plague tick  every 0.875 s, twice as fast (0.4375 s) under the same Epiphany / boss condition: each stack deals
             PlagueDamage() = T(plague) (rune_plague 3, nothing else adds) x DamageMultiplier(); one laser strike =
             6 x 3 = 18 x DamageMultiplier() over 5.25 s.
plague gem   PlagueHeals() = T(plagueHeals) > 0 (trinket_extensionplague): every plague tick on an enemy heals you
             half its damage (HandleNonBulletDamage, type 10: GainHP(0.5 x damage)); a plague damage zone (type 10)
             heals you its damage every 0.25 s instead of hurting you (Player.DamageZoneUpdate).
no spread    Plague does not spread between enemies: PlagueRange() = 2.5 is read only by TrollExplosion (an
             exploding troll's area), never by the stacks.
```

Scar (OpponentBehavior.TryScar, HandleNonBulletDamage, HandleBulletDamage, Player.ScarDamage /
ScarActivationMultiplier, read 2026-12-09; in the calculator from 0.9055 as part scar, see holy.SCAR_*):
```
counter      every enemy keeps a scar counter (OpponentHealth.scar, +0x50), kept until it dies. Each hit adds
             points to it, but only while ScarDamage() > 0 (you hold Scar):
               gun bullet                     4  (side cannon 2; a Shadow bullet half: 2, side 1)
               laser strike (5)               4  (side cannon's laser 2)
               holyHammer, holyBash (8, 9)    16 (Bash, Cleanse and Collapse, which passes holyBash)
               revenge, lightning (2, 4)      2
               fire tick (3), plague tick (10)  1 per tick (one tick deals all the stacks at once)
               bile, focus, echo, bloodbat, shadow (6, 11, 14, 16, 17)  1
               damocles, troll, gold, scar itself (12, 13, 15, 7)        0
proc         when the counter reaches 16 x ScarActivationMultiplier() it loses that much (the rest carries over)
             and the enemy takes ScarDamage() as its own hit, DamageType scar (7): no fire, plague, lightning
             chain or scar from it (HandleNonBulletDamage plays only its FX).
damage       ScarDamage() = round( T(scarDamage) * (1 + T(scarDamageMultiplier)/100) * DamageMultiplier() )
               rune_scar: scarDamage 60 -> 60 x DamageMultiplier() per proc
ScarActivationMultiplier() = 1 + T(scarActivationMultiplier)/100
gem          Scar Gem (trinket_extensionscar): activation +100% (32 points per proc) and damage +400% (300 per
             proc): 2.5x the damage per point.
side         SideCannonScarDamage() = ScarDamage() x baseSideCannonMultiplier 0.5 exists, but TryScar always deals
             ScarDamage(); side cannons count instead by adding half the points.
```
So with the rune alone: every 4th bullet or laser strike on the same enemy adds 60 x DamageMultiplier(), about
15 per bullet (2.5x a 6-damage starting bullet; less as Damage() grows). Every holy Bash, Cleanse or Collapse hit is
16 points: a whole proc by itself, so each holy hit on an enemy also deals 60 x DamageMultiplier() (with the Scar
Gem: 300 every second holy hit). Weight 5 slows the gun a little (ReloadSpeed divides by 1 + weight/100).

Blood (Player, OpponentBehavior.Die, read 2026-12-08; not yet in the calculator, docs/PLANS.md):
```
trigger      OpponentBehavior.Die (once per enemy, whatever killed it) -> TryStartBloodlust when the enemy is within
             BloodlustRange() of the player: baseBloodlustRange 3.2 (HolyHammerSize() with holyHammerSizeIsBloodlustSize,
             the Hammer Gem). Also GetItem (a blood item) and Revive (after StartHoly).
gate         HasBloodEffect(): T(bloodlustReloadSpeedMultiplier) > 0, T(bloodlustRegenMultiplier) > 0,
             BloodlustSideCannonsPairAmount() > 0, HasBloodBile() or Bloodbats() > 0. Bloodlust or Bloodshots alone
             are enough.
stacks       activeBloodlusts (List<float>, seconds left). Below max = round(T(bloodlustMaxStacks)) + 1: add
             BloodlustDuration() = 1.2 * (1 + T(bloodlustDuration)/100), each its own timer; at max: every stack is
             reset to full. Each trigger also makes the next shot instant (reload timer = ReloadTime()).
fire rate    ReloadSpeedMultiplier: + T(bloodlustReloadSpeedMultiplier) * stacks (rune_bloodlust 200), in the same
             sum as Holy Fervor's holyFervorReloadSpeedMultiplier.
regen        x (1 + T(bloodlustRegenMultiplier)/100 * stacks).
side cannons SideCannonsPairAmount() += round(T(bloodlustSideCannonsPairBonus)) * stacks (rune_bloodshots 2 pairs, its
             gem +1). Every main shot, each bullet round(Damage() * 0.5), pair k angled +-k * step degrees,
             SideCannonSpread S = max(0, 66 + T(sideCannonsSpread)), step S/4, S/6, S/9.96, S/14.24 for 1-4 pairs
             (5+: S/(1.9 n)): Bloodshots +-11 and +-22 degrees. Against one target ahead they hit only up close.
             RefreshSideCannons turns the lasers too (inferred): angled laser side cannons in a laser fervor.
```
Uptime comes from deaths within 3.2 of the player: the crowd sampler logs them (die3.2 per second) and the
bloodlust stacks.

**Weight divides fire rate**: +100% weight = you fire half as often. The Holy calculator counts it in what fervor
adds to the gun and in the laser strikes (both scale with shots per second).

## Survival
```
Armor() = round( (T(armor) + gold/1000 * T(goldToArmor)) * (1 + T(armorMultiplier)/100) )
MaxHP() = ( 600 + T(maxHPPerLevel) * (currentStage+1) + HPPerMark() * marks + teeth*10 )
          * max(0.00001, 1 + T(healthMultiplier)/100)
HPPerMark() = max(1, 10 + T(hpPerMark))     (each mark = +10 HP)
Regen() = max(0, 12 + T(regen) + gold/1000 * T(goldToRegen)) * epiphany factor
          * (1 + T(bloodlustRegenMultiplier)/100 * stacks + T(holyRegen)/100 * holy)
          * (1 + T(regenMultiplier)/100) / (1 + T(regenSlow)/100)
          * 2 per regen mercenary effect * bossBonusRegen 3 while a boss is present
```
Regen is applied every frame (`MainManager.Update` -> `RegenUpdate`: `GainHP(Regen() x deltaTime)`, HP per game
second while HP > 0 and not paused), clamped at MaxHP(): at full HP it is wasted. The epiphany factor is
`epiphanyBonusRegenPerEpiphany[currentStage]` (x12 at stage 1, +4 a stage, up to x32) while the altar's epiphany
is on (`Altar.Unlock` sets the flag, `MainManager.StopEpiphany` clears it), else x1. Read 2026-12-11.
Selling teeth (CatacombsInteractionManager_Shop.TryOfferTeeth, from HealthUI.ClickTeeth in a shop): every tooth at once, GainGold(teeth x 10), and the teeth x 10 max HP go with them (TakeDamage teeth x 10 when HP is above it); the 'sell for 300g' at 30 teeth. advice.TOOTH_GOLD / spendable.
Taking damage (`Player.TakeDamage(amount, ignoreArmor, source)`, read 2026-12-11): armor is a flat subtraction
per hit, no cap, no damage-taken multiplier. Nothing while dead, in fast-forward or `invincible` (Divine Shield, 1
game second: the only invulnerability; no window after a hit). With armor (`!ignoreArmor`, Armor() > 0): Damocles
stacks (below), then hpLoss = amount − Armor(); hpLoss ≤ 0 is fully absorbed and nothing else happens. Then
`hp -= hpLoss`, Revenge and Avenge fire with hpLoss, CheckDeath.
Contact (`OpponentBehavior.HandlePlayerCollision`): the enemy's queued bullets land first (dead: no hit); else the
hit is **the enemy's remaining HP** (above HP + Armor(): HP + Armor() + 1, a lethal hit), and the enemy takes the
same as melee (DamageType 1): it dies, unless the hit was clamped. So **an enemy that reaches you deals its
remaining HP − Armor()** and is spent. Armor applies to arrows, instant attacks and troll explosions; distance
strikes and damage zones (a tick every 0.25 s) ignore it.

Damocles (`damoclesAmount`, `damoclesMultiplier`, `damoclesKills`; DamageType 12): every armored hit adds
`ceil((0.4 + T(damoclesMultiplier)/100) x min(hit, Armor()))` to **every** sword (`DamoclesSwords() =
round(T(damoclesAmount))`), each capped at its target's HP − Armor() (its full HP with damoclesKills). A sword's
target: the enemy with the highest max HP at world z 3-44, not inside BloodlustRange, not held by another sword
(hp > Armor() unless damoclesKills; a boss at once in its fight). It strikes once when full, when the target comes
within BloodlustRange() (3.2), when it gets past you (z < 1), a boss within 8, and all swords at the boss finisher:
one hit of the stack, no DamageMultiplier, no scar / fire / plague (HighHP and Echo still apply). Without the gem a
full strike leaves the target at Armor() HP: its contact then does 0.

Revenge / Avenge (`revenge`, `revengeRange`, `avengeRange`; DamageType 2): every hit that costs HP (contact,
arrows, hazards' ticks too; not a fully absorbed hit; no cooldown) deals `T(revenge)/100 x hpLoss` to each target,
no DamageMultiplier (both runes give revenge 40, so both held: 80% each). Revenge: every enemy at world z 2 to
`T(revengeRange)` (8; +3 with its extension). Avenge: one enemy, the highest max HP at z 2 to `T(avengeRange)` (16;
+15), never the one that hit you. In a boss fight both ranges are 20 and the boss is a target. Type 2 adds scar 2,
fire 3, plague 3. `survival.py` models these.

## Movement speed
```
Speed() = 4 * (acceleration) * (1 + T(moveSpeed)/100 ...)
          / (1 + (WeightDivider() - 1) * 0.085)    (unless weightDoesntAffectMovement)
```
Weight barely slows movement (factor 0.085) but cuts fire rate hard.

## Not read from the code
* The special mechanics of the runes listed as Stats or Text in `docs/RUNES.md` (Silver Bullet, Onde, Bloodbile,
  Radius and Noise). Damocles, Revenge and Avenge were read 2026-12-11 (Survival, above). Scar was read 2026-12-09 (above, after Fire and Plague);
  Bloodbat, the rest of Fire and Plague, and bullet pierce, size and overkill (Destroyer, Pierce) 2026-12-10.
* Regen()'s epiphany factor: advice.fallback's pickup heal and survival.py leave it out (x1).

## Healing on pickup (Player.GetItem / GainMark)

- Priest regen gem (`gem_regen`, +6 regen): at once `GainHP(min(5 * Regen(), MaxHP - hp))`, with Regen() already
  including this gem. With `trinket_gembuffregen` (regenGemBuff) the heal is ×2; with
  `trinket_priestsgive2gemsregen` there are two gems (both heal).
- The other gems (damage, armor, fire rate, holy) do not heal.
- Mark (mark imp): `GainHP(HPPerMark * HPMultiplier)`, and MaxHP grows by the same amount.
- maxHPPerLevel (the "giant" and "holy collapse" runes, trinkets): `GainHP(amount)`: heals by the increase.
- healthMultiplier: current HP is scaled in proportion to the new MaxHP.
- hpPerMark (trinkets): `GainHP(marks * amount)`: heals for every mark already collected.

## Priest gems and the Eyes (OpponentBehavior_Priest, read 2026-12-08)

- A priest drops the gem in its `itemID` when it dies (`SpawnObjectOnDeath` -> `PriestGem.Setup(itemID)`); the beige
  priests carry the Holy gem.
- `DoubleGem()`: a second gem of the same type when `PriestsDropTwoGems()` (bonus priestsDrop2, no current item) or
  the Eye for that type is held: `PriestsDrop2Gems_Damage/_Reload/_Regen/_Armor/_Holy()` =
  T(priestsGive2Gems_X) > 0 (`trinket_priestsgive2gems*`, 3200 gold; Eye of Saint Foy is the Holy one).
- So an Eye is worth one extra gem per priest of its type killed for the rest of the run. Not in the calculator yet:
  the crowd sampler logs priests seen and killed per gem type, per stage (docs/PLANS.md).

## Run length

`LevelSettings.levels` (sharedassets0.assets) holds 6 levels, one per stage, each ending in a boss: Anagni, Cluny,
Toulouse, Marseille, Inab, Sorbonne (the final boss), plus the tutorial level.

## Epiphany (altar statue) and boss bonuses (Player.ReloadSpeed / Player.Regen)

- Altars at segments 10 and 21 (LevelSettings.altarSegments); epiphany mob waves at segments 11 and 22.
- Player.StartEpiphany: epiphanyT = LevelConfig.epiphanyDuration / Acceleration (14.7–15 s), EpiphanyUpdate counts it
  down to 0.
- While epiphanyT > 0: fire rate × LevelConfig.epiphanyValues[0] (before the 2nd altar) or [1] (after):
  Philip the Fair ×7.5 / ×6; Hugh, Simon, Philip & Joan, Bernard ×7 / ×5; Sloth ×4 / ×3.
- Enemies run faster during an epiphany: epiphanyChargeMultiplier = 1.6.
- During a boss fight: fire rate × bossBonusFireRate (3.5), regen × bossBonusRegen (3).
