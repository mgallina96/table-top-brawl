## Why

Maps (`maps/*.json`) are hand-written ASCII today: a 50x50 map like `warehouse.json` is hard to edit in a text editor
(counting columns, keeping rows the same length, remembering which glyphs the legend defines), and nothing tells the
author that a room can't be reached or that the map has no exit until a fight goes wrong. The editor already edits
every other kind of data (actions, creatures, fighters) with live lint and safe saves; maps belong there too.

## What Changes

- **Maps in the editor tree**: a "Maps" group beside Common actions / Creatures / Fighters, one node per map file read
  from a `--maps DIR` folder (default `maps/`, `R.MAPS_PATH`), subfolders included, through `R.map_catalog()` (shared
  with `add-map-picker`: whichever lands first adds it); a map's identity is its path; new maps go in the top-level
  folder.
- **Map form** (a new `#form-map` in the `#forms` ContentSwitcher):
  - a paintable grid drawn with `mapview.map_text()` through a `Viewport`, so a 50x50 map scrolls; cursor movement,
    paint the selected glyph on a cell (key or click), rectangle fill, rectangle outline and straight lines from an
    anchor, an eyedropper, and undo of the last strokes;
  - a glyph palette built from the legend (plus the implicit floor `.`);
  - legend editing: add, change (glyph, name, tags, blocks) and remove entries; changing a glyph rewrites its cells,
    removing a used one turns its cells to floor after confirmation;
  - map name and scene tags (`tags`);
  - resize (width, height): cells are added (as floor) or cropped on the right and bottom edges.
- **New map / duplicate map**: a dialog (name, width, height, walled or not) adds a map whose file
  `<maps>/<slug>.json` is written on save; Copy duplicates the open map under a new name and file.
- **Map lint** (`balance.lint_map()`, UI-free): errors are what `schema.Map` rejects (what `R.load_map()` refuses);
  warnings are no exit, floor regions that can't be reached from the largest one (path distance), unused legend entries,
  feature or scene tags no action asks for, and a name another map already uses. ctrl+s refuses while a changed map has
  errors.
- **Saving**: atomic, keeping each file's own formatting (indent, newline style, final newline, and the compact layout
  of `arena.json` or the expanded layout of `warehouse.json`); after a save the engine's map cache, the map pane's layout
  cache and the shipped feature tags are reset, so the next `load_map()` sees the new file.
- **Schema**: a map SHALL have at least one cell that doesn't block (today such a map loads and then breaks object and
  fighter placement).
- Not touched: fighter sheets' saved `position`s, `objects.json` and any `fight.settings` that names a map are left as
  they are (see design). Choosing the map at fight start is `add-map-picker`, not this change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `editor`: maps in the tree, the map form (painting, palette, legend, name and tags, resize), new and duplicate map,
  map lint blocking saves, map files saved in their own format with the engine's caches reset; the action form's
  feature-tag warning uses the maps the editor holds.
- `balance-analysis`: a map lint (`lint_map()`): errors from the schema, warnings from the map's shape.
- `data-validation`: a map needs at least one cell that doesn't block.

## Impact

- `editor.py`: `MapDoc` (a map file: `Source` + its data + an undo stack), `load_maps()`, a `MapPainter` widget (a
  `MapView` subclass), the map form, `NewMapScreen`, tree group, `select_map()`, `action_save()` / `blocking_errors()` /
  `action_quit_safely()` over maps too, `--maps DIR`.
- `mapview.py`: `map_text()` / `legend_text()` take the glyph rows (and legend names) in memory instead of reading the
  map file (`rows=`, `names=`); the fight screen keeps calling them as today.
- `resolve.py`: `map_catalog(folder)` (unless `add-map-picker` added it first), `grid_of(data, path)` (the cell dict `load_map()` builds, factored out so the editor and the lint can
  build a grid from unsaved data) and `forget_map(path)` (drops a path from `_GRIDS` / `_GRIDS_BY_ARG`).
- `balance.py`: `lint_map()`, `map_regions()`; `feature_tags()` reset after a map save.
- `schema.py`: the at-least-one-standable-cell check in `Map`.
- Tests: `tests/test_editor.py` (map form on `tmp_path` copies of `maps/`), `tests/test_balance.py` or a new
  `tests/test_map_lint.py`, `tests/test_schema.py`, `tests/test_data.py` (shipped maps lint without errors).
- Docs: `CLAUDE.md` (editor paragraph, `--maps`, lint, grid section).
- Interacts with `add-editor-create-delete` (both extend New / Copy dispatch by what is selected) and `add-map-picker`
  (new maps written here show up in its list); whichever lands second merges the dispatch.
