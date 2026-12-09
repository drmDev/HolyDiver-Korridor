# AGENTS.md

Agent instructions for this repo live in [CLAUDE.md](CLAUDE.md): read it first.

Quick version: Windows-only Python mod for KORRIDOR. One script, no window: `python tools/build_helper.py` (or
`kh.bat`) runs the in-game overlay and the mod (difficulty, game speed with + / -, and the F1 +3 Rosaries key, which write game memory). Developer-facing
information goes to the log, never to a window. Tests: `python -m unittest discover tests` (no game needed).

## Logging

The log is the developer interface: there is no debug window. When something goes wrong, the log must be enough to
see what happened without attaching a debugger.

**Where it goes.** `build_helper.setup_logging()` (called once in `main()`) sends every record to the console window
and to `logs/debug.txt` (rotated at 1 MB, one backup). Format: `time LEVEL area message`. Verbose (DEBUG) output is off by default; turn it on with `kh.bat --debug` or `KH_DEBUG=1` (it survives F5 reloads). Put detail that is only useful when investigating at `log.debug`. Do not add other ad-hoc log
files; the existing ones (`shop_debug.txt`, `overlay_errors.txt`,
`helper_crash.txt` for native crashes, `selftest.txt`) stay for their specific consumers.

**Run files.** Besides the log, `tools/runlog.py` writes one JSON-lines file per run to `logs/runs/<start>.jsonl`
(an F5 reload within 30 minutes continues the same file through `logs/runs/current.json`): `start`, `run`, `items`,
`speed`, `decide`, `crowd`, `plan`, `end` records, each with `ts`. It is off until `main()` calls `runlog.enable()`,
so tests never write there. `run_report.py` reads these files first (`--summary` for the one-page review) and falls
back to `logs/debug.txt` with `--log`. A new record kind for the review goes through `runlog.write(type, ...)`.

**How to log.**
- `log = logging.getLogger('<area>')` at module level; areas in use: `helper` (startup, game attach, run events),
  `mod` (difficulty, Rosaries, memory writes), `overlay` (esp.py, esp_*.py), `runes` (the rune gate reroll advice),
  `reload` (the F5 supervisor), `decide` (the decision log, see below), `crowd` (the crowd sampler). Never `print()`.
- `log.info` for events: something started, changed or was decided (attached to the game, state play -> boss,
  item gained, difficulty applied, value written). `log.warning` for a recoverable problem; `log.error` /
  `log.exception` for a failure, always with the traceback (`exc_info=True` or `log.exception` inside `except`).
- Log changes, not ticks: code that runs every frame or every poll compares with the last value and logs only when
  it differs. Repeated errors in per-frame code go through `esp_log.log_once(what)` (one line per distinct error).
- Include the values needed to understand the line (ids, addresses, before -> after, the reason), in one line.
- No bare `except: pass`. If an error is really expected and harmless, say why in a comment; otherwise log it.

**What must log.** Complicated sections must add logging: memory discovery (addresses, offsets, sanity checks),
anything that writes game memory (what, where, before -> after), per-frame overlay logic (once per distinct error),
advice and rating code (runes, shop, key targets) where a wrong result needs explaining, and startup
(version, settings, game path, data rebuild).

**What the log shows today** (keep it that way):
* At start: version, difficulty, which overlay parts are on and off (`config/overlay.json`).
* Connecting to the game, and why it failed (each new reason once).
* Run events: state (play/boss/pause/...), stage, gold, marks, HP on every change; items gained and lost.
* Difficulty, game speed and F1: every write to game memory (Rosaries, timeScale).
* Rune advice (`runes:` lines): each ranking, permanent pick and gate reroll decision, with the numbers.
* The decision log (`decide {json}` lines, `tools/decisions.py`): one record per recommendation, once per encounter:
  `gate`, `rune_pick`, `favor`, `ban` and `shop`, each with the run id, stage, gold, dice, build, owned runes and
  trinkets, every option with its value and reason, and what was advised. What the player did follows as
  `{"seq": N, "outcome": ...}`. A run starts with `helper decision log: run N started`. Gem handovers are not decisions.
  New advice of that kind calls `Esp.log_decision(kind, key, **fields)` next to its prose line (`key` names the
  encounter, never the player's progress). `python tools/run_report.py` turns the log into a timeline of one run
  (`--list`, `--run N`, `--raw`, `--log PATH`): that is what to paste when a decision needs questioning.
* The crowd sampler (`crowd {json}` lines, `tools/crowd.py`): one line per segment of level combat (not the boss
  fight, not Epiphany) with the mean and peak number of enemies ahead, in the player's lane and near the player, their
  HP, and where enemies stand across the track; the fire and plague stacks on them (and where the burning ones are);
  the flow (enemies arriving per second with their HP, kills, walk-pasts, the damage dealt). `python
  tools/run_report.py --crowd` averages them per stage, beside the holy damage the decisions' model logged. It
  measures crowds for the Holy calculator and changes no advice.
* Overlay errors (each distinct error once, with a traceback), shop state, an available update.

## Developer docs

* [docs/FORMULAS.md](docs/FORMULAS.md): the game's stat formulas, read from its machine code.
* [docs/DATA_MAP.md](docs/DATA_MAP.md): where the game keeps its data (asset files, save file, process memory).
* [docs/PLANS.md](docs/PLANS.md): designed but unstarted features.
