# Holy Diver

A Windows mod for KORRIDOR that draws an advisor overlay on
top of the game and lets you set the difficulty and game speed.

* **Overlay:** marks the enemies that can kill you, finds catacomb secrets, and says which gate, rune or shop item to take.
* **Difficulty:** three presets for how many Rosaries (revives) a run starts with: 3, 1 or 0 (the base game).
  Starting HP and the gems are always the game's own.
* **Game speed:** `+` / `-` speed the game up or slow it down, and a boss fight drops back to normal speed on its
  own.

Everything shows in the game's overlay, and what the mod is doing is written to the console window it runs in and to `logs\debug.txt`.

> **This mod writes to the game's memory.** The overlay and its advice only read the game, but the difficulty, game
> speed and F1 key change the running game: Rosaries and Unity's time scale. The game speed is
> written back when the helper stops. Your save file is never touched.

## How much to trust it

| Feature | Reliability |
|---|---|
| Danger marks (enemies whose hit kills you or costs most of your HP) | Reliable: read straight from the game |
| Catacomb secrets (hidden spots, treasures, levers, doors) | Reliable |
| Holy advice (gates, rune pick, favor/ban wall, shop, gems) | From the game's own holy formulas and measured level crowds |

The advice always steers toward a Holy build. A choice with nothing for Holy gets no pick; a rune gate with nothing
for Holy says reroll while you have dice.

## Install

You need Windows 10 or 11 (64-bit) and KORRIDOR on Steam.

