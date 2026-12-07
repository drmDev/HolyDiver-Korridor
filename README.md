# KORRIDOR Helper


THIS IN EARLY VERSION of this helper, Im kinda bored with this game atm, and  enhancing this software require a lot of self runs to test and fix thing, and i dont know will I work more on this, maybe if someone will be using it and will say directly wha they want \ what to fix.

Anyway, main function that I want - markers on key enemies is working great, other else is just testing for curiosity


A mod for KORRIDOR: an overlay on top of the game, plus a difficulty setting.
It marks key enemies, finds catacomb secrets, rates gate and shop choices, and suggests where to stand. It gives no boss advice.

There is no helper window: everything happens in the in-game overlay, and what the mod is doing is written to the
console window it runs in and to `logs\debug.txt`.

**This mod writes to the game's memory.** Its advice and overlay only read, but the difficulty, the game speed and the F4 key change the running game (Rosaries, starting HP, gem amounts, Unity's time scale). It never touches your save file.

## How much to trust it

| Feature | Reliability |
|---|---|
| **Key enemy markers** (priests and the gem they drop, golden imps, mark imps) | Works 100%: the data comes straight from the game |
| **Secret search** in the catacombs (hidden spots, treasures, levers, doors) | Works 100% |
| **Gate choice** | Works 100% |
| **Lane choice** ("where to stand", the green frame) | A good hint, but not always the optimal one. Use your own judgement |
| **Rune choice** (rune gates, permanent rune, rune bans) | Based on build archetypes players reported winning with (see Rune advice below), not verified by the helper. The permanent pick (`runepick`) and favor/ban advice (`runes`) are on; turn either off in `config\overlay.json`) |
| Everything else (shop) | Estimates based on a model of the game: useful, but can be wrong |

## Requirements

* Windows 10 or 11 (64-bit).
* KORRIDOR on Steam.

Nothing else: the exe build carries everything it needs.

## Install

1. Download `KORRIDOR_Helper-<version>-win64.zip` from [Releases](https://github.com/drmDev/Huddidor/releases).
2. Unpack it into any folder (not inside the game folder).

**Antivirus.** The exe is not code-signed and it reads and writes another program's memory (the game's), which some
antiviruses dislike. If yours blocks it, add the helper's folder to its exceptions, or use the source build below.

