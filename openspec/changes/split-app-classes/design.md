## Context

- **pyscn on `src/`** (`uv run pyscn analyze src`, with the committed `.pyscn.toml` that spells out the layers): B (76).
  - Complexity 85, duplication 95, coupling 60, architecture 95.
  - The critical findings are all class coupling (CBO above 7).

  | Class | File | CBO |
  | --- | --- | --- |
  | `EditorApp` | `editor.py` (lines 3223–7845, 288 methods) | 37 |
  | `FightApp` | `fight.py` (lines 1905–5076, 200 methods) | 22 |
  | `TilesetForm` | `ui/editor_tiles.py` | 12 |
  | `RosterScreen`, `SlotScreen` | `fight.py` | 11 |
  | `LegendDetailScreen` | `ui/editor_legend.py` | 11 |
  | `ScenarioPickScreen` | `fight.py` | 10 |
  | `MapPickScreen` | `fight.py` | 9 |
  | `FieldRow`, `NewMapScreen`, `NewScenarioScreen` | `editor.py` | 8 |
  | `SpawnScreen`, `SidesScreen` | `fight.py` | 8 |
  | `AskScreen` | `ui/editor_dialogs.py` | 8 |
  | `EffectRow` | `ui/editor_legend.py` | 8 |

- **How pyscn counts:** with `include_imports = true` and `group_namespace_imports = true`, every class a class
  instantiates, annotates with or inherits from counts once, and every module alias (`R`, `B`, `MV`) counts once. A
  screen that composes six Textual containers and widgets is at 6 before it does anything.
- **`EditorApp`'s areas**, from its method names (`select_map`, `refresh_map_form`, `rebuild_palette`, `_legend_*`,
  `apply_size`, `new_map` ... / `select_scenario`, `refresh_placer`, `entry_*`, `wave_changed`, `scenario_add` ... /
  `select_tileset`, `show_tile_fields`, `tile_rule_changed`, `new_tileset` ... / `select_object`, `object_*` ... /
  `field_changed`, `char_field_changed`, `compute_rating`, `compute_stats`, `new_fighter`, `new_creature` ...).
  What spans areas: the tree (`on_mount`, `add_owner_node`, `fill_owner`, `cursor_to`, `on_tree_node_highlighted`),
  selection (`select`, `select_char`), the JSON view (`json_view`, `show_json`, `apply_json`), dirty and save
  (`mark_dirty`, `unsaved`, `blocking_errors`, `action_save`, `_save_docs`, `save_source`), and the New / Copy / Delete
  dispatch (`target_kind`, `dispatch`, `action_new`, `action_copy`, `action_delete`, `confirm_delete`).
- **`FightApp`'s panels**, from its method names: the map (`refresh_map`, `_map_*`, `map_overlay`, `map_marks`,
  `describe_cell`, `map_pick`, `action_rulers`, `action_overlay_cycle`); the log strip (`strip_*`, `redraw_strip`,
  `fit_strip`, `log_line`); the roster (`refresh_roster_text`, `_roster_row`, `full_conditions`, `join`, `leave`,
  `spawn*`, `remove_fighter`); the action and target panel (`rebuild_actions`, `update_detail`, `_detail_*`,
  `rebuild_targets`, `target_*`, `rebuild_compel`, `rebuild_pool`); auto-play (`think`, `thought`, `_apply_thought`,
  `auto_fire`, `play_auto`, `step_delay`, `note_stall`, `vary_pick`, `select_pick`, `rank_with_repeats`); the layout
  (`layout`, `fit_map`, `fit_log`, `fit_window`, `pane_shown`). What spans panels: `__init__`, `compose`, `start` and
  placement, the turn flow (`begin_turn`, `advance_turn`, `start_round`, `do_action`, `_finish_action`, `after_turn`,
  `finish`), the scenario tick and waves, and the settings.
- **Tests** reach into the apps directly: about 700 calls across 91 methods (`app.action_act` 72, `app.by_name` 52,
  `app.select_char` 23, `app.painter` 23, `app.join` 20, `app.placer` 19, `app.map_pick` 17, ...), plus attribute
  reads. `docs/manual/screenshots.py`'s `Do` steps call app methods too.

## Goals / Non-Goals

**Goals:**

- `EditorApp` and `FightApp` each at CBO 15 or less; no class in `src/` above 20.
- Each part of the two apps in a class and module that owns one area, with its own compose and its own event
  handlers.
- Every class still above 7 listed in `docs/dev/` with its reason.
- Nothing observable changes: ids, CSS, keys, layout, screenshots, test assertions.

**Non-Goals:**

- Splitting the screens and forms at 8 to 12 (`TilesetForm`, `RosterScreen`, `SlotScreen`, `LegendDetailScreen`, ...)
  just to get under 7. They are split only where a natural sub-widget falls out of the app split.
- Changing pyscn's thresholds, or `.pyscn.toml`'s CBO settings, to make the numbers look better.
- Any behaviour, layout or wording change, and any engine change.

## Decisions

