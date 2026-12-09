# How the advice works

A high-level guide for developers new to the codebase: how the mod decides what to recommend at gates, after a
boss, at the rune wall, in shops and at the gem handover. It names the functions to read; the formulas themselves are
in `docs/FORMULAS.md` and the per-rune behavior in `docs/RUNES.md`.

Status: a working draft, not yet reviewed for release. Update it when the advice rules change.

## 1. One question behind every decision

The mod coaches one build, Holy. Every option it judges (a rune, gem, shop item or wall page) gets the same
question:

> How much holy damage per second would this add, in an average level fight at your current stage?

Gates, shops, the rune wall and the gem handover are different ways of asking that question. Side cannons,
Bloodshots and the boss fight are not counted.

## 2. Three layers, each importing only the one below

| Module | Job |
|---|---|
| `tools/catalog.py` | What exists in the game: items, their bonuses, `totals(ids)` (the bonuses of everything held, summed). |
| `tools/holy.py` | The calculator: `holy_dps(ids)` = your holy damage per second; `gain(ids, option)` = what one option adds. |
| `tools/advice.py` | The decisions: turns `gain` numbers into favor, ban, buy, reroll or give. |

The overlay (`tools/esp_level.py` for gates, `tools/esp_shop.py` for shops, the rune wall and gems) only draws what
`advice` returns. Imports go one way: catalog <- holy <- advice <- esp.

## 3. The calculator (`holy.holy_dps`)

1. **Sum the bonuses** of everything held into `T` (for example `T['holyLaser']` = the number of Laser copies).
2. **Compute each holy effect** with the game's own formulas, read from its machine code (`docs/FORMULAS.md`):

   | Part | What it is |
   |---|---|
   | Bash | An armor-based hit on the enemies near you, on each holy trigger. |
   | Bullet | The next shot after a trigger hits harder and pierces further. |
   | Collapse | Hits every enemy from both walls in, scaled by your max HP. |
   | Cleanse | The game's code calls it holy hammer: a hit about once a second around you while fervor is on. |
   | Laser | While fervor is on, beams replace the gun's bullets and hit every enemy in your lane; each side cannon fires its own full-damage beam at an angle. |
   | Fervor | What fervor adds to the gun (more damage or fire rate while it is on). |
   | Fire, Plague | Stacks every holy hit and laser strike leaves on each enemy it hits; they tick over a few seconds. Only the stacks beyond those the gun would leave anyway count. |

3. **Scale by the crowd.** `holy.CROWD` holds the measured enemy counts, HP and deaths near you per stage, logged by
   `tools/crowd.py` during real runs (`python tools/run_report.py --crowd`). Each effect hits as many enemies as it
   really reaches. Damage beyond an enemy's HP is discounted with a soft cap (`land()`), so early on reaching more
   enemies beats hitting harder.
4. **Add the multipliers:** Echo repeats hits, Shadow copies some of them, Lightning chains them to more enemies.

`holy.gain` = `holy_dps(held + option)` - `holy_dps(held)`, plus a few words of why:

| Words | Meaning |
|---|---|
| `Starts Holy` | You have no holy effect yet; this gives you one. |
| `+46% holy: Bash` | Adds 46% to your holy damage; Bash is what grows. |
| `Nothing for Laser` | Adds nothing to the holy effects you have. |
| `Hurts Laser` | Lowers your holy damage (weight slows the gun, so the laser fires less). |

The overlay shows the words only; the log has the numbers too. With the context flag `single`, the calculator gives
the old one-enemy number instead of the crowd number; it is logged beside every option for comparison.

## 4. The decisions (`advice.py`)

