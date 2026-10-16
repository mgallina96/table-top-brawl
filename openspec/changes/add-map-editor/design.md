## Context

A map is `schema.Map`: `name`, ASCII `rows` of equal length, a `legend` of `{name, tags, blocks}` per single-character
glyph (`.` is floor when the legend doesn't define it) and optional scene `tags`. `R.load_map(path)` validates it
(`schema.map_error()`), builds `{name, w, h, cells: {(x, y): {name, tags, blocks}}, tags, path}` and caches it in
`_GRIDS` / `_GRIDS_BY_ARG`; the engine's grid keeps no glyphs, so `mapview.map_layout()` re-reads the file for the
rows and caches them in `_LAYOUTS` by path. `R.path_steps(grid, goal)` is the BFS walking distance (8 directions, no
corner cutting between two blocking cells), cached per grid identity. Two maps ship: `arena.json` (10x10, written by
hand: each legend entry on one line) and `warehouse.json` (50x50, written by `json.dumps(indent=2)`: legend entries
expanded). Both round-trip byte for byte with the writer chosen below (checked while writing this design).

The editor (`editor.py`) loads every file raw into a `Source` (kind, path, data, indent, newline, final newline,
dirty, rel) and wraps action lists in `Owner`s; the tree has a group per scope, the middle panel's `#forms`
ContentSwitcher shows `#form` (actions), `#form-sheet` or `#form-creature`; `changed()` / `char_changed()` lint the
open record into `#problems`; `action_save()` refuses while `blocking_errors()` is not empty, writes each dirty
`Source` through `write_atomic()` and resets the engine's common caches; `action_quit_safely()` asks when sources are
dirty. `mapview.MapView` is a focusable `Static` with a cursor that moves only over `shade` cells, a `Viewport`
window that follows the cursor (pan, page, wheel, overview with `z`) and callbacks the owner sets.

The parallel change `add-map-picker` chooses the map at fight start; `add-editor-create-delete` (pending) makes New /
Copy / Delete dispatch on what is selected for fighters and creatures.

## Goals / Non-Goals

**Goals:**
- Edit, create and duplicate maps in the editor with the same guarantees as other data: only touched things change,
  lint errors block saves, files keep their formatting and are written atomically.
- Comfortable painting on a 50x50 map: a scrolling window, cursor painting, rectangle and line tools, undo.
- Catch map mistakes the schema can't see (no exit, unreachable rooms, unused glyphs, tag typos) as warnings.
- Keep `resolve.py`, `balance.py` and `schema.py` UI-free; the lint is usable from tests and scripts.

**Non-Goals:**
- Choosing the map for a fight (`add-map-picker`), terrain fields such as `cost` / `vault` / `cover`
  (`add-grid-terrain`; the legend form is built from `schema.LegendEntry`'s fields so new ones get a row later).
- Deleting map files (out of scope).
- Resizing from the left or top edge, or keeping a uniform border while resizing (a possible follow-up; this version
  grows and crops on the right and bottom only).
- Warning about saved fights (`logs/*/fight.settings`) that name the map being saved.
- Rewriting fighter positions, deploy zones, `objects.json` or `fight.settings` when a map changes.
- Mouse-drag painting (click paints one cell; tools cover areas).

## Decisions

**0. Finding map files: `R.map_catalog(folder)`.** A new engine function (UI-free) lists every `.json` under the
folder, subfolders included, in `R.data_files()` order (hidden files and folders skipped), like the other data
folders. It returns one entry per file, `{path, grid, error}`: `grid` is `R.load_map(path)` and `error` is None, or, for
a broken file (unreadable, not JSON, rejected by `schema.Map`), `grid` is None and `error` the message: it catches the
`SystemExit` `load_map()` raises and never raises itself. The parallel change `add-map-picker` defines the same
function with the same contract; whichever change lands first adds it (with tests in `tests/test_grid.py`), the other
reuses it as is.

**1. Maps are `MapDoc`s, not `Owner`s.** `MapDoc(source, data, undo, redo)` lives in `EditorApp.maps`, loaded by
`load_maps(maps_dir)`: the files `R.map_catalog()` lists, each read raw through `Source.read()` (the editor edits the
file's data, not the engine's grid). A file `map_catalog()` reports with an error is still opened when it is a JSON
object (so a broken map can be fixed in the editor, its lint shows the error); one that isn't a JSON object is skipped
with a notification naming it. A map's identity in the editor is its path (two files may share a `name`; the lint
warns), and the tree labels each node with the name plus the path relative to the folder when it is in a subfolder. `Owner` is about action lists (matchups, action lint,
`fill_owner()`); a map has none, and pretending it did would put maps in the matchup lists and the action lint loop.
`action_save()`, `blocking_errors()`, `show_dirty()` and `action_quit_safely()` iterate `owners` and `maps`.
Alternative: an `Owner` with `scope="map"` and `actions=[]` — fewer loops to touch, but every scope check grows a map
case.

**2. Files are saved in their own layout.** `Source.kind == "map"` and a `layout` attribute decided on load: `compact`
when the text equals `map_text_compact(data)` (rows one per line, each legend entry on one line, other keys inline;
`arena.json`), else `json` (`json.dumps(indent)`, `warehouse.json`, rows are one per line there too). New maps use
`compact` (a 50-line legend of 4-line entries is noise). Indent, newline style and final newline are kept as for
every `Source`. Unknown top-level keys order is kept (dicts keep insertion order).

**3. Errors are what the engine refuses; everything else is a warning.** `balance.lint_map(data, others=(),
asked=None) -> (errors, warnings)`:
- errors: `schema.errors(Map, data)` (all messages, not just the first) — ragged rows, unknown glyph, bad legend
  entry, empty name, bad tag — plus the new schema rule: at least one cell that doesn't block. That last one goes into
  `schema.Map` (so `R.load_map()` refuses it too) because the engine breaks on such a map (`R.spots()` indexes
  `free[0]`, `setup_cell()` and `place_fighter()` find nothing).
- warnings: no cell tagged `exit` ("no exit: flee can't be used here"); standable cells not connected to the largest
  region (`map_regions(grid)`: groups of standable cells by `R.path_steps()` from one cell of each, "12 floor cells
  can't be reached from the rest (first at 30,4)"); a legend entry no row uses (`.` excepted); a feature tag no action
  asks for in `self_near` / `target_near` and a scene tag no action asks for in `env_tag` (`asked`: tags from the
  editor's in-memory actions, like `known_tags`); a map `name` another map in the folder has (the map picker lists
  names); a `.` legend entry that blocks ("floor `.` blocks: most of the map is wall").
Alternatives: making "no exit" an error (rejected: an arena without a door is a legitimate scene, `flee` is just
unavailable) and unreachable regions an error (rejected: a sealed vault room can be on purpose, and setups place
fighters anywhere standable).

**4. A grid from unsaved data: `R.grid_of(data, path=None)`.** The cell-building half of `load_map()` becomes its own
function (no validation, no caching); `load_map()` calls it. The lint and the editor's drawing use it on the map
being edited, rebuilt after every stroke (2500 cells: well under a millisecond-scale concern for one rebuild; the
region BFS is a few ms on 50x50 and runs on lint, i.e. after the edit, not per keypress during a held key — lint is
debounced 0.2 s like the stats). `path_steps()` caches per grid identity; transient grids just age out of `_PATHS`
(LRU, `PATH_FIELDS`).

**5. Drawing reuses `mapview`.** `map_text(grid, chars=(), ..., rows=None)` and `legend_text(..., names=None)`: when
`rows` / `names` are given they are used instead of `map_layout()`'s file read. The fight screen passes nothing and
draws as today. The editor's `MapPainter(MapView)` sets `shade` to every cell (so the cursor moves one cell at a time
anywhere), a `Viewport` fitted to the widget (`fit(grid, cols // 2, rows)`, refitted on resize and after a resize of
the map), and its own bindings on top of MapView's (cursor, pan, page, wheel, `z` overview, `c` recentre):
- `space` / Enter / click: paint the selected glyph on the cursor's cell;
- `r`: rectangle fill, `o`: rectangle outline, `-`: straight line (8 directions; a line that isn't straight or
  diagonal follows Bresenham) — the first press sets the anchor (shown with `DEST_BG`), moving the cursor previews the
  shape (`SHADE_BG`), the second press applies it, Esc cancels;
- `e`: eyedropper (the glyph under the cursor becomes the selected one);
- ctrl+z / ctrl+y: undo / redo (each stroke, resize, legend change pushes the previous `rows` + `legend`; up to 100).
Fighters are never drawn (`chars=()`). The rows, not the grid, are the truth: a stroke edits `data["rows"]` (strings
replaced, never ragged) and marks the source dirty.

**6. Palette and legend.** The palette is an `OptionList` of `glyph  name` lines: `.` floor first (implicit when the
legend lacks it), then the legend's glyphs in file order; selecting one sets `MapPainter.glyph`. Below it a legend
editor: one row per entry (glyph Input of length 1, name Input, tags csv Input, blocks Tick, remove Button) and an Add
button (first unused printable glyph from `#CDTPBW+=*` then A-Z, name "new feature"). Rules enforced by the form, not
the lint: a glyph is one printable, non-space character and not already used by another entry; changing an entry's
glyph rewrites its cells in `rows` (one undo step); removing an entry whose glyph is used asks first and turns those
cells into `.`. A field left as loaded writes nothing back (the editor's `field_changed()` rule); `blocks` unchecked
removes the key, an empty tags list is written as `[]` (the shipped maps' style).

**7. Name, tags, size.** Name Input, scene tags csv Input (empty removes `tags`), width and height Inputs (1..`MAX_SIDE`
= 120; applied on Enter or blur, not per keystroke): growing appends `.` cells on the right / rows at the bottom,
shrinking crops them, after a confirmation when the cropped cells hold anything but floor. Choosing the edge (grow
left / top) or keeping a uniform border is a possible follow-up, not in this version.

**8. New and duplicate.** With a map node (or the Maps group) highlighted, New (button, ctrl+n) opens `NewMapScreen`:
name, width, height (default 20x15), "walls around" (default on: `#` wall border, a `D` door tagged `exit` in the
middle of the bottom row, `.` floor; off: all floor, legend `.` only). The file is `<maps>/<slug of name>.json`, always
in the top-level maps folder (never a subfolder); an existing file or a name another map has is refused in the
dialog. Copy duplicates the open map as "<name> copy" (file
`<slug>_copy.json`, numbered when taken). Both are new `MapDoc`s marked dirty and written on ctrl+s (quitting without
saving writes nothing). The copy is also written in the top-level folder. The dispatch in `action_new()` /
`action_copy()` gains a map branch.

**8b. Overlap with `add-editor-create-delete`.** That pending change makes New / Copy / Delete dispatch on what is
selected (fighters, creatures, actions) and adds dialogs in the same style. This change adds the map branch to the
same `action_new()` / `action_copy()`; whichever lands second merges the two dispatches. No other overlap.

**9. After a save.** `R.forget_map(path)` drops the resolved path from `_GRIDS` and every `_GRIDS_BY_ARG` key that
points at that grid; `mapview._LAYOUTS.pop(str(path))` (fight screens in other processes are unaffected — they loaded
their map at start); `balance._FEATURE_TAGS = None`. The action lint's `features` argument becomes the editor's
in-memory maps' feature tags (unsaved maps count, like unsaved actions count for `known_tags`).

**10. What refers to a map is left alone.** A sheet's `current_status.position` doesn't record which map it is on;
`fight.settings` stores the map's path; deploy zones are rectangles in `fight.settings`; `objects.json` entries have
`at` cells. The editor changes none of them. Consequences: a fight resumed after its map was edited loads the new
version; a saved position or zone that now lies on a blocking cell or off the map is the fight screen's business (an
object on a blocking cell is already moved by `R.place_pool()`). This is stated in the editor spec so nobody expects a
migration.

**11. The right panel for maps.** Matchup selectors hidden (as for characters); `#problems` shows lint; `#stats` shows
a summary: size, standable cells, blocking cells, exits, regions (with their sizes), and the selected glyph's legend
entry. No background worker is needed.

**12. JSON tab.** Shows the whole map; Apply replaces it in place (lint then judges it; an applied text that isn't a
JSON object is refused as for actions). The palette, legend rows and grid are rebuilt from it.

## Risks / Trade-offs

- [Redrawing a 50x50 map per keypress] → only the window's cells are drawn (`Viewport.spans()`); the lint is debounced.
- [A map in use by a saved fight changes shape] → accepted: no warning about `logs/*/fight.settings` (decided);
  positions on blocking cells are the fight screen's business.
- [`MapView`'s focus behaviour (cursor only on `shade`, Esc = `clear()`) was built for picking cells] → `MapPainter`
  sets shade to all cells and maps Esc to cancelling the anchor; the fight screen's tests guard the base class.
- [Two pending changes edit `action_new()` / `action_copy()`] → each adds one branch; the second to land merges.
- [Byte-for-byte round trip relies on detecting the layout] → a test loads both shipped maps, saves untouched and
  compares bytes, and edits one cell and checks only that row's line changed.

## Migration Plan

No data migration: shipped maps already satisfy the new schema rule. `--maps` defaults to `maps/`. Rollback is
reverting the change; map files written by it are ordinary `schema.Map` files.

## Open Questions

None left. Decided: resize on the right and bottom only (other edges / a uniform border may follow); no warning about
saved fights naming the map; no exit is a warning, not an error; deleting map files is out of scope; map folders are
read with subfolders through `R.map_catalog()`, new maps go in the top-level folder, a map's identity is its path.
