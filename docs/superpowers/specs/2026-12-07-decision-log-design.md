# Decision log and run report: design

Status: awaiting approval. Date: 2026-12-07.

## Intent and why

The owner wants to play a run, then hand the developer (Claude) a compact record of every recommendation the mod
made, with the situation it was made in, so individual calls can be questioned and the evaluation logic tuned.
Today the advice is logged as free-text prose in six places with no run id and no context (stage, gold, owned
build items), duplicated lines repeat, and a run can be split by log rotation.

## Goals

- Every evaluated decision is logged as one structured record: **gate rune picks, rune picks (permanent rune wall),
  favor and ban advice, shop buys (shelf plan)**.
- Each record carries the context needed to judge it: run id, stage, gold, rerolls, build lead, owned build items,
  every option with its value and reason, what was advised, and (as a follow-up record) what the player did.
- `tools/run_report.py` turns the log into a short, paste-ready timeline for one run.
- Easy to use: no arguments gives the latest run.

## Non-goals

- Gem handover and gem picks are not logged as decisions (owner does not care).
- No change to any advice logic or score. The `Fire Rate Gem nan` value seen in the log is a separate bug:
  records must serialise nan/inf as null so they stay valid JSON, and the bug is reported, not fixed here.
- No new UI, no overlay change, no game-memory writes.

## Anti-goals

- No new log file (AGENTS.md rule: one log). No per-frame spam: a decision is logged once per encounter, not
  re-logged when the screen redraws. No change to the existing human-readable lines.

## Constraints

- One log: `logs/debug.txt` (rotates at 1 MB, one backup `debug.txt.1`). The script must read both.
- Logging area `decide`. Existing logging and encounter rules in AGENTS.md and CLAUDE.md apply
  (`esp.Encounter` plans once; records are written when the plan settles).
- Windows, Python, no new dependencies. New modules go in the `TOOLS` whitelist in `make_release.py`.

## Approaches considered

- **A. Script only, regex over existing prose.** Cheapest, but breaks silently when a line is reworded and
  cannot show context or alternatives. Rejected.
- **B. Structured records in the normal log plus a script. (Chosen by owner.)** Stable JSON payload on a normal
  log line; prose lines kept.
- **C. Separate per-run JSONL file.** Cleaner to read but breaks the one-log rule and separates decisions from
  the run and item lines. Rejected.

## Design (as decided: B)

**Logging side: new `tools/decisions.py`.**
- `start_run()` / `end_run()` keep a run counter and id. `Mod.log_run_events` calls them on the `started`
  False to True edge and when the run ends (defeat, victory, or leaving the level). Decisions made with no
  active run get `run: null`.
- `record(kind, **fields) -> seq` writes one line:
  `INFO decide {"seq":12,"run":3,"kind":"gate","stage":2,"gold":410,"rerolls":4,"build":"Holy","owned":[...],"options":[{"name":"Damocles","value":68.1,"why":"supports your Holy build"}],"advised":"Damocles"}`
  Kinds: `gate`, `rune_pick`, `favor`, `ban`, `shop`.
- `outcome(seq, what)` writes `INFO decide {"seq":12,"outcome":"took Damocles"}` when the player acts.
- Call sites: gate (`esp.py` ~970), rune pick (~1442), rune verdict / favor / ban (~1495, ~1908 rune wall
  plan), shop plan (~1746). Each is called once per encounter at the point the plan settles; outcomes are
  recorded where the code already ticks items off.

**Script side: new `tools/run_report.py`.**
- Reads `logs/debug.txt.1` then `logs/debug.txt`, parses `decide` JSON lines, groups by run id, and merges
  `outcome` records into their decision by `seq`.
- `python tools/run_report.py` prints the latest run; `--list` lists runs with time, stage reached and decision
  count; `--run N` picks one; `--raw` also includes the surrounding `run:` and `items` lines.
- Output is compact markdown: one block per decision with stage, gold, build, options with values and reasons,
  advised, and outcome. A header notes whether the run's start is missing (rotated away).

## Tests

- `tests/test_decisions.py`: record/outcome produce valid JSON (nan becomes null), one record per encounter,
  run ids advance on start edges.
- Report script against a synthetic multi-run log, including a rotated run and an outcome record.
- A `FollowTheAdvice`-style check that logging adds no extra records when the plan is followed step by step.

## Left to the builder

Exact field set per kind (keep to what the plan already holds), field truncation for long item lists, output
wording, where each outcome hook fits best, and the doc update in AGENTS.md ("what the log shows today") plus a
CHANGELOG entry.
