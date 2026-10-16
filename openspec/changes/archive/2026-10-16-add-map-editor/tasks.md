## 1. Engine and schema (UI-free)

- [x] 1.0 Map catalog: if `R.map_catalog` already exists (from `add-map-picker`), reuse it; else add it with tests in
  `tests/test_grid.py`: `map_catalog(folder)` lists every `.json` under the folder, subfolders included, in
  `R.data_files()` order (hidden files and folders skipped), one `{path, grid, error}` per file, a broken file caught
  (`grid` None, `error` the message), never raised

- [x] 1.1 `schema.Map`: reject a map with no cell that doesn't block ("the map has no cell to stand on"; `.` counts as
  floor unless the legend makes it block); add the case to `tests/test_schema.py`
- [x] 1.2 `resolve.py`: factor `grid_of(data, path=None)` out of `load_map()` (same dict, no validation, no cache);
  `load_map()` calls it; add `forget_map(path)` dropping the resolved path from `_GRIDS` and every `_GRIDS_BY_ARG` key
  pointing at that grid
- [x] 1.3 `balance.py`: `map_regions(grid)` (groups of standable cells by `R.path_steps()`, largest first) and
  `lint_map(data, others=(), asked=None) -> (errors, warnings)` per the balance-analysis delta; a helper giving the
  tags actions ask for (`self_near`, `target_near`, `env_tag`) from a list of actions
- [x] 1.4 Tests (`tests/test_balance.py` or a new `tests/test_map_lint.py`): schema errors come through, no floor is an
  error, sealed room / no exit / unused glyph / blocking `.` / unasked tag / duplicate name are warnings, shipped maps
  have no errors; `grid_of()` equals `load_map()` for both shipped maps; `forget_map()` makes the next `load_map()`
  re-read a changed file (on a `tmp_path` copy)

## 2. Map drawing reuse

- [x] 2.1 `mapview.map_text(..., rows=None)` and `legend_text(..., names=None)`: draw from the given rows / legend names
  instead of `map_layout()`'s file read; the fight screen passes nothing (its tests stay green)
- [x] 2.2 Test: `map_text()` of `grid_of(data)` with `rows=data["rows"]` equals the file-based drawing for the arena,
  and reflects an unsaved edit

## 3. Editor: loading, tree, form

- [x] 3.1 `--maps DIR` (default `R.MAPS_PATH`) in `main()` and `EditorApp(..., maps=)`; `MapDoc` and `load_maps()`
  over `R.map_catalog()` (identity = path; files the engine rejects still open when they are JSON objects; skip and
  notify non-object files); `Source.kind == "map"` with a `layout` (`compact` when the text equals the compact
  writer's output, else `json`) and the compact writer
- [x] 3.2 Tree: a "Maps" group after Fighters, a node per map file labelled with its name, plus the relative path for
  subfolder files (relabelled on rename);
  `on_tree_node_highlighted()` → `select_map()`; `#form-map` in the `#forms` ContentSwitcher; matchups hidden
- [x] 3.3 `MapPainter(MapView)`: shade = every cell, a fitted `Viewport` (refit on resize and after a map resize),
  `space`/Enter/click paint, `r` fill, `o` outline, `-` line (anchor, preview, apply, Esc cancels), `e` eyedropper,
  ctrl+z / ctrl+y over an undo stack of (rows, legend) snapshots (max 100)
- [x] 3.4 Palette (`OptionList`: `.` floor then the legend in file order) and legend rows (glyph, name, tags csv,
  blocks, remove; Add): glyph rules, glyph rename rewrites cells, removing a used glyph confirms and floors its cells,
  untouched fields write nothing back
- [x] 3.5 Name, scene tags, width / height (1..120, applied on Enter or blur; grow with `.` right / bottom; crop with a
  confirmation when non-floor cells go)
- [x] 3.6 New (`NewMapScreen`: name, width, height, walls around) and Copy for maps in `action_new()` /
  `action_copy()`; refused names and files; new maps and copies go in the
  top-level maps folder; written on save only (merge with `add-editor-create-delete`'s dispatch if
  it has landed)
- [x] 3.7 JSON tab for maps: show the whole map, Apply replaces it and rebuilds palette, legend rows and grid
- [x] 3.8 Right panel: `lint_map()` into `#problems` (debounced 0.2 s, with the editor's in-memory actions' asked tags
  and the other maps' names) and the summary (size, standable / blocking cells, exits, regions, selected glyph)

## 4. Editor: saving

- [x] 4.1 `blocking_errors()`, `show_dirty()`, `action_save()` and `action_quit_safely()` cover maps; saving writes
  atomically in the map's own layout, then `R.forget_map()`, `mapview._LAYOUTS.pop()`, `balance._FEATURE_TAGS = None`
- [x] 4.2 The action lint's `features` come from the editor's in-memory maps (unsaved ones included)
- [x] 4.3 Nothing else is written: no sheet, `objects.json` or `fight.settings` is touched by a map save

## 5. Editor tests (`tests/test_editor.py`, maps copied to `tmp_path`)

- [x] 5.1 Fixture: copy `maps/` into the `data` folder; `make_app()` passes it
- [x] 5.2 Maps in the tree (a map in a subfolder listed, a hidden folder skipped, a broken JSON-object map opened
  with its error); opening the arena shows the form; browsing every map marks nothing unsaved
- [x] 5.3 Round trip: both shipped maps saved untouched are byte-identical (CRLF and LF variants); painting 4,4 on the
  arena changes only that row's line
- [x] 5.4 Tools: paint, rectangle fill, outline, line, eyedropper, undo / redo; the warehouse window scrolls with the
  cursor
- [x] 5.5 Legend: glyph rename rewrites cells, a taken glyph is refused, removing a used entry floors its cells,
  blocks unchecked removes the key
- [x] 5.6 Resize grow and crop (with the confirmation declined and accepted)
- [x] 5.7 New walled map saved loads with `R.load_map()` and lints clean; quitting unsaved writes nothing; Copy adds
  "Arena copy"
- [x] 5.8 ctrl+s refuses a map with no floor and a ragged map from the JSON tab; saves with only warnings (no exit)
- [x] 5.9 After a save, `R.load_map()` of that path sees the change; an unsaved map's feature tag silences the action
  lint's tag warning
- [x] 5.10 `tests/test_data.py`: shipped maps lint with no errors

## 6. Docs and checks

- [x] 6.1 CLAUDE.md: editor paragraph (maps in the tree, `--maps`, the map form and its keys, lint errors vs warnings,
  saving layout and cache resets, nothing referring to a map is migrated), `grid_of()` / `forget_map()` in the Grid
  section, `lint_map()` in the balance paragraph, the schema rule
- [x] 6.2 `uv run pytest -n auto` green
