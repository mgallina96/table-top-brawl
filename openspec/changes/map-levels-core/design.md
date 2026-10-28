## Context

A survey of main (58c04fb) found no position type: a cell is a bare `(x, y)` tuple in memory and `[x, y]` on disk,
read mostly by index (`p[0]`, `p[1]`). `R.position()` (resolve.py ~1241) is the one reader (78 calls in resolve, 42
in the AI, ~50 elsewhere, 208 in tests); writers are `place` / `move_to` plus about a dozen direct
`st(c)["position"] = ...` writes (resolve `set_range`, `ghost`, `_drag`, `bury`; ai `at()` / `placed()`; balance
setup; fight.py placement; the editor's scenario placer). About 110 resolve functions take or return cells; distance
is Chebyshev (`cell_dist`, plus 6 inlined copies); neighbours come from `DIRECTIONS` / `_STEPS` / `_RING`. Caches are
keyed by cells or cell pairs (`_SIGHT`, `_COVER`, `_PATHS`, `_FEATURES`, `TRAPS` `(x, y, i)`). Saved forms with cells:
`fight.state` (positions, `died_at`, ground objects, spent and revealed traps), `fight.settings` zones, scenario
files, the outcome JSON. Tests hold about 2,400 two-element cell literals.

The survey's warnings: a third coordinate would be silently cut off wherever cells are read by index (fighters on
different floors would look adjacent, a trap spent upstairs would count downstairs), and mixing `(x, y)` and
`(x, y, z)` keys would make dictionary lookups miss silently.

Decisions taken with the user: levels as real floors (not heights), stairs as links, fixed fall rules (1d6 per level,
prone unless an AGI check that gets harder with height), a high-ground bonus (map-levels-ranged), separate changes.

## Goals / Non-Goals

**Goals:** levels in the map file; positions on a level in every saved and CLI form; stairs in movement and paths;
falls; every rule kept within a level; AI and narration aware; zero change for single-level maps and their tests.

**Non-Goals:** drawing levels (map-levels-screen); sight, ranged attacks and the high-ground bonus across levels
(map-levels-ranged); editing levels (map-levels-editor); jumping down on purpose; ring-outs; per-cell heights inside a
level.

## Decisions

### In memory, levels are stacked bands of one 2-D grid

The engine keeps 2-D cells. A map with levels is built (`grid_of`) as one tall grid: the ground level's rows, then a
separator row, then level 1's rows, and so on. Level `z`'s row `y` is internal row `y + z × (h + 1)`, where `h` is
the map's height; the separator rows are blocking, opaque, never drawn and never standable. Consequences:
- Every 2-D rule works unchanged and stays within a level for free: no neighbour, push, drag, slide, flood fill or
  line of sight crosses a separator, and fighters on two levels are always far apart (so "apart" range, no melee, no
  flanking, no zone of control across levels).
- Caches keep their 2-D keys; there are never mixed key lengths.
- A map without levels is exactly today's grid: the conversion is the identity, so existing data, saves and the
  2,400 test literals don't change.
- `grid["h"]` stays the height of one level; `grid["levels"]` is the count and `grid["level_names"]` their names;
  `start_cell` and anything that uses the height use the ground level.

The conversion between disk / CLI cells (`[x, y]` or `[x, y, z]`) and internal cells lives in two functions,
`R.to_cell(xyz, grid)` and `R.from_cell(cell, grid)`, used only at the boundaries: loading and saving `fight.state`
and `fight.settings` zones, scenario `at` / `zone` / objective zones and wave cells, the CLI's parse and print
(`parse_cell` / `fmt_cell`), and the outcome JSON's cell fields (written through `from_cell` in one place where the
event is finalised). `from_cell` gives `[x, y]` on the ground level and `[x, y, z]` above it.

Alternative: true `(x, y, z)` cells everywhere. Rejected: it touches ~110 engine functions and ~2,400 test literals,
and every missed index read is a silent bug.

