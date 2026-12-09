# Watch list

What the next run should show us: one line per recent change or open question, with how to check it. Add a line
whenever a change needs a run to confirm it; `/run-review` checks the open lines against the latest run and moves
the settled ones down to Verified, with the run and version that settled them.

Each line: **what**: what to look for (in game, or in which `run_report` output). (since version)

## Open

- **Iron style everywhere**: every plaque (top centre, second row, far-left room plaque), banner (LOW HP, gate
  word, shelf why), rune-wall chip, gate badge, hazard triangle and secret mark is the panel's blackened iron with a
  hairline / rim in its colour; no crimson spiked banner left. Each still reads at a glance over gameplay (bright
  floors, fire); the slightly larger rune-wall chips do not crowd each other. In game, screenshots. (unreleased)
- **Shop: tight purse buys per gold**: when the gold cannot pay for every item that helps, the cheaper buy with
  more gain per gold wins (stage 6 run: Collapse Gem 2500 +6% over Bust 3000 +7%). `run_report` shop lines:
  check the buys when the shelf's helpful items cost more than the gold. (0.9049)
- **Laser crowd model vs measured**: the model gave Holy Laser 69% of holy damage per second at stage 6 (17,181 of
  24,998), so anything that speeds the gun (the Bust's -10 weight) outranks a +29% Collapse. Single target the
  laser is far smaller (Bust +2.6/s vs Collapse Gem +23.8/s). Compare the model's laser part with the measured
  flow (dealt vs arrived HP) in `run_report --crowd`; if the laser stage totals exceed what arrives, the laser
  crowd count needs the kill cap first. (0.9049)
- **Rune wall chips**: compact green/red/dim chips with the why above; readable, clear of the page names, not
  overlapping each other; no summary plaque at the top; "✔ Done" when nothing is left. In game, screenshot. (0.9049)
- **Shop rings without a shelf line**: the room plaque names no ringed item; only "Buy, then reroll" or nothing.
  Page seller line short: "Pages ✔ Collapse, Bash · ✖ Noise". In game. (0.9049)
- **Build plan panel (Holy Bullet)**: heading "Holy Bullet", holy (blue) vs gun (orange) per second, Lightning /
  Burst / Echo / Shadow with now and run columns; does the ranking match what the run felt like? Log `plan:` lines.
  (0.9049)
- **Burst as separate bullets**: Burst's gain with Holy Bullet is no longer +0% in stage 1 (model says about +17%);
  later stages close to before. `run_report` gate/wall lines that mention Burst. (0.9048)
- **"+<1% holy" instead of "+0% holy"**: no option shows +0% holy anywhere. In game and `run_report`. (0.9048)
- **Heal at 40%**: the fallback puts healing first only below 40% max HP. `run_report` gate lines with `fallback`
  and the HP in their context. (0.9047)
- **Model vs measured flow**: per stage, the model's holy damage per second against the HP that arrived and the
  damage dealt (`run_report --crowd`, Flow and Model lines). Run 4: stage 1 dealt 92% of what arrived. If the model
  stays far above what arrives, that is the case for the kill cap (`docs/PLANS.md` step 5). (0.9047)
- **Fire and plague overrating**: measured burn damage vs the model's Fire / Plague parts (run 3: 2 to 12 times
  below the model); where the burning enemies are (behind, past 30, farthest). `run_report --crowd`. (0.9047)
- **Pre-Holy keeper**: before Holy, a gate with a rune for 2+ holy builds keeps the dice ("For Bash, Fervor")
  instead of rerolling. `run_report` gate lines with `keeper`. (0.9046)

## Verified

(none yet)