| Where | Function | Rule |
|---|---|---|
| Gate (pick one of two) | `gate_choice`, `gate_reroll`, `keeper` | Take the bigger gain. Before you hold any holy effect, a rune good for many holy builds (`keeper`: +5% or more, `KEEPER_SHARE`, for at least two of Bash, Bullet, Collapse, Cleanse and Fervor (Holy Laser and Holy Fervor as one: both work only during fervor); Lightning, Echo, Fire, Plague, Shadow, Destroyer, Pierce) is the pick ('For Bash, Fervor', in green) and keeps the dice. If neither helps Holy, reroll while you have dice, but once you hold Holy only when a fresh pair is expected to be worth 10% or more (`REROLL_WORTH`, `reroll_worth`: the better of two random runes) of your holy damage, and only while you have fewer than 3 dice (`REROLL_PLENTY`: with 3 or more, or on the last stage, a pair that does not help is always rerolled). Floor runes vanish at the boss, so a rune counts for its stage x0.25 plus what it adds as the permanent pick beyond the best floor rune you hold; the last stage counts in full. A full build keeps its dice; otherwise `fallback` picks something safe (healing below 40% HP, Lightning with a holy effect, gun damage, armor, regen), shown in gold, never the green of Holy advice. |
| Permanent rune after a boss | `rank_runes` | Same as a gate, but `run_gain` averages the gain over the stages ahead: the rune stays for the run. |
| Rune wall / page seller | `wall_marks` | **Favor** if it adds 10% or more (`FAVOR_SHARE`). **Ban** if it adds nothing to your build and nothing to any holy hit (or the Fire and Plague stacks it leaves) of the widest Holy build, so a ban never closes off a future holy rune. **Leave** everything in between. Lightning is never banned. |
| Shop | `shop_plan` | Buy everything that helps, best first, while the gold lasts; reroll when the shelf has nothing and dice are left. |
| Gem handover | `gems_to_give` | Give the gem whose loss costs Holy least, one at a time, at most 3 of one kind while another is left. |
| Turks, single gem | `turks_deal`, `pick_gem` | The option with the bigger gain. |

Two rules apply to all of them:

- **Max HP has a price** (`_price`). A rune that costs max HP (Passion, Hystery, the nails) helps only if the share
  of holy damage it adds is at least the share of max HP it takes (`HP_PRICE` = 1): `+35% holy, -30% HP`, else
  `Not worth -30% HP`. The fallback never picks one.
- **An option that adds nothing does not help.** Every comparison uses `holy.HELPS` (a tiny threshold), never
  exactly zero.

## 5. Two rules that look odd but are deliberate

- **Plan once per encounter** (`plans.Encounter`). Shop shelves, the rune wall, the page seller and the gem handover
  decide their advice when you arrive and only tick items off as you act. Recomputing every frame made the advice
  move as soon as it was followed: buy the starred item and the star jumped to the next one.
- **Never guess a formula.** Every formula and offset comes from the game's code. When a number looks wrong, read
  the code (`python tools/il2cpp_code.py Player HolyHammerSize`) and correct `docs/FORMULAS.md`, rather than tuning
  the number until it looks right.

## 6. Reading or questioning a decision

Every decision is logged with its context and every option's value (the `decide` records, see `AGENTS.md`). After a
run:

```
python tools/run_report.py          # each decision, its options, what was advised and what you took
python tools/run_report.py --crowd  # the crowd measurements that feed holy.CROWD
```

The tests use a synthetic catalog (`tests/holy_cat.py`) and read as a list of the rules: `tests/test_holy.py` for
the calculator, `tests/test_advice.py` for the decisions, the `FollowTheAdvice` tests in `tests/test_overlay.py` for
planned-once advice.

## 7. Known limits of the model

- Lightning assumes every bounce finds a fresh enemy, so it is likely overvalued.
- The laser's length is assumed to be 30.
- All of one cast's Bash hits are assumed to land on the same enemies.
- Armor's survival value is not counted, so the gem handover may give armor away.
- Fire and Plague: lightning bounces, echo and shadow hits also leave small stacks, Plague spreads, and the Fire
  Gem burns an enemy out early; none of that is counted yet. `run_report --crowd` shows the stacks measured on the
  enemies and the damage per second they deal, to compare with the model's `fire` and `plague` parts.
- The crowd figures come from two runs; one Cleanse's radius (3.2) is estimated from the counts measured at 4, 5
  and 6.

## Suggested reading order

This page, then `holy.gain`, `holy.holy_dps`, `advice.wall_marks`, then one `run_report` output next to the code.
