# Plans

Ideas that are designed but not started. Nothing here is implemented.

## Checkpoints and lives (Battletoads-style continues)

**Idea:** the player has 3 lives per run. On a death with lives left, the run restarts from the last checkpoint and
a life is spent. With no lives left the game over is real and normal play resumes.

**Why it is separate:** the helper is read-only toward the game. Respawning needs writes (game memory or the save
file), so this would live beside `tools/dev/`: opt-in, own launcher, never listed in `TOOLS` in `make_release.py`.
The game has a Steam leaderboard (`EndGameUI`); runs that used extra lives must be marked as modded in
`runs/journal.json` and, if possible, kept off the leaderboard.

### Options

| | A. Save-file checkpoint | B. In-memory revive | C. True rewind |
|---|---|---|---|
| How | Copy `SaveFile.data` (JSON in `%USERPROFILE%\AppData\LocalLow\TinyToad\KORRIDOR\`) at checkpoints; after a death restore it and the player clicks Continue | At HP 0 write HP back, brief invincibility, clear nearby enemies (like `tools/dev/devtools.py`) | Restore position, segment and spawn state |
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
2. Existing F-key conventions or a separate launcher with its own `.bat`, like `dev_tools.bat`?
3. Lives reset only on a new run, or also after a boss kill?
