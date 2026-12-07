# Build-only advice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove the stat model; every piece of advice comes from one build value per item.

**Architecture:** `builder.py` splits into `catalog.py` (game data + armor/max HP) and `advice.py` (decisions);
`archetypes.py` gains `build_value`. Imports go one way: catalog <- archetypes <- advice <- esp.

**Tech Stack:** Python 3.11+, unittest, no new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-06-build-only-advice-design.md`

## Global Constraints

- English only in code, comments, docs, config.
- Every decision keeps a log line (`runes:`, `gate:`, `shop:`); no bare `except: pass`.
- Advice the player acts on stays planned once per encounter (`esp.Encounter`); `FollowTheAdvice` tests must pass.
- Build value scale 0-100, `None` = no advice. Config defaults: `gear` 50, `shop.worth_min` 30,
  `reroll.margin` `[35, 20, 12]`, `wall.favor_min` 20, `shop.build_chance` stays 0.35.
- New modules go in `make_release.TOOLS`.
- Each task leaves `python -m unittest discover tests` green.

## Review Focus

- A gate with two off-build gems: no check mark and no demon line (test in Task 4, `gate_shapes` with value None rows).
- A shop shelf with only non-build items and no dice: plaque says skip, nothing starred (Task 3 `shop_plan` test).
- Gem handover when you hold only build gems: still names a gem, the last in the archetype's `gems` list (Task 3).
- No archetype at all (open build): trinkets and gems get `None`, runes still ranked by flexible picks (Task 2).
- An item id missing from the catalog on a gate or shelf: row with `value None`, no crash (Task 3).

---

### Task 1: catalog.py (game data and vitals)

**Files:**
- Create: `tools/catalog.py`, `tests/test_catalog.py`
- Modify: `tools/builder.py` (re-export from catalog until Task 4 deletes it), `tools/build_helper.py`

**Interfaces:**
- Produces: `Catalog`, `ROOT`, `TEXT_COLUMN`, `norm_id(iid)`, `item_kind(cat, iid)`, `totals(cat, ids) -> Counter`,
  `has_holy(S)`, `has_blood(S)`, `gem_of_bonus(cat, btype) -> str | None`, `GEM_BUFF_TARGET` (dict, from
  `build_rules.json` `gemBuffTarget`), `vitals(cat, ids, ctx) -> dict(hp=float, armor=int)`.

- [ ] Step 1: tests `test_vitals_base_hp_and_armor` (no items: hp = baseHP 600, armor 0), `test_vitals_marks_and_health_multiplier` (2 marks + healthMultiplier 50 -> (600 + 2*10) * 1.5), `test_vitals_armor_multiplier` (armor 10, armorMultiplier 50 -> 15), `test_gem_of_bonus` (holyGemBuff -> gem_holy, priestsGive2Gems_Holy -> gem_holy, damage -> None). Fake catalog with `settings` and `items`.
- [ ] Step 2: run, expect ImportError.
- [ ] Step 3: move the functions; `vitals` = the MaxHP() and Armor() formulas from `builder.stats` (docs/FORMULAS.md). `Catalog` no longer loads `build_rules.json`.
- [ ] Step 4: `builder.py` imports these from catalog; `build_helper.py` uses catalog. Full suite green.
- [ ] Step 5: commit.

### Task 2: build_value in archetypes.py

**Files:**
- Modify: `tools/archetypes.py`, `config/archetypes.json`, `tests/test_archetypes.py`

**Interfaces:**
- Consumes: catalog (Task 1).
- Produces: `build_value(cat, ids, ctx, iid, next_floor=False) -> dict(id, name, value, why, archetype, fit)`;
  `rank_runes(cat, ids, ctx, options, next_floor=False)` -> rows like build_value, best first.

- [ ] Step 1: tests `test_rune_value_is_fit_times_100`, `test_build_trinket_has_gear_value` (50), `test_build_gem_value_follows_gems_order` (gem_holy 50, gem_armor 49 for Holy), `test_non_gear_item_is_none`, `test_open_build_gear_is_none`, `test_risky_rune_always_counts_against`; remove `RiskyRunes.test_allowed_when_survivability_is_excellent` and stat assumptions in `Ranking`.
- [ ] Step 2: run, expect failures.
- [ ] Step 3: implement; `fit` drops `_body_with`; config: drop `blend`, `risky.min_body`; add `"gear": 50`; rewrite `_about` texts.
- [ ] Step 4: suite green (builder still uses rank_runes without stats_rows).
- [ ] Step 5: commit.

### Task 3: advice.py (decisions)

**Files:**
- Create: `tools/advice.py`, `tests/test_advice.py`
- Modify: `tests/test_archetypes.py` (move GateReroll, VendorGems, GateGems, ShopReroll, Bans to test_advice, rewritten)

**Interfaces:**
- Consumes: Tasks 1-2.
- Produces: `gate_choice(cat, ids, ctx, options) -> rows`; `rune_pool(cat, ids, unlocked=(), banned=())`;
  `gate_reroll(cat, ids, ctx, offered, dice, unlocked=(), banned=())` (same dict as today);
  `ban_advice(...)`, `rune_plan(...)` (same signatures as builder's);
  `shop_plan(cat, ids, ctx, shelf, pool, k, dice) -> dict(buys=[row], reroll, hunt, hope, p_build, p_hunt, dice, why)`
  (`buys` rows carry `id, name, value, archetype, price, currency`);
  `gems_to_hand_over(cat, ids, ctx, count) -> gem id | None` (one gem type for the whole count, as esp uses it);
  `pick_gem(cat, ids, ctx, gems) -> gem id | None`; `gem_cost_ok(cat, ids, ctx, gem) -> bool` (not a build gem).

- [ ] Step 1: tests: gate two off-build gems -> best value None; gate build gem wins; reroll cases from today (margins rescaled); shop buys only value >= 30 affordable, best first; shop with no gear and no dice -> no buys, no reroll; shop hunts gear in pool with dice (p_hunt >= 0.35); shop buys gear then rerolls for more gear the purse still pays; unknown id -> value None; handover protects build gems, biggest pile, only-build-gems case; cups pick_gem None without build gem; ban targets a diluting rune.
- [ ] Step 2: run, expect ImportError.
- [ ] Step 3: implement per spec "Decisions".
- [ ] Step 4: suite green.
- [ ] Step 5: commit.

### Task 4: switch the overlay, delete builder

**Files:**
- Modify: `tools/esp.py`, `tests/test_overlay.py`, `tools/make_release.py`
- Delete: `tools/builder.py`, `config/build_rules.json`, `tests/test_shop.py`

- [ ] Step 1: update overlay tests that patch `builder` to patch `advice`; add `test_gate_without_build_value_draws_nothing`; panel test asserts no 'Stats' row.
- [ ] Step 2: esp: imports, `C.vitals`, drop `need_text` row and 'Stats' icon, shop plaque lines (rich / likely better go), cups via `pick_gem`, Turks via `build_value` + `gem_cost_ok`, handover via `gems_to_hand_over`.
- [ ] Step 3: delete files, update TOOLS and CONFIG in make_release; grep shows no `builder` left in tools/ and tests/.
- [ ] Step 4: suite green; `python tools/build_helper.py --selftest` passes.
- [ ] Step 5: commit.

### Task 5: selfcheck and docs

**Files:**
- Modify: `tools/selfcheck.py`, `CLAUDE.md`, `README.md`, `docs/FORMULAS.md`, `AGENTS.md` if it names builder

- [ ] Step 1: selfcheck: drop the bonus-type check and its bundle index entry; add checks for archetype ids missing from the catalog and runes named nowhere in archetypes.json; `python tools/selfcheck.py` runs.
- [ ] Step 2: docs updated per spec "Other files".
- [ ] Step 3: suite green; commit.
