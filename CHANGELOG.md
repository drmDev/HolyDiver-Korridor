# Changes

Versions from 0.9000 on count up by 0.0001 (0.9000, 0.9001, 0.9002...).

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
