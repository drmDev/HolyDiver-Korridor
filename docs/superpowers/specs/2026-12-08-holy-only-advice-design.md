# Holy-only advice: one calculator from the game's formulas

Date: 2026-12-08. Status: approved by the user (approach 1, "Replace"; fervor term: count what holy adds to the gun).

## Intent

The build advice today is an archetype engine (8 builds, commitment, pivots, survival rules, late-game floors, a few
dozen tuned weights in `config/archetypes.json`). Most of it was tuned by feel, not from the game. Holy is the one
part of the game whose mechanics are fully read from the machine code (`docs/FORMULAS.md`, Holy section, written
2026-12-08). The mod becomes a Holy coach: every piece of advice pushes the run toward a Holy build, and every value
comes from one calculator built on those formulas. Nothing else is evaluated.

## Goals

- One measure for every decision: **how much an option raises the single-target holy damage per second of what you
  hold right now** (`holy.gain`). Zero or less = it does not help Holy.
- "Right now" is the rule, with no exceptions: an option is judged against the holy runes and items currently held
  (armor counts only while you hold Holy Bash, max HP only with Holy Collapse, fervor duration only with Laser or
  Hammer, ...). The advice changes as the build changes; that is intended.
- Rune gates: take the option with the biggest gain; when no option helps and you have reroll dice, reroll.
- Every piece of advice shows a few words of why on the overlay and writes the same reason (plus the numbers) to the
  log, through the existing `decide` records of `tools/decisions.py` so `tools/run_report.py` keeps working.
- The code reads like the formulas doc: one function per holy effect, no weights to tune.

## Non-goals

- Any other build (Portal, Elemental, Heavy, Status, Boss, Scar, Blood). Their runes are worth exactly what they add to
  holy damage (usually nothing).
- Survival. No regen/armor/max-HP advice, no Goliath value, no "below half HP" rule. Armor and max HP count only through
  Holy Bash and Holy Collapse damage.
- The gun's own damage. It counts only where the game feeds it into a holy effect (each Holy Laser strike = Damage())
  and as the gun's *extra* damage while fervor is on (the `fervor` term: Holy Fervor's fire rate, holy damage). The
  user chose this so Holy Fervor counts as a holy rune; side effect, accepted: with a fervor held, damage and fire rate
  items gain a little through that boost.
- Area damage: Hammer's radius, Bullet's pierce and Collapse's lanes are reduced to one target (see Calculator).
- A config file of weights. If a number is needed it comes from the game (`data/player_settings.json`, the catalog).

## Anti-goals (a failure even if it works)

- New special cases layered on top ("but Echo always...", "a floor for..."). If an answer looks wrong, the calculator
  or the formulas doc is wrong and gets fixed there.
- Advice that flips as it is followed. The `esp.Encounter` rule stays: shop shelves, the rune wall, the page seller
  and the gem handover are planned once per encounter and only ticked off.
- Numbers on the overlay's info panel beyond what it shows now (it is single words and numbers, one row).

## Constraints

- Windows, Python, flat `tools/` modules, `sys.path.insert` imports; English only; LF line endings.
- Formulas come from the game's code (`docs/FORMULAS.md`), never guesses. Base numbers from `PlayerSettings`
  (`cat.settings`), item bonuses from `catalog.totals`.
- Logging rules of `AGENTS.md`: the calculator's breakdown is logged once per decision (not per frame); per-frame code
  logs each distinct error once.
- `make_release.py` whitelists: add `holy`, remove `archetypes` (TOOLS and HIDDEN) and `config/archetypes.json`
  (CONFIG).
- The memory writers (difficulty, game speed, F1), the overlay drawing, the game readers and the update check are
  untouched.

## Approaches considered

1. **Replace (chosen).** New `tools/holy.py` (calculator), `tools/advice.py` rewritten on it, `tools/archetypes.py` and
   `config/archetypes.json` deleted, the overlay's few call sites moved to `holy`. One bigger change, nothing stale left.