**Source build** (for those who prefer to read the code): download `KORRIDOR-Helper-<version>.zip` (without `-win64`),
install Python 3.11+ from [python.org](https://www.python.org/downloads/) with "Add python.exe to PATH" ticked, run
`install.bat` once, then start `kh.bat` (or `python tools\build_helper.py`) instead of the exe.

## Run

1. Start the game in **windowed** or **borderless window** mode. Windows does not show other windows on top of an
   exclusive fullscreen game.
2. Run `KORRIDOR Helper.exe` (or `kh.bat`). A console window opens and shows what the mod is doing.
3. On the first start it finds the game and extracts the data it needs (item catalog, texts) from the game files. The
   console says so; it takes up to a minute and happens again after each game update.
4. To stop, press **End** while the game is in focus, or **Ctrl+C** in the console, or close the console. The
   difficulty's changes are undone on the way out.

If the game runs as administrator, run the helper as administrator too.

## Updates

* **The helper**: on start it checks GitHub for a newer version and writes "version X is available" to the console
  and the log. Download it from Releases and unpack it over the old folder; your settings
  are kept. Turn the check off with `"update": false` in `config\overlay.json`. It only contacts GitHub and sends
  nothing about you.
* **The game**: after a KORRIDOR update the helper re-extracts its data and checks itself. If the game gained something the helper cannot rate yet (new bonuses), the console shows a warning with details in `logs\selfcheck.txt`.

## Keys in game

| Key | Action |
|---|---|
| End | Quit the mod (only while the game is in focus); stock values are restored first |
| F5 | Reload the mod from its files (after editing code or settings); stock values are restored, then reapplied |
| F7 | Hide or show the overlay |
| F4 | +3 Rosaries on top of the difficulty's |
| `+` (or `=`, numpad `+`) | Game faster by one step (0.5x by default; hold to repeat) |
| `-` (or numpad `-`) | Game slower by one step |

## Difficulty

The helper changes the game to match the difficulty in `config\difficulty.ini` (default **easy**; restart the helper
after changing it):

| Setting | Name | Rosaries per run | Starting HP | Gems |
|---|---|---|---|---|
| `easy` | I'm Too Holy to Die | 3 | +2000 | Regen, Armor and Holy Cooldown gems +50% |
| `normal` | Hey, Not Too Penitent | 3 | +2000 | unchanged |
| `hard` | Smite Me Plenty | 1 | unchanged | unchanged |
| `impossible` | Ultra-Martyrdom | 0 | unchanged | unchanged (the base game) |

The stock values are written back when the helper stops (End in the game, Ctrl+C or closing its console). If it is killed instead
(Task Manager, a crash), they stay until the game restarts.

## Game speed

Press `+` / `-` while the game is in focus to speed the game up or slow it down, 0.5x per press; hold the key to keep
stepping. A press takes effect at once. The info panel (top left) always
shows the current speed in its status line ("×1.5 speed"; cyan when it is not normal).

* The speed applies while you play a level. Pause, choices and menus run at the game's own speed.
* **Boss auto-slow**: when a boss fight starts the speed drops to 1x. A plaque announces it for a few seconds ("Boss fight: speed ×1 · ×2 comes back after the fight"), another says "Speed back to ×2" when the boss is down, and the panel's status line shows it meanwhile.
  `+` / `-` still work during the fight, and your speed comes back when the fight is over.
* Normal speed (1x) is written back when the helper stops, like the difficulty values.
* Settings in `config\speed.ini`: starting speed (`default`, 1x), step, minimum / maximum, auto-slow on or off
  and its speed. After editing, press F5 in the game.

## Rune advice

Runes are recommended for the build they lead to, not for the biggest stat gain. The archetypes come from reported winning runs (`config\archetypes.json`):

| Build | Pivot runes | What it wants next |
|---|---|---|
| Holy Bash stacking | Holy Bash | more Holy Bash, armor, Holy CDR |
| Plague propagation | Plague | Pierce, Lightning, Spread |
| Portal + Shadow | Portal, Shadow | Shadow, Pierce, Plague |
| Holy cooldown engine | Holy Collapse | Holy CDR, Echo, boss damage |
| Elemental spread | Aura, Lightning | Lightning, Spread |
| Heavy weapons | Destroyer | weight artifacts, fire rate |
| Laser DoT | Holy Laser | Plague, Spread, Echo |

* With no build yet, a pivot rune or a flexible pick (Focus, Pierce, Silver Bullet, one Holy Collapse) is recommended. Once a build is set (a permanent core rune), more of it is, and unrelated runes count against it.
* Timing and prerequisites count: no Portal on the first floor, Shadow only with Portal, Destroyer only with a weight artifact (Bust of Saint Antonio / Liver of Saint Claire), Holy Laser with Plague or Spread, Aura weaker later. A build heavy on wave clear is pushed toward boss damage, and the other way round.
* Gate runes are lost after the boss, so the build is read from your permanent runes, gems and trinkets.
* **Hystery and Passion** (more damage, but -30% max HP) count against any build unless your survivability stays excellent with them; a rune gate offering one is more likely to say reroll (`risky` in `config\archetypes.json`).
* **Rerolling a rune gate:** while you have reroll dice, the helper compares the better rune on the gate with what a fresh gate would offer (a reroll draws 2 new runes from the same pool). When a reroll is clearly better, a plaque at the top says "↻ Reroll this gate" with the reason, the runes a new gate could bring, your dice left, and which rune to take if you keep your dice. The fewer dice you have, the bigger the gain it asks for (`reroll` in `config\archetypes.json`). The check mark stays on the better rune in case you keep your dice.
* The info panel follows the build through the run: **No build yet** (PIVOT: the pivot runes that make sense now, UNTIL: the flexible picks), **Leaning toward** an archetype (COMMIT: its core rune, THEN: what follows), and **Your build** with its name in gold, how deep you are in it (Just started / Taking shape / Fully online: permanent core runes count most), SEEK and RISK. The check mark on a rune gate and the permanent pick say which build the rune serves. No score is shown.
* Ranking: 70% build fit, 30% stats (`blend` in `config\archetypes.json`; press F5 after editing). Every decision is in `logs\debug.txt` (lines starting `runes:`). Revenge stacking and endgame elemental scaling are left out until they are proven; Onde belongs to no build.

## The in-game overlay

Each part is switched in `config\overlay.json` (create it if missing; restart the helper after editing), for example
`{"targets": true, "runes": false}`. `"overlay": false` turns the whole overlay off.

| Key | Default | What it shows |
|---|---|---|
| `panel` | on | Info panel top left, under the gold, with **the demon** perched on it: a horned paperclip who speaks only when there is something to act on: low HP first, then the gate or shop in front of you, then news about your build when it changes ("Left. Obviously.", "Buy, then roll again.", "I smell Elemental spread..."). Otherwise he sits on the panel in silence. The panel row he means gets a green bar; he snarls when you are about to die. The panel's heading is your build's name; the pips beside it show how deep you are (hollow while leaning, lit as the build deepens). Rows: an icon and a phrase for the runes to seek, what the stats need (amber) and the build's weakness (red). The art is a generated placeholder: put a PNG at `assets\demon\demon.png` (or `demon_warn.png`, `icon_seek.png`...) to replace it. Header: the build state (No build yet / Leaning toward / Your build · Just started, Taking shape or Fully online). Rows: the runes to seek or pivot into, what the stats need, the build's risk. Small status line: Rosaries (red at none, with "F4 +3") and game speed. The keys, small and dim. Shown in the corridor and in the shop |
| `advice` | on | Where to stand: green frame on the floor; "MOVE" when your current lane is deadly |
| `danger` | on | Red marks over enemies that can kill you in one hit |
| `markimp` | on | Green marks over mark imps (worth killing, they heal) |
| `hitbox` | on | Ring under the hero; its colour and arc show HP |
| `targets` | on | Markers on priests (with the gem they drop) and golden imps |
| `hazards` | on | Fire on the floor, arrows, troll blast radius |
| `gates` | on | Which gate to take |
| `shop` | on | One plaque at the top of the shop says what to do, naming the item and where it is: "Buy Red Mare ↘ bottom right, then reroll", "↻ Reroll the shop", "★ Buy Red Mare ↘ bottom right" or "✖ Nothing worth buying: skip". Under it, the gear your build is hunting for and the odds with your dice ("⚄ 85% in 5 rerolls"). A non-build item needs enough value for its price; with reroll dice it rerolls when a fresh shop is clearly better, when nothing here is worth buying and your gold pays for two or more items, or when your dice give a good chance of a build item (`shop` in `configrchetypes.json`). Also: what is under the cups, "Gems Suggested: 5 <gem>" (the gem worth least to your build; its own gems go last) in shops that want gems, and for the page seller, on a small plaque on the right, whether each page is worth paying for ("Pay to ban Strength") |
| `runepick` | on | After a boss, which permanent rune to take: a check mark on it and a line at the top with the reason |
| `runes` | on | Rune ban wall and vendor pages: every page says Favor (green), Ban (red) or Leave (grey), with a summary line; shop runes too. The wall's plan is made once when you arrive (at most 2 favors, one ban: `wall` in `configrchetypes.json`) and does not change as you act; done pages lose their chip |
| `secrets` | on | Hidden spots in the current room and the run's treasures |
| `update` | on | Check GitHub for a new version on start |

The overlay hides while the game is paused.

## Files

* `config\overlay.json`: which overlay parts are on (see above).
* `config\difficulty.ini`: the difficulty (see above).
* `config\speed.ini`: game speed settings (see above).
* `config\build_rules.json`: the weights used to rate builds; you can tune them.
* `config\archetypes.json`: the build archetypes behind rune advice (see Rune advice).
* `config\game_path.txt` (create it if needed): the game folder, the one with `GameAssembly.dll`. Only needed if the helper does not find the game by itself.
* `logs\debug.txt`: the log, the same lines the console shows (start-up, settings, game attach, run events, items
  gained, difficulty changes, errors with tracebacks).
* `logs\shop_debug.txt`, `logs\overlay_errors.txt`,
  `logs\helper_crash.txt` (hard crashes): more detail for specific problems. Send the `logs` folder if something does
  not work.

## Troubleshooting

* **Nothing seems to happen**: look at the console window or `logs\debug.txt`. It says whether the game was found,
  what was loaded and what went wrong.
* **No overlay**: the game must be windowed and in focus; F7 toggles it. Check `logs\debug.txt` for "overlay" lines.
* **The game was not found**: put the path to its folder into `config\game_path.txt`.
* **Something else**: run `KORRIDOR Helper.exe --selftest`. It checks the helper's parts and writes the result to
  `logs\selftest.txt`; send that file together with the `logs` folder.
