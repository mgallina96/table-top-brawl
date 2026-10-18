## Context

- **Maps in the editor:** `MapDoc` (a `Source` with `kind="map"` plus undo/redo stacks), `load_maps()`, the "Maps" tree
  group (`maps_node`), `select_map()` switching `#forms` to `#form-map` (`MapForm`), `MapPainter` (a `MapView` subclass
  with its own `Viewport`, keys to move and pan), `NewMapScreen`, `add_map()`, `map_problems()`, atomic saves in the
  file's own layout (`Source.layout`).
- **Scenarios** (`add-scenarios`): `schema.Scenario`, `R.load_scenario()`, `R.scenario_catalog()`,
  `balance.lint_scenario(data, path, *, grid_for, sheet_for, creatures, objects)`.
- **The editor holds** every common action, creature template, sheet and map in memory (`owners`, `maps`), so lint can
  see unsaved edits.

## Goals / Non-Goals

**Goals:**
- Build and change a scenario without counting cells or typing paths.
- Lint as you go, with unsaved edits of maps, sheets and creatures counted.
- Same habits as the map editor: undo/redo, the JSON tab, New/Copy, ctrl+s refusing errors.

**Non-Goals:**
- Win conditions and reinforcements (planned after).
- Playing a scenario from the editor.
- Editing the map from the scenario form (the map has its own form).

## Decisions

### 1. Documents and the tree

- **`ScenarioDoc`:** a `Source` with `kind="scenario"`, undo/redo stacks of whole-scenario snapshots (`UNDO_MAX`),
  identity = path. `load_scenarios(root)` reads every file `R.scenario_catalog()` lists; a JSON object the schema
  rejects still opens (its lint says why), anything else is skipped with a notification.
- **The tree:** a "Scenarios" group after Maps (`scenarios_node`), a node per file labelled with the name (plus the
  relative path for a subfolder file). Highlighting one calls `select_scenario()`: `mode = "scenario"`, `#forms` shows
  `#form-scenario`, matchups hidden.

### 2. The form

- **Header fields:** name (`Input`), briefing (`TextArea`), map (`Select` of the editor's maps by name, the value
  written as the path relative to the maps folder when it is inside it, else relative to the scenario's folder), tags
  (csv).
- **`ScenarioPlacer`** (a `MapView` subclass like `MapPainter`): draws the chosen map from the editor's in-memory record
  (`R.grid_of()`), with the editor's tileset:
  - presets as fighters (stand-in sheets with their name, side and cell), in side colours by `side_colors`;
  - slots as `S1`, `S2`… (in their side's colour, grey without one), at their cell, or shown in the zone's legend line
    when they have none;
  - objects by the tileset's object rules;
  - each slot zone shaded with `ZONE_BG`, the selected entry's cell or zone with the cursor's background.
- **The entry list** (`#entries`, an `OptionList`): "Preset: Guard dog (dogs, AI) 22,4", "Slot S1: First in (players)
  zone 1,3–4,6", "Object: iron pipe 6,6". Selecting one moves the cursor to it.
- **The entry fields** under the list, for the selected entry: side (`Input`), AI (`Checkbox`), lethality (`Select`,
  unset = the sheet's own), label (slots only). Only touched values change, as in the other forms.

### 3. Keys on the placer (`HELP_GROUP` "Scenario")

- `f`: `PresetPickScreen`, a list of the editor's fighters (by name) and creatures (by id); the pick is added on the
  cursor cell (refused on a blocking or taken cell, with the lint's words).
- `s`: a slot on the cursor cell, labelled "Slot N", on the side of the selected slot if one is selected.
- `o`: a list of the common objects; the pick goes on the cursor cell.
- Enter / click: moves the selected entry to the cursor cell (refused like `f`).
- `z`: marks the selected slot's zone: Enter on two opposite corners; every slot of its side takes the zone and loses
  its `at`; Esc cancels. With no side: "a zone needs a side".
- `c`: clears the selected slot's cell and zone (placed in the fight like anyone without a cell).
- Delete: removes the selected entry.
- ctrl+z / ctrl+y: undo / redo (one step per key, per field edit, per JSON apply).

### 4. Lint and summary

- `scenario_problems(doc)` = `B.lint_scenario(doc.data, doc.path, grid_for=<the editor's map record by resolved path>,
  sheet_for=<the editor's sheet by resolved path>, creatures=<its templates>, objects=<the common objects>)`, debounced
  0.2 s like `map_changed()`.
- The summary: the map, who is in it by side (presets and slots), each zone's free standable cells against its slots,
  and the objects.

### 5. New, Copy, Save

- **New** (ctrl+n with a scenario or the group highlighted): `NewScenarioScreen` (name, a map `Select`), refusing an
  empty or taken name and an existing `<scenarios>/<slug>.json`; the new scenario has no entries.
- **Copy:** "<name> copy" in `<slug>_copy.json` (numbered when taken).
- **Save:** ctrl+s refuses while any changed scenario has lint errors (`blocking_errors()`); a scenario is written
  atomically, compact (fields and each entry on one line, like the maps' compact layout), or in its file's own layout
  when that gives it back unchanged. Delete does nothing for scenarios (as for maps).
- **The JSON tab** shows the whole scenario; Apply replaces it (one undo step) and rebuilds the form.

## Risks / Trade-offs

- **Stand-in sheets for slots** in the drawing: the drawing code must not treat them as real fighters (no HP fade, no
  markers). They are built fresh for each redraw.
- **Path writing:** the map and sheets are written relative so the files stay portable; a scenario saved outside
  `scenarios/` still resolves through the scenario's folder.

## Open Questions

None.
