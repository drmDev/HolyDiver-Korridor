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

## Info panel: speed compartment and visual polish

**Idea:** presentation only, no new information. The panel already has a plate (`panel_art.draw_plate`, procedural),
a recessed speed socket and a cyan speed flash; this makes the speed its own framed compartment and the whole thing
read like the game's HUD (prototype: blackened iron, bronze trim, bevelled corners, gothic heading, plain numerals).

**Today (esp_panel.py `info_panel_shapes`, panel_art.py):** heading (Pirata One) with the Rosary count + icon + F4
squeezed at its right end, one stat line, the speed in a socket carved into the plate, a tiny version line under it.

**Steps**
1. **Version out:** drop the `'v' + VERSION` text and the `foot` row; the plate gets 13 px shorter (smaller footprint). The version stays in the log.
2. **Layout:** three zones on one baseline grid, vertically centred: build (heading + stat line, left), Rosary block
   (right of the build, a fixed width so the heading never jumps: count at ~1.4x the current size, icon, F4 hint
   below or beside it in `P_LABEL`, clearly secondary), speed compartment (right, full plate height minus the rim).
   A thin bronze divider between the build and the speed compartment, as in the prototype.
3. **Assets (PNG, reusable):** export `panel_frame.png` (iron rim + bevel + rivets), `panel_face.png` (pitted dark
   face, tileable) and `speed_frame.png` (the compartment: its own bevel and bronze inner line) to `assets/panel/` via
   `panel_art.export`; the overlay 9-slices the frame at the window's scale so only the corners and rim are art and the
   middle stretches. `draw_plate` stays as the fallback and the generator of the shipped files (the existing rule: a
   missing PNG falls back). Dynamic text, numbers and icons are never baked into them.
4. **Typography:** heading stays Pirata One; numbers (Rosaries, speed) switch to a sturdy readable face
   bundled in `assets/fonts` (OFL, e.g. Cinzel or Alegreya SC lining numerals; check licence and add its OFL text like Pirata's), loaded with
   `overlay.load_private_fonts`, new style `'numeral'`. Speed ~1.6x today's size, Rosary count ~1.3x; stat words
   keep the serif but drop to a dimmer amber so the heading and numbers lead (primary: heading, count, speed; secondary: stats, F4, keys).
5. **Speed colours (`speed_status`):** below 1x cool blue-teal, 1x parchment, above 1x warm amber to orange (1.5x, 2x+),
   the auto-slow arrow keeps its pair; error stays red. Chevron icon tinted to match (or one chevron per step).
6. **Change feedback:** `speed_flash` already rings the slot for `SPEED_POPUP`; replace the cyan outline with a short
   fade of the compartment's bronze line to the speed colour (about 0.4 s, redrawn only while active) and keep the popup. No
   persistent animation.
7. **Contrast:** text gets a 1 px dark shadow on the numerals (the overlay's existing outline mechanism) and the face
   stays near-black, so it reads on bright and dark stages; verify on screenshots of a light stage and a dark one.

**Files:** `panel_art.py` (frame/face/compartment generators, export list, loader), `overlay.py` (the `plate` shape
takes the art; `numeral` font style), `esp_panel.py` (layout, speed colours, flash), `esp_common.py` (panel
constants), `make_release.py` (ship the new PNGs and font), `tests/test_overlay.py` (no version text, speed colour
per range, layout fits at 720p/1080p/1440p, plate size independent of content). Preserve: encounter and panel model
untouched, the treasure line, popups, no mascot, nothing removed from earlier cuts re-added.

**Verification:** unit tests plus an offline render of the panel at 720p/1080p to PNG for every state (open,
committed, 0 Rosaries, 0.5x / 1x / 2x, auto-slow, treasure line), then one in-game look.

**Open decisions**
1. Numeral font: one more bundled font (recommended) or the existing sans bold only?
2. Keep the F4 hint beside the icon (current) or under the count (taller, narrower)?
3. Ship panel PNGs as a 9-slice frame (recommended, scales cleanly) or one fixed-size plate per resolution?
