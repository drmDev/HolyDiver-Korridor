# KORRIDOR formulas (read from GameAssembly.dll)

The mod uses only `MaxHP()` and `Armor()` (`catalog.vitals`, for the danger marks and the HP ring); its advice
comes from build archetypes, not stats. The rest is kept as a reference to the game's rules.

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
                         + [holy active] HolyDamage() * number of active holy ))
DamageMultiplier() = 1 + (T(damageMultiplier) + [full HP] T(maxHPDamageMultiplier)) / 100
SideCannonDamage() = Damage() * 0.5        (each side cannon)
PierceDamage() = 1                          (pierce does not reduce damage)
Burst() = round(T(burst))                   (extra bullets per burst)
```

## Holy
```
HolyDamage()        = T(holyDamage) + gold/1000 * T(goldToHolyDamage)        (added to Damage() while fervor is on)
HolyFervorDuration() = baseHolyDuration 3 * (1 + T(holyFervorDuration)/100)
HolyCooldown()      = baseHolyCooldown 14 / (1 + T(holyCooldown)/100)
                      [/ epiphanyHolyCooldownReductionPerStage[stage] in Epiphany] [* bossBonusHolyCooldownReduction 0.5
                      in a boss fight], never below HolyFervorDuration() when the build has holy fervor
```
Holy fervor's uptime is duration / cooldown (at most 1), since the cooldown runs while fervor lasts.

### Holy damage sources (each is a separate source of damage, read from Player / PlayerWeapon / PlayerLaser)
```
Holy Laser   HolyLaserStrikes() = T(holyLaser) laser objects; PlayerWeapon.Fire strikes once per laser on EVERY shot
             (also on portal extra bullets and shadow copies), each strike = Damage() + T(holyLaser)
             -> about a second weapon: roughly +100% of shot damage per laser while holy effects are on
Holy Bullet  HolyBulletDamage() = round(HolyDamage() + T(holyBulletDamage) * DamageMultiplier())   per holy activation
Holy Bash    HolyBashDamage()   = Armor() * 3,  HolyBashAmount() = round(T(holyBashAmount)) hits   per holy activation
Holy Collapse HolyCollapseDamage() = round(T(holyCollapseDamageMultiplier)/100 * MaxHP * DamageMultiplier())  per activation
Holy Hammer  HolyHammerDamage() = T(holyHammer) * DamageMultiplier() (constant 4000 in the formula; not fully read)
StartHoly    (from HolyUpdate and Revive) fires bullet, bash and collapse together; HolyEffectOn() = the player's
             active-holy-effect list is non-empty
```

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
**Weight divides fire rate**: +100% weight = you fire half as often. The advice uses it for the Status build
(`config/archetypes.json`: `cuts: [weight]`, `value.weight_loss`): minus-weight items are its gear, a heavy rune
outside its own list costs value.weight_loss x the share of your fire rate it takes (+160 on 20 weight: 57%). Blood and
Rapid hit pay it too; Heavy weapons never does.

## Survival
```
Armor() = round( (T(armor) + gold/1000 * T(goldToArmor)) * (1 + T(armorMultiplier)/100) )
MaxHP() = ( 600 + T(maxHPPerLevel) * (currentStage+1) + HPPerMark() * marks + teeth*10 )
          * max(0.00001, 1 + T(healthMultiplier)/100)
HPPerMark() = max(1, 10 + T(hpPerMark))     (each mark = +10 HP)
Regen() = max(0, 12 + T(regen) + gold/1000 * T(goldToRegen)) * level multiplier
          * (1 + T(bloodlustRegenMultiplier)/100 * stacks + T(holyRegen)/100 * holy)
          * (1 + T(regenMultiplier)/100) / (1 + T(regenSlow)/100)
```
Taking damage (`TakeDamage`, `OpponentBehavior.HandlePlayerCollision`):
an enemy that reaches the player deals **its remaining HP − Armor()**.
If armor ≥ the hit, the hit is fully absorbed. If the hit ≥ HP + armor, the player dies (or a revive triggers).

## Movement speed
```
Speed() = 4 * (acceleration) * (1 + T(moveSpeed)/100 ...)
          / (1 + (WeightDivider() - 1) * 0.085)    (unless weightDoesntAffectMovement)
```
Weight barely slows movement (factor 0.085) but cuts fire rate hard.

## Not read from the code
* The effects of lightning, aura, portals and other special runes: their logic lives in other classes.

## Healing on pickup (Player.GetItem / GainMark)

- Priest regen gem (`gem_regen`, +6 regen): at once `GainHP(min(5 * Regen(), MaxHP - hp))`, with Regen() already
  including this gem. With `trinket_gembuffregen` (regenGemBuff) the heal is ×2; with
  `trinket_priestsgive2gemsregen` there are two gems (both heal).
- The other gems (damage, armor, fire rate, holy) do not heal.
- Mark (mark imp): `GainHP(HPPerMark * HPMultiplier)`, and MaxHP grows by the same amount.
- maxHPPerLevel (the "giant" and "holy collapse" runes, trinkets): `GainHP(amount)`: heals by the increase.
- healthMultiplier: current HP is scaled in proportion to the new MaxHP.
- hpPerMark (trinkets): `GainHP(marks * amount)`: heals for every mark already collected.

## Epiphany (altar statue) and boss bonuses (Player.ReloadSpeed / Player.Regen)

- Altars at segments 10 and 21 (LevelSettings.altarSegments); epiphany mob waves at segments 11 and 22.
- Player.StartEpiphany: epiphanyT = LevelConfig.epiphanyDuration / Acceleration (14.7–15 s), EpiphanyUpdate counts it
  down to 0.
- While epiphanyT > 0: fire rate × LevelConfig.epiphanyValues[0] (before the 2nd altar) or [1] (after):
  Philip the Fair ×7.5 / ×6; Hugh, Simon, Philip & Joan, Bernard ×7 / ×5; Sloth ×4 / ×3.
- Enemies run faster during an epiphany: epiphanyChargeMultiplier = 1.6.
- During a boss fight: fire rate × bossBonusFireRate (3.5), regen × bossBonusRegen (3).
