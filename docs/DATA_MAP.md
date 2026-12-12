# KORRIDOR: where the data lives (analysis, read only)

Game: Unity 6000.2.14f1, IL2CPP, metadata v31, no encryption.
Path (example): `D:\SteamLibrary\steamapps\common\KORRIDOR\KORRIDOR\`

## 1. Static data (game files, unchanged during a run)

Everything is in `KORRIDOR_Data\sharedassets0.assets` as ScriptableObjects.
`tools\extract_catalog.py` extracts them into `data\catalog.json`.

| Class | Count | Contents |
|---|---|---|
| `ItemConfig` | 164 (5 gem, 35 rune, 124 trinket) | `id` (e.g. `rune_burst`, `trinket_armordamage`), `bonuses[]` = list of (BonusType, amount), `type`, `requirement` (none/holy/blood), `associatedRune`, `associatedLevel`, `price`, `sellPrice`, `currency` (gold/marks), `offeringAmount`, `cannotSell` (game update 2026-12-11), `unlockable`, `rare`; the fields from `price` on are read from the record's end by the game's own field list (`extract_catalog.item_tail`) |
| `ShopConfig` | 7 (rome, lisbon, naples, lyon, constantinople, mercs, mephisto) | `offeredItems[]` (ItemConfig references), currency, how many to offer |
| `ItemPool` | 2 (Gems, Runes) | the pool gate runes and gems are drawn from |
| `BonusTypeConfig` | 117 | how each bonus is displayed (hide the value, sign, etc.) |
| `BossPatternConfig` | 8 (Philip, Hugh, Bernard, PhilipAndJoan, SimonAndAmaury, Sloth, Sloth2, Tutorial) | waves per phase 1/2/3: `bossAbility`, `slots` (lanes 0..5), delays, `delayBeforeNextWave` (not extracted: the helper gives no boss advice) |
| `OpponentConfig` | 60 | enemies: HP per stage, gold, size |
| `PlayerSettings` | 1 | the player's base stats (HP, damage, fire rate, holy cooldown, etc.) |
| TextAsset `KORRIDOR Textual Content` | 827 rows | localization: name and description of every item by its `id` -> `data\text_KORRIDOR_Textual_Content.csv` (the helper uses the English column) |

Synergies are read straight from the data:
* 35 "extension" trinkets (`trinket_extension*`) have `associatedRune` = the rune they strengthen.
* Items with `requirement = holy/blood` only work in a holy/bloodlust build.
* Shared `BonusType`s (135 kinds: fireRate, baseDamage, damageMultiplier, pierce, burst, armor, regen ...) link runes
  and trinkets: e.g. `rune_burst` gives burst+baseDamage, and damageMultiplier trinkets strengthen it.

## 2. Save file (disk, plain JSON)

`%USERPROFILE%\AppData\LocalLow\TinyToad\KORRIDOR\SaveFile.data`: not encrypted, reads as JSON. The helper never
writes it.

* `currentGameSave`: the current run: `itemIDs` (what was collected), `gold`, `marks`, `hp`, `rerolls`,
  `currentLevel`, `currentStage`, `bannedItems`, `favoredItems`, `totalDistance`.
* Totals: `bestGold`, `bestDistanceTraveled`, `totalBossesKilled`, `KilledByEnemyListString`, `Runes`/`Gates`
  (how often taken), `PurchasedIn_<city>`.

## 3. Live data (process memory)

Classes from `Assembly-CSharp` (full field list: `dump\types.txt`):

* `MainManager.I` (singleton): `gameState` (play/boss/pause/defeat/...), `currentBoss`, `bossT`, `phaseCount`,
  `distanceTraveled`, `currentSegment`.
* `Data.saveFile.currentGameSave.itemIDs`: the inventory during the run.
* `Player.bonusTypeAmounts`: the summed bonuses (the build's final stats).
* `LevelManager.I.currentRolledRunes`: the runes on the current gates. `LevelManager.TryRerollGate` ->
  `SegmentGate.SetupRune` -> `R.RandomItemIDsFromPool`: a reroll draws 2 fresh runes like a new gate.
* `CatacombsManager` / `ShopOfferingDisplay.currentItem`: what is on the shop shelves now.
* `CatacombsDealMaker.price` (int): what a shop deal costs (the vendor you click; `gem` set: the price is a gem count). The deal (`CatacombsDeal_BanPages`, `_Cups`, `_Turks`) has no link to its maker: the maker's `MakeDealEvent` (UnityEvent) has one persistent call whose target is the deal (`m_PersistentCalls` +0x18, its `m_Calls` list +0x10, `PersistentCall.m_Target` +0x10: Unity's managed layout, read live 2026-12-11; re-check on a new Unity branch). The makers are found by the catacomb heap scan (`esp_secrets`); the page seller's price is 300 in one shop, 500 in another.
* `CatacombsInteractionManager_Shop.onlyOneChoice` (bool): the shop sells one item per visit; the shop advice plans one buy there and says Done after any buy. The name is read from the metadata; that it limits buying is from play (two nails planned, one sold), confirmed per shop in the log ('shop: one item per visit').

Field offsets are read from the IL2CPP structures (Il2CppClass -> FieldInfo.offset) of the running game
(`tools\memreader.py`, cached in `data\klass_slots.json`, rebuilt by `update_data.py`).

## Tools

* `tools\dump_metadata.py`: reads `global-metadata.dat`, lists all classes, fields, methods, enum values.
* `tools\il2cpp_code.py`: disassembles a class's methods (`python tools\il2cpp_code.py <Class> [Method ...]`).
* `tools\unity_assets.py`: minimal `.assets` parser (Unity 6, no type tree).
* `tools\extract_catalog.py`: builds `data\catalog.json`.
* `tools\extract_text.py`: writes the game's text table to `data\text_KORRIDOR_Textual_Content.csv`.
* `tools\player_settings.py`: writes `PlayerSettings` to `data\player_settings.json`.
* `tools\update_data.py`: reruns all of the above when `GameAssembly.dll` changes size (also on every helper start).
