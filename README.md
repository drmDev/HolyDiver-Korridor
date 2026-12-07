# KORRIDOR Helper

A Windows mod for KORRIDOR that draws an advisor overlay on
top of the game and lets you set the difficulty and game speed.

* **Overlay:** marks the enemies worth killing and the ones that can kill you, finds catacomb secrets and
  treasures, and says which gate, rune or shop item to take. A small demon on the info panel speaks up when you
  have something to act on.
* **Difficulty:** three presets for how many Rosaries (revives) a run starts with: 3, 1 or 0 (the base game).
  Starting HP and the gems are always the game's own.
* **Game speed:** `+` / `-` speed the game up or slow it down, and a boss fight drops back to normal speed on its
  own.

There is no helper window. Everything shows in the game's overlay, and what the mod is doing is written to the
console window it runs in and to `logs\debug.txt`.

> **This mod writes to the game's memory.** The overlay and its advice only read the game, but the difficulty, game
> speed and F4 key change the running game: Rosaries and Unity's time scale. The game speed is
> written back when the helper stops. Your save file is never touched.

## How much to trust it

| Feature | Reliability |
|---|---|
| Danger marks (enemies whose hit kills you or costs most of your HP) | Reliable: read straight from the game |
| Catacomb secrets (hidden spots, treasures, levers, doors) | Reliable |
| Build advice (gates, rune pick, favor/ban wall, shop, gems) | Based on build archetypes that players reported winning with; not proven |

The advice is about your build only: the runes that make it and the items and gems that work with them. A choice
with nothing for your build (two gems it does not use, a shop without its gear) gets no advice.

## Install

You need Windows 10 or 11 (64-bit) and KORRIDOR on Steam.

1. Download `KORRIDOR-Helper-<version>-win64.zip` from [Releases](https://github.com/drmDev/Huddidor/releases).
2. Unpack it into any folder outside the game folder.

The exe is not code-signed, and it reads and writes another program's memory, which some antivirus programs flag.
If yours blocks it, add the helper's folder to its exceptions, or use the source build.

**Source build:** download `KORRIDOR-Helper-<version>.zip` (without `-win64`), install Python 3.11+ from
[python.org](https://www.python.org/downloads/) with "Add python.exe to PATH" ticked, run `install.bat` once, then
start `kh.bat` instead of the exe.

## Run

1. Start the game in **windowed** or **borderless window** mode. Windows cannot draw over exclusive fullscreen.
2. Run `KORRIDOR Helper.exe` (or `kh.bat`). A console window opens and logs what the mod does.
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
| `+` (or `=`, numpad `+`) | Faster by one step (0.5x; hold to repeat) |
| `-` (or numpad `-`) | Slower by one step |
| F4 | +3 Rosaries on top of the difficulty's (during a run) |
| F5 | Reload the mod and its settings from disk (the game speed is restored, then reapplied) |
| F7 | Hide or show the overlay |
| End | Quit the mod (the game speed is restored first) |

## Difficulty

Set in `config\difficulty.ini` (default **easy**); press F5 in the game after changing it.

| Setting | Name | Rosaries per run |
|---|---|---|
| `easy` | I'm Too Holy to Die | 3 |
| `normal` | Hey, Not Too Penitent | 1 |
| `hard` | Smite Me Plenty | 0 (the base game) |

Rosaries are the only thing a difficulty changes: starting HP and the gems are the game's own. An old
`level = impossible` is read as `hard`.

## Game speed

* The speed applies while you play a level. Pauses, choices and menus run at the game's own speed.
* The info panel shows the current speed, and a short plaque pops up when it changes.
* **Boss auto-slow:** when a boss fight starts the speed drops to 1x, and your speed comes back when the boss is
  down. `+` / `-` still work during the fight.
* Settings in `config\speed.ini`: starting speed, step, minimum and maximum, and auto-slow on/off with its speed.

## The overlay

* **Info panel** (top left), an iron plaque read at a glance: your build's name ("Status", "Status?" while only
  leaning, "Open" with none) and your Rosary count (green, amber at the last one, red at none with the F4 key);
  under it the runes to look for, one word each ("Fire · Plague · Aura"), and in amber the build's stat
  priorities, each with a green up or red down triangle ("▲ Fire Rate ▼ Weight": more fire rate, less weight). The game speed sits big in its own slot on the right (cyan when not 1x, lit
  while a change is announced); the helper's version is the tiny text under it. Shown in the corridor (Epiphany
  included), every catacomb room and the permanent rune pick.
