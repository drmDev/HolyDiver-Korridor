# Watch list

What the next run should show us: one line per recent change or open question, with how to check it. Add a line
whenever a change needs a run to confirm it; `/run-review` checks the open lines against the latest run and moves
the settled ones down to Verified, with the run and version that settled them.

Each line: **what**: what to look for (in game, or in which `run_report` output). (since version)
A line may carry `check:` lines under it, which `run_report --summary` runs and reports as pass / FAIL: `absent
"TEXT"` (no option's why shows it), `present "TEXT"`, `model_below_supply`, `not_keeper RUNE_ID`. Lines without a
check show as [look]: only the user or a screenshot settles them.

## Open

- **Shop rings on the item**: the shelf rings sit on their items (lifted 0.11 of the screen height from the table's
  foot; tuned on one shop's screenshot: check other shops), the same item twice gets two rings, and the plaque under
  the tables ("Buy 1 Ale · 2 Ale · 3 Mutton") does not cover anything. Buying the second of two copies first may leave
  the remaining ring on the bought spot (a bought display keeps its item; only counts are known). (0.9056)
- **Scar priced**: with a holy rune, Scar and the Scar Gem show a gain (never banned at the wall); the panel's holy
  split shows "Scar" while you hold it; after taking it, `run_report --spikes` shows the measured change beside the
  model's. (0.9055)
- **Power spikes**: do the marked spikes match the moments a run felt stronger, and the dips the weaker ones? With
  0.9054 from the start, the model column is filled: compare it with the measured change. (0.9054)
- **Evaluator panel**: Held shares look right (the permanent holy rune near 100, a dead rune dim, a weight rune red
  with Laser), Wants names helpful runes you lack; no "Gun" anywhere. `eval:` lines in the log. (0.9053)
- **Descend level in the records**: a Descend run's summary says `Mode: Descend (starts in Toulouse)` and the stage
  table has a level column; compare its crowd/supply per stage with an Anagni run. (0.9053)
- **Cups label goes after the win**: win the cups game and take the gem: the "★ Damage" (etc.) label over the cup
  is gone at once; the log says `cups: a gem_... was taken, label off`. (0.9052)
- **Run files and the summary**: after a run, `logs/runs/` holds one file for it (F5 reloads in the same file),
  and `run_report --summary` gives versions, the stage table (game seconds), decision counts, anomalies and these
  checks. (0.9052)

- **Holy Fervor panel**: with Holy Fervor permanent, heading "Holy Fervor", holy vs gun, "Fervor N% · X vs Y shots/s",
  then Fire / Plague / Destroyer / Focus / Pierce / Burst now and run. Does the ranking match the run? Does the
  fervor share match how often the game's fervor is on? Log `plan: Holy Fervor` lines. (0.9051)

- **No speed plaque on + / -**: pressing + or - shows no top-centre plaque; the panel's speed compartment shows
  the new speed and lights up for a moment. The boss auto-slow banner still shows. In game. (0.9050)

- **Supply cap**: the model's holy damage per second never passes what the stage sends. `run_report --crowd`: each
  stage's Model holy is below its Flow supply (now per game second); gains shrink near the cap (more of the same
  holy buys less), and the wall still favors runes for the stages ahead. Compare the supply per stage with
  `holy.CROWD` and refine it. (0.9050)
  check: model_below_supply
- **Keeper: Fervor needs Laser too**: before Holy, Pierce (and any rune that slows Holy Laser) is no longer kept
  "For Bullet, Fervor"; Echo, Burst, Lightning still are. `run_report` gate lines with "(no Holy yet)". (0.9050)
  check: not_keeper rune_pierce

- **Iron style everywhere**: every plaque (top centre, second row, far-left room plaque), banner (LOW HP, gate
  word, shelf why), rune-wall chip, gate badge, hazard triangle and secret mark is the panel's blackened iron with a
  hairline / rim in its colour; no crimson spiked banner left. Each still reads at a glance over gameplay (bright
  floors, fire); the slightly larger rune-wall chips do not crowd each other. In game, screenshots. (0.9050)
- **Laser crowd model vs measured**: the model gave Holy Laser 69% of holy damage per second at stage 6 (17,181 of
  24,998), so anything that speeds the gun (the Bust's -10 weight) outranks a +29% Collapse. Single target the
  laser is far smaller (Bust +2.6/s vs Collapse Gem +23.8/s). Compare the model's laser part with the measured
  flow (dealt vs arrived HP) in `run_report --crowd`; if the laser stage totals exceed what arrives, the laser
  crowd count needs the kill cap first. (0.9049)
  Run 3 (Dec 8): crowd stage 2 model holy 1436/s vs 1017 HP/s arriving (141%); stage 4 10,628 vs 11,243 (95%)
  with the gun dealing too. The model reaches past what there is to kill: the kill cap is due.
- **Rune wall chips**: compact green/red/dim chips with the why above; readable, clear of the page names, not
  overlapping each other; no summary plaque at the top; "✔ Done" when nothing is left. In game, screenshot. (0.9049)
- **Shop rings without a shelf line**: the room plaque names no ringed item; only "Buy, then reroll" or nothing.
  Page seller line short: "Pages ✔ Collapse, Bash · ✖ Noise". In game. (0.9049)
- **Build plan panel (Holy Bullet)**: heading "Holy Bullet", holy (blue) vs gun (orange) per second, Lightning /
  Burst / Echo / Shadow with now and run columns; does the ranking match what the run felt like? Log `plan:` lines.
  (0.9049)
- **Burst as separate bullets**: Burst's gain with Holy Bullet is no longer +0% in stage 1 (model says about +17%);
  later stages close to before. `run_report` gate/wall lines that mention Burst. (0.9048)
  Run 3 (Dec 8): never offered in stage 1; later +13% to +19%.
- **Model vs measured flow**: per stage, the model's holy damage per second against the HP that arrived and the
  damage dealt (`run_report --crowd`, Flow and Model lines). Run 4: stage 1 dealt 92% of what arrived. If the model
  stays far above what arrives, that is the case for the kill cap (`docs/PLANS.md` step 5). (0.9047)
  Run 3 (Dec 8): above in stage 2 (141% of arrival), at it in stage 4 (95%), close in stage 5 (model 56k, dealt
  55k of 72k). Below in stage 3 (model 5.7k, dealt 14.8k: a dense stage, only 174 s sampled).

## Verified

- **Heal at 40%**: the fallback puts healing first only below 40% max HP. `run_report` gate lines with `fallback`
  and the HP in their context. (0.9047)
  Confirmed by the user in play (Dec 8); the decide record carries no current HP, so the report cannot show it. (run 3, v0.9049)
- **Shop: tight purse buys per gold**: when the gold cannot pay for every item that helps, the cheaper buy with
  more gain per gold wins (stage 6 run: Collapse Gem 2500 +6% over Bust 3000 +7%). `run_report` shop lines:
  check the buys when the shelf's helpful items cost more than the gold. (0.9049) Run 3 (Dec 8), 21:55:40, after F5 into the fix: same shelf, 5451 gold, Collapse Gem bought over the Bust. (run 3, v0.9049)
- **"+<1% holy" instead of "+0% holy"**: no option shows +0% holy anywhere. In game and `run_report`. (0.9048) 42 "+<1% holy", no "+0% holy" after 0.9048 loaded (the 5 seen were before 20:53). (run 3, v0.9049)
- **Fire and plague overrating**: measured burn damage vs the model's Fire / Plague parts (run 3: 2 to 12 times
  below the model); where the burning enemies are (behind, past 30, farthest). `run_report --crowd`. (0.9047) Run 3 (Dec 8): Fire now close: measured 169/s vs model 189 (crowd stage 2), 536 vs 562 (stage 4). Plague measured 96/s vs model 15 (stage 1): the rest is non-holy plague the model does not count. (run 3, v0.9049)
- **Pre-Holy keeper**: before Holy, a gate with a rune for 2+ holy builds keeps the dice ("For Bash, Fervor")
  instead of rerolling. `run_report` gate lines with `keeper`. (0.9046) Run 3: Pierce "For Bullet, Fervor (no Holy yet)", dice kept (20:38:39), taken. (run 3, v0.9049)
