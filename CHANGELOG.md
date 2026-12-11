# Changes

Versions from 0.9000 on count up by 
0.0001 (0.9000, 0.9001, 0.9002...).

## 0.9184
- **Turks' shop: no reroll, for real.** The shelf plan named the shop from its pool, which did not match what the rings saw, so the Turks' shelf still said "Reroll" (run 25). The shop is now named from what stands on its shelves; the plan's shop is logged ("shop: plan in constantinople: ...") and written to the run file.
- **Spread counts in the gun.** The side cannons' half bullets now count in your shot damage outside fervor too. Pooled over 10 runs, Spread raised damage by +21% while the model said +1%; now it says +18%. The holy advice itself is unchanged: outside fervor the gun is not holy.
- **Holy Bullet reach.** A pierce life reaches about 0.6 enemies, not 1 (a big enemy costs two lives; three runs agree), so the Holy Bullet's reach is scaled by it.
- **Gains under 1% read "+<1% holy",** never "+1%" beside "Under 1% for Holy".
- **Reports:** `--boss` counts the Shadow's copies with the shots (run 25 stages 5-6 now read 0.98 and 1.05 of the model, was 0.00); each option in the run file says whether it was judged now or over the run (`horizon`, `stages`).

## 0.9181
- **Page seller: how many pages to pay for.** Each 300 g payment shows the next page in the seller's fixed order, so the shop plaque now says how many payments reach the last page worth banning or favoring ("Pages: pay 2 x 300g → ✔ Spread", with the pages in order under it), or "Pages: don't pay". That gold is set aside before the shelf is planned.
- **Gem gates look ahead.** A gate of gems and the cups game judge a gem on the better of what it adds now and over the stages ahead (a gem is kept). A Holy Gem no longer loses to a Regen Gem just because the stage's enemies already die as fast as they arrive.
- **Mark imps are marked.** A bright cyan ring on the floor under every mark imp (+10 max HP when killed) up to 40 m ahead, so they stand out in a crowd and on the green levels. No lane or text is drawn. Switch: `markimps` in `config/overlay.json`.
- **Secret labels match the other labels:** the house lettering and colours, with a diamond marker.
- **Turks' shop:** no shelf reroll is advised there (a reroll only deals new trade gems); its shelf rings sit on the gems. Lyon's first table's ring sits on its item.
- The info panel sits a little lower, clear of the gold and golden imp counters.

