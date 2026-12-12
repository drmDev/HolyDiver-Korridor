# How the advice works

This page explains, in plain words, how Holy Diver decides what to recommend: which rune to take at a gate,
which one to keep after a boss, what to favor or ban at the rune wall, what to buy in a shop and which gems to hand
over.

## The one question

The helper coaches one build: **Holy**. Every rune, gem, trinket or wall page it looks at gets the same question:

> If you took this, how much more holy damage per second would you deal in an ordinary fight on this stage?

The bigger the answer, the better the option. Gates, shops, the rune wall and the gem handover all ask this one
question, each in its own place.

**1% or more, or it isn't a Holy pick.** An option has to add at least 1% to your holy damage (or start Holy) to be
recommended in green, at a gate, a reroll, the permanent rune, the cups, the shop, the Turk or the panel's Wants.
Less than that is within the helper's margin of error, so the fallback chooses instead (in gold). The rune wall
still only bans a rune that adds nothing at all.

**A gem is kept, so a gem gate also looks ahead.** At a gate of gems (no rune) and at the cups, an option is judged
on whichever is bigger: what it adds now, or what it adds on average over the stages still to come, with what you
keep past the boss. Early on you often already kill everything the stage sends, so a Holy Gem adds almost nothing
today; on the tougher stages ahead it adds more. A rune gate looks only at now: floor runes go at the boss.

## How it works out your holy damage

1. **It adds up everything you hold:** every rune, gem and trinket.
2. **It works out each holy effect with the game's own numbers.** These were read from the game's files, not
   guessed:

   | Effect | What it does |
   |---|---|
   | Holy Bash | A hit based on your armor, on the enemies just in front of you, each time Holy triggers. |
   | Holy Bullet | The shot after a trigger hits much harder and pierces further. Every Burst bullet of that shot carries it. |
   | Holy Collapse | Hits every enemy on screen, hardest in the lanes by the walls, based on your max HP. |
   | Holy Cleanse | About one hit a second on the enemies around you, while fervor is on. |
   | Holy Laser | While fervor is on, your gun fires beams instead of bullets. Each beam hits every enemy in your lane, and side cannons fire beams too. |
   | Fervor | What fervor itself adds to your gun: faster or harder shots while it is on. |
   | Fire, Plague | The burn and plague stacks that your holy hits and laser beams leave on enemies. |
   | Scar | The extra scar hits that your holy hits and fervor shots set off. |

3. **It counts how many enemies each effect really reaches.** The helper measured real fights, stage by stage: how
   many enemies are in front of you, in your lane and close to you, and how much HP they have. A Collapse counts for
   the whole screen; a Bash counts only for the few enemies in front of you.
4. **It gives no credit for overkill.** Hitting an enemy for more than its HP adds nothing. That is why, early on,
   reaching more enemies beats hitting harder.
5. **You can't kill more than the level sends.** Each level sends enemies at its own pace (Inab is thin, Toulouse
   and Sorbonne are crowded), and each stage makes them tougher. Holy damage is capped at the enemy HP that arrives
   each second. Near that cap, more of the same buys less.
6. **It adds the multipliers last:** Echo repeats hits, Shadow copies some of them, and Lightning chains them to
   nearby enemies.

**What an option is worth** = your holy damage with it, minus your holy damage without it. On screen you see a few
words, never the number:

| Words | Meaning |
|---|---|
| Starts Holy | You have no holy effect yet; this gives you one. |
| +46% holy: Bash | Adds 46% to your holy damage, and Bash is what grows. |
| Nothing for Laser | Adds nothing to the holy effects you have. |
| Hurts Laser | Lowers your holy damage (for example, weight slows the gun, so the laser fires less). |

## Now, or for the rest of the run?

Floor runes vanish at the boss. The permanent rune, wall pages and shop gear last the whole run. So:

- **At a gate**, an option is judged on what it adds right now, on this stage.
- **For the permanent rune, the rune wall, the shop and the Turk**, it is judged on what it adds to the things you
  keep past the boss, averaged over the stages still to come. A rune or trinket that looks like overkill now can pay
  off on the tougher stages ahead. An Eye of Saint X still counts the gems from the stage you buy it on.

## Decision by decision

### Gates

- **It takes the option that adds the most.**
- **Before you have any Holy:** if neither option starts Holy, it picks a rune that would help at least two
  different Holy builds by +5% or more (Echo, Burst or Lightning, for example). The label says which builds it
  helps, like "For Bash, Collapse", and no die is spent. Holy Laser and Holy Fervor count as one build, "Fervor", and
  a rune only counts for it when it helps both.
