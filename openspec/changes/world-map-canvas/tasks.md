## 0. Before starting

- [ ] 0.1 Read `ScenarioPlacer` (`ui/editor/scenarios.py`: the widget, its layout beside / above the list, how the
  form fills it and answers its keys), `FittedMap` (`ui/editor/maps.py`), `MapPickScreen` / `PickMap`
  (`ui/editor/mappick.py`) and the world form (`ui/editor/worlds.py`, `world_groups.py`); match this change's names to
  them

## 1. The placer

- [ ] 1.1 `marks_on()` returns each thing of a map with its kind and key (entry id, road id and end, group id) beside
  its label and zone; the numbering (`numbers()`, `marked()`, `describe_cell()`) moves to a helper `PickMap` and the
  placer share
- [ ] 1.2 New `src/fights/ui/editor/world_placer.py`: `WorldPlacer(FittedMap)` drawing the map, the numbered zones, the
  selected zone highlighted, the start as `@@`; marking (Enter twice, drag, Esc) with its hint line; the keys `p`, `m`,
  `r`, `g`, `s`, `z`, Delete, `<`, `>`, `v`, Enter / click, `HELP_GROUP = "World map"`
- [ ] 1.3 The world form: the placer and the list (side by side or stacked, as the scenario placer) under the map's
  fields, "Pick the map's file first" without a file; the unplaced list under the list
- [ ] 1.4 Tests (`tui_editor`), one per scenario: the town on the placer, the start on the region, a map with no file
  yet, changed their mind

## 2. Making things on the map

- [ ] 2.1 The making state machine (`making`, the pickers in turn, one `edit()` at the end, Esc clears it); ids from
  `free_id()` and `docs.slug()`
- [ ] 2.2 `p` (place + entry), `m` (map + entry), `r` (the far map, its zone, its arrival; the near arrival the zone's
  first cell to stand on; "A road needs another map with a file"), `g` (group), `s` (start)
- [ ] 2.3 Tests, one per scenario: dogs in the back street, the same scenario twice, no scenario picked, an alley off
  the region, out of town by the west gate, no far map, wolves in the hills, starting further west

## 3. Selecting and the details

- [ ] 3.1 Selection as `(kind, key)` on the form, replacing `at_place`, `at_road` and the group index; Enter / click
  on a cell (entries and road ends before group homes, cycling on the same cell), a list row, the unplaced list
- [ ] 3.2 The details `ContentSwitcher`: place entry (entry fields + the moved place box + `remove place`), map entry
  (entry fields, `arrive` with pick, the map below by name), road (the moved road box and end rows), group (the moved
  group box), unplaced place, unplaced map, none (the keys); remove the entry rows, the Places and Roads sections and
  the group selector
- [ ] 3.3 Renames: a place id (entry `to`, NPC homes, arc `places` and `start.enter`), a map id (entries' `to`,
  `start.map`, road ends), in the same `edit()`
- [ ] 3.4 `z` re-mark (entry zone, road end zone, group home; for an unplaced place or map: a new entry there), Delete
  (entry unplaces, road removed, group removed), `remove place`
- [ ] 3.5 `<` / `>` through the tree, with "a place has no map below" / "no map above <id>"
- [ ] 3.6 `--open world:W/ID`: `open_record()` shows the entry's map with it selected (a place: its entry; unplaced:
  selected in the unplaced list), the details highlighted
- [ ] 3.7 Tests, one per scenario: the Anchor selected, renaming the bar, renaming the town, a door and a pack on one
  cell, the door moved, the door taken off the map, the Anchor placed again, gone for good, into town and back

## 4. The editor spec's modified scenarios

- [ ] 4.1 Rewrite the world form tests that drove the removed rows and sections (`tests/test_editor_worlds.py`,
  `test_editor_roads.py`, `test_editor_roam.py`, `test_editor_arcs.py`, `test_editor_dm.py`) to use the placer and
  the details
- [ ] 4.2 Tests, one per modified scenario: a new place in the town, a second way into the town refused, a road along
  the coast, a road over a door refused, the door picked on the map, arriving where the cursor is, changed their mind
  (picker), a pack for the woods, straight to the bar, nothing by that name

## 5. Docs and finish

- [ ] 5.1 Manual: `docs/manual/editor.md` (Worlds: the placer, its keys table, the details, unplaced, the pick buttons
  that remain) and `docs/manual/worlds.md` ("In the editor"); `uv run python docs/manual/generate.py` for the keys
  reference
- [ ] 5.2 A new screenshot recipe `editor-world` in `docs/manual/screenshots.py` (Harbor County's city on the placer,
  The Lantern selected), shown on the editor page; `uv run python docs/manual/screenshots.py --only editor-world`
- [ ] 5.3 `docs/dev/ui.md` (The editor): the world placer shares the scenario placer's pattern; selection by ids, not
  indices, and why; Delete unplaces rather than removes
- [ ] 5.4 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
