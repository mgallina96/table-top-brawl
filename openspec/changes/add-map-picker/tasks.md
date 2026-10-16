## 1. Engine: the map catalog

- [x] 1.1 `R.map_catalog(folder)`: if it already exists (from `add-map-editor`), reuse it and reconcile it with the
  contract in design.md (every `.json` under the folder via `data_files()`, subfolders included, hidden skipped,
  `{path, grid, error}` per file, never raising for a bad file); else add it in `resolve.py` (`load_map()` with
  `SystemExit` caught into `error`, nothing cached for a broken file)
- [x] 1.2 Tests (`tests/test_grid.py`): the real `maps/` lists Arena and Warehouse with grids; a `tmp_path` folder with
  an invalid-JSON file, a schema-breaking file (rows of different lengths) and a good one gives two errors with reasons
  and one grid; a hidden file and a subfolder map behave like `data_files()`; a missing folder raises `SystemExit`

## 2. Fight screen: misfit cells and the start

- [x] 2.1 `misfits(chars, grid)` in `fight.py` (off the map, blocking, taken by a fighter earlier in the list via
  `R.place_problem()`) and `FightApp.drop_misfits()`: pop the position, `relate(c, o, "apart")` with everyone, log
  "<name>'s cell X,Y doesn't fit <map> (<reason>): placed again"
- [x] 2.2 Split `FightApp.on_mount()`: columns, then the picker or `start()`; `start()` opens the log, rolls
  initiative, sets up the `MapView`, runs `drop_misfits()`, then placement / `after_placement()` as today
- [x] 2.3 `FightApp(..., maps=None)`; `use_map(path)`: `map_path` (None for `R.DEFAULT_MAP`, else absolute), grid,
  `R.place_pool(grid, missing=False)`, every fighter's recorded cell cleared (position popped, apart from everyone;
  the "everyone is placed fresh" line logged once `start()` opens the log), zones that `zone_problem()` rejects
  dropped

## 3. Fight screen: MapPickScreen

- [x] 3.1 `MapPickScreen(maps)` (ModalScreen): an `OptionList` of maps (name, `WxH`, file; broken ones dimmed as
  unusable), the default arena (else the first usable map) highlighted, a preview `Static` and a status line
- [x] 3.2 Preview: name, file, size, standable cells, exits, scene tags, `overview_text()` sized to the preview's
  content region (redrawn on highlight and resize), `legend_text()` for the features, no fighters drawn, and "Placed
  fresh: <name> (was X,Y), ..." for fighters with a recorded cell; a broken file shows only its reason
- [x] 3.3 Keys: Enter / click on a usable map dismisses with its path, on a broken one says "can't use <file>:
  <reason>" and stays; Esc dismisses with the preselected default; ctrl+q quits without opening the log

## 4. main()

- [x] 4.1 `--maps DIR` (default `R.MAPS_PATH`); the catalog is built only when no `--map`, `--resume`, `--place` or
  `--zone`; two or more usable maps → `FightApp(..., maps=catalog)`; exactly one → `map_path` = it; none →
  `p.error("no usable map in DIR")` with each reason; a missing folder → `p.error`
- [x] 4.2 Update the module docstring and `--map`/`--maps` help (cells given with `--place`/`--zone` are the default
  arena's unless `--map` is given)

## 5. Tests (tests/test_fight.py, headless `App.run_test()` in `asyncio.run`)

- [x] 5.1 Picker: a `RecordingApp(..., maps=R.map_catalog(MAPS))` opens on `MapPickScreen` with Arena highlighted;
  down + Enter starts on Warehouse (`app.grid["name"]`, `app.map_path` absolute), initiative is logged only after the
  pick, `fight.settings` saves the map; Esc starts on the arena with `map` `null`
- [x] 5.2 Preview: Warehouse in a 40x20 preview draws within 40 columns and 20 rows; size "50x50", exits and the
  legend's feature names appear
- [x] 5.3 Broken file (`tmp_path` folder with `arena.json` copied, `broken.json` invalid): listed as unusable, preview
  shows the reason, Enter keeps the screen up and notes "can't use"; the app never raises
- [x] 5.4 Pick clears cells: A at 3,4 and B at 4,4 (clinched), Arena picked (Enter, and Esc): both unplaced and
  apart before placement, the log says everyone is placed fresh, `place_fighter()` puts them on arena cells
- [x] 5.5 Misfits (no picker, `map_path` given): a sheet at 30,40 on the arena, one at 0,0 (wall) and two on 3,4 are placed again with the log lines;
  fitting cells stay and nothing is logged; a clinch recorded with a misfit ends
- [x] 5.6 Objects: a ground object at a cell the picked map blocks is moved to a free cell after the pick
- [x] 5.7 `TestMain`: no `--map` → `ran[0].maps` is the catalog; `--map`, `--resume`, `--place`, `--zone` →
  `maps` is None; `--maps` with one usable map → no catalog, `map_path` that map; with only broken files →
  `SystemExit` naming the reason; existing `TestMain` tests stay green
- [x] 5.8 Every `FightApp` built without `maps` never shows the picker (existing tests untouched); run
  `uv run pytest -n auto`

## 6. Docs

- [x] 6.1 CLAUDE.md: the fight-screen paragraph (picker, `--maps`, when it shows, Esc = arena, broken files, a pick clearing every
  recorded cell, misfit cells dropped otherwise, `FightApp(maps=)` off by default like `placement`), `R.map_catalog()` under **Grid**,
  the commands block (`--maps DIR`)
- [ ] 6.2 Archive the change once merged so its delta merges into `openspec/specs/fight-screen/spec.md`
