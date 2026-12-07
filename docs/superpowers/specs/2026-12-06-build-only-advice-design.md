# Build-only advice: remove the stat model

Date: 2026-12-06. Status: approved (approach B, "split by job").

## Intent

The mod advises on **build decisions only**: the runes that make a build (the archetypes in
`config/archetypes.json`) and the items and gems that work with them. The old stat model (damage, fire rate,
kills per second, "body kills per minute", value per 1000 gold) is removed with all its tuning. The build engine
will keep being revised; it must be easy to find and change.

## Goals

- One measure for every decision: **build value**, how much an item is worth to the build, with a reason and
  the archetype it serves, or *nothing* (the mod stays silent).
- Rune gates, the permanent pick, the rune wall, the page seller, rune gate rerolls, the shop, cups, the Turks
  deal and the gem handover all decide from build value.
- Code split so each module answers one question.
- Danger marks and the HP ring keep working (they need armor and max HP).

## Non-goals

- Tuning the archetypes themselves (later, outside this rework).
- Any advice not tied to the build.

## Anti-goals

- Advice that sounds sure about things the mod no longer models (stat gains, "nothing here is worth its
  price" for non-build items).
- A framework: no plugin system, no classes where a function does.

## Decisions (from the conversation)

- Remove the stat calculations and `config/build_rules.json`.
- Keep the armor and max HP formulas for danger marks and the HP ring.
- **A choice with nothing for the build gets no advice**: no gate mark for two off-build gems, no star in a shop
  without build gear (the plaque says skip, or reroll for build gear), no cup star.
- Approach B: `builder.py` is replaced by `catalog.py` (game data + vitals) and `advice.py` (decisions);
  `archetypes.py` stays the build engine and gains `build_value`.

## Approaches considered

- A. Strip in place in `builder.py`: smallest diff, but the module stays a grab bag with a misleading name.
- **B. Split by job (picked)**: `catalog.py`, `archetypes.py`, `advice.py`. Each file answers one question; the
  rework touches every call site anyway, so the churn is cheap now.
- C. Two modules (`catalog.py`, one big `build.py`): fewer files, but ~500 lines mixing "what a build is" with
  "what to do in a shop".

## Design

### Modules

| Module | Answers | Contents |
|---|---|---|
| `tools/catalog.py` | What is in the game? | `Catalog` (items, texts, shops, enemies, player settings), `norm_id`, `item_kind`, `totals`, `has_holy`, `has_blood`, `gem_of_bonus` (gem-buff mapping as a constant: it is a game fact), `vitals(cat, ids, ctx)` -> `{hp, armor}` |
| `tools/archetypes.py` | What is a build, and what is an item worth to it? | config, `persistent`, `commitment`, `fit`, `build_archetype`, `build_items`, `build_gems`, `describe`, **`build_value`**, `rank_runes` |
| `tools/advice.py` | What should the player do? | `gate_choice`, `rune_pool`, `gate_reroll`, `ban_advice`, `rune_plan`, `shop_plan`, `gems_to_hand_over`, `pick_gem` (cups) |

`builder.py`, `config/build_rules.json` and `tests/test_shop.py` (stat tests) are deleted. Imports go one way:
`catalog` <- `archetypes` <- `advice` <- `esp`.

### Build value (the one abstraction)

`archetypes.build_value(cat, ids, ctx, iid, next_floor=False)` returns a row
`dict(id, name, value, why, archetype)`; `value` is on one 0-100 scale, `None` = nothing to say.

- **Rune:** `fit(...) * 100` (today's fit: core / support / flexible pick / off-build, timing, prerequisites,
  wave/boss balance). Never `None`; negative = works against the build.
- **Trinket or gem that is build gear** (`build_items`: the archetype's trinkets, bonuses, gem multipliers,
  the extension trinket of a core or owned rune; or a gem in the archetype's `gems`): `gear` value from config
  (default 50), minus its position in the archetype's `gems` list for gems so the list order breaks ties.
- **Anything else:** `None`.

`rank_runes` keeps its signature minus `stats_rows`, value = build value. The 70/30 blend goes.

### Decisions (advice.py)

- **Gate:** rank both sides by build value. Rows with `None` keep it; `gate_shapes` already draws nothing when
  the best row has no value. The stat-era horizon factor and the one-gate look-ahead go (my call: the look-ahead
  existed to pair a rune with its stat gem; with build value it rarely changes the pick).
- **Rune gate reroll, rune wall, page seller, bans:** unchanged logic over build values. Thresholds rescale from
  the old blended units (0.7 x fit x 100 + 0.3 x stats) to fit x 100: reroll margins `[25, 15, 8]` ->
  `[35, 20, 12]`, wall `favor_min` 15 -> 20 (my call; tune later).
- **Hystery / Passion:** always count against the build (`risky.value`). The "unless survivability is
  excellent" escape used the stat model, so it goes (my call).
- **Shop** (`shop_plan(cat, ids, ctx, shelf, pool, k, dice)` replaces `shop_rows`, `shop_buys`, `shop_reroll`,
  `_reroll_after_buys`, `worth_buying`, `rank_shop`, `rate_offer`): buy every affordable item on the shelf with
  a build value at or above `shop.worth_min` (default 30; runes count too, since a core rune is 57+), best value
  first, while the purse pays. Then, with dice: reroll when build gear you can still afford after those buys is
  in the shop's pool (not owned, not on the shelf) and your dice give `shop.build_chance` or more of seeing it.
  Returns `dict(buys, reroll, hunt, hope, p_build, p_hunt, dice, why)`. The "rich", "expected value" and
  margin rules go. Nails need no special rule: a nail is only bought when it is build gear.
- **Gem handover** (vendors, Turks cost): never give the build's gems while others cover the count; among the
  rest give from the biggest pile; if only build gems are left, the one last in the archetype's `gems` list.
- **Cups:** star the cup holding the build gem with the highest value; no star when no cup holds one.
- **Turks deal:** star the best build-gear offer when the gems it costs are not build gems; "Not worth the gems"
  when they are; nothing when no offer is build gear.

### Overlay (esp.py)

- `import builder as B` -> `import catalog as C` and `import advice as AD`.
- Danger marks / HP ring use `C.vitals` (max HP and armor), memoised per build as today.
- Info panel: the amber "Stats" row (`need_text`) goes.
- Shop plaque: the "rich" and "a new shop is likely better" lines go; "Hunting <build> gear" and the odds stay.
- Every decision keeps its log line (`runes:`, `gate:`, `shop:`), now with build values.

### Other files

- `tools/selfcheck.py`: the "bonus types without a value" check goes; instead it warns about ids named in
  `config/archetypes.json` that are missing from the catalog (renamed after a game update) and about runes
  named nowhere in it (new runes the engine cannot place).
- `tools/make_release.py` `TOOLS`: `builder.py` out, `catalog.py` and `advice.py` in; `build_rules.json` out.
- `config/archetypes.json`: `blend` and `risky.min_body` go; `gear` value and `shop.worth_min` come in; the
  `_about` texts that mention stats are rewritten.
- Docs: `CLAUDE.md` architecture, `README.md` (trust table, rune advice ranking, shop, panel rows, Hystery and
  Passion), `docs/FORMULAS.md` (note that only armor and max HP are used now; the rest stays as reference).

## Testing

- Delete the stat tests (`tests/test_shop.py`, stat-dependent cases in `tests/test_archetypes.py`).
- New tests for: `build_value` (rune, gear trinket, build gem, non-gear = None), gate with two off-build gems
  = no advice, shop buys only build value >= worth_min, shop rerolls to hunt gear, gem handover protects build
  gems, cups star only a build gem, `vitals` max HP and armor.
- Existing `FollowTheAdvice` tests in `tests/test_overlay.py` must still pass (advice planned once).

## Left to the builder

- Exact wording of log lines and the shop plaque's second line.
- Whether a tiny helper for "affordable" lives in `advice.py` or inline.