2. Keep `archetypes.py`'s functions (`build_value`, `describe`, `rank_runes`) as a facade over `holy.py`. Smaller diff,
   but keeps the old names and "build" concepts the change is meant to remove.
3. Side by side, migrate decision by decision, delete at the end. Safer per step, slower, two engines disagreeing in
   between.

The user picked 1: simplest result, and the decision points are already isolated (the overlay only calls
`A.describe`, `A.rank_runes` and `advice.*`).

## The calculator: `tools/holy.py`

Imports one way: `catalog` <- `holy` <- `advice` <- `esp*`.

### `holy_dps(cat, ids, ctx) -> dict`

Single-target holy damage per second of the items `ids` (copies repeated), with a breakdown per effect. Every term is
the formula in `docs/FORMULAS.md`; `T(x)` = `catalog.totals(cat, ids)[x]`.

```
cooldown  = max(0.5, max(floor, baseHolyCooldown / (1 + T(holyCooldown)/100)))
floor     = HolyFervorDuration() if HasHolyFervor() else 0
duration  = baseHolyDuration * (1 + T(holyFervorDuration)/100)
casts     = 1 / cooldown                                (per-activation effects)
uptime    = min(1, duration / cooldown) if HasHolyFervor() else 0   (fervor effects)
DM        = DamageMultiplier()
HolyDmg   = T(holyDamage) + gold/1000 * T(goldToHolyDamage)

bash      = round(T(holyBashAmount)) * Armor() * 3                   * casts * (1 + shadow)
bullet    = [T(holyBulletDamage) > 0] round(HolyDmg + T(holyBulletDamage) * DM)   * casts
collapse  = round(T(holyCollapseDamageMultiplier)/100 * MaxHP() * DM) * lane      * casts
hammer    = (T(holyHammer) + 4000 * epiphany) * DM * 1/s              * uptime * (1 + shadow)
laser     = T(holyLaser) * (DamageDuringFervor() + T(holyLaser)) * shots/s during fervor * uptime * (1 + shadow)

fervor    = (GunDPSDuringFervor() - GunDPS()) * uptime   (only what holy adds to the gun: the fervor fire rate
            boost, holy damage, holy weight; the gun's normal damage is not counted)

total     = (bash + bullet + collapse + hammer + laser + fervor) * (1 + echo)
echo      = T(echoDamage)/100,  shadow = T(shadowDamageMultiplier)/100
lane      = (1 + 0.5 + 0.25) / 3, or (1 + 0.75 + 0.5) / 3 with holyCollapseLessReduction
```

- `HasHolyFervor()` is `catalog.HOLY_FERVOR` (the game's list).
- `Armor()` and `MaxHP()` are `catalog.vitals` (already the game's formulas).
- `DamageDuringFervor()` = `Damage()` (FORMULAS "Damage") with one active fervor, so `+ HolyDmg`.
- Shots per second during fervor: the fire-rate formulas of FORMULAS "Fire rate" (reload time, `ReloadSpeedMultiplier`
  with `holyFervorReloadSpeedMultiplier` x 1 active fervor, `WeightDivider` with `holyWeight`). Burst, side cannons and
  portal extra bullets are left out unless the builder confirms in the code that lasers strike on them (FORMULAS says
  lasers strike on portal extra bullets and shadow copies; shadow copies are the `(1 + shadow)` factor).
- Ignored on purpose, each a one-line comment in the code: the boss fight's cooldown halving (scales every effect
  alike), Epiphany's cooldown division (`epiphany` = 0 unless `ctx` gives the Epiphany level; if the reader has it, use
  it), temporary buffs, holy charges (no item gives them), the Hammer manager's on/off flag (assumed on).
- Full-HP bonuses (`maxHPDamageMultiplier`, `maxHPFireRateMultiplier`) count only when `ctx` says hp == max HP.