* **The demon:** a horned paperclip on the panel's edge who says the one thing worth acting on. In a fight that is
  only a key rune on the gate ahead or a gate worth rerolling. After a boss: which permanent rune to take, both
  when two builds are about as good ("Holy Bullet or Plague."); the runes get a gold ring. In the catacombs: the
  shop, the gem handover, treasures and news about your build. Otherwise he stays quiet.
* **Enemies:** the only marks are warnings: small red triangles on enemies that can kill you in one hit, orange
  ones on enemies whose hit costs 75% of your HP or more (once you are below 60% HP); only the 3 nearest. Priests
  and imps get no mark: the game shows them.
* **Hazards:** fire on the floor, arrows.
* **Player ring:** below 60% HP, a ring under the hero whose colour and arc show your HP.
* **During the Epiphany** only the info panel and the demon stay; every marker on the game world (warnings,
  hazards, the HP ring, gate marks) is hidden.
* **Gates:** a check mark over the gate to take, labelled with the build it feeds in one word ("Holy", "Plague"),
  or "Off-build", "Trap", "Lesser evil", as small text beside it; when neither is better, a small "Either" plaque. The full reason is in the log. On a rune gate, if you have reroll dice and a fresh gate is clearly better, a
  "Reroll this gate" plaque says why.
* **Permanent rune:** after a boss, a check mark on the rune to take and the reason.
* **Rune wall and page seller:** every page says Favor, Ban or Leave. The plan is made once when you arrive (at
  most 2 favors and one ban) and does not change as you act on it.
