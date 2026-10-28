## Context

From a survey of the engine (main at 58c04fb): the map is static; a legend entry becomes `cell_kind()` (resolve.py
~958-984) with `name, tags, blocks, cost, cross, opaque, effects, hidden, spent_name, cover, tile, light`; per-cell rules
are `CellEffect`s on `enter` / `stay` / `shoved`. Cover (archived change add-cover) is the model for a new terrain
field: schema, `cell_kind`, the grid index (`_cell_index` ~1028), a resolve hook, the AI, a balance warning, the
editor, `terrain_mark`, narration.

- Push: `push()` (~2475-2513) steps straight away, stops before a blocking cell (shoved onto it) or a fighter.
- Damage: `_damage()` (~4609-4633); in `_resolve`, `_hit_moves()` (~4913: landing, drag, push) runs before `ev["damage"]
  = dmg` (~4934), so the target's final cell is known there. `apply_effect()` (~3972, damage ~4012-4015) applies a
  cell's effect damage. No damage reduction exists anywhere.
- Light: `light` / `light_color` are display only (schema comment ~751); `mapview.light_map()` (ui/mapview.py ~594-630)
  brightens cells a legend light sees within its radius (it also reads tile lights; no shipped tileset has any).
- Defense: `_defense_side()` (~4525-4540) adds cover via `shot_cover()`; the AI mirrors cover in `_engage()` and
  exposure (`COVER_SHARE`).

## Goals / Non-Goals

**Goals:** `slide`, `soft`, `dark` with engine rules, AI, lint, editor, drawing, narration; the four themed maps use
them.

**Non-Goals:** cheaper movement (fractional costs break the bucket search); hiding / ambush in the dark; levels and
falls (explored separately); `wall_slam` running a wall's `shoved` effects.

## Decisions

### Slide lives in `push()`

After `push()`'s own steps, while the target's cell is sliding and `slid < SLIDE_MAX` (3), try the next cell in the
same direction with the same stop rules; record `ev["slid"]` (the cells) for narration and the fight screen's motion.
The ai-hazard-shoves helper (`shove_cells()`) must share this stepping so the AI and the preview see the slide; this is
why this change lands after that one. `mapview.push_cells()` previews the slide.

### Lit cells in the engine

`lit_cells(grid) -> frozenset`: for each legend cell with `light` > 0 (and not spent/hidden in a way that hides the
light: follow `shown_entry`), every cell within Chebyshev radius `light` that `sees()` from the light's cell, plus the
light's own cell. Cached per map like the cover index. `mapview.light_map()` uses it for which cells are lit (keeping
its falloff for brightness) and dims unlit cells on a dark map by a fixed share; tile lights stay drawing-only.
`_defense_side()` adds `("in the dark", DARK_DEFENSE=2)` when the map is dark, the action is one `shot_cover` applies
to, and the defender's cell is not lit. The record gets `dark: true`. The AI: `_engage()` and exposure treat it as
cover of 2 (same formula, its own label "in the dark").

### Soft after the hit moves

In `_resolve`, after `_hit_target` and before `ev["damage"] = dmg`: if the action moved the target (landing, drag,
push/slide) or the hit added `prone`, and `position(target)` is soft, `dmg = max(0, dmg - soft)` and `ev["cushioned"]
= name`. In `apply_effect`, a `shoved` effect from a soft cell lowers its damage the same way. The minimum-1 rule of
`_damage()` stays for unsoftened hits. The AI's `_harm_damage` takes the landing cell (`shove_cells()`'s last cell) into
account for throw / push / drag actions and for actions with `prone` on hit.

### Narration

`summary()` / `beat`: "skids across the polished court", "lands on the mat, which takes the sting out", "hard to make
out in the dark" for a ranged miss helped by darkness (only when it mattered: the defense part decided the roll, as
cover does if it does). Names only, no numbers.

### Data

Rec Center Court: the floor `.` gets `slide: true` (benches, carts, stanchions stop slides). Iron Gym: the mat `m`
`soft: 2`, the ring ropes `soft: 1`. Club Nocturne and Old Attic: `dark: true`; check their lights leave both slots
and the centre partly lit and mirror-symmetric (the symmetry script in `.scratch/duels/` can be extended). Recheck
lint and a short AI-vs-AI smoke run per map.

## Risks / Trade-offs

- [Slides make shoves much stronger on the court] → cap 3, and the court has benches to stop on; watch play.
- [Darkness +2 is big for ranged builds] → it only affects 2+ cell actions on dark maps; tune the constant if needed.
- [Lighting as a rule depends on drawing data] → only legend lights count, never tilesets.
- [Snapshots and ratings move] → refreeze, rerun, record.

## Migration Plan

None: all fields default off.

## What changed in practice

