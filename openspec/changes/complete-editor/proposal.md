## Why

The editor covers actions, the fields of existing sheets and creatures, map painting and placing a scenario's entries.
Several kinds of data still have to be hand-edited as JSON or made elsewhere:

- New characters have to come from the brawl-character skill.
- The common objects can't be edited at all.
- A scenario's win and lose conditions and its reinforcement waves can only be changed in the JSON tab.
- The same goes for a map's cell effects (traps, hazards) and lights.
- Tilesets have no editor.
- Nothing but actions can be deleted.

This change makes every data file the game reads creatable, editable and deletable from the editor, so that a scene
can be built from start to finish without touching JSON.

## What Changes

- **Characters:** create a fighter (name, tier, style, through the builder) or a creature (id, name, type, file).
  Duplicate and delete either. The matchup lists key characters by a stable id, not by position.
- **Objects:**
  - A new "Objects" group lists the common objects (`data/common/objects/`) with a form: name, tags, pick-up
    requirements, damage, damage stat, bleeds, and the to-hit change by distance.
  - Objects can be created, duplicated and deleted.
  - A save mirrors the folder into the skill's `references/common_objects/` and makes the engine reread it.
- **Delete maps and scenarios** (today they are refused):
  - A confirmation names what uses the file: scenarios that name the map, saved fights that are on it.
  - The file is removed on save.
- **Win and lose conditions:** the scenario form gets an Objectives section, one row per objective. It has the type,
  the side, the text, and only the fields the type takes:
  - `who`, picked from the presets' ids;
  - `rounds`, `count`;
  - `zone`, marked on the placer;
  - `object`, picked from the common objects.

  Rows can be added, removed and reordered (the first objective met wins).
- **Preset ids:** the selected preset's fields get an `id` (snake_case, unique in the scenario). It is what "defeat"
  and "protect" name.
- **Waves:** the scenario form gets a Waves section:
  - each wave's trigger (a round; a side entering a zone; a number of a side down) and its message;
  - its fighters, added from the sheets and creatures, each on a cell, in a zone or by an exit, with side, AI and
    lethality.

  The placer draws the selected wave's fighters and zones.
- **Cell effects and lights:**
  - Each legend row gets an effects editor: when, check (stat and DC), conditions, damage, text, once and avoid text.
    It also gets `spent_name`, `light` and `light_color` fields.
  - Effects are no longer JSON-only.
- **Tilesets:**
  - A "Tilesets" group lists `data/tiles/*.json` with a tileset form:
    - tiles: name, glyph, fg, bg, variants, checker, join, lines, light and light colour, with a live swatch;
    - the default rules, the floor tile and the object rules;
    - the side colours and the overview colours.
  - New tile (optionally added to every tileset at once), rename, duplicate and delete.
  - New tileset as a copy of one. The shipped dark, light and ascii can't be deleted.
  - The painter and the placer redraw with the edited tileset.
- **Placer fix:** the scenario placer shows the whole map whenever it fits. Today Night Alley (32x12) is cut off at a
  200x50 terminal.
- **One dispatch for New / Copy / Delete** (buttons and ctrl+n): they act on whatever kind of record is open or
  highlighted (action, fighter, creature, object, map, scenario, tileset, tile).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `editor`:
  - create, duplicate and delete for characters, objects, maps, scenarios, tilesets and tiles, and stable matchup keys;
  - the object form, the objectives and waves sections, preset ids, the legend effects and lights, and the tileset
    form;
  - the placer showing whole maps.
- `balance-analysis`: lint for common objects (`lint_object()`) and for tilesets (`lint_tileset()`), which the editor
  uses to block saves.

## Impact

- `editor.py`:
  - `Owner`/`MapDoc`/`ScenarioDoc` deletion flags;
  - new `ObjectDoc` and `TilesetDoc`;
  - new dialogs: `NewFighterScreen`, `NewCreatureScreen`, `NewObjectScreen`, `NewTileScreen`, `NewTilesetScreen`;
  - `action_new` / `action_copy` / `action_delete` dispatch;
  - `action_save` creates and removes files;
  - the object and tileset forms, the objective and wave rows, the legend effect rows;
  - `matchup_options()` keys;
  - the placer's fit.
- `engine/balance.py`: `lint_object()` and `lint_tileset()`; `lint_scenario()` already covers objectives and waves.
- `engine/tilesets.py` and `ui/mapview.py`: a way to drop a tileset from their caches after a save.
- Tests: `tests/test_editor.py` (the `data` fixture copies objects and tiles too), `tests/test_balance.py` (the new
  lint).
- Docs:
  - `docs/dev/editor.md`, `docs/dev/balance.md`;
  - the manual's editor pages, with their screenshots, and its field references (`docs/manual/generate.py`).
