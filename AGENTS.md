# AGENTS.md

Agent instructions for this repo live in [CLAUDE.md](CLAUDE.md): read it first.

Quick version: Windows-only Python mod for KORRIDOR. One script, no window: `python tools/build_helper.py` (or
`kh.bat`) runs the in-game overlay and the mod (difficulty, game speed with + / -, and the F4 +3 Rosaries key, which write game memory). Developer-facing
information goes to the log, never to a window. Tests: `python -m unittest discover tests` (no game needed).

## Logging

The log is the developer interface: there is no debug window. When something goes wrong, the log must be enough to
see what happened without attaching a debugger.

**Where it goes.** `build_helper.setup_logging()` (called once in `main()`) sends every record to the console window
and to `logs/debug.txt` (rotated at 1 MB, one backup). Format: `time LEVEL area message`. Do not add other ad-hoc log
files; the existing ones (`shop_debug.txt`, `overlay_errors.txt`,
`helper_crash.txt` for native crashes, `selftest.txt`) stay for their specific consumers.

**How to log.**
- `log = logging.getLogger('<area>')` at module level; areas in use: `helper` (startup, game attach, run events),
  `mod` (difficulty, Rosaries, memory writes), `overlay` (esp.py), `runes` (archetypes.py: build detection and every rune ranking). Never `print()`.
- `log.info` for events: something started, changed or was decided (attached to the game, state play -> boss,
  item gained, difficulty applied, value written). `log.warning` for a recoverable problem; `log.error` /
  `log.exception` for a failure, always with the traceback (`exc_info=True` or `log.exception` inside `except`).
- Log changes, not ticks: code that runs every frame or every poll compares with the last value and logs only when
  it differs. Repeated errors in per-frame code go through `esp.log_once(what)` (one line per distinct error).
- Include the values needed to understand the line (ids, addresses, before -> after, the reason), in one line.
- No bare `except: pass`. If an error is really expected and harmless, say why in a comment; otherwise log it.

**What must log.** Complicated sections must add logging: memory discovery (addresses, offsets, sanity checks),
anything that writes game memory (what, where, before -> after), per-frame overlay logic (once per distinct error),
advice and rating code (runes, shop, key targets) where a wrong result needs explaining, and startup
(version, settings, game path, data rebuild).
