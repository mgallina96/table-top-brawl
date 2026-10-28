## Context

From a survey of main after map-levels-core (src/fights/ui/editor/maps.py unless noted):
- `paint_grid` (~132) builds the grid with `levels: []` (ground only); `MapPainter` (~190) draws `map_text(...,
  rows=self.data["rows"])` and paints through `MapDoc.paint` (docs.py ~465, `paint_rows` on `data["rows"]`).
- Undo: `MapDoc.state()` (docs.py ~431) snapshots `(rows, legend)` only; `dark` isn't in it either (an existing gap).
- `rename_glyph` (~1168), `remove_legend` (~1205), `_resize_map` (~1257) touch `rows` only: they would break a leveled
  map.
- The compact writer `map_json_compact` (docs.py ~334) special-cases `rows` and `legend`; `levels` would be written on
  one line.
- Legend panel (`LegendPanel` ~350-523): 7 lines, `#palette-box` 44 wide; `test_every_legend_field_is_visible` holds
  it to 80×24, so a new field can't add a line; the pattern for a field is constant, widget, `load_picks`,
  `_legend_<field>` via `_set_legend_key`, `_legend_edit` table, `terrain_words`, the test's widget list.
- Schema rules: `open` excludes up / blocks / cost / effects / hidden / cover / slide / soft; no open air on the ground;
  no `up` on the top level or under a blocking or open cell.
- Scenario placer (scenarios.py ~159-270, `refresh_placer` ~1122) uses `paint_grid` (ground only); `cell_of` /
  `zone_of` (docs.py ~541) accept 2 / 4 numbers only, so upstairs entries look unplaced; writes at `scenario_pick`
  (~1724) and `apply_zone` (~1780).
- Coupling: `EditorApp` 14 (≤ 15), `MapForm` 13, `ScenarioForm` 18 (≤ 20): new code goes in a `LevelBar` widget in
  maps.py and in `ScenarioPlacer` / module helpers.
- map-levels-screen provides the band viewport, `MapView.level`, `<` / `>` and the see-through helper (reused as the
  onion skin): this change lands after it.

## Goals / Non-Goals

**Goals:** levels painted, added, renamed, removed, reordered; whole-map edits on every level; undo; compact writer;
the legend's open / up; the placer per level.

**Non-Goals:** a 3-D preview; per-level legends (the legend is shared); validating stair reachability beyond the lint.

## Decisions

### The level bar

`LevelBar` (a Horizontal of compact buttons: one per level, then `+`, then `level…`) above the painter, between
`#map-status` and `#map-body` (one line). Selecting a level sets the painter's `level` (the band from
map-levels-screen) and makes `MapDoc.paint` write `levels[z-1]["rows"]` for z > 0. `level…` opens an `AskScreen`:
name, move up / down, remove. Adding a level appends `{name: "Level N", rows: [open × w] × h}`, creating the open-air
legend entry when missing (first free printable glyph, name "open air", `open: true`, a tile if the tileset has one).

### Whole-map edits and undo

`rename_glyph`, `remove_legend` (its replacement glyph), `_resize_map` loop over the ground rows and every level's rows
(a removed open-air entry is replaced by open air's replacement only above the ground). `MapDoc.state()` includes
`levels`, `ground_name` and `dark`.

### Compact writer

`map_json_compact` writes `levels` as a list of objects, each `name` on its line and `rows` one per line, matching how
`rows` are written, so a compact leveled map round-trips byte for byte.

### Legend panel: one Select on an existing line

A "between levels" `Select` (none / open air / stair up) on the `more…` / remove line (it has spare width); refusals as
the schema's, by `notify`; `terrain_words` mentions it; the visible-fields test lists it.

### Placer

`ScenarioPlacer` gets `level` and the band; `cell_of` / `zone_of` accept 3 / 5 numbers through `R.to_cell` /
`R.zone_to_cells` with the leveled grid; writes go through `R.from_cell` / `R.zone_from_cells`. `refresh_placer` builds
the full leveled grid instead of `paint_grid`'s ground-only one.

## Risks / Trade-offs

- [80×24 budget] → the level bar takes one line from the painter's height, not the palette box; check the layout test
  and the 80×24 shot.
- [Shared legend means open air is in the palette of the ground level] → the painter warns on a stroke of open air on
  the ground level (it still paints, as any edit), and the lint's error blocks the save until it's fixed.

## Migration Plan

None.

## What changed in practice

- The level bar sits in a column with the painter (`#paint-col`: the bar, then `#painter`) inside `#map-body`, so its
  line comes from the painter's height only, never from the palette box (the 80x24 layout test holds as it was).
- `level…` is one `AskScreen`: the name and, above the ground, a "this level" choice (stays, up, down, removed); a
  removal then asks through a `ConfirmScreen`. The ground's dialog has the name only.
- A removed legend entry's cells become floor `.` on every level (the design's "open air's replacement" read as the
  same floor everywhere); a resize grows every level with floor `.` and counts what a crop loses as cells that aren't
  floor (or open air, above the ground).
- The "between levels" choice also refuses open air whose glyph has cells on the ground level, as the map file does,
  besides the attributes the design lists and a stair on the top level.
- `cell_of()` / `zone_of()` without a grid return the cell or zone as written (with its level: `(x, y, z)`), which the
  entry list and the summary say as the file writes it; with the placer's grid they return engine cells.
- An undo of the `dark` tick now also puts the tick back (`after_map_edit()` sets it from the data).
- The scenario form sets the cursor on its first entry after the placer has the map's grid, so an entry upstairs opens
  on its level.