## 0.9168
- **Run digests.** `tools/digest.py` parses each run file once into `logs/digests/` (what the report reads: decisions, crowd records, events, and derived tables). Every report reads the digests now; `--from-files` parses the run files. The output is identical on all 25 runs for every view (summary, full, boss, crowd, spikes, list, checks, versus, pool). New: `--table decisions|stages|gains|bosses` prints one line per row, with `--run`, `--stage`, `--kind` filters (`--options` adds the advisor's options to decisions).
- **Boss log: who hit you.** The boss record counts an enemy as having reached you when it hit you, not only when it walked within 1.0 of you. A lancer (Grunt_Lance) hits from further, so run 23's 5,076 + 4,005 HP from it were logged as 'reached you 0'. Each big other enemy now has `hit_you` (HP it took from you), `hit_n` and `hit_from` (the distance ahead it first hit from); the first hit is logged, and `--boss` shows a 'hit you (HP, from ahead)' column. The walking-in test (REACHED) and the damage checks are unchanged.

## 0.9167
- **The mod updates itself.** On start it checks the GitHub releases, downloads a newer version in the background and checks it (GitHub's checksum, the release's `SHA256SUMS.txt`, every file against the zip's manifest). The title screen then says "Update ... ready": F6 there restarts the mod with it, or the next start installs it. Your settings, logs, runs and game data are kept; a version that fails to start is rolled back and skipped. `"check": false` in `config/update.json` turns it off; a git checkout never updates itself.
- **Game data follows the mod too.** The extracted data is rebuilt when a mod update changes what it extracts, not only after a game update.

## 0.9067
- **Test Release.** Test.

## 0.9066
- **Renamed to Holy Diver.** The exe is `HolyDiver.exe` (no spaces), the release zips are `HolyDiver-<version>-win64.zip` and `HolyDiver-<version>.zip`, the launcher is `holydiver.bat`, and the environment variables are `HD_DEBUG` and `HD_CHILD`. The original KORRIDOR Helper is still credited in the README.
- **Update check removed.** The helper no longer asks GitHub for newer versions; the `update` overlay switch is gone. Release publishing still reads `config/update.json`.

## 0.9065
- **A plain info panel.** One row: the heading ("No Holy", "Holy" or the plan's name), the Rosaries and the game speed. The advisor's rows (holy vs shots, the split, Held, Wants) and the version number are gone from the panel and the room plaque; the version is in the startup log line.
- **A quieter console.** Developer detail (decisions, crowd, evaluator, advice lines, run state, items, art and font loading) moved to DEBUG (`kh.bat --debug`). The run files in `logs/runs` are unchanged.

## 0.9064
- **Power spikes read even when you kill everything.** In the last run 30 of 39 gains had no reading: from stage 3 on you killed 95-99% of what arrived, so damage dealt per second only followed the level. The crowd log now times how long each enemy lives from arrival to death, and such a gain is read on that: "spike: enemies die faster" or "dip: enemies live longer". `--spikes` shows it as "enemy life s".
- **"dealt / arrived" stays at or under 100%.** It counted damage on enemies that were there before the window (108%, 120% in the last run); it now counts only the enemies that arrived in it. Runs before 0.9064 show n/a.
- **Gains close together are flagged.** A gain whose window holds another gain says "overlaps ..." in the reading: both are mixed into it.
- **Rosaries are not power gains.** The 3 Rosaries a run starts with (and F1's) showed up as gains in the spike table.

## 0.9063
- **A bought die no longer re-plans the shop.** Buying a Wooden Die added a die, the shelf took that for a reroll, re-planned and rang the die you had just bought. The shelf now re-plans only when a die is spent in that room.
- **Power spikes read honestly.** When almost nobody walks past (5% or less on both sides), damage dealt per second only follows what the level sends, so such a gain is marked "supply-bound: no reading" (run 3 of Dec 9: Burst's +140% was this); one where the arriving HP moved the same way is "follows the arrivals". `--spikes` adds the arrived HP per second and the share of it dealt; `--summary` lists only real spikes and dips and counts the rest.
- **Run reviews judge the advice, not the player.** The summary no longer counts whether the advice was followed: fast play says nothing about the advice.

## 0.9062
- **Plenty of dice rerolls.** With 3 or more reroll dice, a rune gate where nothing helps Holy says reroll even once you hold Holy (stage 3 with 5 dice said "keep the dice"). With 2 or fewer, the 10% worth test still decides; the last stage always rerolls.
- **Treasure off screen gets a pointer.** X drew nothing when the room's treasure sat just past the screen edge (the Rome shop's, at x=1941 on a 1920 screen). It now draws a gold arrow at the edge with "Treasure", pointing at it; the log says which treasures got no ring and why.
- **Version on the room plaque.** A catacomb room's plaque ends with the version ("[V]: Hide  [X]: Treasure  v0.9062"), so an F5 reload shows there too.
- **Under the hood.** The overlay's features are objects that own their state (`esp.level`, `esp.panel`, `esp.shop`, `esp.secrets`), the plan-once rule lives in `plans.py`, the memory writers moved to `game_writer.py` (`GameWriter.start()` starts its keys and tick), and every run context is built by `holy.context`. No behaviour change intended.

## 0.9061
- **Enemy supply follows the level.** Enemies arrive at a rate the level sets (Inab about 3 a second, Toulouse and Sorbonne about 6) with the HP the stage sets; the advisor now caps holy damage at that level's supply, not the stage's average over levels (run 2's Inab stage 5 sent 6,000 HP/s where the old table said 10,455). Stages ahead keep the average: their level is not known yet.
- **The last stage spends its dice.** A rune gate that offers nothing rerolls on the last stage whatever a new pair is worth: the last run ended with 3 dice unused.
- **Bloodlust rated down.** Deaths near you are now the measured 0.1 to 0.6 a second (the old table counted despawns too), and the bloodlust time is capped softly at the 15% seen in play: Bloodlust read +48% and the run measured -37%.
- **Laser with Focus.** A laser strike loses Focus; the crowd model credited the faster Focus bullets to fervor anyway. Fervor and laser together are now counted against the bullets outside fervor.
- **One model, faster.** The single-target number is the crowd model with one target (it now counts the fire and plague a single target takes); every holy source is one list of hits that a single loop turns into its part, stacks and scar; the advice ranks by one `judge` (now or over the run) with `loss` as its other side; and `holy_dps` is cached, so a decision that weighs every rune over every stage ahead costs a fraction of before.

## 0.9060
- **Treasure rings are per room.** X's rings stayed on into the next room and circled its treasure before you had looked. Every room now starts with them off; X turns them on for that room only.

## 0.9059
- **X rings the treasure.** In a catacomb room, X shows or hides the shop's gold ring around each treasure you can still take; it is off at start (finding treasure stays your job), and the ring is sized to surround the item at its distance, not cover it. While the room holds treasure the plaque's last line says "[V]: Hide  [X]: Treasure".

## 0.9058
- **Fewer rerolls once Holy is online.** In the last run the three dice went: Holy Bash (a new Holy), Holy Collapse (+165%), then a duplicate Holy Bash for +1%. Floor runes vanish at the boss, so a rune is worth what it adds this stage (x0.25, `FLOOR_WEIGHT`; in full on the last stage, which has no pick after it) plus what it adds to the run as the permanent pick beyond the best floor rune you already hold (`run_gain`). Holding Holy, a useless pair spends a die only when a fresh pair is expected to be worth 10% (`REROLL_WORTH`) of your holy damage (the better of two random runes; `advice.reroll_worth`). Below that the gate says "Nothing for Bash, Collapse; a new pair adds ~4%, keep the dice" and the fallback pick (a harmless rune) is taken. Replayed on the last two runs: the Holy Collapse reroll (worth 13%) still goes; the duplicate-Bash one (4%) and the stage 1 rerolls of run 1 (2-8%) do not. Before Holy nothing changes: the first Holy always pays.

## 0.9057
- **Power spikes: the model column was always +0%.** The panel logs its evaluation the second an item lands, and the spike report took that record as the "before". It now takes the last one strictly before the gain: in the last run Haste reads +16% (measured +91%), not +0%.
- **Lightning chains the gun in a crowd.** Every bullet chains (`docs/RUNES.md`), but only the holy hits did in the shots-per-second number. In a crowd the gun now carries the chain, so the fallback and the panel's shots line value Lightning; the single-target number is unchanged. Measured in the last run: Lightning +31% and +35% where the model said nothing.
- **Stage supply refreshed** (`holy.CROWD`): the mean of run 3 and the last run (a Descend run, where the level changes what arrives: stage 5 was 6000 and 14910 HP/s). The old stage 4 value (7100) let the model pass the 5840 measured.
- **Run summary mode line:** "first level recorded: Anagni at stage 3" (the level is recorded from 0.9053; the old text claimed the run started there).

## 0.9056
- **Shop rings fixed for a crowded shelf.** Two of the same item to buy (two Ale) got their two rings on one display, "Buy 2" stacked over "Buy 1"; each buy now gets a display of its own. Buying one of two no longer hides the other, and an item you held before the shop can be advised. The rings sit higher, on the item instead of the foot of its table, and a plaque under the tables names the numbered buys: "Buy 1 Ale · 2 Ale · 3 Mutton".

## 0.9055
- **Scar counts for Holy.** Read from the game's code: every hit fills the enemy's scar counter (a holy Bash, Cleanse or Collapse hit 16 points, a bullet or laser strike 4, a side cannon's 2) and every 16 points (32 with the Scar Gem) it takes a scar hit of 60 x your damage multiplier (300 with the gem). The advisor now counts what your holy hits and the fervor's extra bullets or laser strikes add that way, as the holy part **Scar** (on the panel's split and in the gains: "+10% holy: Scar"), and the scar on ordinary bullets in your shots per second. Before, Scar read "Nothing for Holy" and the rune wall banned it; with Holy Laser it is now worth about +10% (the Scar Gem more on top). `docs/RUNES.md` and `docs/FORMULAS.md` explain the mechanic.

## 0.9054
- **Power spikes in the run report.** `run_report --spikes` lists every rune and trinket you gained with the damage you dealt per second over the few combat segments before and after it (same stage, medians), kills per second, the share of enemies that walked past and what the advisor expected; jumps of +30% or more are marked spike, falls of -23% or more dip. `--summary` shows the spikes and dips, and the run review checks each against the model. In the last run: Portals +140%, Holy Laser +105%, Hystery -32%.
- The run file now records what kind each gained item is (rune, trinket, gem), so gems never count as a cause.

## 0.9053
- **The info panel is the evaluator's view, for every holy build.** Under the top row: holy vs **shots** per second (your own shots; "gun" is gone from the overlay, the fallback now says "More shot damage"), the holy damage split by part, then **Held**: each rune you hold with its share of your holy damage now and over the run ("-" for a floor rune, red when it costs holy damage), and **Wants**: the helpful runes the advisor steers toward with their gain now and over the run (a plan's runes with Holy Bullet or Holy Fervor; otherwise the three best over the run). Logged as `eval:` and kept in the run file.
- **Descend runs are told apart.** The menu's Descend starts the run in Toulouse (level 3 of 6) at stage 1; enemy HP follows the stage, but which enemies come follows the level. The log, the run file and every crowd segment now carry the level (and Descend), and `run_report --summary` shows the mode and a level column, so crowd measurements of Descend runs can be compared with Anagni starts.
- **Panel text measured right.** The panel measured its rows at fractional font sizes, which Tk refuses, so every plan row was laid out by a rough estimate.

## 0.9052
- **Cups game: the label goes once you take the gem.** The starred gem name over the cup stayed after you won and took it; it now goes as soon as one of your gem piles grows, and stays gone for that cups game.
- **No Rosaries left shows red.** At 0 Rosaries the info panel's rim turns red and the Rosary icon is struck through in red beside the 0: the next death ends the run.
- **One file per run for the review.** Each run writes `logs/runs/<start>.jsonl`, one JSON record per line (run events, items, speed changes, decisions, crowd segments, build plans); an F5 reload continues the same file. `run_report` reads these instead of the large `debug.txt` (`--log` still reads the log).
- **`run_report --summary`:** one page per run with the versions it used, a stage table (the model's holy damage per second beside the HP that arrived and the damage dealt, per game second), decision counts, anomalies, and the watch list's `check:` lines run as pass / FAIL. Stages are numbered from 1 in the reports, as in the game.

## 0.9051
- **Evaluator view for Holy Fervor.** With Holy Fervor as your permanent rune, the panel's heading says "Holy Fervor" and it shows holy vs gun damage per second, a line with the share of the time fervor is on and the gun's shots per second in fervor and out of it ("Fervor 21% · 20 vs 5 shots/s"), then Fire, Plague, Destroyer, Focus, Pierce and Burst with their gain now and over the run. Holding both Holy Bullet and Holy Fervor, the one doing more holy damage names the panel. Each new plan is logged (`plan: Holy Fervor: ...`).

## 0.9050
- **One iron look for the whole overlay.** Every plaque (top centre, under it, the room plaque on the left), banner (LOW HP, the gate words, the shelf's why), rune-wall chip, gate badge, hazard triangle and secret mark is now the info panel's blackened iron: cut corners, rivets, a thin line in its colour (green good, red bad, gold). The crimson spiked banners and the neon hexagons are gone.
- **Holy damage is capped at what the stage sends.** The advisor's holy damage per second can no longer pass the enemy HP that arrives per second (measured per stage): delivered = supply x (1 - e^(-potential / supply)). In the last run the model gave about 1.5 times what arrived from stage 3 on; now more of the same holy buys less once you outkill the stage, and what helps the stages ahead still counts.
- **The crowd sampler counts game seconds** (wall time x the game speed you set), so `run_report --crowd` compares its flow with the model's damage per game second.
- **Before Holy, a rune counts for Fervor only when it helps Holy Laser and Holy Fervor both.** Pierce (its weight slows the laser) is no longer kept "For Bullet, Fervor".
- **No speed plaque on + / -:** the panel's speed box shows the new speed and lights up. The boss auto-slow banner stays.

## 0.9049
- **Evaluator view in the info panel (Holy Bullet first), for tuning while playing.** With Holy Bullet as your permanent rune, the heading says "Holy Bullet" and the panel grows taller: holy vs gun damage per second, then Lightning, Burst, Echo and Shadow with their gain **now** (what a gate judges) and over the **run** (what the wall and the permanent pick judge), gold from +10%. The version moves under the speed box, and the panel sits higher (27% down the screen, was 37%) to leave room for the taller plate. Each new plan is logged (`plan: ...`, with the Holy Bullet hit, enemy HP, enemies per bullet and the seconds between casts). Option `plan` in `config/overlay.json`.
- **Shop plaque: the rings say what to buy.** An item to buy that has its ring on the shelf is no longer named on the room plaque ("Shelf: buy Hand of Saint Ladislas, Tongue of ..." is gone): the plaque says only "Buy, then reroll", or nothing. The page seller's line is short: "Pages ✔ Collapse, Bash" (✔ favor, ✖ ban, names without "Holy"). Favor is a check mark everywhere now ("✔ Favor"): the star read like an X.
- **Shop: a tight purse buys the most gain per gold.** When the gold cannot pay for every item that helps, the shelf's buys are ranked by gain per gold instead of raw gain, so the gold left buys what a reroll finds. In a stage 6 shop with 5451 gold the Bust of Saint Louis (3000, +7% from its -10 weight speeding the laser) was picked over the Collapse Gem (2500, +6%); now the gem is.
- **Rune wall: small chips, why on top.** Each page's Favor / Ban / Leave is a compact plate with a thin green, red or dim rim (no spiked ends), a little higher than before, with its few words of why ("+75% holy") above the chip instead of under it on the page's name. The summary line at the top ("✔ Focus ✖ Hystery") is gone; "✔ Done" still shows when nothing is left to favor or ban.

## 0.9048
- **Burst with Holy Bullet, each repeat its own bullet.** Every Burst repeat of the flagged shot is a separate bullet fired a moment later: where the first bullet killed, the repeat hits the enemies behind instead of the dead again. Burst on a lone Holy Bullet in stage 1 goes from +0% to +17% (more enemies in your lane than one bullet pierces); later stages barely move (stage 4: +71% to +76%).
- **A tiny gain says "+<1% holy"**, never "+0% holy".

## 0.9047
- **More crowd measurements (logging only).** The crowd sampler now logs the flow of each segment: enemies arriving per second and their HP, kills, enemies walking past, and the damage actually dealt per second. It also logs where the burning enemies are (behind you, past 30 ahead, the farthest one) and how many enemies stand behind you or past 30. `run_report --crowd` prints these per stage beside the holy damage per second the advisor's model gave, to measure how far a strong build outruns the enemies the game sends.
- **Healing is advised a little later:** when Holy gives no answer, the fallback puts healing first below 40% of your max HP (was 50%).

## 0.9046
- **Fewer rerolls before Holy.** Until you hold a holy rune, a rune gate with a rune good for several holy builds is no longer rerolled: that rune gets the check mark ("For Bash, Fervor", "For any Holy") and you keep your dice. It counts when it adds +5% or more for at least two of Bash, Bullet, Collapse, Cleanse and Fervor (Holy Laser and Holy Fervor as one): Lightning, Echo, Fire, Plague, Shadow, Destroyer, Pierce. Once you hold Holy, the gate rerolls as before when nothing helps what you hold.

## 0.9045
- **Side cannons count in fervor.** Read from the game's code: in a Holy Laser fervor every side cannon fires its own full-damage beam at an angle (it counts for the length it stays on the track), and in a bullet fervor each side cannon's half bullet counts, with its 3-tick fire and plague stacks. Side Cannons, the Laser Gem (an extra pair while holy is on) and the Cannon Gem (a narrower spread) are now priced for Holy.

## 0.9044
- **Shop items to buy get a ring.** Each recommended item on the shelf is circled with the rune pick's gold ring and "Buy" ("Buy 1", "Buy 2" for several); the plaque still names them. Where each ring went is logged (`shop: rings ...`) to check it against the game.
- **The version shows under the info panel**, small and dim, so an F5 reload shows which version is running.

## 0.9043
- **Fire and Plague count for Holy.** Read from the game's code: every Holy Bash, Collapse and Cleanse hit and every laser strike leaves a 6-tick fire and plague stack on each enemy it hits. The advisor now counts the damage those stacks add (beyond what your gun's bullets would leave anyway), so with Holy Laser, Fire and Plague are favored instead of banned.
- **The crowd sampler measures the stacks:** enemies burning or plagued, stacks alive and the damage per second they deal, shown by `run_report --crowd`; it also counts enemies within 3.2 (one Cleanse's reach).
- `docs/ADVICE.md`: how the advice decides, for developers new to the code (a draft).

## 0.9042
- **The crowd model uses two full runs.** Enemy counts, HP and deaths near you per stage are the mean of two runs: stage 2 enemies are tougher than thought (Echo and damage count for more early), fewer enemies stand in your lane late (the laser counts a little less), and enemies die near you more often (Bloodlust counts for more). Priests: about 4 of each gem type per stage, which prices the Eyes of Saint X.
- **An option that costs holy damage says where:** "Hurts Laser" instead of "Nothing for Bash, Cleanse" (Spread and Bloodshots weigh the gun down, so the laser fires less).
- **Cleanse's real reach, read from the game's code:** 3.2 with one Cleanse, 4.8 with two (it was taken as 4 and 5). The Cleanse Gem is now priced: it sets Bloodlust's range to Cleanse's reach, so it helps only with two or more Cleanse and a blood effect.

## 0.9041
- **Code cleanup, no change in behavior.** Removed unused panel helpers, the gem handover reuses the gem cost function, room notes join the room plaque directly, and Bloodlust's fire rate is part of the main fire-rate sum.

## 0.9040
- **The gem handover names what to give, spread out.** "Gems: give 3 Regen, 1 Fire Rate, 1 Damage": one gem at a time, the one whose loss costs Holy least, at most 3 of one kind while you hold another (regen adds no holy damage but keeps you alive, so its cost is spread). Planned once on arrival and ticked off as you give.
- **V hides or shows the overlay** (F7 still works); the mod keeps running. A catacomb room's plaque ends with "[V]: Hide".

## 0.9039
- **Room advice moved to one compact plaque on the far left.** In a catacomb room the shop line, page seller, "Treasure", the gem line and the Turks deal are one small plaque under the gold and dice counters, where the info panel sits in the corridor; the top-centre plaque hid treasure. Shorter lines: "Shelf: buy Red Mare ↘" + "then reroll", "Gems: keep Holy, Armor", "Turks: take X". Labels on objects (wall chips, shelf stars) stay where they are.
- **The permanent rune and the wall's favors are judged over the stages ahead,** not the stage just finished: a rune kept for the run serves the tougher stages to come (Echo on a Bash build went from +0% to +28%).

## 0.9038
- **Holy advice judges level combat, not one enemy.** Every "+X% holy" is now holy damage in an average level fight at your stage, from the crowds measured in a full run (`holy.CROWD`): Holy Bash hits the enemies within 15 in the lanes its width reaches (read from its code; the Bash Gem triples the width, to nearly the whole track), Collapse every enemy in each lane, Cleanse the ones within its radius, the laser your lane, Holy Bullet as many as it pierces, and Lightning chains every holy hit to more enemies. Damage past an enemy's HP does not count (a soft cap around the stage's mean HP; all of a cast's Bash hits on one enemy count as one blow), so early on reaching more enemies beats hitting harder. Bloodlust gets its measured uptime. The boss fight is left out.
- **The Eyes of Saint X are priced:** the gems their priests will drop over the stages left (about 6 priests of a type per stage, measured).
- **Comparing calls:** `run_report` shows each option's old single-target value beside the new one (`[one target ...]`); the crowd sampler now also counts the enemies Holy Bash really reaches (`bash15`, `wide15`).
- **The rune wall bans gun runes again.** A rune is banned when it adds nothing to what you keep and nothing to the hits of any holy rune (Bash, Bullet, Collapse, Cleanse); fire-rate runes stay banned until you hold Holy Laser or Holy Fervor. A rune left for a holy rune you do not have yet says which ("For Collapse"). A max HP rune that adds nothing says "Nothing for ..." and can be banned.
- **No info panel in any catacomb room; treasure is on the room's plaque.** "Treasure" ("Treasure x2") sits under the shop's or rune wall's lines, or on a small plaque of its own in other rooms; the rune wall showed no treasure at all before. Each change of a room's treasure count is logged.

## 0.9037
- **The gem handover says which gems to keep, not which to give.** A merchant who wants gems now gets "KEEP / Holy, Armor gems": the gem types whose loss would cost holy damage, most important first. What to give from the rest is up to you; when no gem matters it says "GIVE / Any 5 gems". If the other gems could not cover the count, the least important kept type drops off the list.
- **The crowd sampler counts priests by the gem they carry.** For each gem type: priests seen and priests killed (a priest walking past and despawning behind you is not a kill). `run_report --crowd` prints them per stage. From the game's code: with an Eye of Saint X a priest of that type drops two gems (OpponentBehavior_Priest.DoubleGem); the counts will price the Eyes (docs/PLANS.md).
- **A run has 6 stages** (LevelSettings.levels: Anagni, Cluny, Toulouse, Marseille, Inab, Sorbonne), documented in docs/FORMULAS.md with the priest gem rules.

## 0.9036
- **The permanent rune's reason sits below its ring.** Above it, the label ("+49% holy") covered the rune's name when you looked at it; it now sits under the game's text box. The ring stays where it was.

## 0.9035
- **Runes that cost max HP are priced.** Passion, Hystery and the nails are recommended only when the holy damage they add is at least the share of max HP they take (-30% HP needs +30% holy): "+50% holy, -30% HP", else "Not worth -30% HP". Hystery, for instance, pays off once you have Holy Fervor. The fallback pick never takes one, and the rune wall never bans one for its cost alone.
- **docs/RUNES.md:** what every rune, its gem and each part of the gun does, marked by what was read from the game's code and what is only known from its stats or text.

## 0.9034
- **An opened door loses its "Locked" label.** A catacomb door opened with its object (the fire, a key) kept "Locked: needs fire" and the padlock. The game's own rule (CatacombsDoor.Locked, read from its code) also asks whether that object is in the save's used objects; the label now follows it and goes within a second of opening the door.
- **The crowd sampler measures close kills and bloodlust.** Every frame it counts the enemies that die within 3.2 (the range in which any death starts a bloodlust), 4 and 5 of you, and once a second your bloodlust stacks. `run_report --crowd` shows deaths near you per second and how often bloodlust is on, per stage: the numbers the bloodlust model will be built from (docs/FORMULAS.md, Blood: read from the game's code).
- **"Other slows the gun"** replaces "Keeps the gun" on a fallback gate pick: it was picked because the other option costs gun damage (likewise "Other costs armor", "Other costs regen").

## 0.9033
- **Crowd sampler (logging only).** Most of a run is level combat against groups, and the Holy calculator still counts one target. To change that from real numbers, the helper now measures crowds: once a second of level combat (not the boss fight, not Epiphany) it counts the enemies ahead, in your lane and around you, their HP, and where they stand across the track, and logs one `crowd` line per segment. `python tools/run_report.py --crowd` prints the averages per stage: play a full run and paste it. No advice changes yet (docs/PLANS.md).
- **Burst and Focus are counted, from the game's code.** Burst's repeats are full shots, and the burst delay lengthens the firing cycle: the rune gives 1.81 times the bullets per second before its weight. Focus adds 15 x your damage multiplier to every bullet that hits the front enemy in your lane, laser strikes excluded (and despite the game's text, never holy hits). With Holy Fervor both now add to your holy damage (Focus about +24%, Burst about +11% in one stage-4 build) instead of showing "Nothing".
- **One clear shop plaque.** Every line says what it is about: "Shelf: buy Sienese Scales ↓, reroll", "Shelf: nothing for Holy", "Shelf: done"; then "Pages: favor Focus, Burst" (as big as the shelf line when a page is worth paying for) and "Treasure". The page seller's separate plaque, which covered the game's UI, is gone, and "Looking for Holy gear: ..." is in the log only.

## 0.9032
- **No info panel in the shop or at the rune wall.** There only the advice for what to do shows (the shelf stars, ban and favor marks, the gems to give); the Holy heading, Rosaries and speed plate are hidden. The speed and Rosary popups still appear. The other catacomb rooms keep the panel and its treasure star.

## 0.9031
- **When nothing helps Holy, a fallback pick.** A gate with no Holy option (or a tie) now shows a gold mark (never the green of Holy advice) on the half to take, with a few words: **Heal** below half your max HP (a Regen gem heals 5 x your regen at once), **Chains holy hits** for Lightning while you have a holy effect, **More gun** for the most gun damage per second (a Damage gem beats a Fire Rate gem), then more armor, then more regen. Aura and Portals are never picked ("Skip Portals"). The reroll plaque names it ("Else: Damage Gem"); the cups game takes it when no gem helps; the gem handover breaks ties with it. The shop and the rune wall's bans do not use it. `run_report` shows the pick and the rule that decided it.
- **Holy Bullet hits harder than counted.** Read from the game's code: after a Holy cast every bullet of the next shot carries Holy Bullet's damage, burst repeats and the shadow's copies included (it was counted as one bullet). With the Burst rune Holy Bullet is worth three times as much, so the rune wall no longer bans Burst.
- **Lightning is never banned:** it chains every holy hit (Bash, Collapse, Cleanse, Laser, Holy Bullet) to nearby enemies. docs/FORMULAS.md now has what Lightning, Aura and Portals do with Holy.

## 0.9030
- **A Holy coach.** The helper now steers every run toward a Holy build, and all of its advice comes from one calculator built on the game's own holy formulas (`tools/holy.py`, docs/FORMULAS.md Holy section): what an option adds to your holy damage per second, for what you hold right now (Holy Bash, Bullet, Collapse, Cleanse and Laser, the cooldown and fervor gems and items, Echo, Shadow, and what holy fervor adds to your gun). The build archetypes (`config/archetypes.json`), the survival rules and the damage gauge are gone.
  - **Gates:** take the half that adds the most; a rune gate where neither rune helps Holy says reroll while you have dice.
  - **Permanent rune:** the ring goes on the rune that adds most to what you keep past the boss, with a few words above it ("Starts Holy", "+40% holy"); the game shows the name.
  - **Rune wall and page seller:** ban every rune that does nothing for any Holy build (the game has no ban limit), favor a rune that adds +10% or more to your holy damage (a second holy rune counts: all holy runes fire on one trigger), leave the rest.
  - **Shop, cups, gem handover, Turks deal:** buy the Holy gear you can pay for and reroll for the Holy gear the shop still holds; the cup with the gem that helps most; hand over the gems Holy misses least.
  - Every plaque shows a few words of why ("+20% holy", "Nothing for Cleanse"); the log and `run_report` have the numbers and the holy breakdown (damage per effect, cooldown, fervor uptime).
  - Single target only: Cleanse's area and the laser beam's line are not counted, so Holy Laser is valued low.
- **Cleanse, not Hammer.** The game's code calls Holy Cleanse "holy hammer"; the overlay now says Cleanse.
- **A smaller info panel.** The heading is "Holy" (gold) or "No Holy"; the plate is as wide as its content (282 px at 1080p, was 358) with no empty stretch after the heading, and treasure in a catacomb room is a gold star ("x2" beside it for two or more) instead of the word.
- **Selfcheck** warns when a game update drops a bonus type the Holy calculator reads.

## 0.9029
- **F1 shows one short plaque.** The press showed "+3 / asking the game..." at once, then the result replaced it with a long line ("added · the counter catches up next wave"), so the plaque appeared at one size and jumped to another. Nothing shows at the press now; the plaque appears once, when the game has the Rosaries, and says **+3 / added** (**+0 / no room** when the list is full, **F1 / in a run only** outside a run).

## 0.9028
- **No nails, ever.** Every nail costs max HP, and that is too big a price whatever it gives. Any trinket with a max HP cost (Wooden, Glass, Bloody, the True Nail...) now has no build value: the shop never says buy it, never counts it as gear to hunt for or to sell for, and the reason says "costs max HP: never worth it". It was gear when it named the build (the True Nail for Holy, the Bloody Nail for Blood). The Bile, Hystery and Passion gems and runes keep their own rules.

## 0.9027
- **Hurt: the Regen gem first.** Verified in the game's code (docs/FORMULAS.md, Healing on pickup): picking up a Regen gem heals `min(5 x Regen(), MaxHP - hp)` at once, Regen() already counting that gem, so it is a health potion on top of the regen you keep. Below half your max HP (`survival.hurt_below`, from the run's current HP, now in the advice context) the Regen gem is worth `survival.swing` (12) more than the Armor gem, whatever the build, and the reason says how much it heals ("you are at 31% of your max HP and it heals about 90 at once"). Not applied to what persists next floor, nor when the HP is unknown. The gate's advice refreshes as your HP moves (coarsely, every 250 HP).

## 0.9026
- **The Rosary key is F1** (was F4, too close to F5, which reloads the mod). The panel hint, plaques, log lines and docs say F1; Alt+F1 and F1 in another window are ignored as F4 was.

## 0.9025
- **The game speed moves in whole numbers.** + and - change it by exactly 1 (1x, 2x, 3x ... up to `max`, never below 1x); the `step` and `min` settings are gone from `config/speed.ini` (an old file is read and those lines ignored; a fractional default or slow speed is rounded). The speed banner and popup keep one width, with no "1.5x".

## 0.9024
- **The rune wall favors far less once you are committed.** A level 5 Holy build was told to favor Noise and Haste: both were lifted to 70 by the damage floor (any rune that adds damage), though they belong to other builds. Two changes. (1) Plans for what persists (the wall, the page seller, bans) no longer lift another build's runes with that floor while a build leads; holy runes keep their lift. The gate still uses the floor, where one of two runes must be taken. (2) Once the run is committed, a favor needs `wall.committed_min` (55; was 20): the build's own core runes, the holy ones and Echo pass, support runes and other builds' runes are left, and the one ban goes to what dilutes the build most, since those runes now fall under the bar. Open and leaning runs keep the old bar of 20.

## 0.9023
- **Going Holy, take every holy rune.** A level 4 gate of Strength and Holy Fervor advised Strength: from level 2 any rune that adds damage is floored at 70, and Holy Fervor (57) sat under it. A holy rune (any holy bonus: fervor, cooldown, bash, laser, hammer...) with a holy effect in your items now lands just above that floor (`damage.holy_rune_min`, 75, plus a tenth of its own value so holy runes keep their order), labelled **Holy**: "you are going Holy: take every holy rune". A holy rune already worth more is unchanged.

## 0.9022
- **Holy wants armor over damage until it has a lot.** A level 4 gate of +1 damage or +10 armor advised Damage in a Holy run with 403 armor. Holy Bash hits for armor x 3 and Damocles scales with armor, so while you hold one of them the Armor gem is set against the Damage gem by what one more of each adds (`archetypes.armor_vs_damage`): the armor gem's relative gain on the armor-scaling share of your damage (counted twice: Bash's +30% armor, Damocles and the Manuscript keep multiplying it) against the Damage gem's gain on the gun and Holy Laser, plus a push toward armor that fades to nothing at 800 armor (`damage.armor_scaling`: growth, lean, lot, swing). The late-level survival cut no longer applies to it in that case. With a lot of armor the Damage gem leads again. The reason says how much armor you have and what each gem adds.

## 0.9021
- **Treasure is a gold star on the heading row.** The "Treasure here" line under the build name is gone (the plate is one row now): in a catacomb room that still holds treasure a gold star and the word "Treasure" ("Treasure x2" for two) sit between the build name and the Rosaries. With a long build name there is no room for the word: the star stays, with "x2" when there are several. The text part of the panel is a little wider (250 px at 1080p) to make room.

## 0.9020
- **The L.33 Manuscript is a damage item.** Level 4 Holy shelf (Manuscript, Hand of Saint Ladislas, 2750 each): the advice was the Hand and reroll, because the Manuscript counted as "survival only". It converts armor to base damage (Damage() adds Armor() / 30), and Holy stacks armor (Holy Bash gives armor and armor %), so from level 2 it is damage gear like the others, and in a build that wants armor it is worth `damage.armor_boost` (12) more than a plain damage item. It now comes first on that shelf.

## 0.9019
- **The info panel is one row.** The line of stat words under the build name (the up and down triangles, Fire Rate, Weight...) is gone: the panel says the focused build, the Rosary count with its icon and the F4 key, and the game speed. The heading is a little larger and centred on the plate; the "Treasure here" line still appears under it in the catacombs. The plate keeps a minimum height for the speed compartment.

## 0.9018
- **The info panel is redrawn.** The game speed has its own framed compartment at the right (own bevel and bronze line), set in a new numeral face (Cinzel, bold: classical lining figures; licence in `assets/fonts`) at about 1.6x its old size; the Rosary count, now bigger and in the same face, has its rosary icon right beside it and the F4 reminder, dim, after that. The version number is gone from the panel (it is in the log). The plate keeps one size whatever the build says, the text is centred between equal margins and the plate is a little shorter.
- **Speed colours.** Cool blue below 1x, parchment at 1x, gold above it, orange from 2x, red from 3x. A speed change lights the compartment's edge in the new colour and fades it back to bronze over the popup's 1.4 s; nothing animates otherwise.
- **9-slice frames.** `assets/panel/panel_frame.png` and `speed_frame.png` are stretched to any window size with their corners kept; overwrite a PNG to change the look (keep its size, the corner size is in `panel_art.FRAMES`). `python tools/panel_art.py` re-exports them.

## 0.9017
- **One Holy build for every holy rune.** Holy Laser and Holy Hammer join Holy Bash, Collapse and Bullet as core runes; the separate Laser DoT build is gone. Holy cooldown now counts for every holy cooldown trinket, weighted by the holy share of your damage, against what one more Damage or Fire Rate gem adds (`holy_gem`).
- **Affinity:** when the game says you already have a holy effect (`Player.HasHoly`), holy gear and holy runes no build lists are worth taking whatever build is in focus (`affinity` in `config/archetypes.json`).
- **Rune wall favors up to 4 runes** (was 2): from level 2 runs are won on damage. The shop still rolls after buying when the purse is rich.
- **Treasure here:** the info panel says "Treasure here" (or "Treasure x2") when the room still holds treasure; nothing is marked. New overlay key `treasure`.
- **Cleanup:** `esp.py` split into mixins (`esp_level`, `esp_panel`, `esp_shop`, `esp_secrets`, `esp_scene`, `esp_common`); a version read failure is logged.

## 0.9016
- **Restart gives the Rosaries again.** After F5 and the game's Restart the panel showed 0: the Rosaries had been added, then the restart emptied the list ("items lost: Rosary x3") and the mod still counted the run as granted. Items vanishing all at once (spending Rosaries takes them one at a time) now counts as a restart: the top-up runs again, logged as "rosary: the run was restarted". The top-up may also run while the first level is already playing when the item list is empty, since a restart has no menu in between; with items in the list it still waits for a quiet moment.
- **A new run gets its Rosaries.** The log said "no room in the item list (added 0 of 3; size 0, capacity 0)": a new run's item list is empty with no spare room, and the mod never grew it, so a run started with no Rosaries until the list grew from pickups (and the top-up does not run mid-level). The list now gets a new backing array when it is full (`grow_list`: the header is copied from the current array, the entries follow, and the game's own Add replaces it by a normal array later); the Rosaries are added in the menu before stage 1 loads. If the growth fails it is logged with the sizes and the old limit holds.
- **The game speed comes back when the level ends.** After dying on level 6 the menu ran in fast motion: the game does not reset Time.timeScale itself, and the mod only wrote it while a level was played. When the level is over (death, win, the menu, the catacombs) the mod now writes stock 1.0 back once, only while timeScale still holds the speed it wrote (the pause menu and any value the game set itself are left alone), and logs it. The next level writes your speed again.

## 0.9015
- **Levels 4 to 6 are won on damage.** From level 4 on (stage index 3, `damage.late_stage`) the damage gauge counts as at its worst, the Damage and Fire Rate gems gain 15 more points (`damage.late_gems`) and Regen and Armor gems and survival-only items lose 15, so survival is almost never picked over damage there. Holy spells are worth about 75 in those levels.
- **Runes too: Strength over Goliath at level 4+.** In the last levels a rune that adds damage (base damage, damage multiplier, fire rate) is worth at least 70 whatever build it belongs to (`damage.late_rune_min`; pivot and weight no longer matter), and a survival-only rune (Goliath) loses 30 (`damage.late_rune_cut`). Level 6 offering Strength and Goliath advised Goliath.
- **The Holy gem is valued, not flat.** It was worth its place in Holy's gem list (50) whatever you held. Now one more Holy gem is measured: it fires the holy effects `cooldown / after - 1` more often (HolyCooldown = 14 / (1 + T/100), never below the fervor window with a holy fervor), times `holy_gem.weight` (1.5), against the better of one more Damage gem and one more Fire Rate gem, on the same scale as damage against fire rate (a 4x ratio is the whole 12 point swing, up or down). The reason shows the cooldown and both gains. At the fervor floor a gem adds nothing.
- **Damage is every build's gem.** A Holy run was told to take Regen over the Damage gem because only Fire Rate and Damage builds valued it. The Damage and Fire Rate gems are now balanced in every build (just after the build's own gems), so they come before Regen and Armor.
- **Holy takes burst damage and does not mind weight.** Pierce and Silver Bullet are Holy support runes (Pierce first), Avenge is no longer taken for a Holy rune because of its regen multiplier (it is off-build in a Holy run), and the panel no longer shows a Weight mark for Holy.
- **The config is checked at load.** `config/archetypes.json` must hold the keys the code reads (the in-code default tables for shop, wall, reroll, pick and the value tuning are gone); a missing one is named in the error instead of a bare KeyError later.
- **Cleanup:** the gem balance pairs share one code path; `TestKeys` is now `GameWriter`; `SpeedKeys` and `TapKey` share a poll thread; the 0.9001 `speed.ini` upgrade is gone (an old file is simply read); the shelf's held advice lives in `Encounter` (`say` / `held`); dead panel, colour and read code removed (the unused boss read among them); `main()`'s reload watcher is the `ExitWatcher` class.

## 0.9014
- **Survival gems wait on stage 1.** A Blood run on stage 1 was told to take Regen or Armor over the Fire Rate gem. The survival need now counts for a quarter on stage 1 and in full from stage 4 (`survival.early_stages`), and both survival gems fall up to `survival.demote` (12) points when nothing is pressing, so Fire Rate comes first early and Regen leads again once survival is short.
- **Damage gauge: a holy spell is a whole extra weapon.** A new `damage` config section estimates your damage (one shot x fire rate pool x weapons) against the typical enemy HP of the stage and turns the shortfall into a need, 0 to 1. Every holy spell (Bash, Bullet, Laser, Collapse, Hammer) counts as one more weapon, since Holy Laser strikes beside the gun on every shot (docs/FORMULAS.md), so it is never off-build: worth 40, up to 35 more as the need grows, labelled **Damage**. The Damage and Fire Rate gems gain up to 10 points the same way. With no need nothing changes, so the best defence is chosen as before. The target (`damage.target`) is a guess: every rune ranking in the log now prints the gauge (need, power, enemy HP, weapons) to tune it from real runs.
- **Holy: Damocles and Holy Cleanse beat Shadow.** A Holy Bash run was told to favour Shadow over Damocles (scales with armor, like Holy Bash) and Holy Cleanse (Holy Hammer: damage all around you). Both are now the Holy build's own mechanic runes (`focus`, 62 and 61), above Echo and Shadow (56 and 55). Holy Laser stays a support rune with the damage-gauge boost.
- **Rosary count hidden until set.** The panel shows the Rosary count only once the mod has set the run's Rosaries, never a stale 0 or a partial count.
- docs/FORMULAS.md: the holy damage sources (Holy Laser strikes on every shot, Bullet, Bash, Collapse, Hammer).

## 0.9013
- **F4 answers at once.** The key was read in the mod's 100 ms tick after a full game-state read, so a quick tap could fall between two polls and be lost (the speed keys had the same bug and moved to their own thread earlier). F4 now has its own 10 ms key thread: one press fires once, and Alt+F4 or F4 in another window is ignored. A press shows a "ROSARIES +3" plaque at once and says "added" when the Rosaries are in the game (during a wave it adds that the game's counter catches up on the next wave: that part is the game's own display). The Rosary item is now searched for when a run starts instead of at the first F4, so the first press after a start or F5 no longer waits for a heap scan, and the address is dropped when the game restarts (a stale one would write into the wrong place). The log gets "F4 pressed" and "item located" lines.
- **The gate word says why, not which build.** The label beside the check mark was the build's name ("Blood", "Holy"); the panel already shows that. It is now one word: **Core** (a core rune of your build), **Direction** (the first core rune of an open run), **Pivot** (a core rune of another build), **Synergy** (a support rune, gear or gem that feeds the build, or fire rate powering Status), **Damage** / **DPS** / **Survival** (the Damage, Fire Rate and Regen or Armor gems, where the balance between them decides), **Overpowered** (Echo, Shadow), **Survival** (Goliath), **Flexible**, **Upgrade** (the extension of a rune you own). Off-build, Trap, Too early, Avoid X and Lesser evil are unchanged. The panel keeps the build names.
- **Weight costs what it takes from your fire rate.** A heavy rune off the build's list now costs `value.weight_loss` (0.7) x the share of your fire rate it removes, from the weight you carry (docs/FORMULAS.md): Destroyer (+160 on 20 weight) takes 57% and costs about 40 points, Pierce (+80) 40% and about 28. It was a flat 0.25 per 100 weight whatever you carried. The game you replayed this on was running code from before the weight rule; F5 in the game reloads it.
- **A high fire rate powers Status runes.** Status's burn and plague scale with hits, so fire rate is its gear. In a run committed to another build (Blood) with at least 100% of fire rate in your items, Fire, Plague and Aura are no longer "a pivot away" (about a third of their value) but worth 30 rising to 45 at 300% (`synergy_min`/`synergy_max`, archetype `scales_with`). The wall stops banning Plague in a fast Blood run. With little fire rate they stay a pivot.
- **Echo and Shadow no longer beat the build's own runes.** Once the run leans or commits to a build they are worth 56 and 55 (`general.with_build`): over the plain support runes, under the build's core runes and its mechanic runes. A second copy of either is worth half (`repeat_factor`). In an open run they still lead everything. Blood's mechanic rune is Bloodbile (`focus`, 62): the screenshot offered Shadow again over it.
- **Armor against Regen, balanced like damage against fire rate.** For a build that lists one of the two gems (Blood: Regen, Holy: Armor) or neither but wants survival, the gem you lack more takes the usual place and the other falls up to 12 points (config `survival`), so you still get some of each. Regen's need is its share of max HP per second against 8%; armor's need is Armor() against 10% of a typical enemy's HP on your stage (the game's own enemy table: a hit that reaches you is the enemy's HP minus armor). The build's own gem leads by `bias`. Targets and bias are guesses to tune.
- **Blood gear is no longer all worth the same.** Every build-gear item was a flat 50, so a tie went to the first on the shelf (Heart of Saint Hildegarde, +50% regen, over Historia Orientalis, +15% bloodlust duration and 60 armor, with 52 regen gems in the bag). For Blood an item that is the build's own mechanic (bloodlust duration, stacks) is now worth 6 more (`value.mechanic_bonus`), and an item that is only survival (regen, regen multiplier, armor) loses up to 12 (`value.survival_swing`) once you regenerate more than 8% of your max HP per second (`survival_enough`, doubling to the full cut). Other builds are unchanged. The thresholds are guesses to tune.
- **Weight costs every fire rate build, not only Status.** Weight divides fire rate, but only builds that cut weight paid for a heavy rune. Blood (fire rate is its gear) now pays too, so Pierce (+80 weight, fire rate /1.8) is worth 4 to a Blood build, not 24: no longer favored at the page seller. Heavy weapons, whose weight is "heavy", never pays it, and a build's own heavy runes stay free.
- **Damage or fire rate: the better gem wins, the other still counts.** Damage per second is damage x fire rate, so one more gem is worth its share of what you have: +1 of a base damage of 9 is +11%, +5 of a fire rate pool of 137 is +3.6%. For a build whose gem is Fire Rate (Blood, Status, Rapid hit) the Damage gem is now a real option instead of nothing, and for Boss damage (whose gem is Damage) Fire Rate is balanced against it. The gem with the bigger gain keeps its usual place, the other falls up to 12 points (config `offense`); a shot counts 1.5x for Blood, Status and Rapid hit (`hit_weight`: burn and blood effects scale with hits). A survival gem listed first (Blood's Regen) still comes first. The gem handover and the Turks deal keep the preferred gem. Early on Damage usually wins; Fire Rate catches up once base damage is high.

## 0.9012
- **A second Goliath is worth half the first** (config `repeat_factor`; a third a quarter), and **Fire is a Blood support rune**: its burn scales with hits and Bloodlust makes the build fire fast. The first Goliath still beats Fire; the second no longer does.
- **Echo and Shadow are labelled "Overpowered"** instead of "Must take": they are good in every build, which is why they are taken.
- **A split run is not committed.** A build now needs to lead the runner-up by `commit.margin` (0.5, one floor core rune) to be the committed lead. With two builds level (Blood and Status, say) the run is leaning, so neither gets the committed bonus and neither's runes are marked as pivoting away. It stops the lead flipping on every pick.
- **Blood counts fire rate and regen multipliers as its own.** Avenge, Revenge, Noise and Portals (fire rate, regen multiplier) were worth nothing to a Blood build, so the rune wall asked to ban Avenge. They are now Blood support runes. The wall also never bans a rune the build wants (worth the favor minimum or more).
- **Gem handover gives Armor first** (config `spare_gems`), before a bigger pile of other spare gems.
- **Verbose log:** `kh.bat --debug` or `KH_DEBUG=1`; gem rows with no build value print `no value`, not `nan`; a 404 on the update check says what it means.
- **Treasure pointing is gone.** No gold ring, label or screen-edge arrow for treasure spots any more, and they are no longer scanned for: the game's own display is all there is. Other secrets (trivia pages, levers, doors, items) are unchanged.
- **The demon is gone.** The panel's mascot, his speech bubble and all his lines are removed, with his art (`assets/demon`, now `assets/panel` with just the panel's icons; `demon_art` is now `panel_art`). The panel itself is unchanged. The shop's "Buy X / Reroll" plaque and the gem handover's "Give N gems" plaque stay at the top of the screen. Without him, the "Take X" voice for gates and rune picks and the treasure pointer are gone: the check marks and gold rings remain.

## 0.9011
- **Decision log.** Every gate, permanent rune pick, favor/ban and shop recommendation is now logged as one structured line with its context (run, stage, gold, dice, build, what you own, every option with its value and reason) and, afterwards, what you did. `python tools/run_report.py` turns the log into a short timeline of one run (`--list` for all runs, `--run N`, `--raw`): paste it to question a decision.
- **Difficulty simplified.** Three levels, and the only thing they change is the Rosaries a run starts with: `easy` 3, `normal` 1, `hard` 0 (the base game). No gem multipliers any more, and starting HP was already untouched, so the mod now writes no gem or HP values at all.
- **Demon.** The "X or Y" rune pick line has two phrasings instead of three.

## 0.9010
- **More builds.** New archetypes from player guidance: Boss damage (Strength, Focus, Echo), Rapid hit (Scar with Haste or Onde) and Blood (Bloodlust with Bloodshots or Bloodbat). Holy covers Holy Shot (Holy Bullet + Focus), Armor/Defense (Holy Bash + Damocles) and Max Health (Holy Collapse + Goliath) in its support order; Status covers Flamethrower (Fire, Aura, Noise).
- **Holy Bash first.** Among Holy's runes, ties go to Holy Bash, then Holy Collapse, then Holy Bullet (Status: Plague, then Fire, then Aura).
- **The demon names the rune pick.** The "Take X" plaque in the middle of the screen is gone: the demon says it in his voice, and the picks are ringed. When two builds are both good early on, he names both ("Holy Bullet or Plague"). He no longer says "feast".
- **No nails unless they name the build.** An item that costs max HP is suggested only when its bonus is the build's own: the True Nail (holy cooldown) for Holy, the Bloody Nail and Bile Gem for Blood. The Iron Nail's armor alone is not worth the max HP. Paints are not build gear.
- **A short purse still buys build gear.** Valuable build gear (a build trinket, an upgrade of a rune you own like the Bash Gem) up to 1000 gold out of reach is suggested, with "Sell teeth and gems first" on the plaque and from the demon. The Bash Gem comes before the Harp.
- **No shop reroll with 2000 gold or less** left after buying: the new shelf could not be paid.
- **Panel:** the weight word sits at the end of the stats line ("▲ Fire Rate ▼ Weight"), with no kettlebell. Small key reminders: F4 beside the Rosaries, "+ −" under the game speed.
- **Difficulty no longer changes starting HP** in any preset: it is the game's own. The presets set Rosaries and gem bonuses only.
- **Rosary diagnostics:** when the run-start Rosaries cannot be added, the log names the item list's address, size and capacity.

## 0.9009
- **For developers:** a `/cleanup` skill for Claude Code (`.claude/skills/cleanup/SKILL.md`) that simplifies the code without changing behavior. Nothing changes in the mod.

## 0.9008
- **Weight on the panel.** At the right end of the stats line sits a kettlebell with a triangle: red down = keep weight low (Holy, Status), green up = heavy is fine (Heavy, whose Destroyer and Liver of Saint Claire pay weight back). Weight divides fire rate (1 / (1 + weight/100)) and slows movement a little. The "▼ Weight" word is gone from the stats: the kettlebell says it.
- **The panel is the build's name and what to find more or less of**, nothing else (no rune line). It keeps one width whatever the build. Bigger triangles, and air under the last line.
- **One text style:** names are Title Case ("Fire Rate", "Holy Gem"), phrases sentence case. The reroll banners say just "Reroll".
- **Holy values what Holy uses.** Items are grouped by what they do (survival: armor, regen, max HP; holy: cooldown, holy damage, the holy runes; fire rate), and a build takes its groups whole: Holy takes holy and survival, so armor items (Venetian Scales, Damocles, the L.33 Manuscript) are its gear. Any holy rune supports a Holy build, and holy runes gain value as your holy cooldown reduction stacks (up to +0.3 at 300%): Holy Laser over Lightning, Holy Cleanse kept off the ban list.
- **Early on, pick a direction.** Before any build is chosen, a build's core rune is worth more early in the run, because it gives the run a direction. After floor 1 the permanent pick now says Holy Bash, Plague or Aura over Goliath (it said "Take Goliath"). The bonus fades out by floor 4, when Goliath's survival wins again. The gems you hold tip which build: a pile of Holy and Armor gems favors Holy, a pile of Fire Rate gems favors Status.
- **Echo and Shadow: take them.** Echo repeats 50% of every damage you deal and Shadow's mirror image copies every bullet, so both multiply any build. A gate offering either says "Must take" over anything, even your build's core runes and Goliath, open or committed (Echo over Shadow when both show). The rune wall favors them, the reroll counts them as what a fresh gate could bring, and the demon names them in a fight. Shadow no longer needs Portal, and taking it no longer commits the run to the Portal build.
- **One-item shops:** a shop that sells one item per visit is read from the game, so the plaque names only the best buy and says Done after you buy anything there (it said "Buy Wooden Nail" after the Iron Nail).
- **The shop waits with one die:** the rich rule needs 2 dice, and a shelf item worth buying (the Harp, Venetian Scales) is bought before any roll.

## 0.9007
- **Open means Open.** Until a build is chosen, the info panel says just "Open" (no build names, no runes). A build's runes never repeat on the panel: two builds that open through the same rune (Elemental and Status both use Aura) no longer show it twice.
- **Clearer info panel.** The runes to look for are spaced apart in parchment, with no dot separators. The stat priorities sit below in amber, each with a direction triangle: green up for more ("▲ Fire rate"), red down for less ("▼ Weight"). The game speed is big in its own slot (cyan when not 1x, lit while a change is announced). The version sits tiny under it. Sentences stay in the demon's bubble.
- **The demon's art is shipped as PNG files** (`assets/demon/`), exported from the generator, so start-up draws nothing with Pillow. The info panel's plate is still drawn at start-up, since its size follows the window.
- **Weight divides fire rate** (you fire 1 / (1 + weight/100) as often), and the advice now knows it. For a Status build, minus-weight items are gear (not the Glass Nail: it costs 20% max HP), and a heavy rune it did not ask for is worth less, with the slowdown in the reason ("+80 weight: fire rate ÷1.8"). Pierce leaves Status's list: +80 weight for pierce Aura already gives.
- **Destroyer wants the Liver of Saint Claire** (+1 damage per 10 weight: about +16 with Destroyer's +160). The Bust of Saint Antonio no longer unlocks it: it only lifts weight's small hit on movement (about 12% at +160), never the fire rate. It is still Heavy gear.
- **Shop rerolls are more aggressive:** with 2000 gold or more left after buying, one die says reroll whatever the odds, unless the shop holds no gear for your build. Before any build is chosen (Open), a rich purse rolls too, to find one's gear: the shop no longer says "No build gear" with thousands of gold and dice in hand.

## 0.9006
- **A quieter overlay, in fewer words.** Every plaque and demon line is cut to a few words ("Take Plague", "↻ Reroll", "★ Buy X", "Skip").
- Enemy marks are warnings only: a red triangle on an enemy that can kill you in one hit, orange on one whose hit costs 75% of your HP or more, only the 3 nearest. Priest chevrons and troll blast rings are gone (the game marks priests itself); so are the Key targets and Mark imps switches.
- Gates: one word beside the check mark, the build it feeds ("Holy", "Status", "Survival"), or a small "Either" plaque when the choice is free.
- Info panel: smaller and higher, clear of the rune wall. One line with the build name, your Rosary count (number and rosary icon) and the game speed, then at most three runes to look for.
- During the Epiphany the panel and the demon stay; every marker on the game world hides.
- One **Status** build for Fire and Plague (with Aura as core): Spread and Lightning lead its support, then Noise, Radius, Pierce, Echo, Haste and Onde; fire rate gear and the Fire rate gem. One Holy build in every text.
- **Goliath** (+600 max HP per level) is a survival pick for every build: it beats flexible picks, support runes and a switch to another build, and is never rerolled away. Only a core rune of the build you have or lean toward beats it.
- Support runes break ties by their list order (Holy Bullet over Lightning for Holy).
- Page seller and shop shelf runes favor any rune your build wants, like the rune wall (it said "Skip" to Noise and Onde for a Status build).
- The rune wall's summary is one small line at the top edge.
- No overlay for what is not there: the gem handover no longer flashes at a vendor that takes no gems, and a holy gem treasure is hidden when you have no holy effect to take it with.

## 0.9005
- **Build advice only.** The stat model (damage, fire rate, kills per second, value per gold) is gone. Every piece of advice comes from what an item is worth to your build: its runes, and the trinkets, bonuses and gems that go with them. A choice with nothing for your build gets no star or check mark.
- Gates always say something: a check mark over the half that feeds your build, or "Either is fine" with the reason (and "no need to reroll" while you hold dice) when neither is better, so a free choice never reads as a reroll hint. A neutral half beats a rune that works against your build ("avoid Hystery: ..."). The gate texts float higher, clear of the game's own gate labels.
- During the Epiphany only what can kill you stays: warning triangles, floor hazards and the low-HP warning. Chevrons and rings are hidden.
- Key-target chevrons are half the size.
- The boss auto-slow banner and the other centre plaques sit higher, at two shared heights.
- Shop: the plaque says skip, or reroll to hunt build gear; the demon's shop lines talk about build gear.
- Gem handover never offers a gem you cannot pay with.

## 0.9004
- The info panel and the demon show in every catacomb room and at the permanent rune pick, not only in shops. In a treasure room the demon now points at the treasure instead of saying it to nobody.
- The panel and the demon step aside during the Epiphany.
- Catacomb secrets: a trivia book page already in your book is no longer labelled "book page, click it" (the game hides those pages).
- New README describing the mod as it is now, with credits to the original KORRIDOR Helper by linygany1. Developer notes moved to `docs/`.

## 0.9003
- The demon is quiet in a fight: he speaks only for a key rune on the gate ahead (a core rune of a build, named: "Holy Bash. Take it.") or a gate worth rerolling. No "Left. Obviously." for stat gates, no low-HP line (the HP ring shows it); build news waits for the catacombs.
- One **Holy** build instead of Holy Bash stacking and Holy cooldown engine (they want the same gems, bonuses and trinkets): Holy Bash and Holy Collapse are its core runes, Holy Bullet, Holy Fervor, Focus, Lightning and Echo support it. A permanent pick or rune wall with Holy Bash owned now favors Holy Collapse (it favored Holy Bullet, or Pierce and Lightning, before).
- Shop: an item that multiplies your build's gems is build gear (the Eye of Saint Foy, priests drop 2 Holy gems, for the Holy build). It was rated as a flat special effect and the shop said to reroll instead.
- Nail shop: a nail (10-30% max HP) is only advised when it is gear of your build (the True Nail's holy cooldown for Holy); otherwise skip, or reroll for that nail. It starred a Lead Nail for a Holy build before.
- Treasures stand out: a pulsing gold ring around the spot (the game's gem stays visible inside), the label lifted above it, and a gold arrow at the screen edge when the room's treasure is out of view. The demon points at it ("Treasure on the right. Take it."), over "That's all. Leave." in a shop.
- Info panel: lines are wrapped by their measured width, so long rows no longer run past the frame. The depth pips are gone; game speed has its own row (Speed 1.25x) and a short plaque pops up when it changes.
- The demon is redrawn without the flames: a cleaner horned clip clamped onto the panel's edge like a riveted metal charm.
- Gem handover, Turks deal and rune wall summary on the same framed plaques as the shop; labels are kept apart by their real size.
- Leaner: the lane simulation (no longer shown since 0.9000) and its worker process are gone, the unused updater download/restart code and the unused Metal Mania font removed. One shared game reader instead of three; a missing game class is rescanned at most every 3 s.
- Fixes: the self-check after a game update was never logged; a broken `config/overlay.json` is logged instead of silently resetting every option.

## 0.9002
- **The demon**: a horned paperclip advisor perches on the info panel and says the one most urgent piece of advice in a jagged speech bubble (low HP, then the gate, reroll, shop or gem handover in front of you, then the build). New hellish look for the panel and every plaque: blood-black plates, ember edges, spiked banner ends, icon chips per panel row. Placeholder art is generated with Pillow (new dependency); a PNG in `assets/demon/` replaces it.
- Game speed: 0.5x per press (an unedited old `config/speed.ini` is upgraded); `+` / `-` now apply at once and can be held to repeat (own key thread instead of the 100 ms mod tick, which could drop quick taps).
- Gates: Holy Fervor and Holy Bullet count as Holy cooldown engine runes (they were called off-build, so a flexible pick won over them).
- Shop: with dice and gold to spare after buying the shelf's build item, the advice is "Buy it, then reroll" instead of "Done here".
- Shop: when rich (the purse pays for an item 3x over), any item with a real gain counts as worth buying, so a fresh shop is worth a die. Before, a bought-out shelf with 4 dice and 8000 gold said "Nothing worth buying: skip".
- Shop: after a reroll the last advice (plaque and the demon's line) stays until the new shelf is planned, instead of going blank and falling back to the build line in between (held at most 6 s).
- The demon speaks only when there is something to act on (no "My advice:" prefix, no "stay the course" filler) and in his own voice, a few lines per situation, the same words for the same advice. Build news ("I smell Elemental spread...") is said for a few seconds when the build changes.
- Leaner panel: the build name is the only heading (depth as pips, no BUILD / YOUR BUILD labels), rows are an icon and a phrase without boxes, one frame, no keys line.
- Shop: the extension trinket of a rune you own (e.g. the Bash Gem with a permanent Holy Bash) counts as build gear whichever archetype leads; and the shop no longer keeps gold back to hunt build gear when the odds-weighted hunt is worth less than the best sure item on the shelf (it skipped a Bash Gem worth 73 for a 40% shot at Holy Mare).
- The demon is shorter (a squat clip, 130 px at 1080p instead of 165) so he stays clear of the gold and dice counters, and sits in real-looking fire: layered flame tongues, white-hot to deep red, with embers.
- Fonts: Pirata One (headlines, build name, the demon's punchline) and Metal Mania (small caps labels), bundled in `assets/fonts` under the SIL Open Font License and loaded for the overlay only (nothing is installed).

## 0.9001
- Advice you act on no longer changes as you follow it: the rune wall, shop shelves, the page seller and the gem handover each plan once per encounter and only tick items off (shared `Encounter` helper, with step-by-step tests).
- Shop: one plaque naming the items to buy and where they are, then the reroll; the odds condensed ("⚄ 85% in 5 rerolls"); waits for a rerolled shelf to settle. Shops that want no gems (Mephisto, marks shops) no longer ask for 5 gems.
- Holy damage counts as real damage while holy fervor is on (formulas from the game's code), and holy damage items count as Holy cooldown engine gear.
- Rune wall: at most 2 favors and one ban, decided on arrival.
- Rune gate reroll, page seller and boss auto-slow shown on themed plaques; the panel says how deep your build is in words.
- Catacomb secrets show in about 2 s instead of 15, and a taken treasure's label goes at once.

## 0.9000
Huddidor rework: a lean, window-less mod (overlay, info panel and log only).
- Removed: the helper window, boss advice, catacomb route, recordings and replays, the run journal, detail mode, the trainer, and the Russian translation (everything is in English now).
- Writes game memory: difficulty presets (`config/difficulty.ini`: Rosaries per run, base HP, gem bonuses), game speed (`+` / `-`, boss auto-slow, `config/speed.ini`) and F4 (+3 Rosaries). Stock values are written back on exit.
- F5 in the game reloads the mod from the files on disk (each press logged).
- Build archetypes (`config/archetypes.json`): one build model drives the rune gates, the permanent rune pick, the favor/ban wall, gate gems, the shop and the gem vendor, so they all agree.
- Info panel redesigned in the game's dungeon style: build state (No build yet / Leaning toward / Your build), runes to seek, what the stats need, Rosaries and speed. Fixed on screen (no screen shake). Also shown in the shop.
- Permanent rune pick: a framed "Take <rune>" plaque and a gold ring on the rune. Favor / Ban / Leave on every rune page.
- Rune gates: reroll advice with your dice. Hystery and Passion (-30% max HP) are advised against unless survivability is excellent.
- Shop: reroll advice (hunt for build items, reroll when nothing is worth its price and your gold buys more), a weak item at a high price is never starred, advice waits until a rerolled shelf has settled, the shop pool falls back to the game files. Vendor gems: your build's gems are given last.
- All hint labels share one look: warm black plaques, bronze frames, serif lettering.
- Every overlay feature is on by default.

## 1.0.4
- Shop: a gold purchase is now rated with its price already spent, so items no longer look better than they are when your build has "per 1000 gold" bonuses (GitHub issue #1).

## 1.0.3
- Interface in English by default. Item names come from the game's own texts.
- The run journal no longer loses entries when several helper windows are open.

## 1.0.2
- Exe version (KORRIDOR_Helper-<version>-win64.zip): no Python needed, just unzip and run KORRIDOR Helper.exe.
- The exe updates from GitHub like the source version.
- `KORRIDOR Helper.exe --selftest` checks the program and writes the result to logs\selftest.txt.

## 1.0.1
- README in English, with a table of how reliable each feature is.
- Rune choice and bans in the overlay are off by default: they are situational advice.

## 1.0.0
- First release: build and shop window, in-game overlay, run journal.
- Settings tab: each overlay feature can be turned on separately, F7 hides the overlay.
- Catacomb route: where the doors lead, the keys needed, spend or save for the next shop.
- Self-check after a game update (logs\selfcheck.txt) and helper updates from GitHub at start.