1. **Areas become Textual widgets that compose their own part of the screen.** An area's widgets, CSS and event
   handlers move into one container class (`Vertical` or `Container`) in `src/fights/ui/`. Its `compose()` yields
   exactly the widgets the app's `_compose_*` method yields today, with the same ids, so CSS, queries and the layout
   are unchanged. Textual bubbles a child's messages through its parent containers first, so an area handles its own
   `Input.Changed`, `Select.Changed`, `OptionList.OptionHighlighted` and `Button.Pressed`, where today the app
   dispatches them by id. A handler that stays at the app is one that genuinely spans areas.

   - Editor, proposed modules (the implementer may merge or rename them, and records it):
     - `ui/editor_records.py`: the action, fighter and creature forms (`FieldRow`, the char fields, the matchup,
       rating and stats);
     - `ui/editor_maps.py`: the map form, painter, palette and legend, size, new / copy / delete map;
     - `ui/editor_scenarios.py`: the scenario form, placer, entries, objectives and waves;
     - `ui/editor_tiles.py` (exists): the tileset area joins `TilesetForm`;
     - `ui/editor_objects.py`: the object form;
     - `ui/editor_tree.py`: the tree and its owner nodes;
     - the JSON view, either its own small widget or kept in the app, whichever the CBO count favours.
   - Fight:
     - `ui/fight_map.py`: the map pane around `MapView` (the overlays, marks, rulers, `describe_cell`, `map_pick`);
     - `ui/fight_log.py`: the log and the strip;
     - `ui/fight_roster.py`: the roster panel;
     - `ui/fight_actions.py`: the action list, targets, compel and pool selectors, and the detail panel;
     - `ui/fight_auto.py`: auto-play, as a plain controller class (timers and the AI worker), not a widget;
     - the layout arithmetic (`layout`, `fit_*`): a plain helper that returns sizes, kept apart from the widgets.

2. **Shared state stays on the app, and areas read it through one typed accessor.** The documents, owners, dirty
   flags and the fight's characters stay where they are on the app. An area that is the only reader or writer of
   some state takes that state with it. Each area class reaches the app through one property typed under
   `TYPE_CHECKING` (`def editor(self) -> EditorApp`), so the import doesn't cycle and the area's CBO counts the app
   once. Areas don't call each other directly; they go through the app or post a message.

3. **The app exposes its areas by name, with no forwarding methods.** `app.maps`, `app.scenarios`, `app.tilesets`,
   `app.objects`, `app.records`, `app.tree` (editor) and `app.board`, `app.log_strip`, `app.roster`, `app.actions`,
   `app.auto` (fight). Each is a `query_one` of the area's id, or the controller object. Tests and
   `screenshots.py` change their call sites to the new home (`app.painter()` becomes `app.maps.painter()`). No
   forwarding methods are left on the app, since they would keep the old surface and hide where things live. A
   method that tests call on the app and that genuinely spans areas stays on the app.

4. **Pure moves, behaviour-preserving.** Methods move with their bodies unchanged, apart from `self.` becoming
   `self.editor.`/`self.fight.` for shared state, and calls to another area going through the app. Timers, workers
   and `call_after_refresh` keep their order. For the fight, `do_action`, `after_turn` and the auto-play cycle are the
   paths the TUI tests time. Keep their sequencing exactly, since a reordered refresh shows up as a flaky test.

5. **The bound is a test.** `tests/test_layout.py::test_class_coupling_bound` runs
   `pyscn analyze --json --select cbo src/` (skipped when pyscn isn't installed, like the complexity test). It asserts
   that no class is above 20, and that `EditorApp` and `FightApp` are at 15 or less. `docs/dev/editor.md` and
   `docs/dev/fight-screen.md` list every class still above 7 with its figure and reason.

6. **Order of work.** The editor first (the larger gain, and its areas are the most separate), one area per commit
   with its tests green. Then the fight screen, one panel per commit. Then the bound test and the docs. A commit that
   can't keep the suite green unchanged, apart from call sites, is reworked, not patched in the tests.

7. **Machine load.** The user's PC is shared: at most one helper agent at a time, `pytest -n 4` at most, one full
   suite at a time, and the screenshot rerun only when nothing else runs. A TUI timing failure seen while the machine
   is loaded is rerun alone before it counts. `tests/stress.sh` hardcodes `-n 16`. It gets a `STRESS_WORKERS`
   environment variable (default 16, so its behaviour is unchanged), and this change runs it as
   `STRESS_WORKERS=4 tests/stress.sh 3`.

## Risks / Trade-offs

- **Event routing.** Moving a handler from the app into an area changes who sees a message first. A message the app
  used to catch for an id inside another area must still reach it. Keep the handler at the app until the
  owning area takes it. Tests that type into inputs and check the side panel catch a miss.
- **Mount order.** An area that reads app state in `on_mount` can mount before the app's `on_mount` has filled it.
  Keep app-level setup in the app's `on_mount`, and have areas refresh from it (as `refresh_map_form` and friends do
  today).
- **Call-site churn in tests.** About 700 calls, but mechanical. The test files are excluded from ruff, and their
  assertions don't change.
- **CBO of the areas.** The map area composes many widgets. If it lands above 20, split its legend or palette into a
  sub-widget (the `legend-entry-panel` change already plans a `LegendPanel`).
- **`legend-entry-panel`** is open and edits the map form. Whichever lands second rebases. This change updates that
  change's design and tasks to name the map area's module and methods.

## Open Questions

None.
