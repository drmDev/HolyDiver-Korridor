---
name: run-review
description: Review the KORRIDOR run the user just played - run the run report and crowd report on the latest run, check every open line of docs/WATCH.md against it, compare the advisor's model to what was measured, flag questionable decisions, and propose fixes without editing code. Use when the user says "run review", "run report", "I just finished a run", "analyze the run", "investigate the newest run", or pastes run_report output. Optional argument picks a run number (as `run_report.py --list` shows) or notes on what to look at.
argument-hint: "[optional: run number, or what to focus on]"
---

# Run review: what did the last run tell us?

The user plays KORRIDOR with the overlay as a tuning tool and reviews each run with you. The goal of a review is
to learn whether recent changes work and where the advice model (Holy damage per second, `tools/holy.py`,
`tools/advice.py`) disagrees with what the game measured. It is a report and a proposal: **do not edit code** in
this skill. The user picks what to fix; then work normally (tests, CHANGELOG, docs).

Argument: $ARGUMENTS
(A number means that run: `--run N`. Empty means the latest run. Any other text is what to focus on.)

## Steps

1. **Read the watch list first:** `docs/WATCH.md`. Its Open lines are the questions this run should answer.
   Also note the current version (`tools/version.py`) and the top section of `CHANGELOG.md`.
2. **Start from the summary:** `python tools/run_report.py --summary` (add `--run N` if given). One page: the
   versions the run used (changes newer than those were not in it), the stage table (model holy dps vs the HP that
   arrived and the damage dealt, per game second), decision counts, anomalies, and every Open watch line with its
   `check:` results ([pass] / [FAIL] / [n/a]) or [look] when no check can settle it.
3. **Drill down only where the summary points:** a [FAIL], an anomaly, or a [look] line the run can answer.
   - `python tools/run_report.py` (same run): gates, rune picks, wall, shop, gems with context and outcome.
   - `python tools/run_report.py --crowd`: per-stage crowd, flow and burning positions.
   - `--raw` for the records themselves. The run files are `logs/runs/*.jsonl` (one JSON object per line, small);
     `logs/debug.txt` only for what the run files do not hold (memory, errors). Read the log in parts.
4. **Check each Open watch line**: **Confirmed**, **Wrong** (with the evidence), or **Not seen** (the run never
   reached the situation). A [pass] / [FAIL] check is evidence, not the verdict: glance at the line behind it.
   In-game visual lines (chips, plaques) can only be confirmed by the user or a screenshot: ask in one line, do not
   guess.
5. **Model vs measured:** per stage, compare the model's holy dps and parts with the flow (arrived HP/s, dealt/s)
   and burn measurements. Name the biggest gap and which part of the model it points to (crowd counts, fire/plague,
   kill cap). Quote the numbers.
6. **Power spikes:** the summary's Power spikes table (`--spikes` for every gain): each rune or trinket after which
   the damage dealt per second jumped (spike) or fell (dip) in the same stage, with the advisor's expected change in
   `model`. A spike the model did not expect is an interaction it misses (say which rune and the numbers); an
   expected gain that never showed is one it overrates. Gems picked up meanwhile and the altar segments add noise:
   name a spike only when kills/s or walked past moved with it.
7. **Questionable decisions:** list advice that looks wrong in hindsight (a reroll that skipped a good rune, a ban
   that hurt, a shop buy that did nothing), each with the report line behind it and why the model made it. Judge
   what the advisor recommended at each point, never what the player took: the user often plays at very high game
   speed to gather data, so picks miss gates and differ from the advice. A pick that differs from the advice is not
   a finding, and it does not count against the advice.

## Report to the user

Keep it short and lead with the verdicts:
- **Watch list:** one line per Open item: verdict + the key number or line.
- **Model vs game:** the one or two biggest gaps, with numbers.
- **Power spikes:** the spikes and dips worth knowing, each with measured vs expected.
- **Decisions to question:** at most five, most costly first.
- **Proposed fixes:** a short numbered list, each with what it changes and how a later run would confirm it. Give
  your pick.

## Then update docs/WATCH.md

- Move Confirmed lines to **Verified** with `(run N, vX.XXXX)`.
- Wrong lines stay Open with a short note of what the run showed.
- Not seen lines stay as they are.
- This file edit is the only change the skill makes. Say that you made it.

When the user accepts a fix and it is implemented later, add an Open line for it to `docs/WATCH.md`, so the next
run checks it. Give it a `check:` line when one of the summary's checks can settle it (`absent "TEXT"`, `present "TEXT"`,
`model_below_supply`, `not_keeper RUNE_ID`); a new kind of check is added in `run_report.run_check`.
