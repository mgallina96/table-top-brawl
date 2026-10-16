## Why

`maps/` now holds more than the arena (`warehouse.json`, 50x50, since `add-grid-viewport`), but the fight screen only
uses another map when the user remembers its path for `--map`. Choosing the room is part of setting up a scene, so
the fight screen should offer the maps it knows, with a look at each, before anyone is placed.

## What Changes

- `R.map_catalog(folder)` (engine, no UI, shared with `add-map-editor`: added by whichever lands first): every `.json` under a maps folder (`data_files()` order), each loaded
  through `load_map()` or kept with the reason it can't be (bad JSON, schema error), never raising.
- New `MapPickScreen` in `fight.py`: lists the maps (name, size, file), the default arena preselected; a preview pane
  draws the highlighted map with `mapview.overview_text()` sized to the pane (a 50x50 map fits), its features legend
  (`legend_text()`), size, cells to stand on, exits and the map's scene tags, plus which fighters' recorded cells
  don't fit it. A broken map is listed as unusable and shows its reason; Enter on it refuses. Enter picks, Esc takes
  the default arena, ctrl+q quits.
- `FightApp(..., maps=None)`: with a catalog the picker comes first, before the log file is opened, initiative, the
  placement screen and the objects are fitted to the map; without one (library, tests) nothing changes.
- `main()`: `--maps DIR` (default `maps/` next to `resolve.py`). The picker is shown only for a fresh fight with no
  `--map`, no `--place` and no `--zone` (cells given on the command line are cells of the default arena, as today)
  and two or more usable maps; with exactly one usable map that map is used without a screen; a folder with none is
  an error. `--resume` keeps the saved map and never shows the picker.
- A map picked in the picker clears every fighter's recorded cell (everyone is placed fresh). Without the picker
  (`--map`, resume, library) a fighter whose recorded cell doesn't fit the map (off the map, on a blocking cell, or on
  a cell an earlier fighter already holds) loses it, is logged and goes through placement like any unplaced fighter.
- The picked map is saved in `fight.settings` like `--map` (the default arena as `null`).

Out of scope: changing the map mid-fight, editing maps (`add-map-editor`).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `fight-screen`: a map picker at the start of a fresh fight, the `--maps` folder, and recorded cells that don't fit
  the fight's map being dropped before placement.

## Impact

- `resolve.py`: `map_catalog()` (pure; reuses `data_files()` and `load_map()`).
- `fight.py`: `MapPickScreen`, `FightApp.__init__` (`maps`), `on_mount()` split into the pick and `start()`,
  `use_map()`, `drop_misfits()`; `main()` (`--maps`, when to pick).
- `mapview.py`: reused as is (`overview_text`, `legend_text`, `map_layout`).
- Tests: `tests/test_fight.py` (picker screen, `main()` rules, misfit cells), `tests/test_grid.py` or
  `tests/test_fight.py` for `map_catalog()`.
- `CLAUDE.md` and the fight-screen spec.
