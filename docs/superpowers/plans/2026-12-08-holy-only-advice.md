# Holy-only Advice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the archetype engine with one holy damage calculator built on the game's formulas, and drive every piece of overlay advice from it.

**Architecture:** New `tools/holy.py` computes single-target holy damage per second (`holy_dps`) and what an option adds (`gain`). `tools/advice.py` is rewritten so every decision ranks by `holy.gain`. `tools/archetypes.py` and `config/archetypes.json` are deleted; the overlay's call sites move to `holy` / the new `advice` functions.

**Tech Stack:** Python 3 (Windows), unittest, flat `tools/` modules with `sys.path.insert` imports; `tools/il2cpp_code.py` (capstone) for reading game code.

**Spec:** `docs/superpowers/specs/2026-12-08-holy-only-advice-design.md` (read it first; formulas in `docs/FORMULAS.md`, Holy section).

## Global Constraints

- English only in code, comments, docs; no translation layer.
- LF line endings: edit with the Edit tool, or `open(..., newline='')` in scripts (memory: scripted edits on Windows write CRLF).
- Imports one way: `catalog` <- `holy` <- `advice` <- `esp*`. Do not create another `live.Live`.
- Formulas only from the game's code (`docs/FORMULAS.md`); no weights, no config file for the advice.
- Logging per `AGENTS.md`: `logging.getLogger(<area>)`, per-frame errors via `esp.log_once`, no bare `except: pass`.
- Advice the player acts on stays planned once per encounter (`esp.Encounter`); `FollowTheAdvice` tests keep passing.
- Every overlay feature stays on by default (a test enforces it).
- `make_release.py`: add `holy` to `TOOLS` and `HIDDEN`, remove `archetypes` from both and `config/archetypes.json` from `CONFIG`.
- Tests: `python -m unittest discover tests` must pass at the end of every task.

## Review Focus

1. Ids the catalog does not know (game update renamed an item): `gain` returns value 0 and why `'not in the catalog'`, never raises.
2. `cat.settings` missing a key (old `player_settings.json`): `holy_dps` falls back to the base numbers in this plan (14, 3, 6, 0.2, 600, 10) instead of raising.
3. Live ids with suffixes (`rune_holybash-permanent`): every entry point normalizes with `catalog.norm_id` before looking items up.
4. A gate or shelf with an unknown option next to a known one: ranking still works, the unknown one sorts last.
5. Holding nothing (start of a run, `ids == []`): `holy_dps` total 0, every holy rune is a positive gain with short `'Starts Holy'`, no division by zero in `pct`.

Each has its test in Task 2 or Task 3.

---

### Task 1: Read the remaining holy effects in the game code

Research only; it fixes what Task 2 counts.

**Files:**
- Modify: `docs/FORMULAS.md` (Holy section)

**Interfaces:**
- Produces: a FORMULAS line for each item below, stating what is counted. Task 2 implements exactly what this records.

- [ ] **Step 1:** With `python -I tools/il2cpp_code.py <Class> <Method>` (set `DIS_ALL=1` to read past the first `ret`), find for each:
  - `PlayerWeapon.Fire` (and the laser path, `PlayerLaser` / `HandleLaserDamage`): do lasers strike on burst bullets and side-cannon shots? Record the strikes per main-gun shot.
  - Holy Bullet and the shadow: does the mirror image fire a copy of the charged holy bullet (look where `SpendHolyBullet` / `holyBullets` is read)?
  - `HolyArmorMultiplier` (`holyArmor`), `WiderHolyBash` (`widerHolyBash`), `shadowHasArmor`, `HolyPierce` (`holyPierce`), `HolyMovespeedMultiplier`, `HolyWeight`: which change a holy damage term (e.g. `Armor()` during fervor raising Bash)?
- [ ] **Step 2:** Write each answer in `docs/FORMULAS.md` under "Holy damage sources", one line each: the formula, or "no holy damage effect: counted 0".
- [ ] **Step 3:** Commit.

```bash
git add docs/FORMULAS.md
git commit -m "FORMULAS: laser strikes per shot, shadow and holy bullet, the remaining holy bonuses"
```

---

### Task 2: The calculator `holy.holy_dps`

**Files:**
- Create: `tools/holy.py`
- Create: `tests/holy_cat.py` (synthetic catalog shared by the new tests)
- Create: `tests/test_holy.py`

