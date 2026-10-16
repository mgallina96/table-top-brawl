## Context

`fight.py main()` resolves the map before the app exists: `map_path = --map` (absolute) else the saved one on
`--resume` (gone: the arena, with a word on stderr), `grid = R.load_map(map_path)`, then checks saved and given zones
against it (`zone_problem()`) and applies `--place` through `R.place(..., grid)` (`p.error` on a bad cell), and builds
`FightApp(..., map_path=, placement=not --auto-place, zones=)`. `FightApp.__init__` loads the grid and runs
`R.place_pool(grid, missing=False)`; `on_mount()` opens the log, rolls initiative, sets up the `MapView` and pushes
`PlacementScreen(unplaced)` when `placement` is on, then `after_placement()` auto-places the rest, saves the sheets and
begins the first turn. `fight.settings` saves `map` (None = the default arena). Tests build `FightApp` directly (no
placement, no picker) and test `main()` with `FightApp.run` monkeypatched (`TestMain.ran`), so `main()` never runs a
Textual app in tests.

Sheets keep `current_status.position` from the last fight. A sheet from a fight on the warehouse can carry `30,40`;
started on the arena today it would sit off the map (`R.blocking()` is true there, nobody checks). The joiner path
already drops a joiner's cell (`join()`); the start doesn't.

`load_map()` raises `SystemExit` with the reason for an unreadable or malformed file; `R.data_files(root)` lists the
`.json` files of a folder recursively, in path order, hidden ones skipped. `mapview.overview_text(grid, chars, cols=,
rows=)` draws a whole map in half blocks scaled to fit, and `legend_text()` names its features.

## Goals / Non-Goals

**Goals:**

- Pick the room for a fresh fight from a list, seeing each map before choosing.
- Never crash on a broken map file in the folder; say why it can't be used.
- Keep library use, tests and `--map` / `--resume` exactly as they are.
- Never start a fight with a fighter standing where the map has no floor.

**Non-Goals:**

- Changing the map mid-fight.
- Editing or creating maps (`add-map-editor`, written in parallel).
- Recording on a sheet which map its position belongs to.

## Decisions

### The picker is a screen of FightApp, off unless main() asks

`FightApp(..., maps: list | None = None)`: a catalog (see below) turns the picker on; `None`, the default, skips it,
like `placement=False`. `main()` passes the catalog only when it wants the screen. `on_mount()` becomes: build the
status columns, then either push `MapPickScreen(maps)` with the callback `lambda path: (self.use_map(path),
self.start())`, or call `start()` directly. `start()` is today's `on_mount()` body from opening the log onward
(initiative, `MapView` setup, `drop_misfits()`, placement or `after_placement()`).

The log file is opened in `start()`, after the pick, so quitting on the picker (ctrl+q) leaves no log and writes no
sheet. Sheets of creatures spawned with `--creature` are already in the fight's folder (`main()` spawns them before the
app); that stays as is.

Alternative: a separate small Textual app run by `main()` before `FightApp`, so `--place` and `--zone` could be
validated against the picked map with `p.error`. Rejected: two apps in a row redraw the terminal twice, and the
`TestMain` tests (which monkeypatch only `FightApp.run`) would start a real app for every `main()` call without
`--map`. As a screen, `TestMain` keeps working and just asserts `ran[0].maps`.

### When main() shows it

The picker is shown when all hold: no `--map`, no `--resume`, no `--place`, no `--zone`, and the catalog of `--maps
DIR` (default `R.MAPS_PATH`) has two or more usable maps.

- `--resume` keeps the saved map (or `--map`): the picker never shows.
- `--place` and `--zone` are cells, which only mean something on a known map; `main()` checks them before the app
  exists. Given without `--map` they are cells of the default arena, as today, and the picker is skipped.
  Alternative: carry them into the app and check them after the pick (marking maps they don't fit as unusable).
  Rejected: it moves `--place`'s errors from `p.error` into the app (decided: keep skipping the picker).
- One usable map: it is used without a screen (`map_path` as below). None usable: `p.error("no usable map in DIR")`
  followed by each file's reason. `--maps` naming a missing folder: `p.error` (from `data_files()`'s message).

### R.map_catalog(folder)

Shared with `add-map-editor` (implemented in parallel; whichever lands first adds it, the other reuses it). The
contract, in `resolve.py` (pure, no Textual):