* **Shop:** one plaque says what to do and where: buy your build's gear, reroll to hunt for it, or skip. Valuable
  gear up to 1000 gold out of reach is still suggested, with a note to sell teeth and gems first. Items that cost
  max HP (the nails) are only suggested when they name your build (the True Nail for Holy). With dice
  it names the gear still in that shop and your odds of finding it. With 2000 gold or more left after buying, even
  one die says reroll, whatever the odds (unless the shop holds no gear for your build at all). Also: which cup hides one of your build's gems,
  whether the Turks deal is worth it, and which gems to hand over (never your build's own while others will do).
* **Secrets:** hidden spots in the current room, and a pulsing gold ring on a treasure you can take (an arrow at
  the screen edge when it is out of view).

The overlay hides while the game is paused.

### Turning parts off

Every part is on by default. To turn one off, create `config\overlay.json` and press F5 in the game, for example:

```json
{"secrets": false, "runes": false}
```

Keys: `panel`, `danger`, `hitbox`, `hazards`, `gates`, `runepick`, `runes`, `shop`,
`secrets`, `update`. `"overlay": false` turns the whole overlay off.

## Rune advice

Runes are recommended for the build they lead to. The builds come from reported
winning runs and player guidance and live in `config\archetypes.json`:

| Build | Core runes | Supported by (best first) |
|---|---|---|
| Holy | Holy Bash, Holy Collapse, Holy Bullet | Focus (Holy Shot), Damocles (Armor), Goliath (Max Health), Holy Fervor, Lightning, Echo, Shadow |
| Status (Flamethrower) | Fire, Plague, Aura | Spread, Lightning, Noise, Radius, Echo, Haste, Onde; fire rate gear, minus-weight items and the Fire rate gem |
| Portal + Shadow | Portal, Shadow | Pierce, Plague |
| Elemental spread | Aura, Lightning | Side Cannons, Shadow |
| Heavy weapons | Destroyer | Liver of Saint Claire (Bust of Saint Antonio is gear too), Lightning, Aura |
| Laser DoT | Holy Laser | Plague, Side Cannons, Echo |
| Boss damage | Strength | Focus, Echo, Silver Bullet, Pierce, Shadow; damage gear and the Damage gem |
| Rapid hit | Scar | Haste, Onde, Silver Bullet, Noise, Radius, Echo, Shadow; fire rate gear, minus-weight items and the Fire rate gem |
| Blood | Bloodlust, Bloodshots, Bloodbat | Bloodbile, Spread, Goliath, Echo, Shadow; blood and regen gear, Regen then Fire rate gems |

* With no build yet, a core rune or a flexible pick (Focus, Pierce, Silver Bullet) is recommended. Once a build is
  set by a permanent core rune, more of it is, and unrelated runes count against it.
* Goliath (+600 max HP per level) is a survival pick for every build: it beats flexible picks, support runes and
  a switch to another build, and is never rerolled away. Only a core rune of the build you have or lean toward
  (Holy with Holy runes, Plague or Aura with Fire) beats it.
* Timing counts: no Portal on the first floor, Shadow only with Portal, Destroyer only with the Liver of Saint Claire (+1 damage per 10 weight). The Bust of Saint Antonio
  (weight no longer slows movement) is not enough: weight barely slows you anyway and still divides fire rate.
* Gate runes are lost after the boss, so your build is read from your permanent runes, gems and trinkets.
* Hystery and Passion (more damage, -30% max HP) always count against your build.
* **Weight divides fire rate**: you fire 1 / (1 + weight/100) as often (+80 weight: 1.8x slower). It barely slows
  you down. The Status build lives on fire rate (burn and plague scale with hits), so minus-weight items are its
  gear, and a heavy rune it did not ask for (Pierce +80, Burst +80, Silver Bullet +40, Destroyer +160) is worth
  less to it; the reason says how much slower you would fire. Its own runes are heavy too (Aura +30, Spread +25,
  Lightning +25), which is why Pierce, whose pierce Aura already gives, is no longer on its list.
* Every decision is logged in `logs\debug.txt` (lines starting with `runes:`, `gate:` and `shop:`).

## Settings and logs

* `config\overlay.json`: which overlay parts are on.
* `config\difficulty.ini`: the difficulty.
* `config\speed.ini`: game speed settings.
* `config\archetypes.json`: the builds behind all the advice, with the shop, reroll and rune wall settings.
* `config\game_path.txt` (create it if needed): the game folder, the one with `GameAssembly.dll`. Only needed if
  the helper does not find the game itself.
* `logs\debug.txt`: the same lines the console shows.
* `logs\shop_debug.txt`, `logs\overlay_errors.txt`, `logs\selfcheck.txt`, `logs\helper_crash.txt`: more detail for
  specific problems.

Settings are kept when you unpack a new version over the old folder.

## Updates

* **The helper** checks GitHub for a newer version on start and writes "version X is available" to the console.
  Nothing is downloaded and nothing about you is sent. Turn the check off with `"update": false` in
  `config\overlay.json`.
* **The game:** after a KORRIDOR update the helper re-extracts its data. If the game added runes no build mentions, or renamed
  items a build relies on, the console warns you, with details in `logs\selfcheck.txt`.

## Troubleshooting

* **Nothing seems to happen:** read the console or `logs\debug.txt`. It says whether the game was found, what was
  loaded and what went wrong.
* **No overlay:** the game must be windowed and in focus; F7 toggles the overlay.
* **The game was not found:** put the path to its folder in `config\game_path.txt`.
* **A recommendation looks wrong:** the helper logs every gate, rune, favor/ban and shop recommendation with the
  situation it was made in. After the run, `python toolsun_report.py` (the source version; `--list` shows all
  runs) prints them as one timeline: send that. With the exe, send the `logs` folder instead.
* **Something else:** run `KORRIDOR Helper.exe --selftest` (or `kh.bat --selftest`) and send `logs\selftest.txt`
  together with the `logs` folder.

## Credits

The original [KORRIDOR Helper](https://github.com/linygany1/korridor-helper) was written by
[linygany1](https://github.com/linygany1). Their reverse-engineering of the game is the
foundation of this mod: locating the item catalog in the game's asset files, reading the stat formulas out of the
game's machine code (`docs/FORMULAS.md`), mapping where the game keeps its data in memory (`docs/DATA_MAP.md`),
the item, gate and shop rating model, and the overlay's enemy markers and catacomb secret finder.

This fork reworked it into a window-less overlay mod with difficulty presets, game speed control, build-archetype
rune advice and the demon advisor. See `CHANGELOG.md` for the history.

The display font is [Pirata One](https://fonts.google.com/specimen/Pirata+One) by Rodrigo Fuenzalida and Nicolas
Massi, under the SIL Open Font License (`assets/fonts/OFL-PirataOne.txt`).
