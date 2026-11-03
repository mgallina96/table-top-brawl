## Why

Putting a location on an overworld map takes seven steps across two sections of the world form: a place made in
Places, an entry added in the map's entry rows (born on `1,1,1,1`, pointing at whichever place comes first), its `to`
re-pointed by id, its zone typed or picked in a modal picker, and only the save says what is wrong. The map itself is
never on screen while editing: the form is rows of text, and a place has no position of its own, only the entry that
leads to it does. Now that worlds carry maps, places, roads, groups, people and stories, the map should be the surface
they are edited on, as the scenario placer is for a scenario.

## What Changes

- **The world placer**: under the map shown's fields, the world form draws that map (the editor's record, unsaved edits
  included) with what lies on it: each entry's zone, each road end's zone, each group's home, the start cell when the
  map is the start map. Each is numbered on its first cell, the numbers matching a **list** beside the map (above it
  when the map is too wide for both, as the scenario placer does), which names each thing by where it leads ("The
  Lantern", "Harbor City", "coast road → Gull Cove", "group the wolves").
- **Creating on the map**: keys on the placer mark a zone (Enter on two corners, or a drag) and then make the thing in
  one step: `p` a place (a scenario picked: the place and its entry are created together and linked, ids and names from
  the scenario's name), `m` a map below (a map file picked: the world map and its entry, ids and names from the map's
  name), `r` a road from here to another of the world's maps (the far end's zone and arrival picked on that map), `g`
  a group (a scenario picked); `s` puts the start on the cursor's cell of this map.
- **Selecting and the details**: Enter or a click on a zone (or a row of the list) selects it; its fields show under
  the list: an entry into a place shows the entry (id, name, zone) together with the place's own fields (id, name,
  scenario, side, briefing, win, lose and done texts, `once`, `peace`); an entry into a map shows the entry, its arrival
  (picked on the map below) and that map's file; a road end shows the road (id, name, `turn`, `risk`, encounters) and
  both ends; a group shows its fields as today. `z` re-marks the selected thing's zone, Delete removes it, `>` goes down
  into the map a selected entry leads to, `<` up to the map shown's parent, `v` the overview.
- **Unplaced**: places and maps (other than the start map) that no entry reaches are listed under the list as
  **unplaced**; selecting one and marking a zone on the map places it there. Deleting an entry into a place or a map
  leaves that place or map unplaced instead of removing it (it keeps its NPCs' and stories' references); `remove` in
  its details removes it for good.
- **BREAKING (editor layout)**: the form's **Places** section, **Roads** section, a map's entry rows and its group
  selector are gone: their fields live in the placer's details. The pick buttons stay beside every cell and zone typed
  in the details (an arrival on the map below, a road's far end).
- `--open world:NAME/ID` opens the world on the map holding that place's or entry's zone, the thing selected.

## Capabilities

### New Capabilities

- `world-placer`: the world form's map placer: what it draws, the list, creating places, maps, roads and groups on the
  map, the start cell, selecting and the details, re-marking, deleting, going down and up the tree, the unplaced list.

### Modified Capabilities

- `editor`: "Worlds in the editor" (the form's sections: places, entries and roads edited through the placer), "Roads
  in the world form" (edited from either end on the placer), "Picking cells and zones on the world's maps" (the pick
  buttons that remain), "Groups in the world form" (selected and created on the placer), "Opening the editor on a world
  record" (the selection on its map).

## Dependencies

None open: worlds, roads, groups, NPCs, arcs and save games are merged. Builds on the scenario placer
(`ui/editor/scenarios.py`) and the map picker (`ui/editor/mappick.py`).

## Impact

- `src/fights/ui/editor/worlds.py` (the form's layout, the details), a new `src/fights/ui/editor/world_placer.py` (the
  placer widget: drawing, keys, marking), `src/fights/ui/editor/mappick.py` (the marks shared with the placer),
  `src/fights/ui/editor/world_groups.py` (`GroupFields`) (its fields shown in the details); `editor.py`'s
  `--open` target.
- No data or engine change: the world file's shape is unchanged; the world lint is reused as is.
- Tests: `tests/test_editor_worlds.py`, `test_editor_roads.py`, `test_editor_roam.py`, `test_editor_arcs.py` and
  `test_editor_dm.py` where they drive the removed rows and sections.
- Docs: the manual's editor page (Worlds) and worlds page ("In the editor"), a new editor screenshot of the world
  placer; `docs/dev/ui.md` (the placer's pattern, shared with the scenario placer).
