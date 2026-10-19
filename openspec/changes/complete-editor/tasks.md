## 1. Groundwork

- [x] 1.1 `new` and `deleted` flags on `Owner` (and `MapDoc` / `ScenarioDoc` gain `deleted`). Hide deleted records from
  the tree, the matchup lists and every picker. `action_save` writes new files, unlinks deleted whole-file records and
  rewrites the file of a deleted entry.
- [x] 1.2 Stable matchup keys (`sheet:<path>`, `creature:<file>#<id>`) in `matchup_options()` / `fighter_for()`;
  `rebuild_matchups()` after add, delete and rename; a deleted selection falls back to `base:5`.
- [x] 1.3 One dispatch for New / Copy / Delete and ctrl+n, by the highlighted node, else the open form (design
  decision 3). Delete always confirms and says it happens on save.
- [x] 1.4 The `data` fixture of `tests/test_editor.py` also copies `data/common/objects/` and `data/tiles/`.
  `make_app()` passes them and a mirror folder inside `tmp_path`.

## 2. Characters

- [x] 2.1 `NewFighterScreen` (name, tier, style): build the sheet with `balance.builder().build()`, or with
  `balance.derived()` and the tier budget when the skill isn't there. Refuse an empty name, a taken name (any case)
  and an existing `<fighters>/<slug>.json`. The new sheet is selected, dirty, and written on save.
- [x] 2.2 `NewCreatureScreen` (id, name, creature type, existing or new file): refuse non-snake_case and taken ids.
  The template has stats 5 and no actions. A new file is written as `{"creatures": [...]}`.
- [x] 2.3 Copy a fighter (new name and file, fresh status) and a creature (`<id>_copy`).
- [x] 2.4 Delete a fighter or a creature. The confirmation lists the scenarios that name it. A file emptied of its
  creatures stays.

## 3. Objects

- [x] 3.1 `ObjectDoc` and the "Objects" group after Fighters, loaded raw from `--objects DIR` (default
  `R.COMMON_OBJECTS_PATH`).
- [x] 3.2 `OBJECT_SECTIONS`: name, tags, requires (per stat), damage, damage_stat, bleeds, range_mod rows.
  `test_form_covers_every_field` covers `schema.GameObject` (every field but `at`).
- [x] 3.3 `balance.lint_object(o, other_names=())`: errors and warnings per the balance-analysis delta. The right
  panel and `blocking_errors()` use it.
- [x] 3.4 New (name, file), Copy and Delete. The confirmation and the rename warning list the scenarios that name the
  object.
- [x] 3.5 Save: own format, mirror into `<mirror>/../common_objects/` (`--no-mirror` turns it off), reset
  `R._COMMON_OBJECTS`. The scenario lint and the object pickers use the in-memory objects.

## 4. Deleting maps and scenarios

- [ ] 4.1 Delete a map. The confirmation lists the scenarios the editor holds that name it, and the saved fights in
  `paths.LOGS` whose `fight.settings` `map` is its absolute path (read only). On save: unlink the file and run
  `R.forget_map()`.
- [ ] 4.2 Delete a scenario; on save, unlink it.

## 5. Scenario rules

- [ ] 5.1 Preset `id` in the selected preset's fields (snake_case, unique, empty = removed). Renaming it updates the
  `who` lists in the same undo step.
- [ ] 5.2 Objectives section:
  - one row per objective: type, side (the scenario's sides or free text), text, and the fields
    `schema.OBJECTIVE_TAKES` lists;
  - add, remove, up and down;
  - a type change drops the fields the new type doesn't take;
  - the default shown when the list is empty;
  - one undo step per edit.
- [ ] 5.3 Waves section:
  - each wave's trigger kind and fields, its message, add and remove;
  - wave fighters in the entry list and drawn on the placer;
  - `w` adds a wave, `f` with a wave selected adds a fighter to it, `z` marks the zone of the selected slot,
    objective, trigger or wave fighter.
- [ ] 5.4 Compact layout: new objectives and waves are written one per line (`SCENARIO_COMPACT`); the shipped
  scenarios round-trip byte for byte.

## 6. Legend effects and lights

- [ ] 6.1 `LegendDetailScreen` from a "more…" / "effects (N)" button on each `LegendRow`: the effects rows (when;
  check stat and DC; conditions through the `conds` rows with no margin; damage, text, once, avoid text), plus
  spent_name, light and light_color with a swatch.
- [ ] 6.2 Apply writes only touched keys as one undo step. The schema's messages show in the dialog and block Apply.

## 7. Tilesets

- [ ] 7.1 `TILESETS_PATH` from `paths.TILES` and `--tilesets DIR`. Load each tileset raw into a `TilesetDoc`, under
  a "Tilesets" group after Scenarios.
- [ ] 7.2 Tileset form:
  - the tile list drawn in each tile's look, and the tile fields (glyph checked with wcwidth, colours, variants,
    checker, join, lines, light, light_color);
  - floor, default rules and object rules (rows, up, down, add, remove; the last stays catch-all);
  - side colours, `side_sample`, `braille`, overview colours;
  - a preview strip;
  - one undo step per edit.