- **When neither option adds 1% to Holy, it rerolls**, with these limits once you hold Holy:
  - With 3 or more dice, it always rerolls.
  - With 2 dice or fewer, it rerolls only when a fresh pair is expected to add at least 10% to your holy damage.
    Otherwise it says "keep the dice".
  - On the last stage it always rerolls, since a die has no later use.
- **Damocles steers you to Holy Bash.** In the first two stages, if you hold Damocles and no permanent holy rune
  yet, Holy Bash is the pick whenever it is offered ("Damocles: Holy Bash"), even when the numbers favor another
  holy rune. Damocles' armor feeds Bash fully, and its stored damage isn't in the numbers. The same goes for the
  permanent rune after the first two bosses, the rune wall (Holy Bash is favored) and the panel's Wants (Holy Bash
  first).

### After a boss: the permanent rune

It recommends the rune with the biggest gain over the stages ahead, counting only what you keep (Holy Bash first
while Damocles steers, see Gates).

### Rune wall and page seller

- **Favor** a rune that adds 10% or more to what you keep.
- **Ban** a rune only if it does nothing for what you hold, and would do nothing for any Holy hit even in the
  widest Holy build. The Holy hits are Bash, Bullet, Collapse and Cleanse, plus the fire, plague and scar they
  leave. So a ban never shuts out a Holy rune you might take later.
  - Laser and Fervor are left out of this test, because nearly every gun rune helps them, so nothing would ever be
    banned. Once you hold Laser or Fervor, gun runes help you and are kept.
- **Leave** everything else.
  - A rune kept for later says which hit it is for ("For Collapse").
  - Lightning is never banned ("Chains holy hits").
  - A rune that costs HP but helps a little is left, because it may pay off later.

**Paying the page seller.** The page seller in a shop takes a price per page that depends on the shop (300 gold in one, 500 in another); the helper reads it from the seller. Each payment shows the next page in
the seller's fixed order, and the ban or favor is then free. The helper already knows every page, so it tells you
how many payments to make: as many as reach the last page you would ban or favor, paying through any pages in front
of it ("Pages: pay 2 x 300g → ✔ Spread"). If no hidden page is worth acting on, it says "Pages: don't pay". Some sellers take a single payment and show every page for it; there one payment is the advice, and the shown pages each get their word ("Pages ✖ Haste · skip Hystery"). Until the
seller has dealt its pages (in a shop whose vendors come only after you turn in the seals) it says nothing about
them: no page can be read yet. The pages come before the shelf: their gold is set aside before
the shelf's buys are planned. Short of gold, it pays only as far as a page you would act on ("Not enough gold for
..." names the rest), never for a payment that shows only pages to skip.

### Shops

The game is hard, and leaving a shop with thousands of gold and dice wastes them, so a shop buys in three tiers, in
this order, while you can pay:

1. **Holy gear:** every item that adds at least 1% to Holy, best first. Below 1% it is judged as good gear, which
   takes nothing with a downside (Lute: a hair of holy for less shot damage is skipped). If you can't afford all of them, it ranks by gain per
   coin, so the gold left over can buy what a reroll finds. Named in green.
2. **Lifesavers:** Rosary (an extra life), then Bust of Saint Francis (no damage from hazard zones), then Bust of
   Saint Louis (no stun or slow). A bust you already hold is skipped; a second Rosary is still a life. Gold.
3. **Good gear:** a trinket or gem that adds shot damage, armor, regen, max HP or speed (in that order of
   preference) with no downside: no max HP cost, no weight, nothing it makes worse, no holy loss. Gold.

Gems and teeth count as gold too, at every stage. A gem sells for 100 gold; only the gems that add nothing to what
the advice coaches count (in a Holy Bash or a Survival run the Damage and Fire Rate gems; Regen keeps 10 in a Holy
run). The teeth sell all at once for 10 gold each (and you lose the max HP they give). When a buy needs them, the
plaque says what to sell first: the spare gems before the teeth ('Sell 3 Damage gems first', '..., then the
teeth').

In a shop that sells one item per visit, it recommends the best one only.

- **It rerolls the shelf** when you have dice and the shop could still offer an item of any tier that you could
  pay for. The gold is the brake: once nothing left is affordable, it stops.
- **With 5 or more dice it hunts the heavy hitters first.** A heavy hitter is Holy gear that adds 5% or more (or
  starts Holy) or a lifesaver. While the shop's stock still holds one you could pay for, it buys only heavy items
  and rerolls for heavy ones, so okay buys don't eat the gold; once none is left, it buys the rest as usual.
- **With 5 or more dice it also rerolls for better.** When the buys would leave too little gold for a reroll, the
  worst buy waits while the shop's stock holds something that ranks above it (a higher tier, or more holy damage)
  that the gold could pay for instead: 2695 gold buys one item, so good gear waits while +2% Holy gear can still show.
- **Before the last stage, with no holy effect yet, it keeps one die** for a rune gate, since a gate reroll is how
  Holy starts.
- **Two shops never reroll the shelf:** in the imp shop a reroll only shows more imps, and in the Turks' shop the two items on the shelf stay for the visit (a reroll only deals new gems for the Turks' trade). Both say "Shelf: done" once the buys are made.
- **An Eye of Saint X** is priced as the gems its priests will drop over the rest of the run.