- `R.map_catalog(folder) -> list[dict]`, one entry per file of `R.data_files(folder)`: every `.json` under `folder`,
  subfolders included, hidden files and folders skipped, in `data_files()` path order. `folder` may also be a single
  file (a list of one), and a missing folder raises `SystemExit` ("<folder>: no such folder", `data_files()`'s message).
- Each entry is `{"path": str, "grid": dict | None, "error": str | None}`: `path` is the file's path as
  `data_files()` gives it (`str()`), `grid` is `R.load_map(path)` when the file loads (cached like any map), else
  `None` with `error` set to the `SystemExit` message `load_map()` raised ("<path>: can't read the map (...)" or
  "<path>: <schema message>"); exactly one of `grid` / `error` is set.
- It never raises for a bad file and caches nothing for one, so a fixed file loads on the next call.

If `add-map-editor` has already added it when this change is implemented, reuse it as is and reconcile any
difference with this contract (both changes need the same shape; adjust tests on both sides) rather than adding a
second helper.

### MapPickScreen

A `ModalScreen` in `fight.py`, two panes: an `OptionList` of the maps (`Arena  10x10  arena.json`; a broken one
`broken.json  unusable`, dimmed) and a preview `Static`. The highlighted option starts on the default arena when
listed (path equal to `R.DEFAULT_MAP` resolved), else the first usable map. The preview, redrawn on highlight and on
resize:

- name, file (relative to the folder), size `WxH`, cells to stand on (not blocking), exits (cells tagged `exit`), the
  map's scene tags (`grid["tags"]`, "none");
- the map from `overview_text(grid, [], cols=, rows=)` with `cols`/`rows` from the pane's content size (a 50x50 map
  fits a 25-row pane at scale 1; smaller panes scale down); no fighters are drawn, since picking a map places everyone
  fresh;
- `legend_text(grid, [], None, {}, width)` for the features;
- "Placed fresh: Marco (was 12,30), Dario (was 3,4)" when any fighter has a recorded cell (it will be cleared);
- for a broken file, only its reason.

Enter (or a click on an option) on a usable map dismisses with its path; on a broken one it says "can't use
broken.json: <reason>" in the screen's status line and stays. Esc dismisses with the preselected default. ctrl+q quits
the app (the app's binding).

Alternative: Esc quits. Rejected: Esc closes every other screen of the app without consequences; taking the default is
what starting without the picker did.

### use_map(path)

Sets `self.map_path` (None when `path` resolves to `R.DEFAULT_MAP`, so the arena is saved as `null` exactly like a
fight started without `--map`; else the absolute path), `self.grid = R.load_map(path)`, runs `R.place_pool(self.grid,
missing=False)` (objects on cells the new map blocks or lacks move to free cells; `blocking()` is true off the map),
clears every fighter's recorded cell (see below; the log line waits in `pending_log` until `start()` opens the log),
and drops any deploy zone that `zone_problem()` rejects on the new map (a
library caller could pass both `zones` and `maps`; `main()` never does). `__init__` keeps loading `map_path` (the
arena with a catalog) so `self.grid` is never missing.

### Recorded cells: cleared on a pick, misfits dropped otherwise

**A map picked in the picker clears every recorded cell.** The sheet doesn't say which map its cell belongs to, so on
a freshly picked map no recorded cell means anything: `use_map()` gives every fighter with a position the joiner
treatment (position popped, `relate(c, o, "apart")` with everyone, so a clinch or pin from the old fight ends) and
`start()` logs "On Warehouse: everyone is placed fresh (Marco was at 12,30, ...)". Everyone then goes through the
placement screen or `place_fighter()`. This applies whatever was picked, the arena included, and also to Esc (the
default is a pick).

**Otherwise (`--map`, `--resume`, one usable map, library use) only misfits are dropped**, as below; cells that fit
are kept (a resume relies on them, `--reset` clears them as today).

`misfits(chars, grid)` (fight.py) returns `[(c, cell, reason)]`: in sheet order, a fighter with a recorded cell that is
off the map, on a blocking cell (`R.place_problem()` against the fighters already accepted, so the second of two on
the same cell is the misfit, "taken by A"). `drop_misfits()` runs in `start()` before the unplaced list is computed, for
every fight (after a pick it finds nothing, everyone being unplaced): each misfit gets the joiner treatment (`R.leave_grid()`-style: the
position popped, `relate(c, o, "apart")` with everyone, so a clinch or pin from the old map ends) and the log says
"Marco's cell 12,30 doesn't fit Warehouse (off the map): placed again". They are then unplaced and go through the
placement screen or `place_fighter()` like anyone else; `after_placement()` saves the sheets.


### Settings

No new key: the picked map goes into `map` through `self.map_path`, saved at the first turn start like everything
else. `--maps` is not saved (a resume never picks).

## Risks / Trade-offs

- [With `--map` (no picker), sheets from an older fight keep their valid cells on a map they weren't for] → today's
  behaviour, kept on purpose for `--map`/`--resume`; logged positions at the start show it, `--reset` clears them.
- [A pick clears cells the user may have wanted to keep] → the preview says who will be placed fresh before Enter;
  `--map` keeps them.
- [`--place`/`--zone` silently skip the picker] → documented in `--help` for `--maps` and in CLAUDE.md.
- [The preview recomputes on every highlight] → `overview_text()` of a 50x50 map is a few ms; maps are loaded once
  (`load_map()` cache).
- [A huge folder of maps] → the list scrolls; loading happens once at `main()`.

## Open Questions

None. Decided: a pick clears every recorded cell (`--map`/`--resume` drop misfits only); `--place`/`--zone` without
`--map` skip the picker; no picker on `--resume`; `R.map_catalog()` (subfolders included) is shared with
`add-map-editor`.
