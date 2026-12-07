# KORRIDOR build helper: developer notes

There is no window. `tools\build_helper.py` runs the in-game overlay (gate, shop and rune advice, danger and key-target marks,
the info panel) and the mod itself, which writes game memory: difficulty (`config\difficulty.ini`), game speed
(`config\speed.ini`, `+`/`-`) and the F4 key (+3 Rosaries).
Everything needed for debugging goes to the log: the console and `logs\debug.txt` (rules: `AGENTS.md`, Logging).

## Running
`python tools\build_helper.py`, `kh.bat` or `KORRIDOR Helper.exe`. Stop: End in the game, Ctrl+C or close the console
(stock difficulty values and game speed are written back). F5 in the game reloads the mod. Install check:
`--selftest` -> `logs\selftest.txt`. User guide: README.md (install, keys, settings).

## What goes to the log
* At start: version, difficulty, which overlay parts are on and off (`config\overlay.json`).
* Connecting to the game, and why it failed (each new reason once).
* Run events: state (play/boss/pause/...), stage, gold, marks, HP on every change; items gained and lost.
* Difficulty, game speed and F4: every write to game memory (HP, gems, Rosaries, timeScale).
* Rune advice (`runes:` lines): each ranking, permanent pick and gate reroll decision, with the numbers.
* Overlay errors (each distinct error once, with a traceback), shop state, an available update.

## Where the data comes from
* Item catalog: `data\catalog.json` (extracted from the game files, `tools\extract_catalog.py`).
* Build, gold, marks, rerolls, gates, rune choice: game memory (`tools\live.py`).

## Note
Stats (damage, shots per second, HP, regen, armor, speed, weight effects) use the formulas read from the game code:
see `FORMULAS.md`. What remains an estimate: how much HP an enemy has left on contact (this sets the value of armor),
the value of special effects (lightning, aura, portals) and the offense/survival balance. Those weights are in
`config\build_rules.json` and can be changed. Rune advice weighs build archetypes (`config\archetypes.json`).