### Open air and links

`LegendEntry.open: bool` (nothing to stand on; never on the ground level, lint) and `LegendEntry.up: bool` (links to
the cell directly above, same x and y, which must be standable: lint). In the grid, `open_cells` and `links` (internal
cell → internal cell, both directions) are indexed with the others. Walking never enters open air (`blocking` for
movement purposes: a cell that is open is not standable; placement refuses it). The searches (`_bfs`,
`_cheapest_first`, `_straightest_way`, `path_steps`, `reachable`, `move_path`, `then_cells`) add `links[cell]` to the
neighbour steps, costing the destination cell's cost; corner-cutting rules don't apply to a link. `move_path` and the
narration describe a link step as going up or down the stairs (the entry's name).

### Falls

A forced movement (push and its slide, drag, a throw's landing, a closing step if one could) whose final cell is open
air calls `fall(c, cell)`: go down level by level at the same x, y to the first standable cell; if a fighter or a
blocking cell is there, the nearest free standable cell on that level (as `place_pool` picks spots). Damage: 1d6 per
level fallen (`FALL_DIE`), lowered by soft ground; prone unless d10 + AGI ≥ 8 + 2 × (levels − 1) (`FALL_DC`,
`FALL_DC_STEP`; the cell-effect check semantics). Record `ev["fell"] = {from, to, levels, damage, prone}` (cells
through `from_cell`), and narrate "goes over the railing and crashes down to the bar floor" (names, no numbers). A
fall can knock a fighter down or kill them like any damage. If a push passes over open air without ending there (it
can't: open air stops nothing, so a push across open air ends on the first open cell), the first open cell entered
ends the movement and starts the fall.

### Same-level rules, ranged actions

Ranged actions across levels: the separator rows block sight, so `sight_problem` refuses them ("can't see X") with no
new code; map-levels-ranged replaces this with real cross-level sight and the high-ground bonus.

### The AI

Nothing new for movement and paths (links are in the searches; distance between levels comes from `path_steps`, not
Chebyshev, where it matters: goals and progress already use paths). Exposure and threat use Chebyshev on internal
cells, which puts other levels far away: correct while ranged actions can't cross levels. ai-hazard-shoves'
`shove_cells()` returns the open cell, and the hazard part values a fall as its expected damage and prone chance.

### Saved forms

- `fight.state`: positions, `died_at`, ground objects' `at` via `from_cell`; trap state `spent` becomes
  `[x, y, z, i]` only on maps with levels, `[x, y, i]` otherwise (unchanged); `revealed` `[x, y(, z)]`.
- Schema: `Position` accepts 2 or 3 integers (z ≥ 0); `Zone` accepts 4 or 5 (the 5th is the level). Validation that
  z < the map's level count happens where the map is known (scenario lint, placement).

### Narration

`place_of` / `positions_prose` / `describe_move` add the level name when the map has levels ("on the mezzanine, by
the railing"); flood fills (features) work per level for free.

## Risks / Trade-offs

- [Code that uses `grid["h"]` or iterates rows as the whole map] → audit `grid["h"]` users and `rows` loops; the
  separator rows must never be offered (placement, auto-placement, `place_pool`, `spots`). A test walks every
  standable-cell helper on a two-level map and asserts no separator cell appears.
- [Something prints internal cells] → the outcome JSON and CLI go through `from_cell`; a test runs the CLI on a
  two-level map and checks every cell field in the outcome has a level when above the ground.
- [UI before map-levels-screen] → the fight screen draws the tall grid as is (levels one below the other); usable for
  testing, replaced by map-levels-screen.
- [Overlap with pending changes] → land after ai-hazard-shoves and terrain-slide-dark-soft; if bounded-path-fields
  lands first, its searches gain the links the same way.

## Migration Plan

None: single-level maps and every existing file read and write exactly as before.
