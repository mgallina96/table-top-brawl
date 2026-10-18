## Why

`add-scenarios` makes scenarios JSON files. Writing one by hand means counting cells on the map and keeping sheet
paths, creature ids and object names right. The editor already edits actions, fighters, creatures and maps, with a map
painter and live lint: scenarios belong there, placed on the map by cursor.

## What Changes

- **A "Scenarios" group in the editor's tree** (after Maps; `--scenarios DIR`, default `scenarios/`), a node per file.
- **The scenario form:**
  - name, briefing (a text area), map (a `Select` of the editor's maps), scene tags;
  - **a placer:** the scenario's map drawn with the editor's tileset (a `MapView`), with the presets as their labels in
    side colours, slots as `S1`, `S2`… , objects by the tileset's object rules, and slot zones shaded;
  - **an entry list** (presets, slots, objects) beside it; the selected entry's fields under it: side, AI, lethality,
    and the label for a slot;
  - **keys on the placer:** `f` adds a preset (a sheet from the editor's fighters or a creature from its creatures, on
    a small picker), `s` adds a slot, `o` adds an object (from the common objects), Enter or a click moves the
    selected entry to the cursor, `z` marks the selected slot's zone (two corners, Esc cancels; the side's other slots
    take it too), Delete removes the selected entry; ctrl+z / ctrl+y undo and redo.
- **Live lint:** `balance.lint_scenario()` with the editor's in-memory maps, sheets, creatures and objects, so unsaved
  edits count; the summary lists who is in it and the free cells of each zone.
- **New / Copy / Save:** New asks for a name and a map; Copy makes "<name> copy"; ctrl+s refuses while there are
  errors and writes atomically in a compact layout; the JSON tab replaces the whole scenario.
- **Renames elsewhere:** a sheet or creature renamed in the editor keeps scenarios working (they refer to files and
  ids, not names); a scenario naming a map, sheet or creature that's gone shows a lint error.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `editor`: scenarios in the tree, the scenario form and placer, lint, new/copy/save.

## Impact

- **`editor.py`:** `ScenarioDoc`, `load_scenarios()`, `ScenarioForm`, `ScenarioPlacer` (a `MapView` subclass),
  `PresetPickScreen`, `NewScenarioScreen`, `scenario_problems()`, save and dirty handling.
- **`mapview.py`:** drawing labels for slots and presets that aren't fighters yet (`map_text(..., chars=)` already
  takes sheets; slots get stand-in sheets).
- **Tests:** `tests/test_editor.py` (open, place, move, zone, add/remove, undo, lint with unsaved edits, save round
  trip, new/copy, quit with unsaved changes).
- **Depends on:** `add-scenarios` (merged first).
