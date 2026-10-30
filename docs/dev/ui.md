# The UI: fight screen, map drawing, editor

Behaviour is in `openspec/specs/fight-screen` (map drawing included) and `openspec/specs/editor`. This file holds why the two Textual apps are shaped as they are and what bites. Engine rules: [engine.md](engine.md). Map rules: [grid.md](grid.md). Tests: [testing.md](testing.md).

## Structure

- Two apps on the engine: `src/fights/fight.py` (`FightApp`, the pickers and modal screens, `ScenarioApp`) and `src/fights/editor.py` (`EditorApp`). Each hands its work to **areas**, plain objects or widgets built in `__init__` and reached as attributes: `app.board`, `app.actions`, `app.roster`, `app.log_strip`, `app.autoplay` for the fight screen (`src/fights/ui/fight/`), `app.map_form`, `app.records`, ... for the editor (`src/fights/ui/editor/`). Tests call `app.<area>.<method>()`.
- Code both apps need lives in `src/fights/ui/` itself (`mapview.py`, `ticks.py`) or in the engine; the two area packages never import each other or the other app (`tests/test_layout.py`). The engine never imports Textual.
- `fight.py` re-exports the names it held before the split (`F.Selector`, `F.StripLog`, ...). A test that patches a constant patches the module that reads it now (`fights.ui.fight.log.STRIP_KEEP`, `fights.ui.fight.auto.AUTO_ROUNDS`), not the re-export.
- `start.py` is the start menu and the pickers (`main()` sends a command line that names a target straight to a fight, a scenario or a tournament); `tournament.py` is `TournamentApp` and the per-match app. Both are imported lazily, so a plain fight pays for neither.
- Panel keys (a key on every pane's border, `src/fights/ui/panels.py`) are described under "Panel keys" below.
- Checkboxes and selection lists are `Tick` and `TickList` (`ticks.py`): Textual's own draw an X whether on or off. `tests/test_layout.py` fails on a raw one.

## Why the apps are split into areas

`FightApp` and `EditorApp` sit at the CBO bound (15). Every new feature that would add a class to an app's own file adds its coupling too, so new code goes into the area it belongs to, and an area that needs another area's state asks the app, not the other way round. `Undo` is built by `LogStrip` for exactly this reason: it trims the strip and the narration log, and building it in `FightApp` broke the bound.

## Class coupling (CBO) above 7

Bounds: no class above 20, `FightApp` and `EditorApp` at 15 or less (`tests/test_layout.py`). Every class above 7 and why it stays; all are UI classes (no engine class is above 7). The reasons are the Textual widgets a form composes plus the engine records it edits, not logic that wants splitting.

- `ScenarioForm` (18), `TilesetForm` (17), `TournamentForm` (16), `MapForm` (12), `ObjectForm` (9): one form per record kind, each composing a dozen widgets (inputs, selects, ticks, lists, the placer or painter) and touching its `Doc` class and the engine's validators.
- `FightApp` (15), `EditorApp` (14): the apps; they compose the areas, the screens they push and the engine modules. Kept at the bound by moving code out, never by raising it.
- `CenterPane` (14): the editor's middle panel, a `ContentSwitcher` over every form.
- `FighterPickScreen` (13), `MenuScreen` (11), `HomeScreen` (8), `TournamentPickScreen` (9), `ScenarioPickScreen` (10), `SlotScreen` (11), `MapPickScreen` (8): start-menu and picker screens; each composes lists, buttons, a preview pane and the catalog it lists.
- `RosterScreen` (12), `SidesScreen` (9), `SpawnScreen` (8), `NewMapScreen` (8), `NewScenarioScreen` (8), `AskScreen` (9): modal dialogs composing inputs and buttons and returning one value.
- `TournamentApp` (11): the bracket screen plus the match app it starts.
- `LegendDetailScreen` (11), `EffectRow` (8), `LegendPanel` (8), `FieldRow` (8), `TileList` (9), `Records` (8): editor parts built from many small widgets (legend effects, one field per row, the tile list, the New / Copy / Delete dispatch).

## The fight screen

- **Layout.** `screen_layout()` (`ui/fight/layout.py`) is the arithmetic of the layout as a plain function of the terminal's size; `FightApp.layout()` calls it. Keep it pure: the tests and the manual's screenshots feed it sizes.
- **Keys.** Bindings are declared in named groups (`KEY_GROUPS`) and `FightApp.BINDINGS` is the flattened table, so a new key goes in a group. The footer shows only the spec's keys; the manual's key reference is generated from the groups.
- **The log.** Every log line goes to the fight folder's `log.txt` (never trimmed); the narrator's lines also go to `narration.txt` through `NarrationLog`, the one place a narrator line is kept. The big map's strip keeps the last 200 lines of each kind, each stamped with `session.seq` so an undo can drop what came after the kept entries.
- **Turn bookkeeping.** The order, the actor, the turn number, the round and the scenario's progress are the state's `turns` and `scenario`, written by `Undo.sync_turns()` at the top of every `save_settings()`, and with `begin=True` when a turn starts. A resume reads them back (no new initiative roll); a fight saved before them is rolled as before.
- **Undo** (`u` / `ctrl+z`): the engine takes the last played turn back (`Session.undo_turn()`, see [engine.md](engine.md)); the screen then restores what it keeps beside the state: the picks, summaries, the AI's notes, the held callouts, the narration file's last paragraph (`NarrationLog.take_back()`, atomic, keeps the file's newlines) and the strip's summaries stamped after the kept entries. Refused while the AI is thinking, in a recorded tournament match (`FightApp.undo_refusal()`), and with nothing to take back. Auto-play is cancelled first and left paused. Not undone: the delay, lethality, zones, the AI's memory, the dice generator, spawned creature sheets.
- **Mid-fight roster.** Leaving takes the fighter off the map and out of the order (the turn index adjusts); a joiner rolls initiative and slots in (`slot_in_order()`, also used by a resume that finds someone missing from the saved order).
- **The AI plays off the UI thread.** `think()` runs in a worker and `thought()` lands the result; undo, quit and a roster change must cancel or ignore a result that arrives late. A fight whose AI plays itself is never idle, so tests wait with `until()`.
- **Tournaments.** The engine side is in [scenarios.md](scenarios.md). On screen, `TournamentApp` builds a match app per match from the record (`saved_match()` rebuilds one on resume from the match's recorded fighters and sides); a finished match's result is recorded once, which is why undo is refused in it.
- **Levels.** `MapView.level` (None without levels) is the window's level; the window keeps to one level's band, and every level layer is gated on the map having levels, so a flat map draws exactly as before.

## Panel keys

A **panel** is a focusable widget that is more than one control; the controls (`CONTROLS` in `ui/panels.py`: buttons, inputs, selects, ticks, the one-line `Selector`s, the tab strip) are reached with Tab inside their panel and get no key. A screen with two or more panels declares `PANELS` (rows of `Panel(id, title, key)`) and binds each key; the border title is made from the row (`title_with_key()`), so a title and its key can't drift apart. A row id may be `a|b` for a key that serves whichever widget is shown (`log|strip`, `painter|placer`).

- **Plain letters, never modifiers.** A text field stops printable keys, so a panel key works whenever no field has the focus and never steals typing. `alt` needs Option-as-Meta on macOS terminals and the editor's `ctrl+` keys are taken. A focused widget's own bindings win over the app's, so a key must differ from every binding active when no field has the focus: that is why the editor's map is `M`, the tiles `T` and the rules `R` (not `m`, `r`, `l`), and why the fight never uses `h j k l`. `test_panel_keys.py` checks the tables against the bindings.
- **Esc leaves a text field** for the panel that holds it, else the tree (the editor, a priority `escape` whose `check_action` is true only in an input, a closed select or a text area of the main screen; an open list closes first, and it must beat `TextArea`'s own Esc). The roster dialog's Esc leaves the path field first, then closes. On the fight screen Esc goes back to the actions from the fighters, details, log and selector lines (`check_action` keeps it off the map and the strip, which have their own).
- **Where the code goes.** The apps gain no class: `FightApp` and `EditorApp` read their table as data (`ui/fight/keys.py`, `ui/editor/panes.py`) and call functions. The Form and JSON keys sit on the tab labels.
- **The log is focusable but not by a click** (`focus_on_click()` is False), so selecting its text never takes the focus from the actions. The strip under the big map has a top border for its title, so `strip_rows()` counts `STRIP_BORDER` on top of the lines.
- **Levels.** `<` and `>` step along `mapview.level_order()`, the order the overview and the editor's level bar draw the levels left to right; change the order there.

## Timers and readiness

- Every timer an app makes goes through its own `set_timer` / `set_interval`, so `tests/tui.py`'s `ManualTimers` can put them in the test's hand (and an app that keeps a `clock` attribute has it replaced too). `tests/test_layout.py` refuses a timed `pilot.pause()` in a test.
- `app.ready` is set once start-up has finished (the fight's map and log fit; the editor's start-up tree cursor). The apps never read it; `start()` in `tests/tui.py` waits for it. A new start-up step that runs after the first paint must come before `ready` is set.
- A widget's initial events fire on mount (a `Select` without a blank takes its first option). A form that writes on change must guard with a ready flag set after its first fill, or the mount overwrites the record (`StepBlock` does).

## Drawing the map

- `map_text()` draws the pane; `draw_cell()` draws one cell from a **tile** (`engine/tilesets.py`; `ascii` reads glyphs from the map file because the engine's grid keeps none). A tileset's glyphs must be single-width (wcwidth), which the loader checks.
- Layers, in order: terrain tile, light (a dark map's unlit cells are dimmed, in the fight only; the painter shows them as they are), objects, fighters (a label from the name's first letters), overlays (threat and sight, off by default so the frozen drawing is unchanged), the turn's marks (move path, `to` and `then` destination, shaded cells), the cursor. Each layer is a pure function over the grid, so the editor's painter and the onion skin reuse them.
- **Motion and callouts are display only.** The engine has already applied the turn. `build_animation()` is given the state before and after and the turn's events (`Moved`, `Fled`, push and landing slides, the move after the action) and returns frames; `callout_specs()` turns the same events into short words, never numbers. Neither may write to the state, and both are skipped on a dry run and when the map isn't showing.
- The `Viewport` is the window: fitted to the pane, refitted on resize, one level at a time on a levelled map. The overview scales through `OvScale`.

## The editor

- **Raw, not loaded.** Every list is read raw into a `Doc`: a `Source` per file (keeps indent, newline style and final newline so a save diffs by the edited lines only), an `Owner` per common file, creature template or sheet, and `MapDoc`, `ScenarioDoc`, `TournamentDoc`, `TilesetDoc` and `ObjectDoc` for the rest. The editor never goes through the engine's loaders, which inject `source` and migrate. Old-format actions and sheets open migrated in memory, marked unsaved with a notice; saving rewrites them.
- **Forms are generated** from `SECTIONS` / `FIELDS` (and the sheet and creature sections): a `Field` is a path, a kind, a label, help and choices. A new field needs a row in the form, help text (the manual's reference is generated from it and fails without), and the schema or the engine does nothing with it.
- **Effect steps.** The action form's five lists (`before`, `always`, `on_hit`, `on_crit`, `on_miss`) are `StepList`s in `ui/editor/steps.py`: a `StepBlock` per step whose rows come from the step's params model, and a picker offering only the step types the list and the action allow. A list is written back whole when a step changes; an emptied list is removed. A new step type needs no form code, only its model's help strings.
- **Saving.** One writer per file, atomic. A common actions or objects file is also written to the skill's mirror folder (`--mirror DIR`, `--no-mirror`); `tests/test_shipped_data.py` checks the mirror matches, so never edit the mirror by hand. A sheet saves the sheet only (a leftover `current_status` is a lint warning).
- **Undo in the editor** is per document: maps keep snapshots of the editable keys, scenarios, tournaments and tilesets snapshot the whole record, and `saved` is the record as on disk, so undoing back to it clears the unsaved mark.
- **New, Copy, Delete** go through one dispatch on the kind of the node last highlighted or the record last opened; names are unique in any case, files are new uuid4 names, and a delete asks first.
- **The map painter** is a `MapView` subclass that never draws fighters; shapes use Bresenham lines, the first press sets an anchor. A levelled map is painted from the whole levelled grid, and the scenario placer converts cells with the engine's `to_cell` / `zone_to_cells`, so a level the map lacks is None, not an error.
- **Workers.** Stats and rating run in workers; their results land back on the UI thread; a result for a record no longer selected must be dropped, not shown.

## Pitfalls

- A test that starts an app carries `tui_editor` or `tui_fight` (the conftest guard fails it otherwise).
- Never assert after a bare pause; wait through `tests/tui.py`.
- A rename in the editor must also fix the matchup keys and anything that holds the name; fights hold ids, so a sheet rename no longer loses fight state.
- `F.DELAY` and the other app-level constants stay on the app; area constants live in their module.
- Changing what the screen shows: update the manual page, run `docs/manual/generate.py`, and rerun the screenshots it affects (`docs/manual/screenshots.py --only NAME`).