- [ ] 7.3 Tiles:
  - New tile (snake_case, untaken, "add to every tileset" ticked by default) and Copy;
  - Rename across tilesets, their floor and default rules, and the maps the editor holds, after one confirmation;
  - Delete, refused for the floor tile and for a tile a default rule names, else the confirmation lists the maps that
    name it.
- [ ] 7.4 New tileset as a copy of the highlighted one. Delete, refused for `tilesets.TILESETS`.
- [ ] 7.5 `balance.lint_tileset(data, others=())` per the balance-analysis delta. The right panel and
  `blocking_errors()` use it, with the other tilesets as `others` (ascii aside).
- [ ] 7.6 Live drawing: when the editor holds the `--tiles` tileset, the painter, the placer and the tile pickers draw
  with the in-memory record (debounced 0.2 s). On save, a new `tilesets.forget(path)` clears the tileset caches and
  mapview's layout caches. Round trip: untouched tilesets are byte for byte.

## 8. The placer shows whole maps

- [ ] 8.1 Reproduce in a test: Dogs in the Alley at 200x50 must draw all 32x12 cells of Night Alley. Fix the fit
  (`ScenarioPlacer`'s `Viewport` and the pane's size). The warehouse at 80x24 still uses the window or overview as
  today.

## 9. Tests

- [ ] 9.1 Characters: the spec scenarios "New fighter saved", "Not saved, not written", "Taken name", "New creature in
  a new file", "Taken id", "Duplicate a creature", "A sheet deleted on save", "Cancelled", plus the matchup scenarios.
- [ ] 9.2 Objects: "A new throwable" (with the mirror), "Round trip", "Renaming an object a scenario uses", "A taken
  object name refused", "Duplicate an object", deleting the last object of a file.
- [ ] 9.3 Maps and scenarios: "A map a scenario uses" (with a saved fight in a `tmp_path` logs folder named in the
  confirmation), deleting a scenario, quitting without saving leaves both files.
- [ ] 9.4 Scenario rules: "Survive eight rounds", "Type change drops a field", "Protect needs an id", "Naming the
  alpha", "A wave at round three", "Adding a reinforcement", "A digit in the message", round trips of the three shipped
  scenarios.
- [ ] 9.5 Legend: "Broken glass", "Light without a radius", a hidden entry given light refused, the bar's fireplace
  round trip.
- [ ] 9.6 Tilesets: "A pool table in both tilesets", "Live preview in the painter", "Renaming a tile maps use", "A bad
  colour", "A shipped tileset", the floor tile delete refused, round trips of dark, light and ascii.
- [ ] 9.7 `tests/test_balance.py`: the Object lint and Tileset lint scenarios.
- [ ] 9.8 "Night Alley whole at 200x50".
- [ ] 9.9 `uv run pytest -n auto` green, and `tests/stress.sh` after the TUI tests.

## 10. Docs and manual

- [ ] 10.1 `docs/dev/editor.md`:
  - the dispatch, `new` / `deleted` and save-time files;
  - matchup keys;
  - characters, objects, deleting maps and scenarios;
  - objectives, waves, preset ids;
  - `LegendDetailScreen`;
  - tilesets and `tilesets.forget()`;
  - the placer fit.
- [ ] 10.2 `docs/dev/balance.md`: `lint_object()` and `lint_tileset()`. `docs/dev/scenarios.md`: the editor now edits
  objectives and waves (drop "edited in the JSON tab").
- [ ] 10.3 Manual pages:
  - `docs/manual/editor.md` (new, copy, delete per record kind, the Objects and Tilesets groups, the new keys);
  - `docs/manual/characters.md` and `creatures.md` (making one in the editor);
  - `objects.md` (the object form);
  - `maps.md` (effects and lights in the legend dialog; tilesets and tiles);
  - `scenarios.md` (objectives, waves, preset ids, the placer keys `w`, `f` on a wave, `z`).
- [ ] 10.4 `docs/manual/generate.py`: an `object-fields` section (objects.md) from `OBJECT_SECTIONS`, and the new placer
  keys in the key reference. Rerun it.
- [ ] 10.5 Screenshots:
  - rerun `editor-action`, `map-painter` and `scenario-placer`;
  - add the recipes `editor-object`, `legend-effects`, `scenario-objectives` and `tileset-editor`, and shoot them.
- [ ] 10.6 `CLAUDE.md`: the editor command line (`--objects`, `--tilesets`).
