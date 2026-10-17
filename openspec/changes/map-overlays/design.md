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
