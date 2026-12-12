# Runes and the gun: how they behave

What every rune and its gem (the `trinket_extension*` item, shown in game as the rune's gem) actually does, in plain
words. Formulas and the methods they were read from are in `docs/FORMULAS.md`; this file is the per-rune index.
Stats are from `data/catalog.json` (game version of 2026-12-08).

Status:
* **Code**: the behavior was read from the game's machine code (`tools/il2cpp_code.py`).
* **Stats**: only the bonus numbers are known; each bonus's formula is in the code (Damage, ReloadSpeed, Armor, MaxHP),
  but the rune's own special mechanic was not read.
* **Text**: only the game's description; nothing read.

## The gun

| Part | How it works | Status |
|---|---|---|
| Main cannon | One bullet per shot, every `ReloadTime() = 0.2 / ReloadSpeed()` s, damage `Damage()`. Pierce does not reduce damage. | Code |
| Fire rate | `ReloadSpeed() = (1 + additive fire rate %/100) x (1 + fireRateMultiplier/100) / (1 + weight/100)`. The additive sum holds `fireRate`, gold, Holy Fervor x fervor on, Bloodlust x stacks, full-HP bonus. Weight divides. Boss fight x3.5, Epiphany x3..7.5. | Code |
| Burst | `Burst()` extra repeats of the whole shot, `0.066 / ReloadSpeed()` s apart, added to the cycle. Bullets/s = `(1+B) x RS / (0.2 + 0.066 B)`. Each repeat is a full shot: every cannon, portals, shadow, Holy Bullet flag, laser strikes. | Code |
| Side cannons | `SideCannonsPairAmount()` pairs, each bullet `round(Damage() x 0.5)`, pair k angled `+-k x step`, spread `66 + sideCannonsSpread` (1 pair: +-16.5 deg; 2 pairs: +-11, +-22 deg). Fire with every main shot. | Code |
| Lasers | Only in a Holy Laser fervor: one laser per cannon (main + each side cannon); they replace the bullets. Each strike `Damage() + T(holyLaser)` to every enemy on the line, side lasers too (full damage; only their fire/plague stacks are 3 ticks, not 6). Radius and Noise do not touch lasers: they are read only by `PlayerCannon.Fire`, which a laser fervor skips. | Code |
| Portals | Every bullet and laser strike leaves from a random lane of six. | Code |
| Shadow | A mirror image copies shots and holy hits at `ShadowDamageMultiplier()`. | Code (holy hits, laser); bullets not read |
| Echo | Every damage hit (but echo itself) is repeated after a delay at `EchoDamageMultiplier()`. | Code |
| Taking hits | An enemy that reaches you deals its remaining HP minus `Armor()`. | Code |

## Holy runes

All fire from one shared cooldown (`HolyCooldown()`), every cast fires every holy rune you hold.

| Rune | Stats | Behavior | Status |
|---|---|---|---|
| Holy Bash | holyBashAmount 1, armor +30, armorMultiplier +30% | Per cast: `HolyBashAmount()` hits in a lane ahead (15 long, 1.2 wide), each `Armor() x 3`. Not x DamageMultiplier: armor is its damage. Copies add hits and armor (faster than linear). Gem: wider lane. | Code |
| Holy Bullet | holyBulletDamage 800, holyBulletPierce 2 | Per cast: flags the next shot; every bullet of it (burst repeats, side cannons, portal repeats, shadow) adds `round(HolyDamage() + 800 x DamageMultiplier())`. Hits Pierce() + 3 + 2 imps (a larger enemy costs 2; see Bullets below). Gem: +2. | Code |
| Holy Collapse | holyCollapseDamageMultiplier 4, maxHPPerLevel +200 | Per cast: hits the 6 lanes from the walls in, 0.1 s apart, `4% x MaxHP() x DamageMultiplier()` per lane, x1 at the walls, x0.5, x0.25 in the middle. Gem: x1, x0.75, x0.5. | Code |
| Holy Cleanse (code: holy hammer) | holyHammer 800, holyHammerSize +1 | While fervor: about once a second hits every enemy within `HolyHammerSize()` = 3.2 x (0.5 + 0.5 x copies) (3.2, 4.8 with two) for `(800 + 4000 x epiphany level) x DamageMultiplier()`. Gem (Cleanse Gem, holyHammerSizeIsBloodlustSize): the bloodlust range (3.2) becomes `HolyHammerSize()`; it helps only with two or more Cleanse and a blood effect, and shrinks the range with none. | Code |
| Holy Laser | holyLaser 1 | While fervor: lasers replace bullets (see the gun). +1 damage per strike over the bullet; its worth is hitting the whole line. Gem: +1 holy side-cannon pair. | Code |
| Holy Fervor | holyFervorReloadSpeedMultiplier 300 | While fervor: +300% in the additive fire rate sum. Fervor lasts `3 x (1 + duration%)` s. Gem: +30 holy damage on every bullet while fervor is on. | Code |

Holy gems and items: `gem_holy` +3% holy cooldown; cooldown and duration trinkets; `trinket_holyregen`;
`trinket_goldtoholydamage`.

## Runes that change holy damage

| Rune | Stats | Behavior with Holy | Status |
|---|---|---|---|
| Echo | echoDamage 50 | Every hit (holy included) repeats at 50%: x1.5 on all holy runes. Gem: echoSpeedMultiplier 100, a shorter delay, no more damage. | Code |
| Shadow | shadowDamageMultiplier 33 | The shadow repeats Bash, Cleanse and laser strikes at 33%; not Collapse. Gem: the shadow has armor (no damage). | Code |
| Lightning | lightning 1, weight 25 | Every hit (bullets, laser strikes, Bash, Collapse, Cleanse) chains to another enemy within 4.2 at full damage; never the first target. Single target 0, crowd multiplies. Gem: +20% per bounce, compounding. | Code |
| Aura | aura 1, pierce +3, weight 30 | Bullets grow and slow, reach about 11 units (17 with the gem); +3 pierce. No single-target damage; far targets can be out of reach. | Code |
| Portals | portals 1, fireRateMultiplier +50% | Every bullet and laser strike from a random lane: about 0.25x the hits on one target. Gem: one extra volley from another random lane (about 0.5x). | Code |
| Burst | burst 2, baseDamage +6, weight 80 | x1.81 bullets before weight, about +40% after it; repeats the Holy Bullet and laser strikes. Each repeat is its own bullet: with Holy Bullet it hits the enemies behind those the first bullet killed (worth little while one bullet's pierce already reaches your whole lane, a lot once enemies outlast the hit). Gem: +1 burst. | Code |
| Focus | focus 15, fireRate +30, sideCannonsSpread -10, bulletNoise -1 | Every bullet that hits the front enemy in your lane adds `round(15 x DamageMultiplier())`. Not laser strikes; holy hits only after a kill (so never). Gem: bullet speed +10, fire rate +10. | Code |
| Bloodlust | bloodlustReloadSpeedMultiplier 200 | A death within 3.2 of you adds a stack (1.2 s, max 1); +200% fire rate per stack in the same sum as Holy Fervor; the next shot is instant. Gem: +1 max stack, -25% duration. | Code |
| Bloodshots | bloodlustSideCannonsPairBonus 2, weight 20 | +2 side-cannon pairs per bloodlust stack (+-11, +-22 deg, half damage); turns the lasers too (inferred). Weight always. Gem: +1 pair, +25 spread. | Code |
| Damocles | damoclesAmount 1, armor +30, armorMultiplier +30% | Armor feeds Bash fully. Each armored hit stacks 40% of what armor stopped (min(hit, Armor())) on every sword; the sword holds the biggest enemy 3-44 ahead and strikes it once (no DamageMultiplier) when the stack reaches its HP − Armor(), when it comes near (3.2) or gets past you. Without the gem it never kills: it leaves the target at Armor() HP, so its contact does 0. Gem (damoclesKills): the strike can kill. docs/FORMULAS.md, Survival. | Code |

## Max HP cost runes

| Rune | Stats | Behavior | Status |
|---|---|---|---|
| Passion | damageMultiplier +20%, baseDamage +8, healthMultiplier -30% | Damage multiplier scales Bullet, Collapse, Cleanse, laser; not Bash. Gem: +25% damage multiplier at full HP, -20% HP. | Stats (formulas Code) |
| Hystery | fireRateMultiplier +50%, healthMultiplier -30% | Multiplies all fire rate, fervor included. Gem: +50% fire rate at full HP, -20% HP. | Stats (formulas Code) |

## Scar (Code)

Scar marks every enemy you hit and bursts once enough marks pile up. Each enemy has its own scar counter that fills as
you hit it: 4 per gun bullet or laser strike (2 from a side cannon), **16 per holy Bash, Cleanse or Collapse hit**,
2 per lightning or revenge hit, 1 per fire or plague tick and per echo, shadow, focus, bile or bloodbat hit. At 16 the
counter drops by 16 and the enemy takes a scar hit of `60 x DamageMultiplier()`. The rest carries over, and the counter
lasts until the enemy dies. The scar hit itself adds no fire, plague, lightning chain or scar.

| | Rune (scarDamage 60, **weight 5**) | With the Scar Gem (scarActivationMultiplier +100, scarDamageMultiplier +400) |
|---|---|---|
| Points per scar hit | 16 | 32 |
| Damage of a scar hit | 60 x DamageMultiplier() | 300 x DamageMultiplier() |
| Per gun bullet / laser strike | 15 (one hit per 4) | 37.5 (one per 8) |
| Per holy Bash, Cleanse or Collapse hit | 60: every holy hit procs | 150 (one 300 hit per 2 holy hits) |

So Scar is a flat add-on per hit: early it is about +250% on a 6-damage bullet, and it shrinks as damage gems raise
`Damage()`. With the holy hits it adds 60 x DamageMultiplier() to every enemy each Bash, Cleanse or Collapse touches.
It does not grow with holy damage, armor or max HP. The advisor counts it from 0.9055 as the holy part **Scar**: what
the holy hits (16 points) and the fervor's extra bullets or laser strikes (4, side cannons 2) add, under the same
soft HP cap as every hit; the scar on your ordinary bullets goes into the shots per second. Lightning, fire, plague,
echo and shadow points (1-2 each) are left out. Formulas in `docs/FORMULAS.md` (Scar).

## Bloodbat (Code)

Bloodbat sends a bat to bite an enemy each time bloodlust triggers. The bats drain the enemy, and when bloodlust ends
they fly back and heal you for everything they drained. Read from the game's code 2026-12-10 (`Player.TryStartBloodlust`,
`OpponentsManager.BestBatOpponent`, `Bloodbat.SetOpponent` / `BiteUpdate` / `ComeBack`, `PlayerEffects.BloodbatUpdate`
and `BloodBatsComeBackCoroutine`).

- **When:** every bloodlust trigger, that is, every enemy death within 3.2 of you (any kill counts, holy kills too),
  plus picking up a blood item and a Revive. Bloodbat is a blood effect, so it starts bloodlust by itself. Each
  trigger sends `round(T(bloodbat))` bats: 1 with the rune (no item adds more).
- **Which enemy:** among the enemies the bullets can reach (`validOpponentsForBullets`) that have no bat yet, from
  world z 3 to `PlayerSettings.bloodBatRange` 30 (about 0 to 27 ahead of you): a **Priest** first, else the one with
  the **highest max HP**. In the boss fight (`MainManager.bossT` > 0) the boss is taken at once, and its bat lands a
  random -2..2 to the side. One bat per enemy (`OpponentBehavior.hasBloodBat`).
- **The bite:** the bat flies in for 0.33 s, then bites every 0.33 s (3 bites a second) for
  `BloodbatDamage() x (currentStage + 1) x DamageMultiplier()`: BloodbatDamage = round(T(bloodbatDamage)) = 10, so
  10 / 20 / ... / 60 x DamageMultiplier() per bite in stages 1 to 6. The stage factor is unusual: bat damage keeps up
  with the stage on its own, as enemy HP does. A bite is damage type bloodbat (16) through `HandleNonBulletDamage`:
  1 scar point, a 1-strength fire and plague stack with Fire / Plague, no lightning chain, not holy (the panel's Live
  DPS counts it as Other).
- **When it stops:** the bat leaves its enemy when the enemy dies, or once it has drained more than 10 bites' worth
  (about 11 bites, 4 s after it was sent). All bats are recalled the moment bloodlust ends (`BloodlustOn()`: no stack left).
- **The heal:** the recalled bats add up everything they drained; 0.33 s later `Player.GainHP` heals you for that
  total, all at once.

Bloodlust is short, so bloodlust's length sets the damage. A stack lasts `1.2 x (1 + T(bloodlustDuration) / 100)` s:
1.2 s with the rune, 1.8 s with its upgrade (+50%). A lone close kill gives a bat about 2 bites (4 with the upgrade)
before it is recalled. Every new close kill adds a stack and sends another bat, and while any stack lives, the bats
already out keep biting. So bats pay off when enemies keep dying near you.

| Stage | One bite (x DamageMultiplier()) | A lone close kill: 2 bites | Most one bat can drain (11 bites) |
|---|---|---|---|
| 1 | 10 | 20 | 110 |
| 3 | 30 | 60 | 330 |
| 6 | 60 | 120 | 660 |

**With Holy: no direct interaction.** Holy does not spread to the bats, and no holy bonus makes a bat stronger. The
links are indirect:
- Holy kills near you (Bash, Cleanse, Collapse in your lane) trigger bloodlust like any other kill, and so send bats.
- The Hammer Gem (holyHammerSizeIsBloodlustSize) makes the bloodlust range your Holy Cleanse size: with a big Cleanse,
  more kills count as close, so more bats.
- A bite adds 1 scar point (a holy hit adds 16) and a 1-strength fire / plague stack (a holy hit adds 6): small.

The Holy calculator does not count bat damage or the heal; it reads `bloodbat` only to know you have a blood effect
(`holy.BLOOD_EFFECTS`). For the advice Bloodbat is worth about nothing to Holy, but its heal is real survival: the Survival measure
(`survival.bat_heal`) counts it as regen, each death within bloodlust range a bat that bites three times a second for
the rest of that bloodlust ((e^(deaths/s x duration) - 1) / deaths/s on average, at most 11 bites).

## Fire and Plague (Code)

Every holy Bash, Cleanse or Collapse hit and every laser strike leaves a 6-tick stack (3 from a side cannon); every
gun bullet a 6-tick stack; lightning and revenge hits 3; echo, shadow, focus, bile and bloodbat hits 1. Stacks never
cap. Read 2026-12-08 and 2026-12-10; formulas in `docs/FORMULAS.md` (Fire and Plague).

| | Fire (fire 4) | Plague (plague 3) |
|---|---|---|
| Tick | every 0.4375 s | every 0.875 s |
| Per stack per tick | `T(fire) x DamageMultiplier()` | `T(plague) x DamageMultiplier()` |
| One 6-tick stack | 24 x DamageMultiplier() over 2.6 s | 18 x DamageMultiplier() over 5.25 s |
| Faster | twice as fast while Epiphany is on or in the boss fight | the same |
| Extra damage | only a Brabançon Imp's short fire boost (its power adds to T(fire)) | none |
| Gem | **Fire Gem (fireCombusts):** when all the fire still pending on an enemy (ticks left x damage) reaches its HP, it is dealt at once: the enemy dies right away instead of burning out | **Plague Gem (plagueHeals):** every plague tick heals you half its damage; plague floor zones heal instead of hurt |

Plague does **not** spread between enemies: the game's PlagueRange (2.5) is used only by an exploding troll. The
"modifiers not identified" of the old notes are now known: none apply in a normal fight, so the calculator's fire and
plague parts already use the right per-tick numbers; it does not count the faster boss ticks (the boss fight is not
modeled), the Fire Gem's early kill or the Plague Gem's heal.

## Bullets: pierce, size and overkill (Code)

How a bullet decides whom it hits, read 2026-12-10 (`docs/FORMULAS.md`, Bullet hits). This is what the Pierce and
Destroyer runes (and the Holy Bullet's pierce) change.

- **Lives:** a bullet starts with `Pierce() + 1` lives; the Holy Bullet adds 2 + its holyBulletPierce (2 from the rune,
  2 more from its gem), so it hits **Pierce() + 3 + holyBulletPierce** imps: 5 with the rune alone, 7 with the gem.
- **A row costs one life:** each hit takes the nearest enemy in the bullet's path and every enemy within 0.15 behind
  it, all at once. Enemies side by side at the same depth cost the bullet one life between them.
- **Larger enemies cost two:** a hit that includes anything but a plain imp (grunt, priest, troll, golden / mark /
  boss imp) costs one more life ("larger opponents resist 1 pierce"). Against a line of grunts, Pierce 2 goes through
  one and a half of them, not three.
- **What stops it:** 0 lives, the boss, and enemies that block or absorb bullets (pierce never goes past the boss).
  Damage does not drop as it pierces.
- **Width:** the bullet's half-width is `0.13 x size` on top of each enemy's own hit width. Size = 0.48 + bulletSize +
  a little per point of damage (0.013 up to 50 damage, a fifteenth of that above), capped at 4 (Holy Bullet: +0.7,
  cap 6). A starting bullet is 0.56 (0.07 half-width).

| Rune | What it really does to your bullets |
|---|---|
| Pierce (pierce 2, baseDamage +6, weight 80) | 3 lives: three imps in a line, or one larger enemy and one imp. Gem: +1 life. Adds 2 to the Holy Bullet's reach too. Weight 80 cuts the fire rate to 1/1.8. |
| Destroyer (baseDamage +50, damageMultiplier +20%, weight 160, bulletSize 0.5) | Huge hits from a bullet about 3x as wide (size ~1.6, half-width 0.21) at 1/2.6 the fire rate; with 1 life it stops at the first enemy, so most of that damage is overkill on imps. **Gem (bulletOverkill):** when the bullet would stop and its damage is more than the enemy's remaining HP, it goes on with the leftover damage and one more life, again and again until the damage runs out: a Destroyer bullet then cuts through a lane of weak enemies. |

## The other runes

Stats only: their mechanic was not read. The bonuses in bold have a known formula.

| Rune | Stats | Gem |
|---|---|---|
| Strength | **baseDamage +16**, **weight 20** | **fireRateMultiplier +30%** |
| Reload | **fireRate +70**, moveSpeed +5 | **damageMultiplier +15%** |
| Side Cannons (Spread) | **sideCannonsPairAmount 1**, **weight 25** (a pair at +-16.5 deg; in a laser fervor two more full-damage beams) | **sideCannonsSpread -25** (narrower: the side beams stay on the track longer) |
| Giant | bodySize 10, **maxHPPerLevel +600**, moveSpeed +15 | **hpPerMark +10** |
| Radius | gunSpread 50 (`GunRadius()`: a bigger bullet, bullets only), **fireRate +75** | bulletNoise -1 |
| Noise | bulletNoise 2 (`BulletNoise()`: a random angle on each bullet, bullets only), **fireRate +80** | randomBulletSize 0.5, moveSpeed +10 |
| Onde | ondeFireRateMultiplier 90, **fireRate +120** | ondeSpeedMultiplier 75 |
| Silver Bullet | silverBullet 40, silverBulletPierce 2, **weight 40** | megaSilverBullet, **weight 20** |
| Revenge | revenge 40, revengeRange 8, **regenMultiplier +30%** | revengeRange +3 |
| Avenge | revenge 40, avengeRange 16, **regenMultiplier +40%** | avengeRange +15 |

Revenge and Avenge (read 2026-12-11, docs/FORMULAS.md, Survival): every hit that costs you HP deals T(revenge)% of
the HP lost, no DamageMultiplier, to every enemy within z 2-8 (Revenge) and to the biggest enemy within 16 that did
not hit you (Avenge); both held, each deals 80%. A fully absorbed hit triggers neither, so armor and Revenge pull
against each other.
| Bloodbat | bloodbat 1, bloodbatDamage 10 (one bat per bloodlust trigger; see Bloodbat above) | **bloodlustDuration +50%** |
| Bloodbile | bloodbileSlow 15, bloodbileDuration 3, bloodbileDamage 10 | **bloodlustRegenMultiplier +200%**, **healthMultiplier -20%** |

Bloodbat and Bloodbile are blood effects: holding one starts bloodlust stacks on close deaths (`HasBloodEffect()`), so
with the Bloodlust or Bloodshots runes they share the stacks.
