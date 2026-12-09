# Watch list

What the next run should show us: one line per recent change or open question, with how to check it. Add a line
whenever a change needs a run to confirm it; `/run-review` checks the open lines against the latest run and moves
the settled ones down to Verified, with the run and version that settled them.

Each line: **what**: what to look for (in game, or in which `run_report` output). (since version)
A line may carry `check:` lines under it, which `run_report --summary` runs and reports as pass / FAIL: `absent
"TEXT"` (no option's why shows it), `present "TEXT"`, `model_below_supply`, `not_keeper RUNE_ID`. Lines without a
check show as [look]: only the user or a screenshot settles them.

## Open

- **Enemy life reading**: in a run on 0.9064, `--spikes` fills 'enemy life s' and the gains where nobody got away
  read 'spike: enemies die faster' / 'dip: enemies live longer' or nothing, not 'supply-bound: no reading'. Does a
  rune the model rates high (Holy Laser, Lightning in stages 4-6) shorten enemy life? Is the life number steady
  between gains (no swings of 30% with nothing gained)? 'dealt / arrived' never passes 100%. Rows that share a window
  say 'overlaps ...'. The summary's 'No reading for N gains' line should count 0 supply-bound. (0.9064)
- **Bought die ticks off**: buying a Wooden Die (or any die) the shelf rings drops its ring and the 'Buy Wooden Die'
  plaque at once and the shelf is not re-planned (no second `shop: plan for this shelf` line with the same items
  right after `items gained: Wooden Die`); a real reroll still re-plans the new shelf. In-game: confirm by screenshot.
  (0.9063)
  Run 4 (Dec 9, v0.9062, before the fix): the bug shows: shop #80 took Wooden Die, #81 4 s later re-planned the
  same shelf and said "Buy: Wooden Die" again.
- **Spike readings**: `--summary`'s Power spikes table lists only gains where enemies still got away and the
  arrivals held still; the rest are counted on the 'No reading for N gains' line. In `--spikes`, do the remaining
  spikes line up with a rise in 'dealt / arrived', and is 5% walked past (`BOUND_PASSED`) the right cutoff? Run 3 of
  Dec 9 replayed: 14 of 50 gains supply-bound (Burst's +140% among them), 2 following the arrivals. (0.9063)
  Run 4 (Dec 9): 30 of 39 gains supply-bound, 3 following the arrivals; stages 4-6 dealt 95-99% of arrivals, so
  almost nothing after stage 3 reads. Of the 6 left, Haste, Holy Collapse, Holy Fervor and Destroyer moved with
  walked past (e.g. Destroyer 44% -> 15%); the Holy Bash and Holy Cleanse dips did not (noise). 'dealt / arrived'
  often passes 100% (108%, 120%: damage on enemies that arrived before the window), so it is no clean measure.
- **Treasure pointer and room version**: in a room whose treasure is off screen, X draws a gold arrow at the
  screen edge with 'Treasure', pointing at it (the Rome shop's spot sat at x=1941 on a 1920 screen); walking that way
  finds it. The room plaque's last line ends with the version ('v0.9062'), so an F5 reload shows. The log line
  'treasure ring(s) on screen; not drawn: ...' says why a spot got no ring. (0.9062)
- **Supply by level**: the summary's model / supply stays at or under 100% on thin levels (Inab, Cluny) as well as
  dense ones (Toulouse, Sorbonne); compare each stage's measured supply with `LEVEL_RATE[level] x ARRIVE_HP[stage]`
  and refine the two tables (Marseille has no rate yet). (0.9061)
  check: model_below_supply
  Run 3 (Dec 9): pass on 6 stages (15% to 64%); Marseille (stage 3) still has no rate.
  Run 4 (Dec 9): pass on 6 stages (25% to 75%; Anagni, Cluny, Inab, Sorbonne).
- **Bloodlust model vs measured**: Bloodlust's model gain in `--spikes` is now small (the bloodlust time is capped at
  15%); compare with the measured change and the crowd report's "bloodlust: on N% of the time". (0.9061)

- **Shop rings on the item**: the shelf rings sit on their items (lifted 0.11 of the screen height from the table's
  foot; tuned on one shop's screenshot: check other shops), the same item twice gets two rings, and the plaque under
  the tables ("Buy 1 Ale · 2 Ale · 3 Mutton") does not cover anything. Buying the second of two copies first may leave
  the remaining ring on the bought spot (a bought display keeps its item; only counts are known). (0.9056)
  Not seen (run 1, Dec 8-9): the run never loaded 0.9056 (last F5 was 0.9055).
- **Power spikes**: do the marked spikes match the moments a run felt stronger, and the dips the weaker ones? With
  0.9054 from the start, the model column is filled: compare it with the measured change. (0.9054)
  Run 1: Lightning +31% / +35% measured (stages 3, 4) vs model +0%; Haste +91% vs +0%; Holy Laser +41% (stage 6)
  vs +2%; Scar +72% vs +3% (kills/s fell, so gem noise). The model misses Lightning's chain, Haste and laser gains.
- **Evaluator panel**: Held shares look right (the permanent holy rune near 100, a dead rune dim, a weight rune red
  with Laser), Wants names helpful runes you lack; no "Gun" anywhere. `eval:` lines in the log. (0.9053)
- **Cups label goes after the win**: win the cups game and take the gem: the "★ Damage" (etc.) label over the cup
  is gone at once; the log says `cups: a gem_... was taken, label off`. (0.9052)
- **Holy Fervor panel**: with Holy Fervor permanent, heading "Holy Fervor", holy vs gun, "Fervor N% · X vs Y shots/s",
  then Fire / Plague / Destroyer / Focus / Pierce / Burst now and run. Does the ranking match the run? Does the
  fervor share match how often the game's fervor is on? Log `plan: Holy Fervor` lines. (0.9051)

- **No speed plaque on + / -**: pressing + or - shows no top-centre plaque; the panel's speed compartment shows
  the new speed and lights up for a moment. The boss auto-slow banner still shows. In game. (0.9050)

- **Supply cap**: the model's holy damage per second never passes what the stage sends. `run_report --crowd`: each
  stage's Model holy is below its Flow supply (now per game second); gains shrink near the cap (more of the same
  holy buys less), and the wall still favors runes for the stages ahead. Compare the supply per stage with
  `holy.CROWD` and refine it. (0.9050)
  Run 1: FAIL, stage 4 at 109% of supply (6343 vs 5840; laser 5355 of it, the gun dealt 5444 in all).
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
  Run 1: stage 4 laser 5355/s of 5444 dealt (model above supply); stage 6 laser 19.4k of 25.7k vs 27.9k dealt: fine.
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
  Run 3 (Dec 9): stage 4 Burst measured +140% (kills/s 2.2 -> 5.0) vs model +6%; stage 5 -26% vs +9%.
- **Model vs measured flow**: per stage, the model's holy damage per second against the HP that arrived and the
  damage dealt (`run_report --crowd`, Flow and Model lines). Run 4: stage 1 dealt 92% of what arrived. If the model
  stays far above what arrives, that is the case for the kill cap (`docs/PLANS.md` step 5). (0.9047)
  Run 3 (Dec 8): above in stage 2 (141% of arrival), at it in stage 4 (95%), close in stage 5 (model 56k, dealt
  55k of 72k). Below in stage 3 (model 5.7k, dealt 14.8k: a dense stage, only 174 s sampled).
  Run 1: model at 29-40% of dealt in stages 1, 2, 3, 5 (e.g. stage 5: 5.7k vs 15.2k dealt, supply 14.9k); 109% in
  stage 4; 82% in stage 6. Plague measured 747/s (stage 5) vs model 311.

## Verified

- **Plenty of dice rerolls**: with 3 or more dice, a rune gate where nothing helps Holy shows the ↻ Reroll plaque
  even with Holy held (no "keep the dice" in its gate line); with 2 or fewer the worth test still decides.
  `run_report` gate lines: "Reroll: YES" with dice >= 3. Does spending down to 2 leave enough for later shops?
  (run 4 of Dec 9, v0.9062)
  Run 4: stage 1 with 3 dice and Collapse held: "Reroll: yes ... Nothing for Collapse"; every "keep the dice" had
  2 dice or fewer (~3%, ~8%, ~2%). Shops still rerolled (stage 3 shelves with 3 and 2 dice).
- **Rerolls kept once Holy is online**: with Holy held and nothing helping, a gate worth ~<10% expected says
  "...a new pair adds ~N%, keep the dice" and no ↻ Reroll plaque; pre-Holy gates still reroll. (run 4 of Dec 9,
  v0.9062)
  Run 4: stage 2 "a new pair adds ~3%, keep the dice" (2 dice; Haste taken, no HP or weight cost); the kept dice
  went into stage 3 shop rerolls that found the Collapse Gem and Wooden Die.

- **Overlay and writers after the module split**: no behaviour change is intended. The overlay's features are now
  objects (`esp.level`, `esp.panel`, `esp.shop`, `esp.secrets`), the plans live in `plans.Planner`, and the memory
  writers live in `game_writer.py` (`GameWriter.start()`). In game, everything should look and act as before: the
  corridor markers and panel, the rune pick ring, shop rings and plaque, rune wall chips, the gem handover, secrets,
  X treasure rings, the + / - speed, F1 Rosaries, End restoring the stock speed, and F5 reloading. Nothing new should
  appear in `logs/overlay_errors.txt` or as "failed" lines in `logs/debug.txt`. (run 3 of Dec 9, v0.9062)
  Run 3 (Dec 9): ran from 15:26 on; no "failed" lines and no overlay_errors.txt; shop rings, rune pick, wall,
  gem handover, secrets and F5 all logged as before (End's speed restore not checked).
- **Last stage spends its dice**: on the last stage no gate line says "keep the dice"; a run that reaches it with
  dice ends with fewer unused. `run_report` gate lines of the last stage. (run 3 of Dec 9, v0.9061)
  Run 3 (Dec 9): no "keep the dice" on stage 6; the one useless gate (Hystery) rerolled with 4 dice.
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
- **Run files and the summary**: after a run, `logs/runs/` holds one file for it (F5 reloads in the same file),
  and `run_report --summary` gives versions, the stage table (game seconds), decision counts, anomalies and these
  checks. (0.9052) Run 1: one file `logs/runs/`, F5 reloads kept it, summary complete. (run 1, v0.9055)
- **Treasure rings on X**: in a room with treasure the plaque's last line reads "[V]: Hide  [X]: Treasure"; X puts
  a gold ring around each treasure left (around it, not over it, near and far), X again clears them, a taken
  treasure's ring goes, and the next room starts with no rings (0.9060: `treasure rings off: new room`). Log `treasure rings on (X)` and `catacombs: N treasure ring(s) on screen`. Does X do
  anything in the game itself? In game, screenshot. (0.9059) Run 2 (Dec 9): rings drawn (1-3 on screen), X toggles, `treasure rings off: new room` at 12:11:52; the user found a missed treasure with them. (run 2, v0.9060)
- **Spikes model column is real**: the Power spikes table's `model` is no longer +0% for every row; compare it with
  the measured change (the last run re-read: Haste +16% vs +91%, Scar +9% vs +72%, Lightning -7% / -1% vs +31% /
  +35%). Lightning chains the gun in a crowd now (shots line up on Lightning); if the model still says Lightning
  is flat or negative while the run measures +30%, the weight cost or the chain reach is wrong. (0.9057) Run 2: model filled for 17 of 22 rows (Scar +51% vs +41% measured, Radius +14% vs +44%). (run 2, v0.9058)
- **Summary mode line**: "Mode: Descend (first level recorded: X at stage N)" names no start level it did not see.
  A run played on 0.9053 or later from stage 1 shows the real start. (0.9057) Run 2: 'Mode: Descend (first level recorded: Toulouse)', from stage 1. (run 2, v0.9058)
- **Descend level in the records**: a Descend run's summary says `Mode: Descend (starts in Toulouse)` and the stage
  table has a level column; compare its crowd/supply per stage with an Anagni run. (0.9053)
  Wrong (run 1): the summary says 'Descend (starts in Anagni)', not Toulouse, and the level column is n/a for stages
  1-2, then Anagni, Cluny, Toulouse, Sorbonne for stages 3-6: the mode or level record is off. Run 2 (0.9057 from the start): Toulouse at stage 1, a level for every stage; Descend starts in Toulouse. (run 2, v0.9058)
- **Scar priced**: with a holy rune, Scar and the Scar Gem show a gain (never banned at the wall); the panel's holy
  split shows "Scar" while you hold it; after taking it, `run_report --spikes` shows the measured change beside the
  model's. (0.9055)
  Run 1 (0.9055 only from 00:16:33, stage 4 on): Scar was already held (taken 00:09:25 under 0.9053, then 'Hurts
  Laser'); the one later Scar line says '+1% holy' (222/s), not the +10% the changelog expects with Holy Laser; no
  gate offered it before holding it, so no wall ban to check. Still open. Run 2: Scar +54% / +15% / +17% at the picks, favored at the wall (+20%), never banned; panel split showed Scar. (run 2, v0.9058)
