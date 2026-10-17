## Context

- **The drawing order** after `map-look`: `map_text()` composes each cell as tile → texture → overlay → selection →
  content, and the overlay hook (`overlay=`, cell → style) is empty.
- **The engine:** `reachable()` returns `{cell: cost}`, and `sees()` and costs come from `add-grid-terrain`.
- **The AI:** `exposure()` computes which enemies threaten a cell (reach by `threat()`, ranged actions, and fixed
  creatures by their reach).
- **The fight screen:** destinations (`dest`), away and landing cells are already drawn as backgrounds. Keys are
  declared in `KEY_GROUPS`, and `TestKeys` checks them.

## Goals / Non-Goals

**Goals:**
- What the details pane says about a move, drawn on the map.
- Threat and sight at a glance, toggled.
- Cheap enough to redraw on every cursor move.

**Non-Goals:**
- Animation (`map-motion`).
- Fog of war that hides fighters.
- Overlays in the editor's painter (it has no fighters).

## Decisions

### 1. Paths

`reachable(c, ..., paths=True)` returns `({cell: cost}, {cell: previous})` from the same cheapest-first search, with
ties broken by the existing order so the reachable set and costs don't change. `path_to(prev, cell)` walks back.

- **Free moves:** the actor's start cell is excluded and the destination is drawn as today.
- **Dashes and disengages:** `move_cells()` passes `paths` through.
- **Drags:** they mark their path from `drag_paths()` the same way.

The path is drawn as `∙ ` in a muted foreground, only on cells whose content layer is empty.

### 2. Lines and arrows

- **Lines:** with an action highlighted that needs a line (a throw, or a ranged opponent action at distance 2+), the
  Bresenham line from the actor's cell after the move to the target's is marked `∙` in the line colour. It stops at
  the first opaque cell when sight is blocked, and the details already say "can't see".
- **Arrows:** with a push action highlighted, the defender's far cell, in the snapped direction (`snap()`), shows an
  arrow from `ARROWS` (the off-screen arrows' set), or the push's end cell when free.

### 3. Threat

`threat_cells(actor, chars, grid, sides) -> {cell: count}` covers every enemy of the actor who can act:

- **Melee:** their `reachable()` cells, plus the 8 neighbours of each, for melee.
- **Ranged:** for each ranged action they can use (a range listing apart, or a held ranged object), the cells within
  its reach that they `sees()` from their current cell.
- **Fixed creatures:** they use their own cell instead of `reachable()`.

`exposure()` and `threat_cells()` share `enemy_reach(enemy, ...)` (moved into `ai.py`), so the tint matches what the
AI weighs.

The tint is a background mix: `THREAT_BG` at 25% for one enemy, 45% for two or more, mixed with the composed tile
background by `_mix()`. It is computed once per (turn, situation key) and cached on the app; a move or a new turn
invalidates it.

### 4. Sight

`seen_cells(actor, grid)` is the set of cells `sees()` from the actor's cell (the cell and its neighbours always
included), cached per actor cell. Unseen cells have fg and bg darkened by `DIM_SHARE` (60%) through `_mix()`. Fighters
and objects on unseen cells keep their glyph, also dimmed: everyone stays known.

### 5. Light

A tile or legend entry may have `light: R` (an integer, 1-8) and `light_color`. Each light-emitting cell brightens the
bg of the cells it sees within R by `(1 - d / (R + 1)) × LIGHT_SHARE`. With several lights the brightest wins. Lights
are computed once per map and cached, so they don't depend on fighters. They are drawn under the overlays and over the
tile.

### 6. Fighters' state

- **Fading:** the label's fg is `_mix(side colour, grey, 1 - hp_share)`, clamped to at most 70% grey, so the side
  stays recognisable. Down and unconscious fighters keep today's dim.
- **Condition markers:** a background marker when no selection layer is on the cell: bleeding `#4a1414`, pinned or
  locked `#3a1f4a`. One marker per cell: pinned beats bleeding.

### 7. Keys and the sub-title

- **`O`** (`overlay_cycle`, Map group, `show=False`) cycles `FightApp.overlays` through `()` → `("threat",)` →
  `("sight",)` → `("threat", "sight")`.
  - The sub-title adds "threat", "sight" or both.
  - The legend adds "threat" / "unseen" sample items while they are on.
  - The setting isn't saved.
  - Without terrain sight (a map with no opaque cell except walls), sight still works: walls block sight.
- **`R`** (`rulers`, Map group, `show=False`) toggles rulers.
  - The top ruler shows x mod 10 for each cell (2 characters), with every fifth emphasised.
  - The left ruler shows y right-aligned in 2 columns.
  - `window_size()`'s budget subtracts them only while on, and `cell_at()` accounts for them.

`TestKeys`' footer set doesn't change.

### 8. Cost

All overlays are computed per refresh for the window's cells only. The threat and light caches keep a redraw on cursor
moves at a dictionary lookup per cell. A bench task measures a 50×50 window redraw with both overlays on (target: under
20 ms).

## Risks / Trade-offs

- **Visual noise:** with tiles, selection, threat, sight, light and markers, a cell can carry a lot. The order is fixed
  (selection wins), mixes are kept subtle, and the overlays are off by default.
