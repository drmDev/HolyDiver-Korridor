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
| Holy Bullet | holyBulletDamage 800, holyBulletPierce 2 | Per cast: flags the next shot; every bullet of it (burst repeats, side cannons, portal repeats, shadow) adds `round(HolyDamage() + 800 x DamageMultiplier())`. Pierce = Pierce() + 3 + 2. Gem: +2 pierce. | Code |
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
| Damocles | damoclesAmount 1, armor +30, armorMultiplier +30% | Armor feeds Bash fully. Text: 40% of the damage armor mitigates builds up on high-HP enemies and lands when you get near or when it brings them below your Armor. Gem: Damocles can kill. | Stats + Text |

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

## The other runes

Stats only: their mechanic was not read. The bonuses in bold have a known formula.

| Rune | Stats | Gem |
|---|---|---|
| Strength | **baseDamage +16**, **weight 20** | **fireRateMultiplier +30%** |
| Destroyer | **baseDamage +50**, **damageMultiplier +20%**, **weight 160**, bulletSize 0.5 | bulletOverkill |
| Reload | **fireRate +70**, moveSpeed +5 | **damageMultiplier +15%** |
| Pierce | pierce 2, **baseDamage +6**, **weight 80** | pierce +1 |
| Side Cannons (Spread) | **sideCannonsPairAmount 1**, **weight 25** (a pair at +-16.5 deg; in a laser fervor two more full-damage beams) | **sideCannonsSpread -25** (narrower: the side beams stay on the track longer) |
| Giant | bodySize 10, **maxHPPerLevel +600**, moveSpeed +15 | **hpPerMark +10** |
| Radius | gunSpread 50 (`GunRadius()`: a bigger bullet, bullets only), **fireRate +75** | bulletNoise -1 |
| Noise | bulletNoise 2 (`BulletNoise()`: a random angle on each bullet, bullets only), **fireRate +80** | randomBulletSize 0.5, moveSpeed +10 |
| Onde | ondeFireRateMultiplier 90, **fireRate +120** | ondeSpeedMultiplier 75 |
| Silver Bullet | silverBullet 40, silverBulletPierce 2, **weight 40** | megaSilverBullet, **weight 20** |
| Revenge | revenge 40, revengeRange 8, **regenMultiplier +30%** | revengeRange +3 |
| Avenge | revenge 40, avengeRange 16, **regenMultiplier +40%** | avengeRange +15 |
| Bloodbat | bloodbat 1, bloodbatDamage 10 | **bloodlustDuration +50%** |
| Bloodbile | bloodbileSlow 15, bloodbileDuration 3, bloodbileDamage 10 | **bloodlustRegenMultiplier +200%**, **healthMultiplier -20%** |
| Plague | plague 3 (every holy hit, laser strike and bullet adds a 6-tick stack; 3 x DamageMultiplier() every 0.875 s per stack) | plagueHeals |
| Fire | fire 4 (every holy hit, laser strike and bullet adds a 6-tick stack; 4 x DamageMultiplier() every 0.4375 s per stack) | fireCombusts (pending fire >= HP: dealt at once) |

Bloodbat and Bloodbile are blood effects: holding one starts bloodlust stacks on close deaths (`HasBloodEffect()`), so
with the Bloodlust or Bloodshots runes they share the stacks.