`GunDPS()` = Damage() x shots per second (FORMULAS "Damage" and "Fire rate", main gun only); `GunDPSDuringFervor()` the
same with one active fervor (`+ HolyDmg` in Damage(), `holyFervorReloadSpeedMultiplier` and `holyWeight` in the fire
rate). Echo applies to bullets, so the `(1 + echo)` factor covers this term too.

Returns `dict(total, parts={bash, bullet, collapse, hammer, laser, fervor}, cooldown, uptime, casts, echo, shadow)`.

### `gain(cat, ids, ctx, option) -> dict`

`after = holy_dps(ids + [option])`, `before = holy_dps(ids)`:
`dict(id, name, kind, value, pct, why, short)` where `value = after.total - before.total` (holy damage per second),
`pct = value / before.total` (None when before is 0), and `why`/`short` are the reason words (below). This is the only
measure the advice uses. A gem, trinket and rune all go through the same function.

What falls out without rules (worth a test each): the first holy rune always has a positive gain; a 2nd Holy Bash
gains more than the 1st (hits x armor); holy cooldown at the fervor floor gains 0; fervor duration with only
Bash/Bullet/Collapse gains 0 (and below 0 at the floor, since it raises the floor); Echo multiplies everything; armor
helps only with Bash; a holy-requirement trinket gains 0 with no holy rune.

### Why-words

Short, the same text on the overlay and in the log (the log record also carries `before`, `after` and the parts):

- a gain: `+45% holy` (pct), or `starts Holy` when before is 0;
- the effect it feeds when it is not itself a holy rune: `armor → Bash`, `cooldown → all`, `duration → Laser`;
- nothing: `nothing for Holy` / `nothing for Bash` (naming the held holy runes when there is one or two).

The overlay keeps its current shape kinds; only the strings change.

## The decisions: `tools/advice.py`

Kept as they are: `rune_pool`, `gate_pairs`, `RUNE_GATES_PER_FLOOR`, `persistent` (moved from `archetypes.py`), the
encounter planning in the overlay, the `decide` logging. Every function below ranks by `holy.gain`.

| Decision | Advice |
|---|---|
| Gate (`gate_choice`) | Take the option with the biggest gain. All gains <= 0: no pick ("No Holy option"). |
| Rune gate reroll (`gate_reroll`) | With dice: reroll when no offered rune has a gain > 0, else take the best. (Binary: no expected-value margin, no check of what the pool holds: the user judged "no helpful rune left in the pool" too rare to handle.) |
| Permanent pick after a boss (`rank_runes` replacement) | Biggest gain, judged on `persistent` items (what survives the boss). `pick_alternative` goes. |
| Rune wall / page seller (`ban_advice`, `rune_plan`, favors) | Every page gets one of three marks, judged on `persistent` items: **Ban** every rune with gain <= 0 (it distinctly does not help Holy; the game has no ban limit, so no count or cap). **Favor** the runes that grow what you already hold: their gain comes from a holy effect already in `before.parts` (a copy of a held holy rune, a scaler of one, Echo, Shadow). **Leave** the rest that still help Holy (gain > 0 only through a holy effect you do not hold yet, e.g. a new holy rune): neither ban nor favor. Before the first holy rune nothing is favored and every holy rune is left. The page seller uses the same mark per page. |
| Shop (`shop_plan`) | Buy every item with gain > 0, best first, while the purse pays. Reroll with a die when the shop's pool (not owned, not on the shelf) holds an item with gain > 0 the purse can still pay for; otherwise keep the dice. "only one item per visit" keeps its rule (the best buy only). |
| Cups (`pick_gem`) | The gem with the biggest gain; none > 0: no advice. |
| Gem handover (`gems_to_hand_over`) | A pile you hold enough of, the gem whose loss costs least holy damage (smallest `before - holy_dps(ids minus one)`), ties to the bigger pile. |
| Turks deal (`turks_deal`) | The offer with the biggest gain; `ok` when its gain beats the holy damage lost by handing over the gems asked. |

