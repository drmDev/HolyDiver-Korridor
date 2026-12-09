# Iron Overlay Style Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** every overlay graphic (plaques, banners, chips, badges, warnings, secret marks, rune ring) matches the info panel's blackened iron.

**Architecture:** big plates reuse the panel's 9-sliced `panel_frame` image (`panel_art.draw_plate`, cached in `Images`);
small marks use one canvas helper that draws a flat cut-corner iron plate. Shape tuples emitted by feature modules
stay the same except the warning triangle and secret diamond colours.

**Tech Stack:** Python 3, tkinter canvas, Pillow.

**Spec:** `docs/superpowers/specs/2026-12-08-iron-overlay-style-design.md`

## Global Constraints

- English only; LF line endings (use Edit, never scripted CRLF writes).
- No new modules (else `make_release.py` TOOLS whitelist); no new dependencies.
- Hard alpha only (the overlay window uses a colour key, `KEY = '#010101'`): never draw that colour.
- Good/bad colour stays visible: the accent is the theme tone (`TONE`) of the shape's colour.

## Review Focus

- A plaque whose text changes every frame (speed popup) must not regenerate images every frame: plates cached by size, cache grows to 48 before clearing.
- Very small plaques (gate "Either", 13px text) still get a readable plate: `plate_k` floors at 0.5.
- `label_box` must equal the drawn plate box, or declutter overlaps labels: one function computes both.
- Plate image failure (Pillow error) falls back to the flat iron helper, logged once.
- Warning "!" never gets plated: emitted as `textp`, not `text`.

---

### Task 1: Iron geometry and palette in overlay.py

**Files:** Modify `tools/overlay.py`; Test `tests/test_overlay.py` (new class `IronStyle`).

**Interfaces — Produces:**
- `IRON_FACE='#1e1714'`, `IRON_HI='#544c46'`, `IRON_LO='#24201e'` (panel band colours).
- `octagon(x0, y0, x1, y1, c) -> list[float]`: 8-point cut-corner outline, clockwise from top-left.
- `plate_k(h) -> float`: `min(1.5, max(0.5, h / 48))`, the panel_art scale for a plate `h` px tall.
- `Overlay.iron(x0, y0, x1, y1, accent, cut=None)`: canvas flat iron: ink shadow (+2,+3), black rim octagon (width 4),
  band light top-left / dark bottom-right, face octagon inset 3 px in `IRON_FACE`, accent hairline inset 4 px width 1.
  `cut` defaults to `min(8, (y1-y0)/4)`.

- [ ] Step 1: tests `test_octagon_has_cut_corners` (`octagon(0,0,100,40,8)` == `[8,0,92,0,100,8,100,32,92,40,8,40,0,32,0,8]`), `test_plate_k_is_clamped` (`plate_k(10)==0.5`, `plate_k(48)==1.0`, `plate_k(500)==1.5`).
- [ ] Step 2: run `python -m unittest tests.test_overlay.IronStyle` → fails (names missing).
- [ ] Step 3: add constants, `octagon`, `plate_k`, `Overlay.iron`. Delete `spiked` and the horn/chevron code only in Task 2.
- [ ] Step 4: test passes.

### Task 2: Big plates are the panel's iron

**Files:** Modify `tools/overlay.py` (`frame`, `label_box`, `label`, `plaque`, `plate`), `tools/panel_art.py` (`Images.plate` cache limit 12 → 48).

**Interfaces — Consumes:** Task 1. `Images.plate(w, h, k, None)`.

- `frame(x0, y0, x1, y1, accent)`: `self.plate(x0, y0, x1, y1, plate_k(y1-y0))`, then the accent hairline: canvas
  `octagon` inset `6*k+1` px with cut `max(2, 6*k)`, width `max(1, round(k))`. On an exception: `self.iron(...)`,
  logged once (`_bad_plate`). `spiked`, horns, chevrons and `P_BRONZE`/`P_EMBER` uses in frames go.
- Padding: label `pad = 12 + size * 0.4`; plaque `pad = 18 + size * 0.4` (no room for points). `label_box` and `label` share the pad.
- Plaque kicker rule keeps its diamond stud in `P_EMBER_DIM`/accent.
- Update the module docstring and the "house style" comment: iron, not hell banner.

- [ ] Step 1: test `test_label_box_has_no_point_room`: with a stub overlay whose `measure` returns 100 and linespace 20, `label_box(500, 100, 'Hello', 20)` width == 100 + 2*(12+8). (Build `Overlay.__new__` and set `measure`/`font` stubs.)
- [ ] Step 2: fails; Step 3: implement; Step 4: passes, full suite passes.
- [ ] Step 5: visual check script in the scratchpad: a Tk window drawing one of each shape kind, `ImageGrab` it, look at the PNG.
- [ ] Step 6: commit "Overlay plaques and banners in the panel's iron".

### Task 3: Small marks in iron

**Files:** Modify `tools/overlay.py` (`chip`, `badge`), `tools/esp_level.py` (`warning_sign`), `tools/esp_secrets.py` (diamond, lock body), `tools/esp_shop.py` (sigil ring); Test `tests/test_overlay.py` (`badges_of`, warning test).

- `chip`: `self.iron(box, col)` instead of the square rectangles; text in `col`.
- `badge`: `iron` octagon box of radius r+3 around the point, accent rim width 2, mark in the accent (font as now).
- `warning_sign(cx, cy, r, col)`: `('poly', pts, IRON_FACE, col, 3, '')` and `('textp', cx, cy + r*0.2, '!', col, max(9, int(r*1.1)), 'numeral', 'center')`.
- Secret diamond: `('poly', diamond, IRON_FACE, col, 2, '')`; lock body `('poly', ..., IRON_FACE, col, 2, '')`.
- Sigil ring: `P_BRONZE` rings → `IRON_HI` / `IRON_LO`; studs: ink diamond then gold diamond outlined `IRON_LO`.

- [ ] Step 1: update `badges_of(shapes, col)` to `s[0]=='poly' and s[2]==O.IRON_FACE and s[3]==col`; warning test asserts a `textp` '!'.
- [ ] Step 2: run → fails on the old look; Step 3: implement; Step 4: full suite passes.
- [ ] Step 5: rerun the visual script, check the PNG.
- [ ] Step 6: add the WATCH.md Open line (iron style reads over gameplay, every mark); commit "Small overlay marks in iron".
