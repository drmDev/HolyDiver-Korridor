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
2. **Get the run:**
   - `python tools/run_report.py` (add `--run N` if given): gates, rune picks, wall, shop, gems with context and
     outcome. Check the version the log shows for the run; changes newer than that version were not in it.
   - `python tools/run_report.py --crowd` (same run): per-stage crowd, flow (arrived HP, dealt), burning
     positions and the model's holy damage per second beside them.
   - If a question needs more, `--raw`, or grep `logs/debug.txt` for the run's `decide`, `plan:`, `crowd` lines.
     Read the log in parts; it is large.
3. **Check each Open watch line** against the run: **Confirmed**, **Wrong** (with the evidence), or **Not seen**
   (the run never reached the situation). In-game visual lines (chips, plaques) can only be confirmed by the user
   or a screenshot: ask in one line, do not guess.
4. **Model vs measured:** per stage, compare the model's holy dps and parts with the flow (arrived HP/s, dealt/s)
   and burn measurements. Name the biggest gap and which part of the model it points to (crowd counts, fire/plague,
   kill cap). Quote the numbers.
5. **Questionable decisions:** list calls that look wrong in hindsight (a reroll that skipped a good rune, a ban
   that hurt, a shop buy that did nothing), each with the report line behind it and why the model made it.

## Report to the user

Keep it short and lead with the verdicts:
- **Watch list:** one line per Open item: verdict + the key number or line.
- **Model vs game:** the one or two biggest gaps, with numbers.
- **Decisions to question:** at most five, most costly first.
- **Proposed fixes:** a short numbered list, each with what it changes and how a later run would confirm it. Give
  your pick.

## Then update docs/WATCH.md

- Move Confirmed lines to **Verified** with `(run N, vX.XXXX)`.
- Wrong lines stay Open with a short note of what the run showed.
- Not seen lines stay as they are.
- This file edit is the only change the skill makes. Say that you made it.

When the user accepts a fix and it is implemented later, add an Open line for it to `docs/WATCH.md`, so the next
run checks it.
