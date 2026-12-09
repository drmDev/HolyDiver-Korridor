# Plans

Ideas that are designed but not started. Nothing here is implemented.

## Checkpoints and lives (Battletoads-style continues)

**Idea:** the player has 3 lives per run. On a death with lives left, the run restarts from the last checkpoint and
a life is spent. With no lives left the game over is real and normal play resumes.

**Why it is separate:** respawning needs bigger writes than the difficulty and the F4 key (game memory or the save
file), so it would be its own opt-in feature in `tools/build_helper.py`, off by default.
The game has a Steam leaderboard (`EndGameUI`); runs that used extra lives must be marked as modded and, if possible, kept off the leaderboard.

### Options

| | A. Save-file checkpoint | B. In-memory revive | C. True rewind |
|---|---|---|---|
| How | Copy `SaveFile.data` (JSON in `%USERPROFILE%\AppData\LocalLow\TinyToad\KORRIDOR\`) at checkpoints; after a death restore it and the player clicks Continue | At HP 0 write HP back, brief invincibility, clear nearby enemies (like the test keys in `tools/build_helper.py`) | Restore position, segment and spawn state |
| Writes | A file, while the game is at the menu | Memory | Lots of memory |
| Risk | Low | Medium (race with the death check) | High (state spread across many objects) |
| Result | Restart from the last room/shop/stage | A second wind in place | Exact respawn |
| Effort | Small | Small to medium | Large |

### Recommended: A first, with a lives counter

1. Checkpoints: snapshot `SaveFile.data` at each shop/catacomb room and each new stage (the game saves there anyway),
   so build, gold, marks and rerolls stay consistent.
2. Lives: a run starts with 3. Watch `GameSave.started` and the `EndGameUI` game-over state (memory reads).
3. Death: lives left → spend one, restore the newest snapshot once the game is at the menu or game-over screen; the
   player clicks Continue. No lives left → do nothing.
4. Reset: a new run or a victory resets the counter and clears the snapshots. Small overlay readout `LIVES ♥♥♥`.
5. B can be layered on later as "retry this boss fight".

### Must be verified before building

- When the game wipes the run's save on death, and whether it rewrites `SaveFile.data` on quit (overwriting a
  restored file). First test: die on purpose and watch the file at each step.
- Steam Cloud (`steam_autocloud.vdf` is in the same folder) may sync an older save over the restored one.
- A restarts from the last room or stage, not from the spot of death; that needs C.

### Open decisions

1. A first (with B/C later) or straight to B?
2. Existing F-key conventions or a separate launcher with its own `.bat`, or a new F-key next to F4?
3. Lives reset only on a new run, or also after a boss kill?

## Holy advice for level crowds, not one target

Status (0.9038): steps 1, 3 and 5 done: `holy.py` counts holy damage in an average level fight per stage
(`holy.CROWD`, measured in run 9), with a soft HP cap and the Eyes priced; the single-target value is logged beside
every option (`[one target ...]` in run_report). Next run: check the calls, then refine the constants (Bash's reach is
now measured directly: `bash15` / `wide15`; priests per stage for every stage). Still open: the laser's length (30
assumed), whether a cast's Bash hits land on the same enemies (assumed: pooled per cast), and step 4.

The Holy calculator (`tools/holy.py`) counted single-target damage, which is the boss case; most of a run is level
combat against groups. Plan:

1. **Measure** (started: `tools/crowd.py`, `run_report --crowd`): once a second of level combat, count the enemies
   ahead within 15 / 30, in the player's lane, within radius 4 / 5 / 6, their HP, and where they stand across the
   track. One or two full runs.
2. **Read the missing code facts:** lane width, Cleanse's size in those units (HolyHammerSize(), read: 3.2 with one
   Cleanse), whether Collapse hits every enemy in a lane, the laser's length, Holy Bullet's real pierce count.
3. **Change the measure** to holy damage per second against a level crowd: each part times the enemies it typically
   reaches (Bash its lane, Collapse lane weights x enemies per lane, Cleanse its radius, Laser its line, Holy Bullet
   pierce + 1 capped by its lane, Lightning +1 per bounce, Portals spread over the lanes, Aura's pierce and short
   reach). One table of constants, documented in docs/FORMULAS.md; the single-target number stays in the log.
4. **Drop the special cases** (advice.NEVER, CHAINS, Lightning's never-ban); the fallback keeps its survival rules.
5. **A cap at the enemy HP the game sends** (measuring: 0.9047, the sampler's `flow`). Run 3 of 2026-12-08 (a
   laser build) thinned its crowd far below `holy.CROWD` (lane30 0.3 to 1.8 vs 4 to 6 in stages 4 to 6) and the
   model's fire part was 2 to 12 times what the stacks measured: the fixed crowd overrates whatever hits many enemies
   once a build outkills what arrives. Plan: delivered = supply x (1 - e^(-potential / supply)), supply = the
   measured arriving max HP per second per stage; then retune FAVOR_SHARE, KEEPER_SHARE and HP_PRICE. The same run
   had 17 burning enemies with 6.9 within 30 ahead: `fire_past30` / `fire_far` settle the laser's length.
   **Done (unreleased, after 0.9049):** `holy.supply_cap` with `CROWD` supply per game second from run 3 of
   2026-12-08 (re-timed by the logged game speed); the sampler counts game seconds from now on. Still open: refine
   the supply from more runs (stage 4 above stage 5 in one run), then retune FAVOR_SHARE, KEEPER_SHARE, HP_PRICE.

## Pricing the Eyes (priests drop two gems)

An Eye (`trinket_priestsgive2gems*`) adds nothing now: it doubles the gems of one priest type for the rest of the
run (docs/FORMULAS.md, Priest gems). Plan: value it as `holy.gain` of N more gems of its type, N = priests of
that type killed per stage (measured: the crowd sampler's `priests` field, `run_report --crowd`) x the stages left
(6 stages in a run, `LevelSettings.levels`). Done in 0.9038 (`holy.eye_gems`, `PRIESTS_PER_STAGE` from stage 5 of
run 9 only: refine with a full run).
