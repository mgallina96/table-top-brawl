## 0. Before starting

- [ ] 0.1 `add-trap-cells` and `add-fixed-creatures` are merged and archived; rebase on main

## 1. Tilesets

- [ ] 1.1 `schema.Tileset` (design Decision 2; single-width check with `wcwidth`, added with `uv add wcwidth`);
  `LegendEntry.tile`
- [ ] 1.2 `tiles/dark.json`, `tiles/light.json`, `tiles/ascii.json` (ascii = today's drawing exactly); default rules
  for every tag the shipped maps use (wall, exit, bar, tree, ...) and the terrain and trap features
- [ ] 1.3 `mapview.load_tileset(name_or_path)` (cached), `tile_of(grid, cell, tileset)` through `shown_entry()`

## 2. Drawing

- [ ] 2.1 `draw_cell()`: tile → texture → overlay hook → selection → content (design Decision 1); `map_text(...,
  tileset=, overlay=None)`
- [ ] 2.2 Joined walls (the mask table); variants by stable hash; checker
- [ ] 2.3 Object rules replace `OBJECT_GLYPH`; `legend_text()` samples tiles and objects; the "(slow N)" /
  "(climb N)" marks kept
- [ ] 2.4 Side palette (Okabe-Ito order, tileset override); sample labels in the legend
- [ ] 2.5 `overview_text()`: tile colours; braille mode when the scale exceeds 1; `overview_cell()` for braille
- [ ] 2.6 The pane's border title is the map's name

## 3. Apps

- [ ] 3.1 `fight.py` and `editor.py`: `--tiles NAME|PATH`, default by the Textual theme
- [ ] 3.2 Editor: tile picker per legend row; the summary's resolved tiles; `lint_map()` warning for a missing tile

## 4. Tests

- [ ] 4.1 `tests/test_viewport.py`: the frozen drawing with the ascii tileset; the arena's joined frame with dark;
  stable variants across two draws; tags pick tiles; a named tile wins; selection over a tile; an unrevealed plate
  draws exactly as floor
- [ ] 4.2 Overview: braille on the warehouse fits the pane; half blocks on the arena unchanged in shape
- [ ] 4.3 `tests/test_schema.py` / `test_map_lint.py`: tileset messages; the missing-tile warning
- [ ] 4.4 `tests/test_data.py`: the shipped tilesets validate; every shipped map's features resolve to a tile
- [ ] 4.5 `tests/test_editor.py`: the tile picker writes and removes `tile` (with `tests/tui.py` helpers)
- [ ] 4.6 `uv run pytest -n auto` green

## 5. Docs

- [ ] 5.1 CLAUDE.md: the map pane (tiles, composition order, tilesets, `--tiles`, braille), the editor's tile
  picker, the tests paragraph

## 6. Look

- [ ] 6.1 Screenshots (Textual `save_screenshot()` SVGs of the arena, the warehouse and the bar with dark and light)
  attached to the PR for the author to judge
- [ ] 6.2 Tune the shipped tilesets' colours and variants for calm floors and readable labels
