# One iron style for every overlay graphic

## Why
The info panel (blackened iron, cut corners, bevelled band, rivets, Pirata One / Cinzel) is the look the user likes.
Every other overlay graphic still uses the older "hell banner" look (crimson-ember rim, pointed ends, horns, chevrons)
or a third neon look (white-rimmed hexagon badges, white "!" triangle). They should all read as one UI.

## Goals / non-goals
- Goal: every graphic the overlay draws matches the panel: plaques (top centre, second row, far left), big text
  banners (LOW HP, gate words, shelf why), rune-wall chips, badges, hazard warnings, secret marks, the rune sigil ring.
- Non-goal: changing what any feature says or where it puts it. The advice and the feature modules stay as they are.
- Anti-goal: marks that read worse over gameplay than today. Good/bad colour must still show at a glance.

## Approaches
- A. Real iron image (panel_frame 9-slice) for everything: exact match, but many images for chips and tiny marks whose
  texture cannot be seen.
- B. Iron drawn with flat canvas polygons for everything: cheap, but big plaques look flatter than the panel.
- **C. Mix (picked by the user):** big plates use the real panel_frame image; small marks use flat canvas iron.

## Design
- **Big plates** (`plaque`, plated `text`/`textl`): `Overlay.frame()` stops drawing the spiked banner and draws the
  panel's iron plate: `panel_art` 9-slices `panel_frame` to the plaque size (cached by size, like `Images.plate`). On
  top, a thin inner line in the accent colour (theme tone of the headline / label colour) replaces the ember chevrons.
  Plaque padding loses the room the pointed ends needed. `label_box` keeps returning the real drawn box (declutter).
- **Small iron** (canvas, no image): one helper draws a cut-corner plate: hard ink shadow, black rim, grey bevel band
  (light top-left, dark bottom-right, the panel's band colours), dark iron face, accent hairline. Used by `chip`.
- **Badges** become an iron octagon (the panel's cut-corner shape) with an accent rim and the mark in the accent
  colour, replacing the white-rimmed neon hexagon.
- **Hazard warning** (`warning_sign`) and **secret marks**: an iron-faced triangle / diamond with a black rim and the
  accent colour as rim and mark, no white.
- **Rune sigil ring** (`esp_shop`): iron and gold instead of bronze; studs as small iron diamonds with gold.
- **Small text** (unplated): unchanged (hard shadow), set in the theme tone.
- **Palette:** the crimson/ember plate colours retire from frames; `P_*` text colours stay. Fonts: Pirata One headlines,
  Cinzel numbers, the serif for body, as on the panel.
- **Shape tuples stay the same** so feature modules and their tests do not change, except where a test checks the old
  look (white rim, spiked outline).

## Left to the builder
Exact bevel colours, hairline widths and cache limits; whether `badge`/`warning` become new shape kinds or stay
`poly` based. A WATCH.md line: confirm in a run that every mark reads over gameplay.