**Interfaces:**
- Produces:
  - `holy.holy_dps(cat, ids: list[str], ctx: dict) -> dict` with keys `total: float`, `parts: dict[str, float]` (keys exactly `'bash', 'bullet', 'collapse', 'hammer', 'laser', 'fervor'`, each already multiplied by its shadow and echo factors, so `total == sum(parts.values())`), `cooldown: float`, `uptime: float`, `casts: float`, `echo: float`, `shadow: float`.
  - `holy.BONUS_TYPES: tuple[str, ...]`: every bonus type `holy_dps` reads (Task 6's selfcheck uses it).
  - `tests/holy_cat.py`: `class HolyCat` (`items`, `settings`, `name(iid)`), `def ctx(stage=0, gold=0, marks=0, hp=None, permanent=()) -> dict`.
- Consumes: `catalog.totals`, `catalog.vitals`, `catalog.norm_id`, `catalog.HOLY_FERVOR`.

`HolyCat.settings` = `dict(baseHolyCooldown=14.0, baseHolyDuration=3.0, baseDamage=6, baseReloadTime=0.2, baseHP=600, baseHPPerMark=10)`. Items (`typeName`, `bonuses` as `dict(type, amount)`, `unlockable=False`, `rare=False`, `requirementName=None` unless noted, `price` 1000, `currencyName='gold'`):

| id | type | bonuses |
|---|---|---|
| rune_holybash | rune | holyBashAmount 1, armor 30, armorMultiplier 30 |
| rune_holybullet | rune | holyBulletDamage 800, holyBulletPierce 2 |
| rune_holycollapse | rune | holyCollapseDamageMultiplier 4, maxHPPerLevel 200 |
| rune_holyhammer | rune | holyHammer 800, holyHammerSize 1 |
| rune_holylaser | rune | holyLaser 1 |
| rune_holyfervor | rune | holyFervorReloadSpeedMultiplier 300 |
| rune_echo | rune | echoDamage 50 |
| rune_shadow | rune | shadowDamageMultiplier 33 |
| rune_giant | rune | maxHPPerLevel 600 |
| rune_burst | rune | burst 1, baseDamage 2 |
| gem_holy / gem_armor / gem_damage / gem_reload / gem_regen | gem | holyCooldown 3 / armor 10 / baseDamage 1 / fireRate 5 / regen 6 |
| t_cd60 | trinket | holyCooldown 60 (requirementName 'holy') |
| t_cd400 | trinket | holyCooldown 400 |
| t_dur15 | trinket | holyFervorDuration 15 |
| t_holydmg30 | trinket | holyDamage 30 |
| t_collapse_ext | trinket | holyCollapseLessReduction 0.75 |

- [ ] **Step 1: Write the failing tests** in `tests/test_holy.py` (`assertAlmostEqual(..., places=2)`; ctx() unless noted). Expected values are hand-worked from the formulas:

```python
class Effects(unittest.TestCase):
    def test_bash_one_copy(self):          # armor round(30*1.3)=39, 1 hit x 39*3 = 117 per cast, no fervor: cd 14
        self.assertAlmostEqual(dps(['rune_holybash'])['total'], 117 / 14)
    def test_bash_two_copies(self):        # armor round(60*1.6)=96, 2 hits x 288 = 576 per cast
        self.assertAlmostEqual(dps(['rune_holybash'] * 2)['total'], 576 / 14)
    def test_bullet(self):                 # round(0 + 800 * 1) per cast
        self.assertAlmostEqual(dps(['rune_holybullet'])['total'], 800 / 14)
    def test_collapse_lanes(self):         # MaxHP 600+200*1 = 800 -> round(32) x (1+.5+.25)/3
        self.assertAlmostEqual(dps(['rune_holycollapse'])['total'], 32 * 1.75 / 3 / 14)
    def test_collapse_extension(self):     # (1+.75+.5)/3
        self.assertAlmostEqual(dps(['rune_holycollapse', 't_collapse_ext'])['total'], 32 * 2.25 / 3 / 14)
    def test_hammer_uptime(self):          # fervor: uptime 3/14, one hit a second
        self.assertAlmostEqual(dps(['rune_holyhammer'])['total'], 800 * 3 / 14)
    def test_hammer_at_the_floor(self):    # cd 14/5 = 2.8 < duration 3 -> cd 3, uptime 1
        d = dps(['rune_holyhammer', 't_cd400'])
        self.assertAlmostEqual((d['cooldown'], d['uptime'], d['total']), (3.0, 1.0, 800.0))
    def test_laser(self):                  # 5 shots/s x (Damage 6 + 1) x 3/14
        self.assertAlmostEqual(dps(['rune_holylaser'])['total'], 5 * 7 * 3 / 14)
    def test_fervor_adds_to_the_gun(self): # gun 6 x 5 = 30/s, in fervor 6 x 20 = 120/s: (120-30) x 3/14
        self.assertAlmostEqual(dps(['rune_holyfervor'])['parts']['fervor'], 90 * 3 / 14)
    def test_echo_multiplies_every_part(self):
        self.assertAlmostEqual(dps(['rune_holybash', 'rune_echo'])['total'], 117 / 14 * 1.5)
    def test_shadow_on_bash_not_collapse(self):
        d = dps(['rune_holybash', 'rune_holycollapse', 'rune_shadow'])
        self.assertAlmostEqual(d['parts']['bash'], 117 / 14 * 1.33)   # Bash's armor here is from its own copy only
        self.assertAlmostEqual(d['parts']['collapse'], 32 * 1.75 / 3 / 14)
    def test_half_second_minimum(self):    # no fervor, 14/31 = 0.45 -> 0.5
        self.assertAlmostEqual(dps(['rune_holybash'] + ['t_cd400'] * 8)['cooldown'], 0.5)
    def test_nothing_held(self):
        self.assertEqual(dps([])['total'], 0.0)
    def test_unknown_and_suffixed_ids(self):
        self.assertAlmostEqual(dps(['rune_holybash-permanent', 'no_such_item'])['total'], 117 / 14)
    def test_missing_settings_fall_back(self):
        cat = HolyCat(); cat.settings = {}
        self.assertAlmostEqual(holy.holy_dps(cat, ['rune_holybash'], ctx())['total'], 117 / 14)
```

`dps(ids, **kw)` = `holy.holy_dps(HolyCat(), ids, ctx(**kw))`. Adjust the collapse/bash-with-shadow cases if Task 1 changed a formula (and say so in the commit).

- [ ] **Step 2: Run** `python -m unittest tests.test_holy -v`. Expected: FAIL (`No module named 'holy'`).
- [ ] **Step 3: Implement `holy_dps(cat, ids, ctx) -> dict` in `tools/holy.py`** exactly as the spec's "The calculator" block and Task 1's FORMULAS lines. Base numbers from `cat.settings` with fallbacks `baseHolyCooldown 14.0, baseHolyDuration 3.0, baseDamage 6, baseReloadTime 0.2` (`catalog.vitals` needs `baseHP 600, baseHPPerMark 10`: pass a settings dict with those defaults merged). Normalize ids with `catalog.norm_id`, drop ids not in `cat.items`. Module docstring names `docs/FORMULAS.md`; each ignored effect (boss halving, Epiphany unless `ctx['epiphany']`, buffs, charges, Hammer flag) is a one-line comment.
- [ ] **Step 4: Run** `python -m unittest tests.test_holy -v`. Expected: PASS.
- [ ] **Step 5: Commit.**

```bash
git add tools/holy.py tests/holy_cat.py tests/test_holy.py
git commit -m "holy.py: holy damage per second from the game's formulas"
```

---

### Task 3: `holy.gain`, the why-words and the panel words

**Files:**
- Modify: `tools/holy.py`
- Modify: `tests/test_holy.py`

**Interfaces:**
- Produces:
  - `holy.gain(cat, ids, ctx, option: str) -> dict` with keys `id, name, kind, value: float, pct: float | None, before: float, after: float, grows: list[str], why: str, short: str`. `grows` = part words (`PART_WORDS`) whose part was > 0 before and is larger after. `value = after - before`; `pct = value / before` or None when `before == 0`.
  - `holy.PART_WORDS = {'bash': 'Bash', 'bullet': 'Bullet', 'collapse': 'Collapse', 'hammer': 'Hammer', 'laser': 'Laser', 'fervor': 'Fervor'}`
  - `holy.held(cat, ids, ctx) -> list[str]`: `PART_WORDS` of the parts > 0, in `PART_WORDS` order.
  - `holy.describe(cat, ids, ctx) -> dict(state: 'holy' | 'none', name: 'Holy' | 'No Holy', words: list[str], total: float)`.
  - `holy.HELPS = 1e-9`: an option helps when `value > HELPS`.

Why-word rules (exact copy):
- helps and `before == 0`: short `'Starts Holy'`.
- helps: short `'+%d%% holy' % round(pct * 100)`; why = short, plus `': ' + ', '.join(grows)` when `grows` is non-empty.
- does not help: short = why = `'Nothing for Holy'` when `held` is empty, else `'Nothing for ' + ', '.join(held[:2])`.
- unknown id: value 0, short `''`, why `'not in the catalog'`.

- [ ] **Step 1: Write the failing tests** (class `Gain`):

```python
def test_first_holy_rune_starts_holy(self):      # value > 0, pct None, short 'Starts Holy' (Review Focus 5)
def test_second_bash_gains_more_than_first(self):  # gain(['rune_holybash'], 'rune_holybash').value > gain([], 'rune_holybash').value
def test_cooldown_at_the_floor_gains_nothing(self):  # ids ['rune_holyhammer', 't_cd400'], option 't_cd60' -> value 0, short 'Nothing for Hammer'
def test_duration_without_fervor_gains_nothing(self):  # ['rune_holybash'] + 't_dur15' -> value 0
def test_duration_at_the_floor_costs(self):      # ['rune_holybash', 'rune_holyhammer', 't_cd400'] + 't_dur15' -> value < 0, not helping
def test_armor_helps_only_bash(self):            # gem_armor: > 0 with Bash (grows ['Bash']), 0 with Laser only
def test_giant_helps_only_collapse(self):        # rune_giant: > 0 with Collapse, 0 with Bash ("right now")
def test_echo_grows_every_held_part(self):       # ['rune_holybash', 'rune_holylaser'] + echo -> grows ['Bash', 'Laser'], short '+50% holy'
def test_echo_alone_is_nothing(self):            # [] + 'rune_echo' -> short 'Nothing for Holy'
def test_fervor_makes_damage_count(self):        # gem_damage: 0 with [] , > 0 with ['rune_holyfervor']
def test_unknown_option(self):                   # 'no_such_item' -> value 0, why 'not in the catalog' (Review Focus 1)
def test_describe(self):                         # [] -> ('none', 'No Holy', []); ['rune_holybash','rune_holylaser'] -> ('holy', 'Holy', ['Bash', 'Laser'])
```

- [ ] **Step 2: Run** `python -m unittest tests.test_holy -v`. Expected: the new tests FAIL (`no attribute 'gain'`).
- [ ] **Step 3: Implement** `gain`, `held`, `describe`, `PART_WORDS`, `HELPS` in `tools/holy.py`.
- [ ] **Step 4: Run** `python -m unittest tests.test_holy -v`. Expected: PASS.
- [ ] **Step 5: Commit.**

```bash
git add tools/holy.py tests/test_holy.py
git commit -m "holy.gain: what an option adds to holy damage, and why in a few words"
```

---

### Task 4: Rewrite `advice.py` on `holy.gain`

**Files:**
- Modify (rewrite): `tools/advice.py`
- Modify (rewrite): `tests/test_advice.py` (uses `tests/holy_cat.py`; drop every import of `archetypes` / `test_archetypes`)

**Interfaces:**
- Consumes: `holy.gain`, `holy.holy_dps`, `holy.held`, `holy.HELPS`, `catalog.item_kind`, `catalog.norm_id`.
- Produces (a row is a `holy.gain` dict; shop rows add `price: int`, `currency: 'gold' | 'marks'`):
  - `persistent(cat, ids, ctx) -> list[str]` (moved unchanged from `archetypes.py`).
  - `gate_choice(cat, ids, ctx, options) -> list[row]`: best value first; `rows[0]['pick'] = rows[0] helps and (one row or rows[0].value > rows[1].value)`; when not pick, `rows[0]['either']` = `'No Holy option'` (no row helps) or `'Same for Holy'` (a tie).
  - `gate_reroll(cat, ids, ctx, offered, dice) -> dict | None`: None unless `dice > 0` and `offered` is 2 runes; else `dict(reroll: bool, best: row, dice: int, why: str)`, `reroll = not best helps`, `why = best['why']`.
  - `rank_runes(cat, ids, ctx, options) -> list[row]`: judged on `persistent(...)`, best first (the permanent pick).
  - `wall_marks(cat, ids, ctx, pool) -> dict[str, dict(mark: 'favor' | 'ban' | 'leave', row: row)]`: judged on `persistent(...)`; `ban` when the row does not help, `favor` when it helps and `row['grows']` is non-empty, else `leave`.
  - `offer_rows(cat, ids, ctx, shelf) -> list[shop row]`.
  - `shop_plan(cat, ids, ctx, shelf, pool, dice, only_one=False) -> dict(buys: list[shop row], reroll: bool, dice: int, hope: list[str], why: str)`: buys = helping rows, best first, while the purse (`ctx['gold']`, `ctx['marks']`) pays; `only_one` keeps the best buy only; `reroll` when `dice > 0` and some pool item (not owned, not on the shelf, not bought) helps (judged with the buys added) and costs no more than what is left in its currency; `hope` = names of the best two such items; `why` = `'Holy gear here'` / `'Looking for Holy gear: ' + ', '.join(hope)` / `'No Holy gear here'`.
  - `gem_loss(cat, ids, ctx, gem, n=1) -> float`: `holy_dps(ids).total - holy_dps(ids minus n of gem).total`.
  - `pick_gem(cat, ids, ctx, gems) -> str | None`: the helping gem with the biggest value.
  - `gems_to_hand_over(cat, ids, ctx, count) -> str | None`: held gem types ordered by `(have < count, gem_loss(gem), -have)`; None with no gems.
  - `turks_deal(cat, ids, ctx, offers, gem, need) -> dict(pick: row, ok: bool) | None`: None when you hold fewer than `need` of `gem` or no non-gem offer helps; `ok = pick.value > gem_loss(gem, need)`.
- Removed: `rune_pool`, `gate_pairs`, `expected_gate_best`, `rune_plan`, `ban_advice`, `favor_min`, `wall_config`, `shop_config`, `kept_gems`, `pick_alternative`, `RUNE_GATES_PER_FLOOR`, `_buy` credit logic. Remove `catalog.has_blood` / `BLOOD_ON` if nothing else uses them (grep).

- [ ] **Step 1: Write the failing tests** in `tests/test_advice.py`, one per decision:

```python
test_gate_takes_the_bigger_gain            # ['rune_holybash'], options ['rune_holybash', 'rune_holycollapse'] -> rows[0] Bash, pick True
test_gate_with_nothing_for_holy_is_no_pick # ['rune_holybash'], ['rune_burst', 'rune_giant'] -> pick False, either 'No Holy option'
test_gate_unknown_option_sorts_last        # ['rune_holybash', 'no_such_item'] (Review Focus 4)
test_reroll_when_nothing_helps             # dice 2, ['rune_burst', 'rune_giant'] with ['rune_holybash'] -> reroll True, why 'Nothing for Bash'
test_take_when_something_helps             # dice 2, ['rune_burst', 'rune_holybash'] -> reroll False
test_no_reroll_advice_without_dice         # dice 0 -> None
test_permanent_pick_judges_what_persists   # ids ['rune_holycollapse'] not permanent, ctx permanent=() ; rank_runes(['rune_giant','rune_holybash']) -> Bash first (Collapse does not persist)
test_wall_bans_favors_and_leaves           # ids ['rune_holybash'] permanent; pool [bash, collapse, burst] -> favor Bash, leave Collapse, ban Burst
test_wall_before_any_holy_rune             # ids [] -> every holy rune 'leave', non-holy 'ban', none 'favor'
test_shop_buys_what_helps_best_first       # gold 2500, shelf ['t_cd60', 'gem_regen', 'gem_armor'] with Bash -> buys ['t_cd60', 'gem_armor'] (prices 1000)
test_shop_skips_without_holy_gear          # shelf ['gem_regen'] -> buys [], why 'No Holy gear here', reroll False with dice 0
test_shop_rerolls_for_gear_in_the_pool     # dice 1, shelf ['gem_regen'], pool ['t_cd60'] -> reroll True, hope [cat.name('t_cd60')] (HolyCat.name returns the id)
test_shop_only_one                          # only_one=True -> one buy
test_cups_pick_the_best_gem                # with Bash: ['gem_regen', 'gem_armor', 'gem_holy'] -> the larger of armor/holy by value
test_hand_over_the_cheapest_gem            # ids Bash + 3 gem_armor + 3 gem_regen, count 3 -> 'gem_regen'
test_turks_ok_when_the_offer_beats_the_gems  # Bash + 3 gem_regen, offer 't_cd60' for 3 gem_regen -> ok True (loss 0)
test_turks_not_ok_when_the_gems_cost_more    # Bash + 3 gem_armor, offer 'gem_holy'-free 't_dur15' (gain 0) -> None; offer 't_cd60' for 3 gem_armor -> ok == (pick value > gem_loss(gem_armor, 3))
```

- [ ] **Step 2: Run** `python -m unittest tests.test_advice -v`. Expected: FAIL.
- [ ] **Step 3: Rewrite `tools/advice.py`** with the interfaces above. Module docstring: every decision ranks by `holy.gain` (the spec's decision table).
- [ ] **Step 4: Run** `python -m unittest tests.test_advice tests.test_holy -v`. Expected: PASS. (Overlay tests may fail until Task 5.)
- [ ] **Step 5: Commit.**

```bash
git add tools/advice.py tests/test_advice.py tools/catalog.py
git commit -m "advice.py: every decision from holy.gain"
```

---

### Task 5: Move the overlay and the run report to `holy` / the new `advice`

**Files:**
- Modify: `tools/esp.py` (`decision_context` ~L80-93, rune pick ~L244-247)
- Modify: `tools/esp_common.py` (drop `import archetypes as A`)
- Modify: `tools/esp_panel.py` (`panel_model` ~L38-53, the build heading ~L148 and ~L200-219)
- Modify: `tools/esp_level.py` (`gate_advice` ~L88-115, `reroll_advice` ~L117-139, `reroll_shapes` ~L146-161, gate key ~L95-96)
- Modify: `tools/esp_shop.py` (`rune_pick_marks` ~L111-140, `rune_verdict` ~L175-196, `shop_plan` ~L293-307, `shelf_plan` ~L426-450, `shop_advice_line` ~L462-484, `turks_shapes` ~L503-530, `banwall_verdict` ~L584-612)
- Modify: `tools/run_report.py` (~L160-190)
- Modify: `tests/test_overlay.py`, `tests/test_run_report.py`

**Interfaces:**
- Consumes: Task 3 (`holy.describe`, `holy.held`) and Task 4 (all `advice` functions).
- Produces (what the overlay shows, a few words of why on every first piece of advice):
  - Panel heading: `describe()['name']` (`'Holy'` gold when state `'holy'`, `'No Holy'` parchment otherwise) followed by `describe()['words']`; no stats or weight words.
  - Gate label: `rows[0]['short']` (unchanged path, L304); a non-pick shows `rows[0]['either']`.
  - Reroll plaque: `'↻ Reroll'`, then `info['why']` (P_DIM, 12), then the `'Else: ...'` line as now.
  - Rune pick ring: the name, and under it `best['short']` (P_PARCH, 14 scaled). No alternative ring.
  - Shop plaque: the action line as now, then `rr['why']` (P_PARCH, 15) instead of the sell line.
  - Turks plaque: offer name, gems line, then `deal['pick']['short']`.
  - Wall and page seller: marks from `advice.wall_marks` for every page, planned once per visit as now (page seller: `self.encounter('page seller')` unchanged); the plaque lines read `'Ban Noise · Nothing for Bash'`, `'Favor Holy Bash · +80% holy'` (`row['short']` after a middle dot). `rune_verdict(iid, ids, ctx)` returns the same `(text, colour)` shape, from `wall_marks(..., [iid])`.
  - Decision records (`log_decision`): gate `options` keep `id, name, value, why`; reroll becomes `dict(advised, dice, best, best_value, why)`; rune_pick drops `alt`; shop drops `p_build, p_hunt, hunt, sell` and keeps `buys, reroll, dice, hope, why, options`; wall/verdict records `id, name, value, mark, why`. `decision_context` replaces `build_state` with `holy_dps` (`describe()['total']`) and keeps `build` (`describe()['name']`).
  - Logs: `gate:`, `runes: reroll ...`, `rune pick:`, `shop: plan ...`, `rune wall plan:` lines keep their prefixes and carry value, pct and why.
  - `run_report.py` prints the new fields: `Reroll: yes/no (dice N; best here X +P%) why`, wall lines `Ban/Favor X (value V) why`, shop `Looking for Holy gear: ...` from `hope`.
- The gate memo key drops the coarse HP term (survival is gone): `(left, right, sorted ids, stage, permanent)`.

- [ ] **Step 1: Update the tests first.** In `tests/test_overlay.py`: `InfoPanel` asserts the heading `Holy · Bash · Laser` / `No Holy`; `RerollLine` asserts the plaque lines `['↻ Reroll', 'Nothing for Bash', 'Else: ...']`; `ShopPlaque` asserts the second line is `rr['why']`; `RunePick` asserts the short under the name and one ring only; `RuneWall` asserts every page has a mark and the line format above; `DecisionRecords` asserts the record fields above. `FollowTheAdvice` keeps its assertions (adjust stubs to the new `shop_plan` return keys only). In `tests/test_run_report.py`: the reroll, wall and shop lines above.
- [ ] **Step 2: Run** `python -m unittest tests.test_overlay tests.test_run_report -v`. Expected: the updated tests FAIL.
- [ ] **Step 3: Implement** the overlay and run report changes above. Remove every read of `archetype`, `build`, `fit`, `state`, `hunt`, `sell`, `p_build`, `p_hunt`, `expected`, `margin`, `p_better`, `ban_gain`, `favor_min`, `alt` on advice rows.
- [ ] **Step 4: Run** `python -m unittest discover tests`. Expected: all pass except `tests/test_archetypes.py` and archetype cases in `tests/test_selfcheck.py` / `tests/test_catalog.py` (Task 6 removes them).
- [ ] **Step 5: Commit.**

```bash
git add tools/esp*.py tools/run_report.py tests/test_overlay.py tests/test_run_report.py
git commit -m "Overlay: Holy advice with a few words of why on every plaque"
```

---

### Task 6: Delete the archetype engine and update the docs

**Files:**
- Delete: `tools/archetypes.py`, `config/archetypes.json`, `tests/test_archetypes.py`
- Modify: `tools/catalog.py` (remove `offense_gains`, `damage_power`, `damage_need`, `holy_share`, `base_damage_share`, `holy_cooldown_gain`, `survival_needs`, `typical_enemy_hp` unless still used; docstring), `tests/test_catalog.py`
- Modify: `tools/selfcheck.py` (replace the archetype checks), `tests/test_selfcheck.py`
- Modify: `tools/make_release.py` (TOOLS, HIDDEN, CONFIG), `tests/test_release.py` if it lists files
- Modify: `CLAUDE.md`, `README.md`, `docs/DATA_MAP.md`, `docs/PLANS.md`, `docs/FORMULAS.md` (the fire-rate note about the Status build and `config/archetypes.json`, the header line "advice comes from build archetypes")

**Interfaces:**
- Produces: `selfcheck.holy_gaps(cat) -> list[str]`: bonus types in `holy.BONUS_TYPES` (Task 2) that no catalog item has. A non-empty list is a warning (not an error).

- [ ] **Step 1: Write the failing test** `tests/test_selfcheck.py::test_holy_gaps_names_missing_bonus_types`: a catalog without any `holyLaser` item -> `'holyLaser' in selfcheck.holy_gaps(cat)`; the full `HolyCat` (plus a laser item) -> `[]`.
- [ ] **Step 2: Run** `python -m unittest tests.test_selfcheck -v`. Expected: FAIL.
- [ ] **Step 3:** Delete the files, remove the dead `catalog.py` functions (grep each name across `tools/` and `tests/` first), add `holy_gaps` and wire it where `archetype_gaps` was, update `make_release.py` lists, update the docs: CLAUDE.md's "Build advice only" architecture bullet becomes `holy.py` (calculator from FORMULAS) <- `advice.py`; README says the mod coaches a Holy build and rerolls what does not help it.
- [ ] **Step 4: Run** `python -m unittest discover tests` and `python tools/selfcheck.py`. Expected: all tests pass; selfcheck reports no errors. Also `grep -rn "archetypes" tools tests config` returns nothing but the CHANGELOG history.
- [ ] **Step 5: Commit.**

```bash
git add -A tools tests config CLAUDE.md README.md docs
git commit -m "Remove the archetype engine: the advice is Holy only"
```