1. Download `HolyDiver-<version>-win64.zip` from [Releases](https://github.com/drmDev/HolyDiver-Korridor/releases).
2. Unpack it into any folder outside the game folder.

The exe is not code-signed, and it reads and writes another program's memory, which some antivirus programs flag.
If yours blocks it, add the helper's folder to its exceptions, or use the source build.

**Source build:** download `HolyDiver-<version>.zip` (without `-win64`), install Python 3.11+ from
[python.org](https://www.python.org/downloads/) with "Add python.exe to PATH" ticked, run `install.bat` once, then
start `holydiver.bat` instead of the exe.

## Run

1. Start the game in **windowed** or **borderless window** mode. Windows cannot draw over exclusive fullscreen.
2. Run `HolyDiver.exe` (or `holydiver.bat`). A console window opens and logs what the mod does.
3. On the first start, and after every game update, the helper finds the game and extracts the item data it needs
   from the game files. This takes up to a minute.
4. To stop, press **End** while the game has focus, press **Ctrl+C** in the console, or close the console. The
   speed change is undone on the way out. If the helper is killed instead (Task Manager, a
   crash), it stays until the game restarts.

If the game runs as administrator, run the helper as administrator too.

## Keys

All keys work only while the game has focus.

| Key | Action |
|---|---|
| `+` (or `=`, numpad `+`) | One whole speed faster (1x, 2x, 3x...; hold to repeat) |
| `-` (or numpad `-`) | One whole speed slower (never below 1x) |
| D-pad up / down (Xbox-style pad) | Same as `+` / `-`, from the start of a stage on. The game gets the press too, so in menus it also moves the cursor. Before a stage the D-pad is not read |
| Up / Down (arrows or D-pad) | Pick the difficulty (title screen only) |
| Left / Right (arrows or D-pad) | Pick the build the advice coaches: Holy or Survival; it wraps around (title screen only) |
| F1 | +3 Rosaries on top of the difficulty's (during a run) |
| F5 | Reload the mod and its settings from disk (the game speed is restored, then reapplied) |
| V (or F7) | Hide or show the overlay; the mod keeps running (a room's plaque reminds you: "[V]: Hide") |
| X | In a catacomb room: show or hide a gold ring around each treasure you can still take (off in every new room, for that room only; the plaque says "[X]: Treasure" while the room holds some) |
| F6 | Title screen only, when it says "Update ... ready": restart the mod and install the update |
| End | Quit the mod (the game speed is restored first) |

## Difficulty

Pick it on the title screen with up / down (arrow keys or the D-pad): the Difficulty section under the Holy Diver
banner in the top-right corner (the logo, one random joke and the version) shows the difficulty of your next run and
its Rosaries (Smite Me Plenty is the original game). During a run up / down change the game speed instead. The choice is saved in
`config\difficulty.ini` (default **easy**), which you can also edit by hand (then press F5 in the game).

| Setting | Name | Rosaries per run |
|---|---|---|
| `easy` | I'm Too Holy to Die | 3 |
| `normal` | Hey, Not Too Penitent | 1 |
| `hard` | Smite Me Plenty | 0 (the base game) |

Rosaries are the only thing a difficulty changes.

## Build target

Pick it on the title screen with left / right (arrow keys or the D-pad): the Build section under the difficulty.
It wraps around: left on the first target gives the last, right on the last gives the first.
The choice is saved in `config\target.ini` (default **holy**) and holds for the run.

* **Holy** (default): every piece of advice is what an option adds to holy damage per second.
* **Survival**: armor and regen first. Every option is judged by how long you last under the hits your stage sends
  (armor takes a flat amount off every hit, regen heals it back, max HP holds it), times the damage your defense
  deals: Holy Bash (3x your armor), Damocles (it stores 40% of what your armor stops), Revenge and Avenge (40% of
  the HP you lose, to the enemies near you) and the armor-to-damage trinket. Plain damage (damage gems, fire rate,
  Passion) counts for nothing. Survival advice is shown in **cyan**, Holy advice in green.

The Survival model's hit sizes are an estimate from earlier Holy runs; it is checked against your Survival runs as
they come in (`run_report.py --pool --target survival`).

## Game speed

* The speed applies while you play a level. Pauses, choices and menus run at the game's own speed.
* The info panel shows the current speed; it glows for a moment when it changes.
* **Boss auto-slow:** when a boss fight starts the speed drops to 1x, and your speed comes back when the boss is
  down. `+` / `-` still work during the fight. When the boss is down the speed goes back to your default speed (1x unless
  you changed it in `config/speed.ini`), not to the speed you had before the fight, so the menus and UI look normal.
* Settings in `config\speed.ini`: starting speed, the maximum, and auto-slow on/off with its speed.

## The overlay

* **Info panel** (top left), in the title screen's Holy Diver look (outlined gold lettering, no plate): a small cross and
  your build's name once you have a holy effect: "Holy" and its biggest source ("Holy Laser", "Holy Collapse"; "No
  Holy" before); under a gold rule your Rosary count (green, amber at the last
  one, red at none with the F1 key, and the rule turns red) and the game speed (blue below 1x, parchment at 1x, gold
  above, orange from 2x; it glows when it changes); then **Live DPS** for Holy, Lightning, Fire, Plague and Other: the damage you actually dealt per
  second over the last one and a half holy cooldowns (8 to 20 seconds, so a holy burst does not make it jump),
  updated each second, to three figures, blank outside level fights. Lightning, Fire and Plague get a row only
  while they deal damage. Each has its colour: Holy blue, Lightning yellow, Fire red, Plague green, Other pale; a
  thin bar under them splits the damage in those colours, with the Holy and Other shares at its ends. It sorts each hit
  by the game's own damage type: Bash, Collapse, Cleanse, Laser and the mirror's copies are holy; Lightning, Fire and
  Plague are their own; everything else (bullets, the Holy Bullet too, scar, echo) counts as Other. A kill counts for
  the hit that made it. The mod's version sits small at the bottom. Shown in the corridor and the boss fight (there Live DPS counts the boss and its adds; Epiphany
  included) and at the permanent rune pick; never in a catacomb room (the room's plaque says what matters there).
  The heading names your biggest holy source right now (it can change within a stage); Holy Bullet or Holy Fervor
  as your permanent rune names its plan while it is that source. Beside the name, up to three small
  icons show what your build looks for next (Holy Bash: armor, Lightning, Echo); a rune you already hold drops off.
* **One look:** the title screen's Holy Diver lettering everywhere: every plaque, banner and chip is outlined
  text straight on the game, in its colour (green good, red bad, gold), with gold rules and diamonds; no plates.
* **Advice plaques:** in a catacomb room one compact plaque on the far left, under the gold and dice counters, says
  what to do there (the shop, the rune wall, which gems to give: "Gems: give 3 Regen, 1 Fire Rate, 1 Damage", the Turks deal, "Treasure"). The middle of the screen stays clear, since treasure can be anywhere. After a boss the permanent rune to take gets a gold ring with a few words of why ("Starts Holy") below it, clear of the rune's name.
* **Enemies:** the only marks are warnings: small red triangles on enemies that can kill you in one hit, orange
  ones on enemies whose hit costs 75% of your HP or more (once you are below 60% HP); only the 3 nearest. Priests
  and imps get no mark: the game shows them.
* **Hazards:** fire on the floor, arrows.
* **Player ring:** below 60% HP, a ring under the hero whose colour and arc show your HP. Below 30% it pulses, says
  "LOW HP", and the game's HP orb (bottom left) beats like a heart: a red ring around it, a ripple on every beat.
* **During the Epiphany** only the info panel stays; every marker on the game world (warnings,
  hazards, the HP ring, gate marks) is hidden.
* **Gates:** a small gold cross over the gate to take, with what it adds in a few words in green lettering
  ("+40% holy", "Starts Holy") beside it; a gold diamond and gold words when the pick comes from the simple rules
  instead of Holy; when neither is better, "Either" between two gold diamonds. The full reason is in the log. On a rune gate where
  neither rune helps Holy and you have reroll dice, a "Reroll" plaque says why.
* **Permanent rune:** after a boss, a check mark on the rune to take and the reason.
* **Rune wall:** every page gets a small chip, green "✔ Favor", red "✖ Ban" or dim "Leave", with a few words of
  why just above it ("+75% holy"). The plan is made once when you arrive and does not change as you act on it.
* **Shop:** each item to buy gets a gold ring on the shelf, and a line under the tables names them ("Buy Ale · Mutton"); the room plaque on the left adds only
  what the rings cannot say: "Buy, then reroll", "Shelf: reroll" (with a die, whenever that shop's stock still holds
  something worth buying that you can pay for; never in the imp shop) or "Shelf: done" (an item without a ring is named: "Shelf: buy Red Mare ↘"); when gold spent
  elsewhere (favoring pages) leaves too little for a planned buy, its ring goes and the plaque says "Shelf: not
  enough gold". The shop counts as gold the gems that add nothing to your build (100 g each) and your teeth (sold all at once, 10 g each): "Sell 3 Damage gems first" when a buy needs them, gems before teeth. The page seller: "Pages ✔
  Collapse, Bash" (✔ favor, ✖ ban, as on the wall's chips; small for "skip"). And
  "Treasure" while the room holds some. The reasons are in the log.
  Also: which cup hides the gem that helps Holy most, whether the Turks deal is worth it, and which gems to keep
  when the merchant wants some.
* **Secrets:** hidden spots in the current room (trivia pages, levers, doors, items). Treasure is not marked: when the room you are in still holds some, the room plaque on the left
  says "Treasure" ("Treasure x2" for two or more; under the shop's or rune wall's own lines) and finding it
  is up to you.

The overlay hides while the game is paused and while the book is open.

### Turning parts off

Every part is on by default. To turn one off, create `config\overlay.json` and press F5 in the game, for example:

```json
{"secrets": false, "runes": false}
```

Keys: `panel`, `danger`, `hitbox`, `hazards`, `gates`, `runepick`, `runes`, `shop`,
`secrets`, `treasure`, `plan`. `"overlay": false` turns the whole overlay off.

## Holy advice

The helper coaches one build: Holy. Every recommendation is what an option adds to your holy damage per second,
worked out from the game's own formulas (`docs/FORMULAS.md`) for what you hold right now: Holy Bash, Bullet,
Collapse, Cleanse and Laser, the cooldown and fervor gems and items, Echo and Shadow, and what holy fervor adds to
your gun.

* **Gates:** take the half that adds the most. A rune gate where neither rune helps Holy: reroll it while you have dice.
* **Permanent rune:** the rune that adds the most to what you keep past the boss, averaged over the stages still
  ahead (the rune wall's favors too): a stronger hit that overkills now can pay on the tougher stages to come.
* **Rune wall and page seller:** ban every rune that does nothing for Holy (the game has no ban limit): nothing for
  what you hold and nothing for the hits of any holy rune (gun runes such as fire rate are banned until you hold
  Holy Laser or Holy Fervor). Favor the ones that add +10% or more to your holy damage (a second holy rune counts:
  all holy runes fire together). Leave the rest; a rune left for a holy rune you do not have yet says which ("For
  Collapse").
* **Shop:** three tiers, bought in order while you can pay. Holy gear first (green; it must add at least 1%; when the gold
  cannot cover it all, most gain per gold first). Then lifesavers: Rosary (an extra life), Bust of Saint Francis (no hazard damage),
  Bust of Saint Louis (no stun or slow). Then good gear: a trinket or gem with more shot damage, armor, regen, max
  HP or speed and no downside (no lower stat, no max HP cost, no weight, no holy loss). Lifesavers and good gear are named in gold.
  With dice, reroll while the shop still holds anything of the three you can pay for; before the last stage, with
  no holy effect yet, the last die stays for a rune gate. With 5 or more dice it hunts the heavy hitters first
  (Holy gear worth +5% or more, lifesavers): okay buys wait while the shop's stock still holds a heavy one. And
  when the buys would spend the gold a reroll needs, the worst buy waits while the stock holds something better.
* **Gems:** the cup with the gem that helps most; when a merchant wants gems, which to give: the ones Holy misses least, one at a time and at most 3 of one kind (regen adds no holy damage but keeps you alive, so the cost is spread), ticked off as you give; take the Turks deal when
  its item adds more than the gems it costs.
* **Max HP costs:** Passion, Hystery and the nails cost max HP. One is recommended only when it adds at least as
  much holy damage as the share of HP it takes (-30% HP needs +30% holy): "+50% holy, -30% HP", else "Not worth
  -30% HP". Hystery, for instance, pays off once you have Holy Fervor. The rune wall never bans one for it.
* **Nothing for Holy:** a gate shows a gold pick from simple rules instead (heal when hurt, more gun, armor,
  regen), never Aura, Portals or a max HP cost.
* Each recommendation shows a few words of why ("Starts Holy", "+45% holy", "Nothing for Bash"); the log has
  the numbers.
* **Level combat, not the boss:** every value is holy damage in an average level fight at your stage, from crowds
  the helper measured: Holy Bash hits the enemies in its lanes (the Bash Gem widens it to nearly the whole track),
  Collapse every enemy in each lane, Cleanse the ones near you, the laser your whole lane, Holy Bullet as many as it
  pierces, and Lightning chains every holy hit to more enemies. Damage past an enemy's HP does not count, so early on
  more damage per hit is worth less than reaching more enemies. An Eye of Saint X counts the gems its priests will
  drop over the stages left. Side cannons and Bloodshots are not counted.
* Every decision is logged in `logs\debug.txt` (lines starting with `gate:`, `rune pick:`, `rune wall plan:`
  and `shop:`).

## Settings and logs

* `config\overlay.json`: which overlay parts are on.
* `config\difficulty.ini`: the difficulty.
* `config\target.ini`: the build the advice coaches (holy or survival).
* `config\speed.ini`: game speed settings.
* `config\update.json`: `"check": false` turns the update check off.
* `config\game_path.txt` (create it if needed): the game folder, the one with `GameAssembly.dll`. Only needed if
  the helper does not find the game itself.
* `logs\debug.txt`: the same lines the console shows.
* `logs\shop_debug.txt`, `logs\overlay_errors.txt`, `logs\selfcheck.txt`, `logs\helper_crash.txt`: more detail for
  specific problems.

Settings are kept when you unpack a new version over the old folder.

## Updates

* **The mod itself:** each time it starts, the helper looks for a newer version on its
  [Releases](https://github.com/drmDev/HolyDiver-Korridor/releases) page and downloads it in the background. It is
  installed only once its download has been checked (every file against the release's checksums), and only when you
  say so: the title screen says "Update ... ready", and **F6** there restarts the mod with it; otherwise the next
  start installs it. Your settings, logs, runs and game data are kept. If the new version fails to start, the old
  one is put back and that version is skipped. `"check": false` in `config\update.json` turns this off.
* **The game:** after a KORRIDOR update the helper re-extracts its data (also when the game updates while the helper
  runs: it reloads itself). If it renamed or dropped a bonus the Holy advice reads, the console warns you, with
  details in `logs\selfcheck.txt`.
* **Safe mode:** if an update changed something the memory writers rely on (the save's item list, the game states,
  the Unity engine version), the helper leaves them alone: no Rosaries added (difficulty, F1) and/or no game speed,
  while the overlay and the advice keep working. The title screen says 'Game updated: ... off' and
  `logs\selfcheck.txt` says why. They come back on by themselves once a helper update fixes it; to force them on
  anyway, start with `holydiver.bat --trust-update` (at your own risk).

## Troubleshooting

* **Nothing seems to happen:** read the console or `logs\debug.txt`. It says whether the game was found, what was
  loaded and what went wrong.
* **No overlay:** the game must be windowed, and either in focus or in full view (no other window over any of it, such as the console on another monitor); V (or F7) toggles the overlay. Closing and starting the game again while the mod runs is fine: it attaches to the new game by itself.
* **The game was not found:** put the path to its folder in `config\game_path.txt`.
* **A recommendation looks wrong:** the helper logs every gate, rune, favor/ban and shop recommendation with the
  situation it was made in. After the run, `python tools\run_report.py` (the source version; `--list` shows all
  runs) prints them as one timeline: send that. With the exe, send the `logs` folder instead.
* **Something else:** run `HolyDiver.exe --selftest` (or `holydiver.bat --selftest`) and send `logs\selftest.txt`
  together with the `logs` folder.

## Credits

The original [KORRIDOR Helper](https://github.com/linygany1/korridor-helper) was written by
[linygany1](https://github.com/linygany1). Their reverse-engineering of the game is the
foundation of this mod: locating the item catalog in the game's asset files, reading the stat formulas out of the
game's machine code (`docs/FORMULAS.md`), mapping where the game keeps its data in memory (`docs/DATA_MAP.md`),
the item, gate and shop rating model, and the overlay's enemy markers and catacomb secret finder.

This fork reworked it into a window-less overlay mod with difficulty presets, game speed control, and Holy
build advice. Each GitHub release lists what changed in it.

The display font is [Pirata One](https://fonts.google.com/specimen/Pirata+One) by Rodrigo Fuenzalida and Nicolas
Massi, under the SIL Open Font License (`assets/fonts/OFL-PirataOne.txt`).
