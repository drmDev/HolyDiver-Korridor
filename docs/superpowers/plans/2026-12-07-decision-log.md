# Decision log and run report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Log every gate, rune pick, favor/ban and shop-buy recommendation as a structured, run-tagged record in `logs/debug.txt`, and add `tools/run_report.py` to print one run's decisions as a paste-ready timeline.

**Architecture:** A small `tools/decisions.py` owns the run counter and writes `decide {json}` lines through the standard `logging` module (area `decide`). `esp.py` call sites and `Mod.log_run_events` feed it. `tools/run_report.py` is read-only: it parses `debug.txt.1` + `debug.txt` and groups by run id.

**Tech Stack:** Python stdlib only (`json`, `logging`, `argparse`, `math`), `unittest`.

**Spec:** [docs/superpowers/specs/2026-12-07-decision-log-design.md](../specs/2026-12-07-decision-log-design.md)

## Global Constraints

- One log only: `logs/debug.txt` (rotates at 1 MB, backup `debug.txt.1`). No new log files (AGENTS.md).
- Logging area name `decide`; format is the existing `time LEVEL area message`.
- Decision kinds: `gate`, `rune_pick`, `favor`, `ban`, `shop`. Gem handover and gem picks are NOT logged.
- No change to any advice logic or score. Existing prose log lines stay unchanged.
- Log changes, not ticks: one record per encounter, never per frame. No bare `except: pass`; per-frame errors use `esp.log_once(what)`.
- nan/inf values serialise as JSON `null`; payload is one line, ASCII-safe (`ensure_ascii=True`).
- English only in code, comments and docs. New modules go in the `TOOLS` whitelist in `tools/make_release.py`.
- Do not stage the unrelated working-tree change in `tools/demon.py`; `git add` named files only.
- Commit messages end with: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`

## Review Focus

- A run whose start line was rotated into/out of `debug.txt.1`: the report says the start is missing, does not crash.
- A decision logged outside any run (run id null, e.g. page seller seen before `started`): report lists it under "no run", does not drop it.
- Item and rune names with non-ASCII characters or quotes: JSON stays one valid line, report prints them readably.
- A score of nan (the `Fire Rate Gem nan` case): record is valid JSON with `null`, report prints "n/a".
- Missing, empty or log-less `logs/`: `run_report.py` prints a clear message and exits non-zero without a traceback.
- A line in the log that merely contains `decide` text but is not valid JSON (truncated by rotation): skipped, counted, not fatal.

---

### Task 1: `decisions.py` core

**Files:**
- Create: `tools/decisions.py`
- Test: `tests/test_decisions.py`

**Interfaces:**
- Produces (module `decisions`, uses `logging.getLogger('decide')`):
  - `start_run() -> int` (increments and returns the run id; resets de-duplication and open decisions)
  - `end_run() -> None` (run id becomes `None`; open decisions cleared)
  - `current_run() -> int | None`
  - `record(kind: str, key, **fields) -> int | None`: writes one `decide` JSON line with `seq`, `run`, `kind` and `fields`; returns its `seq`, or `None` (writes nothing) when the last record of that `kind` had the same `key` (the encounter key, never player progress). Stores it as an open decision.
  - `outcome(seq: int, what: str) -> None`: writes `{"seq":N,"outcome":what}`; ignored (no line) if that seq was already resolved.
  - `open_decisions(kind: str | None = None) -> list[dict]`: unresolved records (copies of what was logged).
  - `reset() -> None`: clears all state (for tests).
- Line format: `decide ` + `json.dumps(payload, ensure_ascii=True, separators=(',', ':'))`, level INFO. `seq` is a process-wide counter, run-independent.

- [ ] **Step 1: Write failing tests in `tests/test_decisions.py`** (use `self.assertLogs('decide', 'INFO')`; call `decisions.reset()` in `setUp`). Tests, each with exact assertions:
  - `test_record_is_one_valid_json_line`: `record('gate', 'k1', stage=2, options=[{'name': 'Damocles', 'value': 68.1}])` logs one line whose text after `decide ` parses to `seq == 1`, `run is None`, `kind == 'gate'`, `stage == 2`.
  - `test_nan_and_inf_become_null`: `record('gate', 'k', options=[{'value': float('nan')}, {'value': float('inf')}])` parses with `json.loads` (default strict) and both values are `None`.
  - `test_same_key_is_not_logged_twice`: two `record('gate', 'same')` calls: second returns `None`, one log line total; a third with key `'other'` logs; then `'same'` again logs (only the LAST key per kind is remembered).
  - `test_kinds_dedupe_independently`: `record('gate','x')` then `record('shop','x')` both log.
  - `test_run_ids_advance_and_tag`: `start_run()==1`; a record carries `run == 1`; `end_run()`; a record then carries `run is None`; `start_run()==2`.
  - `test_start_run_resets_dedupe`: same kind and key logged again after a new `start_run()`.
  - `test_outcome_links_by_seq_once`: `s = record(...)`; `outcome(s, 'took Damocles')` logs `{"seq":s,"outcome":"took Damocles"}`; a second `outcome(s, ...)` logs nothing; `open_decisions()` no longer holds `s`.
  - `test_non_ascii_names_survive`: a name `'Cœur "Saint"'` round-trips through `json.loads`.

- [ ] **Step 2: Run to verify failure:** `python -m unittest tests.test_decisions -v`. Expected: ImportError / FAIL (no module `decisions`).

- [ ] **Step 3: Implement `tools/decisions.py`** with the signatures above. Add the repo's usual `sys.path.insert` header only if the other tools do for sibling imports (check `tools/catalog.py` top). Sanitise payloads with a recursive helper that maps non-finite floats to `None` and leaves other JSON types alone; coerce other objects with `str`. State is module-level (single mod process).

- [ ] **Step 4: Run to verify pass:** `python -m unittest tests.test_decisions -v`. Expected: all PASS.

- [ ] **Step 5: Commit:** `git add tools/decisions.py tests/test_decisions.py` / `git commit -m "Decision log: structured decide records with run ids"` (with the Co-Authored-By trailer).

---

### Task 2: Run boundaries and item outcomes in `Mod`

**Files:**
- Modify: `tools/build_helper.py` (`Mod.log_run_events`, ~line 685)
- Test: `tests/test_decisions.py` (add a class `RunEvents`)

**Interfaces:**
- Consumes: `decisions.start_run/end_run/outcome/open_decisions` (Task 1).
- Produces: `decisions.note_gains(gained: dict[str, int], name_of) -> None` added to `tools/decisions.py`: for each open `gate`, `rune_pick` or `shop` decision whose logged `options` ids (field `id`) or `buys` (field `buys`, list of ids) contain a gained item id, call `outcome(seq, 'took <name_of(id)>')`; if a `gate`/`shop` decision stays open and a gain matches nothing in it, leave it open. `name_of` maps an item id to a display name.

- [ ] **Step 1: Failing tests.** `test_note_gains_resolves_matching_gate`: record a `gate` with `options=[{'id':'rune_a','name':'A'},{'id':'rune_b','name':'B'}]`; `note_gains({'rune_b':1}, lambda i: i.upper())` logs an outcome `"took RUNE_B"` and clears it. `test_note_gains_ignores_unrelated_items`: gaining `gem_x` leaves the gate open and logs nothing. `test_shop_buys_resolve_from_buys_field`: a `shop` record with `buys=['trinket_k']` resolves on gaining `trinket_k`.
- [ ] **Step 2: Run, expect FAIL** (`note_gains` missing).
- [ ] **Step 3: Implement `note_gains`**, then in `Mod.log_run_events`: call `decisions.start_run()` when `st['started']` goes False to True and `decisions.end_run()` when it goes True to False or `in_level` goes False (compare against `self.run_last` before it is overwritten); include `run=<id>` in the existing `run:` log line only if trivial, otherwise leave that line unchanged. After the existing `items gained` computation call `decisions.note_gains(got, self.cat.name)`.
- [ ] **Step 4: Run** `python -m unittest tests.test_decisions -v` and `python -m unittest discover tests`. Expected: PASS.
- [ ] **Step 5: Commit** `tools/decisions.py tests/test_decisions.py tools/build_helper.py` ("Decision log: run boundaries and item outcomes").

---

### Task 3: Log the decisions from `esp.py`

**Files:**
- Modify: `tools/esp.py` at `gate_advice` (~970), `rune_pick_marks` (~1442), `rune_verdict` (~1495) and `banwall_verdict` (~1908), `shelf_plan` (~1746), `rune_pool_state` (~1507)
- Modify: `tools/decisions.py` (add `note_pool`)
- Test: `tests/test_overlay.py` (new class `DecisionRecords`), `tests/test_decisions.py`

**Interfaces:**
- Produces in `esp.Overlay` (the class holding these methods): `decision_context(ids, ctx) -> dict` returning `stage`, `gold`, `marks`, `rerolls` (`self.state.get('rerolls')`), `build` (current lead archetype name or `None`; find the accessor next to `archetypes.py:597`), `owned` (list of the build-relevant item names, capped at 40 entries, most relevant first; a sorted `Counter` of names is acceptable). Every `record()` call merges this dict.
- Produces in `decisions.py`: `note_pool(banned: Iterable[str], favored: Iterable[str]) -> None`: diffs against the previous call (first call only stores the baseline, writes nothing) and resolves open `favor` decisions whose rune id newly appears in `favored` (`outcome 'favored <id>'`) and open `ban` decisions whose id newly appears in `banned` (`'banned <id>'`).
- Field contract per kind (all include the context dict):
  - `gate`: `options=[{id,name,value,why}]` (from the `rows` already logged), `either` (the existing `rows[0]['either']` text or `None`), `reroll` (the `reroll_advice` result: `YES`/`no` plus margin, or `None`). Key: `(left, right, stage)`.
  - `rune_pick`: `options=[{id,name,value,why}]` for all offered rows, `advised` (`best['name']`), `alt` (name or `None`). Key: the existing `key` tuple at line 1439.
  - `favor` / `ban`: one record per rune page the plan acts on (from `banwall_verdict` for the rune wall and from `rune_verdict` for the page seller and shelf runes): `id`, `name`, `value`, `ban_gain`, `gate_average`, `favor_min`, `why`, and for the wall also the full `verdict` map of every page as `{name: action}`. Runes whose action is `leave` are included in the wall's `verdict` map but get no record of their own. Key: `(rune id, 'wall' | 'seller' | 'shelf')` plus the encounter, so one rune is recorded once per encounter.
  - `shop`: `shelf` (item ids), `buys` (ids), `reroll` (bool), `dice`, `p_build`, `p_hunt`, `why`. Key: the same tuple already given to `self.encounter('shop shelf', ...).get(...)`.
- `rune_pool_state` calls `decisions.note_pool(banned, favored)` each time it reads the save (it is already throttled to once a second).

- [ ] **Step 1: Failing tests in `tests/test_overlay.py::DecisionRecords`** (follow the existing `FollowTheAdvice` style in that file for building a fake overlay and catalog; run with `assertLogs('decide')`):
  - `test_gate_logs_one_record_while_player_stays`: call the gate advice path twice with identical gate and changed owned ids (simulating a pickup); exactly one `gate` record, with `options` ids matching the offered pair.
  - `test_shop_shelf_logs_once_when_followed`: play the shelf step by step as `FollowTheAdvice` does (buy the starred item, re-evaluate); exactly one `shop` record for the encounter and its `buys` equals the first plan's buys.
  - `test_wall_plan_logs_favor_and_ban_records`: a wall plan with one favor, one ban and one leave logs one `favor` and one `ban` record, and the `verdict` map names all three pages.
  - `test_favor_outcome_from_pool_change`: after a `favor` record for rune X, `decisions.note_pool([], ['X'])` (after a baseline call) writes an outcome `favored X`.
  - `test_no_decisions_for_gems`: advising a gem handover writes no `decide` line (`assertNoLogs`).
- [ ] **Step 2: Run** `python -m unittest tests.test_overlay.DecisionRecords tests.test_decisions -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `note_pool`, `decision_context`, and the `decisions.record(...)` calls at the five sites, placed directly after each existing `log.info(...)` so the prose line is unchanged. Wrap each `record` call so a failure goes through `log_once('decision log: <kind>')` and never breaks the overlay frame.
- [ ] **Step 4: Run** `python -m unittest discover tests`. Expected: PASS (nothing else regresses).
- [ ] **Step 5: Commit** `tools/esp.py tools/decisions.py tests/test_overlay.py tests/test_decisions.py` ("Decision log: record gate, rune, favor/ban and shop decisions").