- **Slide** lives in `push_way()` as one loop: once a push has covered its `n` cells and the target stands on a sliding
  cell, it keeps stepping while the cell reached slides, at most `SLIDE_MAX` (3) cells more, with the push's own stops.
  `PushWay` gained `slid` (how many of its cells were the slide). A push cut short (a fighter, a wall) never slides.
  `push()` puts `info["slid"]` and `info["slid_on"]` (the sliding cell the slide started from, for the narration); the
  record has `slid` (cells) and `slid_on`. A slide that ends against a wall-tagged cell records `against` and corners
  the target like a blocked push, even with nothing left of the push (the `against` step moved out of `if left:`).
- **AI and slides:** `shoved_near()` (the quick "a `shoved` cell within reach?" check before `push_harm()` and the
  shove-risk exposure) reaches `n + SLIDE_MAX` on a map with sliding cells, else a slide into the ropes from three
  cells away was never looked at.
- **Darkness:** `lit_cells(grid)` is cached per map without the trap state: a hidden entry can't have a light (schema)
  and a spent name keeps it, so the trap state never changes it. The gate cover and darkness share is `_shot()`
  (`shot_cover()` uses it now). `shot_dark()` and `dark_at()` give the AI the same +2 (`_engage()`, `exposure()`).
  `mapview.light_map()` keeps its own loop (it needs the falloff per light and reads tile lights for the drawing); which
  cells a legend light reaches is the same rule as `lit_cells()`, so it doesn't call it. The fight's map dims unlit cells
  (`UNLIT_SHARE` 0.35, `unlit_look()`), and the legend adds an "unlit (dark map)" sample.
- **Soft:** `_cushion()` runs after `_hit_target()` (so a knockdown's `prone` is known) and only when there is damage;
  `apply_effect()` lowers a `shoved` effect's damage by its own cell's `soft`, and at 0 there is no hurt and no nerve
  die. The AI's `soft_landing()` takes the whole `soft` off the expected damage for an action with `prone` on a hit
  (not weighted by the chance of the knockdown); `shove_cells_chosen()` now also runs on a map with soft cells only, and
  picks the landing or the drag's end with the least soft ground under an enemy.
- **Lint:** the spec's "soft on a blocking cell that has no `shoved` effect and isn't next to a crossable cell" became
  "soft on a blocking cell with no `shoved` effect": nobody ever stands on a blocking cell, crossable neighbours or
  not, so the soft only ever applies to its `shoved` effect.
- **Schema:** a hidden entry can have neither `slide` nor `soft` ("a hidden entry must look like floor (no slide or
  soft)"), as with cover; the editor refuses both ways round.
- **Editor:** the `dark` tick sits on the map form's width/height line (a line of its own pushed the legend panel out
  of the 80x24 layout); "ground" (hard, soft 1, soft 2) shares the cover line and "slide" the blocks/hidden line.
- **Legend and marks:** `terrain_mark()` says "slides" and "soft N"; the legend lists the floor `.` when it slides or is
  soft (the court's floor), since a plain floor is otherwise left out.
- `_cell_index()` went over the complexity bound with the new indexes and is split into `_effect_index()` and
  `_ground_index()`.
- **Data:** Rec Center Court's floor `.` slides (the wet patches don't); Iron Gym's canvas is soft 2 and its ring ropes
  soft 1 (their `shoved` effect deals no damage, so today the ropes' soft changes nothing; kept as the design says);
  Club Nocturne and Old Attic are dark. Their lit cells are mirror-symmetric (Club Nocturne, left-right) and
  rotation-symmetric (Old Attic), as their duels are (`.scratch/duels/symmetry.py`: all four duels still pass): Club
  Nocturne lights 184 of 316 standable cells (the dance floor and the bar end; both slots, on the side walls, unlit),
  Old Attic 88 of 196 (the middle between the beams and the dormer windows' corners; both slots lit). The four maps lint
  clean.
- **AI snapshots:** `tests/test_frozen_ai.py` passes unchanged (its cases are on maps with none of the three fields),
  so nothing was refrozen.
- **Ratings** (`uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30`, on the arena),
  identical to before: Marie-Claire Girardot 3.8, Pete Rammer 8.7, Hatsumi Masane 5.2, Luz Avalos 5.9, Britney Rogers
  4.8, Julia Hartman 5.5, Zoie Ross 5.5, Aida Grassi 4.9, Irina Prikhodko 3.6, Zoya Mitchell 6.8, Aria Calder 5.0,
  Lola Corredor 4.8, Daisy Murray 4.9, wolf 6.2, cyclops 11.5.
- **In play** (the fight screen's AI on both sides, 3 seeds, each pair played both ways round, up to 60 rounds): Aida
  Grassi vs Zoie Ross: Rec Center Court red 2 / blue 4, Iron Gym red 5 / blue 1, Club Nocturne red 4 / blue 2 (4
  throws met "in the dark"), Old Attic red 4 / blue 2 (6 "in the dark"); Pete Rammer vs Zoya Mitchell: the court red 4 /
  blue 2, the gym red 4 / blue 2. Both sides and both fighters won on every map. No slide and no cushioned landing came
  up in those duels: these pairs seldom shove or throw.
