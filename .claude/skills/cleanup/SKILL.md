---
name: cleanup
description: Clean up the KORRIDOR Helper repo without changing behavior - simplify code, remove duplication and dead code, tighten readability, keep docs in step. Use when the user says "cleanup", "clean up the repo/code", "tidy up", "simplify the code", "refactor for readability", "remove dead code", or "code simplification audit". Optional argument narrows the scope to files or modules (e.g. "/cleanup esp.py").
argument-hint: "[optional scope: files, modules or an area like 'shop advice']"
---

# Repo cleanup: simplify without changing behavior

You are cleaning up KORRIDOR Helper, a Windows-only Python mod that reads (and on purpose writes) the memory of the
Unity IL2CPP game KORRIDOR and draws a tkinter overlay. The goal is less complexity and easier maintenance with
**identical behavior**: same advice, same overlay shapes, same memory reads and writes, same log lines for events.

Scope: $ARGUMENTS
(If empty, the whole of `tools/`, `tests/` and the docs, with the hot spots first: `tools/esp.py`,
`tools/holy.py`, `tools/advice.py`, `tools/build_helper.py`.)

## 1. Read before touching anything

1. `CLAUDE.md` (architecture, conventions) and `AGENTS.md` (logging rules). They override anything here.
2. `docs/PLANS.md` (designed, unstarted features: code that looks unused may be waiting for one) and
   `docs/FORMULAS.md` / `docs/DATA_MAP.md` when touching formulas, offsets or data reading.
3. `git log --oneline -20` and `git status`. **If the working tree has uncommitted changes, stop and ask** whether to
   work on top of them; a cleanup diff mixed into feature work cannot be reviewed.
4. Run `python -m unittest discover tests` and record the result. If tests already fail, report it and do not start.

## 2. What to look for

Order of value, highest first:

1. **Duplication.** The same logic in several places: id normalizing, item-kind checks, totals over held items,
   shape-tuple building in `esp.py`, repeated encounter/settle boilerplate. Reuse what exists before writing a
   helper: `catalog.norm_id`, `catalog.item_kind`, `catalog.totals`, `holy.gain`, `esp_log.log_once`,
   `plans.Encounter` / `self.core.plans.encounter(name, settle)`, `paths.ROOT` / `paths.BUNDLE`.
2. **Dead code.** Functions, options, config keys and branches nothing reaches. Check with Grep across `tools/`,
   `tests/`, `config/`, `kh.bat` and `make_release.py` (the `TOOLS` whitelist) before calling anything dead. Leftovers
   from cut features (see the rework notes: boss, route, recordings, journal, detail panels) are prime candidates.
3. **Functions doing too much.** Long feature functions in `esp.py` that mix reading state, deciding and drawing:
   split along those seams only when each piece gets a clear name and the call site reads better.
4. **Needless complexity.** Deep nesting (use early returns), flag variables that mirror other state, hand-written
   loops the standard library already does (`any`/`all`, `max(key=)`, `dict.get`, `collections.Counter`,
   `itertools`, `functools.lru_cache`, `dataclasses`), defensive checks for cases that cannot happen.
5. **Readability.** Confusing names, stale comments, comments that repeat the code, magic numbers that deserve a name
   (but game offsets and formula constants stay next to the comment saying where they came from).
6. **Docs in step.** `CLAUDE.md`, `AGENTS.md` and `docs/` naming functions, files or behavior that no longer exist.

Do not add abstraction layers, base classes or config switches unless they remove more code than they add.

## 3. Protected: looks odd, is on purpose

Never "simplify" these away. If one seems wrong, report it instead of changing it.

- **Memory writes** in `game_writer.GameWriter` / `gamespeed.py`: the game speed is always stock x multiplier, never
  compounding; `GameWriter.shutdown()` restores the stock speed; the Rosaries are only added; the save file is never written.
- **One game reader:** a single `live.Live` made by `Mod`, served through `Live.state(max_age)`. Do not add another.
- **Planned-once advice** (`plans.Encounter`): shop shelves, rune wall, page seller and gem handover decide once per
  encounter and tick items off. Recomputing per frame looks simpler and is the bug it fixed. Encounter keys name the
  encounter, never the build, purse or gem counts.
- **Offsets and record parsing** from the game's code: `extract_catalog.py` reads record tails from the end because
  game updates shift fields. Offsets and formulas are not guesses; leave them and their source comments.
- **Logging** required by `AGENTS.md`: memory discovery, memory writes, per-frame errors via `log_once`, rune and shop
  advice lines with numbers, startup lines. A cleanup may shorten a log call, never drop one of these.
- **Holy calculator in `holy.py`:** its terms follow `docs/FORMULAS.md` (Holy section) one for one; every decision
  in `advice.py` comes from `holy.gain`. Keep the formulas and their source comments as they are.
- **Frozen-exe paths:** `paths.ROOT`/`paths.BUNDLE`, and `update_data.rebuild()` running steps in-process (no
  `python.exe` in the frozen build).
- **Overlay defaults:** every feature in `esp.DEFAULT_OPTS` stays on by default (a test enforces it).
- **Supervisor exit code 3** (F5 hot reload) and the `KH_CHILD` environment variable.

## 4. Rules for every change

- English only in code, comments and docs. No translation layer.
- **Keep LF line endings.** Files in the index are LF; an editor or tool that rewrites them as CRLF turns a small diff
  into thousands of lines. Check with `git ls-files --eol -m` (look for `w/crlf`) and fix with
  `sed -i 's/\r$//' <file>` before reporting.
- No bare `except: pass`; do not widen or narrow an `except` without a reason.
- Do not rename public functions used across modules or by tests just for taste.
- New modules go into the `TOOLS` whitelist in `tools/make_release.py`; better, do not create new modules.
- Do not bump the version, edit `CHANGELOG.md`, commit or push unless the user asks.

## 5. How to work

1. **Survey** the scope and draft a list of findings, each with location, what is complex, the simpler version and a
   risk level:
   - **Low:** local, covered by tests or obviously equivalent (dead code with no references, early returns, using an
     existing helper, comment fixes).
   - **Medium:** crosses modules, or touches per-frame overlay or advice logic with thin test coverage.
   - **High:** touches memory reads/writes, offsets, encounter planning, the supervisor, or anything in section 3.
2. **Apply Low-risk findings**, one coherent change at a time. After each: run the tests and
   `python tools/selfcheck.py` when data code was touched; if anything fails, revert that change and file it as
   Medium.
3. **Do not apply Medium or High findings.** List them for the user, with the test that would need to exist first.
   If a Low change lacks test coverage and is worth having, add a small test in `tests/` alongside it.
4. Finish with `python -m unittest discover tests`, `git diff --stat` and the line-ending check above.

## 6. Report

Keep it short and lead with the outcome:

- **Applied:** one line per change (file:function, what got simpler, lines removed). Test result.
- **Proposed, not applied:** Medium/High findings ranked by benefit vs. risk; each with location, current approach,
  simpler version, benefit, risk and why.
- **Left alone on purpose:** anything that looked like a candidate but is protected (section 3), one line each.
- Net line count change from `git diff --stat`.