Removed from the shop: credit buying (`sell_reach`, selling teeth and gems), the rich-purse and probability rules, the
"no build chosen" roll. Removed from gates: margins, the risky-rune rule, Goliath's keep rule.

## The overlay

- `esp.py` / `esp_panel.py`: the panel's build word comes from `holy` instead of `A.describe`: `Holy` plus the held
  holy runes as single words (`Bash`, `Laser`, ...), or `No Holy` before the first holy rune. Rosaries and speed
  unchanged.
- `esp.py` rune pick and `esp_shop.py`: call the new `advice` functions; rows keep `id`, `name`, `value`, `why`,
  `short` so the drawing code changes only where it read build-only keys (`archetype`, `build`, `fit`, `state`,
  `hunt`, `sell`, `either`). The builder removes those reads.
- The HP ring and danger marks keep using `catalog.vitals` (display only).

## Removed

- `tools/archetypes.py`, `config/archetypes.json`.
- In `tools/catalog.py`: `offense_gains`, `survival_needs`, `damage_need`, `damage_power`, `typical_enemy_hp` (if
  nothing else uses it), `holy_share`, `base_damage_share`, `holy_cooldown_gain`, `gem_label` callers that only served
  the engine. Kept: `Catalog`, `norm_id`, `item_kind`, `totals`, `vitals`, `HOLY_ON`, `HOLY_FERVOR`, `has_holy`,
  `has_blood` (used by `rune_pool`), `gem_of_bonus` if still used.
- `tools/selfcheck.py`: the archetype checks (ids the config names, unplaced runes). A replacement check: every bonus
  type `holy.py` reads exists in the catalog's bonus types.
- Tests: `tests/test_archetypes.py`, the archetype parts of `tests/test_advice.py`, `tests/test_catalog.py` and
  `tests/test_overlay.py`, `tests/test_selfcheck.py`'s archetype cases. `FollowTheAdvice` tests stay, rewritten on
  `holy.gain`.
- Docs: `CLAUDE.md` (architecture: build advice section), `README.md` (what the advice does), `docs/DATA_MAP.md`
  references, `docs/PLANS.md` items that assume archetypes; a `CHANGELOG.md` section at release time.

## Tests

- `tests/test_holy.py`: each effect against a hand-worked example from the formulas (synthetic catalog, as the other
  tests): Bash with 1 and 2 copies, Bullet, Collapse lanes with and without the extension, Hammer and Laser with
  uptime < 1 and at the floor, Echo and Shadow factors, cooldown floor, the 0.5 s minimum; plus the "falls out" list
  above.
- `tests/test_advice.py`: one test per decision row in the table, including "gate with nothing for Holy and dice ->
  reroll", "no dice -> no pick", "shop with nothing helping -> skip", wall favors and ban.
- `tests/test_overlay.py`: the existing `FollowTheAdvice` tests kept and adapted; the all-features-on test unchanged.

## Left to the builder

- Exact strings of the why-words within the rules above.
- Where the panel's holy rune words come from (the catalog's English names, stripped of "Holy ").
- Whether `persistent` lives in `advice.py` or `holy.py`.
- How the `decide` record lays out the breakdown, as long as `run_report.py` still prints gate, rune, wall and shop
  decisions with their reason.
- Whether lasers strike on burst / side-cannon / portal bullets: check `PlayerWeapon.Fire` with
  `tools/il2cpp_code.py` and record the answer in `docs/FORMULAS.md` before counting them.
- Whether the shadow copies the charged Holy Bullet: same, and count `(1 + shadow)` on `bullet` only if it does.
- (Designer's call) Holy bonus types with no formula yet (`widerHolyBash`, `shadowHasArmor`, `holyArmor`, `holyPierce`,
  `holyMovespeed`, `holyWeight`, `holyGemBuff`, `priestsGive2Gems_Holy`): read each in the game code. One that changes
  holy damage (e.g. `holyArmor` raising Armor() for Bash during fervor) gets its term in `holy_dps`; the rest count 0.
  Record each answer in `docs/FORMULAS.md`.