---

### Task 4: `run_report.py`

**Files:**
- Create: `tools/run_report.py`
- Test: `tests/test_run_report.py`

**Interfaces:**
- Produces:
  - `parse_log(paths: list[str]) -> tuple[list[Entry], int]` where `Entry` is a dict with `ts` (str from the line prefix), `area`, `text`, and `data` (parsed JSON or `None`); the int counts `decide` lines skipped as invalid JSON.
  - `group_runs(entries) -> dict[int | None, Run]`: `Run` holds `decisions` (list of dicts with `outcome` merged by `seq`), `first_ts`, `last_ts`, `stage_max`, and `start_missing: bool` (true when the run's first `decide` line has no preceding `run:` line with `started=True` in the parsed entries).
  - `render(run_id, run, raw_entries=None) -> str` (markdown) and `main(argv=None) -> int`.
- CLI: `python tools/run_report.py` (latest run, reads `logs/debug.txt.1` then `logs/debug.txt` under `paths.ROOT`); `--list`; `--run N`; `--raw` (include the run's `run:` and `items gained/lost` lines, interleaved by time); `--log PATH` (override, repeatable; for tests and for logs sent by others). Exit code 1 with a one-line message on no log or no runs.
- Output per decision: `### #<seq> <kind> · stage <n> · gold <g> · build <b>`, then one line per option `- Name value (why)`, then `Advised: ...` and `Outcome: ...` (`Outcome: none seen` when unresolved). Values `null` print `n/a`. The header lists the run id, time span, decision count and a warning line when `start_missing` or skipped lines > 0.

- [ ] **Step 1: Failing tests** with a synthetic log written to a temp dir (no game data):
  - `test_parse_skips_bad_json_and_counts`: one valid line, one truncated; returns 1 entry with data and skipped count 1.
  - `test_reads_rotated_then_current_in_order`: two files, entries in file order.
  - `test_outcome_merged_by_seq`
  - `test_latest_run_is_default` and `test_run_flag_selects`
  - `test_no_run_decisions_are_listed_separately`: records with `run: null` appear under "no run" in `--list`.
  - `test_start_missing_flagged`: a run with decisions but no preceding `run: ... started=True` line renders the warning.
  - `test_null_value_prints_na_and_unicode_name_prints`
  - `test_missing_log_exits_1_with_message` (calls `main(['--log', '<missing path>'])`, asserts return 1 and no exception).
  - `test_raw_interleaves_run_and_item_lines_by_time`
- [ ] **Step 2: Run** `python -m unittest tests.test_run_report -v`. Expected: FAIL.
- [ ] **Step 3: Implement** with a line regex for `^(\S+ \S+) (\w+)\s+(\S+)\s+(.*)$` (matches the format in `build_helper.LOG_FORMAT`); open files with `encoding='utf-8', errors='replace'`; read `logs/` through `paths.ROOT`.
- [ ] **Step 4: Run** `python -m unittest discover tests`. Expected: PASS. Then run `python tools/run_report.py --list` against the real `logs/debug.txt` (it has no `decide` lines yet) and confirm it prints a clear "no decisions logged" message and exits 1.
- [ ] **Step 5: Commit** `tools/run_report.py tests/test_run_report.py` ("Run report: paste-ready timeline of a run's decisions").

---

### Task 5: Docs and release wiring

**Files:**
- Modify: `tools/make_release.py` (`TOOLS` whitelist: add `decisions.py`, `run_report.py`), `AGENTS.md` ("What the log shows today": add the `decide` records and the report script; area list: add `decide`), `CLAUDE.md` (one line under Commands: how to produce a run report), `README.md` (short "Troubleshooting a run" paragraph), `CHANGELOG.md` (entry in the format already used)
- Test: `tests/` existing release-whitelist test if there is one; otherwise assert in `tests/test_run_report.py` that both filenames appear in `make_release.TOOLS`.

- [ ] **Step 1: Failing test** that `'decisions.py'` and `'run_report.py'` are in `make_release.TOOLS` (import path as used by existing tests; if `make_release` is not importable in tests, read the file and assert on its text).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Make the edits above.** Do not bump `tools/version.py` (release step, owner's call); the CHANGELOG entry goes under whatever heading the file uses for the next version.
- [ ] **Step 4: Run** `python -m unittest discover tests` and `python tools/selfcheck.py`. Expected: PASS, no new selfcheck errors.
- [ ] **Step 5: Commit** the listed files ("Decision log: docs, changelog, release whitelist").

---

## Self-review notes

- Spec coverage: records (T1, T3), run ids (T1, T2), outcomes (T2 items, T3 favor/ban via `note_pool`), script and options (T4), tests (all), AGENTS/CHANGELOG/whitelist (T5). Non-goals respected: no gem records, no score changes, nan serialised as null.
- Deviation from the spec text, for the owner to note: `record()` takes an explicit `key` argument so de-duplication is per encounter (the spec said "once per encounter"; the key is how it is done). Outcomes for gate/rune/shop come from item gains in `Mod.log_run_events`, and favor/ban outcomes from the save's favored/banned lists, instead of hooks inside each encounter.