- **Threat honesty:** the tint shows reach, not intent. That's the right level for a player, and it matches the AI's
  own notion of exposure.
- **Rulers and small terminals:** rulers only show when the pane has room, so the small window size is unchanged.

## Open Questions

None.

## Implementation notes

- **Task 0.1:** `map-look` is merged and archived (`openspec/changes/archive/2026-10-17-map-look`); the branch starts
  from main after it. The overlay hook it left (`map_text(..., overlay=)`, cell -> style) is kept as is for a plain
  style, and also takes a `mapview.Look(tint, share, dim)`, which the design's mixes need (a style can't say "mix 25%
  into whatever the tile's background is"). A cell is composed: tile, texture, light, overlay, condition marker,
  selection, content. Overlays are off by default, so `tests/frozen_arena_map.json` passes untouched.
- **Paths (Decision 1):** `_search()` already kept parents for `move_path()` (terrain's way taken), so
  `reachable(..., paths=True)` returns them from the same search, and `move_path()` now walks them with `path_to()`.
  The test checks the same cells, costs and order with and without `paths`, on the arena (breadth-first) and on the
  bar (the bucket queue), and that each path's cost is the cell's.
- **Lines (Decision 2):** a line is drawn for any opponent action used from 2+ cells that isn't a movement action, a
  drag or a closing action: exactly the actions the engine checks sight for. `R.sees()` is clear when either of two
  Bresenham lines is, so the drawn line is a clear one of the two (`R.line_cells()`, the cells `_line_clear()` walks);
  when neither is, the one from the actor, stopping before its first opaque cell. On the bar a table is opaque (it
  blocks and has no `opaque: false`), so a throw over one is refused and its line stops there.
- **Arrows (Decision 2):** the arrow goes on every cell the push would cover (`push_cells()`, `R.push()`'s rule without
  moving anyone), so a shove of 1 marks the cell beyond the defender; when nothing can move them, on the cell beyond
  them (the wall they would hit). None on a fixed target.
- **Threat (Decision 3):** `threat_cells()` lives in `ai.py`, next to `enemy_reach()` (speed + 1, 0 when
  `R.move_block()`; what `foe_rows()` used inline, so `exposure()` is unchanged and `tests/frozen_ai.json` passes
  untouched). An enemy with `enemy_reach()` 0 threatens the ring round their own cell (fixed, clinched, pinned, down,
  prone: the AI's rule). The ranged term follows the AI too: since `add-grid-terrain` the AI's notion of a ranged
  threat is `shot_threat()` (a ranged weapon in hand, a fixed shooter via `fixed_shot()`) within `THROW_RANGE`, so a
  thrown bottle or a taunt from afar doesn't tint. Only cells one can stand on are tinted, and an enemy's own cell is
  not theirs. The cache key is the map, the actor, the sides and every placed fighter's cell, can-act, move block and
  speed.
- **No leak:** a hidden cell is floor for movement and sight by the schema, so threat, sight and paths are the same
  with or without an unrevealed plate; the path's tie-break already uses only known effects. Lights go through
  `R.shown_entry()` and the schema refuses a light on a hidden entry. `test_no_trace_before_it_is_revealed` and
  `TestOverlays.test_no_trace_of_a_hidden_plate_with_the_overlays_on` draw the bar with every overlay, a path across
  the plate and the legend items, against the bar without a plate.
- **Light (Decision 5):** the bar's fireplace has `light: 4` and `light_color: #ffb347`. A light brightens a tile's
  background, so with `ascii` (no backgrounds) nothing is lit. Schema: `light` 1-8, `light_color` `#rrggbb`, both on
  `LegendEntry` and `Tile`; `light_color` without `light` and a light on a hidden entry are errors, which
  `balance.lint_map()` reports through the schema (no new warning was needed).
- **Markers (Decision 6):** the marker is composed after the overlay, so a pinned fighter on an unseen cell keeps a
  clear marker.
- **Path colour (Decision 1):** a muted path mark was indistinguishable from the dark floor's dot variants in the
  screenshots; `PATH_MARK` is a bold light grey `∙ `.
- **Rulers (Decision 7):** "shown only when the pane has room" is `ruler_room()`: the big map, or a pane window
  larger than the smallest of `WINDOWS`; with no room `R` still toggles the setting and says so. With rulers the
  window is one cell narrower and one row shorter, `view.ruler` = (2, 1) and `cell_at()` subtracts it after `pad`.
- **Bench (task 3.2):** the whole 50x50 warehouse with 24 fighters, dark tiles, threat and sight on, redraws in
  11.2 ms with the caches warm (6.2 ms with no overlay; 28 ms the first draw for an actor's cell, while the sight
  cache fills); a 24x16 pane window 1.5 ms; `threat_cells()` 0.5 ms. `test_the_cost_of_a_redraw_with_both_overlays`
  bounds it against the plain drawing (CI machines vary).
- **Screenshots** (`docs/screenshots/map-overlays/`, dark): `bar_path_dark.svg`, `bar_throw_dark.svg`,
  `bar_shove_dark.svg`, `bar_threat_dark.svg`, `warehouse_sight_dark.svg`, `bar_fireplace_light_dark.svg` (with a
  hurt fighter's faded label), `warehouse_rulers_threat_dark.svg`.