### Gem handover

It gives one gem at a time: always the one whose loss costs Holy the least.

- On a tie, it gives the gem the fallback values least: gun damage, then armor, then regen.
- It gives at most 3 of one kind while you still have another kind to give. Regen adds no holy damage but keeps you
  alive, so the cost is spread out: "Gems: give 3 Regen, 1 Fire Rate, 1 Damage".
- It never gives away your last 10 Regen gems while another kind is left.
- Before you have any holy effect, every gem would cost Holy nothing, so it judges them against the build you are
  heading to: Holy Bash while Damocles steers, else every holy rune that hits. Holy gems (faster casts) and, for
  Bash, Armor gems are kept; Fire Rate and Damage gems go first.

### Cups game and the Turk

- **Cups:** the gem with the biggest gain. If none helps, the fallback chooses.
- **The Turk:** the offer that helps most. An item is a good deal when it adds more than the gems it costs you. An
  offer of gems (3 Holy gems for 1 Regen gem) is judged as the trade itself: what you gain minus what the gems you give
  were worth, and only when that adds at least 1% to your holy damage. Only the best offer is shown ("Turks: take
  Holy gem for 1× Regen gem"), or "Turks: skip". It never asks for Regen gems that would leave you under 10, and never
  trades back a gem you got in the same shop visit.
- **Rerolling the Turk:** a die redraws the gem the Turk asks for (never the same one again) and the gem he offers
  (never the one he asks for). When the trade you can expect from a fresh draw beats the deal in front of you by 2% or
  more, the plaque says "Turks: ↻ reroll", with what to do once you stop rolling ("Else: take Holy Gem" or "Else:
  skip"). It does not go all in: before the last stage it keeps 2 dice for the shops and rune gates ahead, so with 3
  dice it rolls once.

## When Holy has no answer: the fallback

When nothing helps Holy, or two options are equal, the fallback chooses. It goes down this list and stops at the
first rule that tells the options apart:

1. Below 40% HP, whichever heals you more when you pick it up.
2. Lightning, if you have any holy effect (it chains holy hits).
3. More gun damage.
4. More armor.
5. More regen.

It never picks Aura or Portals, or anything that costs max HP. Its advice is shown in **gold**, never in the
**green** of Holy advice. Wall bans never use it; shops have their own lifesaver and good-gear tiers (see Shops).

## Survival: the other target

On the title screen, left / right picks what the advice coaches (`config/target.ini`). With **Survival** the one
question becomes: how much does this add to how long you last, times the damage your defense deals? Every decision
below (gates, rerolls, the permanent pick, the rune wall, shops, cups, the gem handover, the Turks) asks it instead
of the holy question; `survival.py` answers it, and the words read '+20% survival'.

* **How long you last:** (max HP + 30 seconds of regen) / the HP the stage's hits take per second. An enemy that
  reaches you deals its remaining HP minus your armor (read from the game's code), so armor matters most when the
  hits are small; the hits' sizes per stage come from earlier runs, and regen beyond what the hits take is wasted.
* **The damage your defense deals:** Holy Bash (3x armor), Damocles (40% of what armor stops, struck on the biggest
  enemy), Revenge and Avenge (40% of the HP you lose, each), the armor-to-damage trinket. Damage gems, fire rate and
  Passion add nothing, and no other damage option takes anything from them: Holy Bash is counted as if it were your
  only killer, the trinket's part as the shots its armor points add, so Holy Collapse or a Damage Gem never reads
  'Hurts Bash' or 'Hurts Armor shots' (run 29 priced them below zero 32 times). What still reads below zero is a real
  cost: max HP (Passion), weight that slows the gun (Pierce, Silver Bullet), armor that leaves Revenge less to return.
* **Healing:** Bloodbat's bats bring back what they drained, Bloodbile's gem multiplies regen while bloodlust lasts;
  both count as regen, from how often enemies die near you. Bloodbat is not banned on the rune wall in Survival.
* **Equal shares:** the two multiply, so +10% to how long you last and +10% to that damage count the same.
* Max HP is in the measure itself, so a Survival option that costs max HP is not priced again (the 30% cap stays).
* At a gate or the cups, anything that helps survival at all is the pick, even under 1%: a Holy Gem that feeds Holy
  Bash beats a Damage Gem that adds nothing (Holy keeps its 1% floor).
* The fallback order is heal, armor, regen, max HP, then shot damage. The gem handover gives damage and fire rate
  gems first. Holy-only advice is off: no keeper runes, no Damocles steer, no Holy Bullet / Holy Fervor plan.
* The run file keeps each held rune's share of how long you last and of the damage, apart ('Held runes by the
  model' in the run summary), and with each decision the bats' heal and the heal that counts (`bats`, `healed`:
  regen and bats beyond what the hits take are wasted).
* The info panel heading reads 'Survival' (with the biggest damage source: 'Survival: Damocles'), in cyan.

## Max HP has a price

Passion, Hystery and the nails cost max HP, and less HP is a real risk of dying. Such an option counts as helping
only if the share of holy damage it adds is at least twice the share of max HP it takes: "+65% holy, -30% HP" helps,
but "Not worth -30% HP" does not. And the advice never takes you past 30% max HP lost in all: one nail, never two
("Too much max HP lost (-50%)").

## Advice that stays put while you follow it

In shops, at the rune wall, at the page seller and at the gem handover, the advice is decided once, when you arrive.
After that it only ticks items off as you act. If it were worked out again every moment, it would change as soon as
you followed it: buy the starred item and the star would jump to the next one.

## The info panel

Once you have holy damage, the panel at the top shows what the helper sees:

- **Holy vs shots:** your holy damage per second next to your gun's.
- **The split:** how much of your holy damage each effect deals (Collapse, Laser, Fire...).
- **Held:** each rune you hold, with its share of your holy damage now and over the rest of the run. A floor rune
  shows "-" for the run, because it goes at the boss.
- **Wants:** the runes you don't have that would help most.

The heading always names your biggest holy source right now ("Holy Collapse"), so it can change within a stage.
With Holy Bullet or Holy Fervor as your permanent rune the heading becomes that plan while it is your biggest
source. Either way, with such a rune Wants lists the runes that grow its plan: Lightning, Burst, Echo and Shadow for Holy Bullet; Fire, Plague, Destroyer, Focus, Pierce
and Burst for Holy Fervor. Holy Fervor also shows how much of the time fervor is on.

Beside the build's name, up to three icons show what that build looks for, best first; a rune you already hold drops
off and the next moves up. Holy Bash: armor (its hit is 3 x your armor), Lightning, Echo, then Shadow. Holy Bullet:
Burst, Lightning, Echo, Shadow. Holy Collapse: max HP, Scar, Lightning, Fire. Holy Cleanse: Lightning, Echo, Shadow.
Holy Laser: Fire, Plague, Destroyer, Scar. Holy Fervor: Fire, Destroyer, Plague, Pierce. In a catacomb room the panel
steps aside, and the room's advice goes on a small plaque on the far left.

## What the helper doesn't see (known limits)

- **The boss fight** is not counted.
- **Runes that only make your gun stronger or faster** count only when they feed a holy effect (Holy Laser, fervor).
  Otherwise they show "Nothing for ..." even if they make you clear faster.
- **Staying alive** is not valued, except to break ties. So the gem handover may give armor away.
- **Lightning** assumes every bounce finds a fresh enemy while any are left in front of you, so it is probably
  rated too high.
- **The laser's reach** is assumed to be 30.
- **Holy Bash:** all of one trigger's hits are assumed to land on the same enemies.
- **Some fire and plague isn't counted:** the stacks from Echo and Shadow hits (1 tick each) and the Fire Gem's early
  burst. The stacks Lightning bounces leave (3 ticks each) are counted, so Lightning is worth more with Fire or
  Plague. Plague does not spread between enemies in the game, so there is nothing to count there.
- **The crowd and arrival figures** come from the 13 runs that reached stage 6. Each level has its own arrival rate
  and its own enemy toughness: Marseille sends many light enemies, Cluny fewer heavy ones. How crowded the screen
  is (how many enemies each effect reaches) is still one figure per stage, not per level.

## For developers

| Where | What |
|---|---|
| `tools/holy.py` | The holy damage calculator (`holy_dps`, `gain`), the crowd and arrival tables (`CROWD`, `LEVEL_RATE`, `ARRIVE_HP`). |
| `tools/advice.py` | Every decision on this page, with its numbers as named constants (`FAVOR_SHARE`, `REROLL_WORTH`, `GEM_CAP`...). |
| `docs/FORMULAS.md`, `docs/RUNES.md` | The game's formulas and each rune's behavior, as read from the game's code. |
| `python tools/run_report.py` | Every decision of your last run, with its options and numbers (`--crowd` for the measured fights). |

Update this page when an advice rule changes.
