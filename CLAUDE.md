# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

KORRIDOR Helper: a Windows-only Python mod for the Unity IL2CPP game KORRIDOR. **No window:** it runs an in-game overlay (tkinter transparent window) and the mod logic; everything developer-facing goes to the log (console + `logs/debug.txt`, see `AGENTS.md`). **This mod writes game memory, always, in the release too.** The build advice, overlay and data pipeline only read; the writers are the difficulty presets (`config/difficulty.ini`: Rosaries per run, `PlayerSettings.baseHP`, gem `ItemConfig` bonus amounts) the game speed (`Time.timeScale`, `+`/`-` keys, boss auto-slow; `tools/gamespeed.py`, `config/speed.ini`) and the F4 key (+3 Rosaries). They live in `tools/build_helper.py` (`TestKeys`, headless; its state shows on the overlay's info panel and in the log). Writes are always stock x multiplier / stock + bonus (never compounding), and `TestKeys.shutdown()` writes stock values back on exit (End while the game has focus, Ctrl+C, or the console closing via `SetConsoleCtrlHandler`). The save file is never written.

Everything is in English: code strings, comments and docs (`README.md` for users; `BUILD_HELPER.md`, `FORMULAS.md`, `DATA_MAP.md` for developers). There is no translation layer.

## Commands

- Run: one script, `python tools/build_helper.py` (or `kh.bat`, which keeps the console open). No window: the overlay plus log output. `--selftest` checks the install. F5 in the game hot-reloads: the started process is a supervisor (`build_helper.supervise`) that reruns the mod process (env `KH_CHILD`) whenever it exits with code 3. Install deps once: `install.bat` (`pip install --user -r requirements.txt`: pymem, numpy, capstone, pefile).
- Tests: `python -m unittest discover tests` (synthetic catalog, no game data needed). Single test: `python -m unittest tests.test_shop.<Class>.<method>`.
- Rebuild game-derived data after a game update: `python tools/update_data.py [--force]` (also runs automatically on helper start). Sanity check: `python tools/selfcheck.py`.
- Release: bump `tools/version.py`, add a section to `CHANGELOG.md`, commit and push, then `python tools/make_release.py [--no-exe] [--publish]` (builds source zip and PyInstaller `-win64` zip; `--publish` needs `gh auth login`). New modules must be added to the `TOOLS` whitelist in `make_release.py` or they won't ship. Selfcheck errors block a release.

## Architecture

All code is flat in `tools/` (no package; modules do `sys.path.insert` to import each other).

- **Data pipeline (from the player's own game install, never committed: `data/`, `dump/` are gitignored):** `gamepath.py` locates the game (process → Steam → `config/game_path.txt`); `dump_metadata.py`/`il2cpp_code.py` read IL2CPP metadata and disassemble code (capstone); `unity_assets.py`/`extract_catalog.py`/`extract_text.py`/`player_settings.py` read `sharedassets0.assets` ScriptableObjects into `data/catalog.json`, `player_settings.json`, texts CSV. `update_data.py` rebuilds all when `GameAssembly.dll` size changes; `selfcheck.py` flags new game content the model can't rate. `DATA_MAP.md` and `FORMULAS.md` document where data lives and the game's formulas (extracted from machine code).
- **Live game access:** `memreader.py` (ReadProcessMemory, field offsets by class), `unitynative.py`, `heapscan.py`, `live.py` combine into per-frame game state (gates, rune choice, mobs, boss, `GameSave`).
- **Evaluation:** `builder.py` (`Catalog`, build stats, item/gate/rune/shop rating; weights in `config/build_rules.json`), `archetypes.py` (rune advice by build archetype from `config/archetypes.json`: `rank_runes` = 70% archetype fit + 30% stats, used by `gate_choice` for runes, `rune_plan`, `ban_advice`, the permanent pick and the panel's Build line; only reasons are shown, never the score), `sim.py` (movement/damage simulation, `choose_spot` lane advice; numpy version for ≥80 mobs, python for fewer).
- **Entry point:** `build_helper.py` (`main()`: logging, data rebuild, hidden Tk root; `Mod`: overlay start, run-event logging, update check (log only); difficulty presets and `TestKeys`, which write game memory). **UI:** `esp.py` (largest module: overlay features, drawing, memory-derived shapes; lane planning runs in a separate process via `Esp.plan` / ProcessPoolExecutor), `overlay.py` (transparent overlay window). Overlay toggles in `config/overlay.json` (`esp.DEFAULT_OPTS`), edited by hand (no settings window).
- **Updates:** `updater.py` (GitHub releases, `config/update.json`, sha256 verify, preserves settings/logs).
- **Paths:** always use `paths.ROOT` (exe folder when frozen, project folder otherwise) and `paths.BUNDLE` (PyInstaller internals). In the frozen exe there is no `python.exe`: `update_data.rebuild()` runs steps in-process.

## Conventions worth knowing

- **Text:** user-visible strings are written in English directly in the code (no Russian, no translation layer). Item/bonus names come from the English column of the game's own text table (`builder.TEXT_COLUMN`).
- Game structure offsets and formulas come from the game's code, not guesses; when the game updates, fields can shift: `extract_catalog.py` reads record tails from the end for that reason.
- **Logging: complicated sections must add logging** (memory discovery, per-frame overlay logic, rune/shop/target advice, anything that writes game memory, any `try/except` that would swallow an error). Use `logging.getLogger(<area>)`; `build_helper.setup_logging()` sends every line to the console and `logs/debug.txt`. Developer information goes to the log, never to a window. Per-frame code logs each distinct error once (`esp.log_once(what)`). No bare `except: pass`. See `AGENTS.md`.
- Overlay tracebacks also go to `logs/overlay_errors.txt`; shop state to `logs/shop_debug.txt`; self-test: `KORRIDOR Helper.exe --selftest` → `logs/selftest.txt`.
- **Advice the player acts on is planned once (`esp.Encounter`).** Shop shelves, the rune wall, the page seller and the gem handover each decide their advice once per encounter (after the screen settles) and only tick items off as the player acts. Recomputing from live state every frame made the advice switch as soon as it was followed (buy the starred item and the next gets the star). The encounter key names the encounter (shelf items including bought ones, the wall's pages including acted-on ones), never the build, purse or gem counts. New advice of this kind uses `self.encounter(name, settle)` and gets a `FollowTheAdvice` test in `tests/test_overlay.py` that plays it step by step with an evaluator that would change its mind.
- Overlay logic: check `PLANS.md` and the recent commits before changing it; what is verified in-game vs. only from files is not yet recorded in a handoff note.
