# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

KORRIDOR Helper: a Windows-only Python (tkinter) companion for the Unity IL2CPP game KORRIDOR. It shows a build/shop advice window plus an in-game overlay. The helper is **read-only** toward the game (reads process memory and game files, never writes). The only exception is `tools/dev/` (dev-only test keys that write memory; never shipped).

Much of the existing documentation is in Russian (`BUILD_HELPER.md`, `FORMULAS.md`, `DATA_MAP.md`, code comments in places). `README.md` is the user-facing English doc.

## Commands

- Run (source): `build_helper.bat` or `python tools/build_helper.py` (`--demo` = sample build without the game). Install deps once: `install.bat` (`pip install --user -r requirements.txt`: pymem, numpy, Pillow, capstone, pefile).
- Tests: `python -m unittest discover tests` (synthetic catalog, no game data needed). Single test: `python -m unittest tests.test_shop.<Class>.<method>`.
- Trainer (replays recordings in `recordings/` through current advice logic, doesn't touch the game): `trainer.bat`.
- Dev tools (writes game memory: F9 boss, F10 invincible, F11 finish boss, F6 x10): `dev_tools.bat`.
- Rebuild game-derived data after a game update: `python tools/update_data.py [--force]` (also runs automatically on helper start). Sanity check: `python tools/selfcheck.py`.
- Release: bump `tools/version.py`, add a section to `CHANGELOG.md` (bilingual EN/RU entries), commit and push, then `python tools/make_release.py [--no-exe] [--publish]` (builds source zip and PyInstaller `-win64` zip; `--publish` needs `gh auth login`). New modules must be added to the `TOOLS` whitelist in `make_release.py` or they won't ship. Selfcheck errors block a release.

## Architecture

All code is flat in `tools/` (no package; modules do `sys.path.insert` to import each other).

- **Data pipeline (from the player's own game install, never committed: `data/`, `dump/` are gitignored):** `gamepath.py` locates the game (process → Steam → `config/game_path.txt`); `dump_metadata.py`/`il2cpp_code.py` read IL2CPP metadata and disassemble code (capstone); `unity_assets.py`/`extract_catalog.py`/`extract_text.py`/`player_settings.py` read `sharedassets0.assets` ScriptableObjects into `data/catalog.json`, `player_settings.json`, texts CSV. `update_data.py` rebuilds all when `GameAssembly.dll` size changes; `selfcheck.py` flags new game content the model can't rate. `DATA_MAP.md` and `FORMULAS.md` document where data lives and the game's formulas (extracted from machine code).
- **Live game access:** `memreader.py` (ReadProcessMemory, field offsets by class), `unitynative.py`, `heapscan.py`, `live.py` combine into per-frame game state (gates, rune choice, mobs, boss, `GameSave`).
- **Evaluation:** `builder.py` (`Catalog`, build stats, item/gate/rune/shop rating; weights in `config/build_rules.json`), `boss.py` (boss attack patterns from `BossPatternConfig`), `sim.py` (movement/damage simulation, `choose_spot` lane advice; numpy version for ≥80 mobs, python for fewer).
- **UI:** `build_helper.py` (main tk window, tabs), `esp.py` (largest module: overlay features, drawing, memory-derived shapes; lane planning runs in a separate process via `Esp.plan` / ProcessPoolExecutor), `overlay.py` (transparent overlay window). Overlay toggles in `config/overlay.json` (`esp.DEFAULT_OPTS`).
- **Recording / journal:** `recorder.py` writes `recordings/<time>/` (F8 bookmark); `analyze_rec.py`, `replay.py`, `trainer.py` replay them; `runlog.py` maintains `runs/journal.json`.
- **Updates:** `updater.py` (GitHub releases, `config/update.json`, sha256 verify, preserves settings/journal/recordings/logs).
- **Paths:** always use `paths.ROOT` (exe folder when frozen, project folder otherwise) and `paths.BUNDLE` (PyInstaller internals). In the frozen exe there is no `python.exe`: `update_data.rebuild()` runs steps in-process.

## Conventions worth knowing

- **i18n:** code strings are written in Russian; `i18n.T(text)` maps them to English via the `EN` dict in `lang_en.py` (English is the default language). Language is read once at import, so module-level constants are translated at import. When adding or changing a user-visible Russian string, add/update its entry in `lang_en.py`. Item/bonus names come from the game's own text table.
- Game structure offsets and formulas come from the game's code, not guesses; when the game updates, fields can shift: `extract_catalog.py` reads record tails from the end for that reason.
- Errors in the overlay go to `logs/overlay_errors.txt`; helper state to `logs/helper_*.jsonl`; self-test: `KORRIDOR Helper.exe --selftest` → `logs/selftest.txt`.
- Boss/overlay logic: check `PLANS.md` and the recent commits before changing it; what is verified in-game vs. only from files is not yet recorded in a handoff note.
