# The UI: fight screen, map drawing, editor

Behaviour is in `openspec/specs/fight-screen` (map drawing included) and `openspec/specs/editor`. This file holds why the two Textual apps are shaped as they are and what bites. Engine rules: [engine.md](engine.md). Map rules: [grid.md](grid.md). Tests: [testing.md](testing.md).

## Structure

- **The fight is drawn from its presenter** (`web-fight`): `FightLogic` (`fights.present.fight.logic`) is the turn
  flow, the order, the AI's turns, the roster, the scenario, the settings; `FightPresenter`
  (`fights.present.fight.screen`) is `FightLogic` plus `Presenter`, and `FightApp` is a `PresenterApp` whose one
  screen (`FightScreen`) draws that presenter through the Textual adapter, as the browser and the harness do. What
  the logic touches on a screen goes through the host's side named on `FightLogic` (`part(id)`, `apply_layout()`,
  `later()`, `in_worker()`, the dialogs' `open_*()`); the parts (`fights.present.fight.parts`) are what the view
  reads. `FightApp` keeps Textual's side: the fight's Textual bindings (`KEY_GROUPS`, so an owner's `BINDINGS` and
  `check_action()` join them as before), the theme's tileset, the clipboard of a selection, and the dialogs' Textual side:
  every dialog is a presenter of `fights.present.fight.screens` drawn by the adapter (`screen_of()`; `FightDialog`
  draws the fight below after each of the dialog's events), and `KeysScreen` is `KeysPresenter` drawn. `ScenarioApp`
  is a `PresenterApp` over `ScenarioProgram`; `F.SlotScreen(sc, options, given, back=)` is still what a native app
  (a campaign, a world) pushes, and its Enter ends that app with the scenario and the sheets.
- **No compatibility layer: the fight is `app.fight`.** `FightApp` and its subclasses (`MatchApp`, `StepApp`,
  `PlaceApp`, `PeaceApp`) are shells: every override of the fight's logic is a presenter's (`MatchFight`,
  `StepFight`, `PlaceFight`, `PeaceFight`), and the fight's state is read and written on `app.fight`, never on the
  app (`app.board` is an AttributeError; `app.over = True` sets an app attribute nobody reads). Each of the fight's
  Textual bindings (`KEY_GROUPS`) runs the presenter's action of its name (`F.FIGHT_ACTIONS`, generated actions that
  call `app.fight.action_<name>()` then `redrawn()`; a presenter's `KY.Skip` is Textual's `SkipAction`), so an
  owner's `BINDINGS` and `check_action()` still join them. The fight's dialogs are pushed by the presenter through
  its context (`ctx.push()`, as on the web host); `FightApp.screen_of()` draws them with their classes (`F.DIALOGS`,
  their first view at the screen's size) and any other with its registered screen (`F.DRAWN`). `app.query()` looks in
  the fight's screen (`_get_dom_base()`), so `query_one("#actions")` is the adapter's list. Pitfalls: a test that
  changes the presenter from outside an event (`app.fight.actions.set_target(...)`) calls `app.redrawn()` before it
  looks at the widgets; a test helper shared by the harness and Textual takes the presenter as `fight_of(app)`
  (`app.fight` for a `FightApp`, the presenter itself on the harness); a write to a widget the presenter draws
  (`#act`'s `disabled`) is lost at the next draw, so write the part (`app.fight.part("act").disabled`); "a dialog
  is up" is `dialog_open()`, not the screen stack's length (the fight's screen is over the default one).
  `FightApp.PRESENTER` is the presenter class an app builds (with `presenter_args`), `FightApp(presenter=...)` draws
  one built already (a flow's).
- **The tournament and the campaign are presenters** (`web-campaign-tournament`): the bracket (`Bracket`), a match
  (`MatchFight`), the party picker (`Party`), the campaign screen (`Campaign`) and a step (`StepFight`), their text,
  set-up and flows (`TournamentFlow`, `CampaignFlow`) are in `fights.present.tournament` and
  `fights.present.campaign`, re-exported by `ui/fight/tournament.py` and `campaign.py`, whose apps are shells:
  `TournamentApp`, `PartyApp` and `CampaignApp` `PresenterApp`s (their screens `BracketScreen`, `PartyScreen`,
  `CampaignScreen`), `MatchApp` and `StepApp` `FightApp`s over `MatchFight` and `StepFight`. `play()` runs the flow
  one app per screen (`presenter_host.run_flow()`). `StepApp` is the base of the world's `PlaceApp` and `PeaceApp`,
  shells over `PlaceFight` and `PeaceFight` (`fights.present.world`): no subclass app defines a FightLogic override
  any more, so the presenter's hooks are FightApp's dialogs alone. The world screen, the DM app and the world's
  dialogs are presenters too (`WorldApp`, `DMApp`: `PresenterApp`s), and `play()` runs `WorldFlow` one app per
  screen.
- **The map, the log and the strip are in panes**: the border, its title and the focus colour are the pane's
  (`#mappane`, `#logpane`, `#strippane`), the widget inside (`#map`, `#log`, `#strip`) has none; a test that measures
  or clicks "inside the border" goes through the pane. The map's state is the presenter's `MapState`
  (`app.part("map")`: the window, the cursor, the title and the text Board draws, `render()`), which the adapter's
  `MapView` shows; in `FightApp` a motion's frames are stepped on the app's timers (`whole_motion` off), as before.
  The border titles reach Textual as written (`markup_titles`: `[cost]` is Textual markup, with its own look).
  A test that patches a moved module's constant patches `fights.present.fight.<module>` (`AUTO_ROUNDS`, `STRIP_KEEP`,
  the board's `map_text`).
- Two apps on the engine: `src/fights/fight.py` (`FightApp`, the pickers and modal screens, `ScenarioApp`) and `src/fights/editor.py` (`EditorApp`). Each hands its work to **areas**, plain objects or widgets built in `__init__` and reached as attributes: `app.board`, `app.actions`, `app.roster`, `app.log_strip`, `app.autoplay` for the fight screen (`src/fights/ui/fight/`), `app.map_form`, `app.records`, ... for the editor (`src/fights/ui/editor/`). Tests call `app.<area>.<method>()`.
- Code both apps need lives in `src/fights/ui/` itself (`mapview.py`, `ticks.py`, `presenter_host.py`: the adapter that draws a presenter) or in the engine; the two area packages never import each other or the other app (`tests/test_layout.py`). The engine never imports Textual.
- `fight.py` re-exports the names it held before the split (`F.Selector`, `F.StripLog`, ...). A test that patches a constant patches the module that reads it now (`fights.ui.fight.log.STRIP_KEEP`, `fights.ui.fight.auto.AUTO_ROUNDS`), not the re-export.
- `start.py` is the start menu's app (`StartApp`, a `PresenterApp`: its screens are presenters in `src/fights/present/start/`, see [presenters.md](presenters.md)) and the loop (`main()` sends a command line that names a target straight to a fight, a scenario or a tournament); `tournament.py` is `TournamentApp` and the per-match app; `campaign.py` is the party picker, `CampaignApp` and the per-step app (a campaign's slot screen is the scenario's `SlotScreen` on the living party), all shells over `fights.present.tournament` and `fights.present.campaign`. All are imported lazily, so a plain fight pays for none of them.
- Panel keys (a key on every pane's border, `src/fights/ui/panels.py`; `Panel` and `title_with_key()` live in `fights.present.keys`) are described under "Panel keys" below.
- Checkboxes and selection lists are `Tick` and `TickList` (`ticks.py`): Textual's own draw an X whether on or off. `tests/test_layout.py` fails on a raw one.

## Why the apps are split into areas

`FightApp` and `EditorApp` compose areas (`ui/fight/*.py`, `ui/editor/*.py`) instead of growing: new code goes into the area it belongs to, and an area that needs another area's state asks the app, not the other way round. `Undo` is built by `LogStrip` for exactly this reason: it trims the strip and the narration log. There is no coupling or complexity gate (pyscn is an on-demand tool).

## The fight screen

- **Where its logic lives (web-fight, in progress).** The Textual-free parts have moved to `fights.present`: the setup's helpers (`fights.present.fight.setup`: zones, misfits, the scenario's fighters, the sheets loaded, the fight's folder, the map picker's preview), the scenario screens' helpers (`fights.present.scenario`), the words (`fights.present.fight.text`), the layout, the panel table and the roster's drawing (`layout.py`, `keys.py`, `roster.py` there). `fights.fight` and `ui/fight/{text,layout,keys,roster}.py` re-export every name (the old modules copy the new one's namespace, private names included), so `F.scenario_setup` is the moved object; `tests/test_fight_setup.py` checks every `F.<name>` a module of `src/` reads. The turn panel's `Selector` and the log's `SelectableLog` are in `ui/widgets.py` (the adapter draws the kit's `Selector` and `Log` with them). The fight presenter and its areas are `fights.present.fight` (see the first item).
- **Layout.** `screen_layout()` (`fights.present.fight.layout`) is the arithmetic of the layout as a plain function of the terminal's size; `FightApp.layout()` calls it. Keep it pure: the tests and the manual's screenshots feed it sizes.
- **Keys.** Bindings are declared in named groups (`KEY_GROUPS`) and `FightApp.BINDINGS` is the flattened table, so a new key goes in a group. The footer shows only the spec's keys; the manual's key reference is generated from the groups.
- **The log.** Every log line goes to the fight folder's `log.txt` (never trimmed); the narrator's lines also go to `narration.txt` through `NarrationLog`, the one place a narrator line is kept. The big map's strip keeps the last 200 lines of each kind, each stamped with `session.seq` so an undo can drop what came after the kept entries.
- **Turn bookkeeping.** The order, the actor, the turn number, the round and the scenario's progress are the state's `turns` and `scenario`, written by `Undo.sync_turns()` at the top of every `save_settings()`, and with `begin=True` when a turn starts. A resume reads them back (no new initiative roll); a fight saved before them is rolled as before.
- **Undo** (`u` / `ctrl+z`): the engine takes the last played turn back (`Session.undo_turn()`, see [engine.md](engine.md)); the screen then restores what it keeps beside the state: the picks, summaries, the AI's notes, the held callouts, the narration file's last paragraph (`NarrationLog.take_back()`, atomic, keeps the file's newlines) and the strip's summaries stamped after the kept entries. Refused while the AI is thinking, in a recorded tournament match (`FightLogic.undo_refusal()`, which `MatchFight` overrides), and with nothing to take back. Auto-play is cancelled first and left paused. Not undone: the delay, lethality, zones, the AI's memory, the dice generator, spawned creature sheets.
- **Mid-fight roster.** Leaving takes the fighter off the map and out of the order (the turn index adjusts); a joiner rolls initiative and slots in (`slot_in_order()`, also used by a resume that finds someone missing from the saved order).
- **The AI plays off the UI thread.** `think()` runs in a worker and `thought()` lands the result; undo, quit and a roster change must cancel or ignore a result that arrives late. A fight whose AI plays itself is never idle, so tests wait with `until()`.
- **Tournaments.** The engine side is in [scenarios.md](scenarios.md). On screen, `TournamentFlow` builds a match (`MatchFight`) per match from the record (`saved_match()` rebuilds one on resume from the match's recorded fighters and sides); a finished match's result is recorded once, which is why undo is refused in it.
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

- **Where it lives.** The drawing and the widget's logic are Textual-free, in `fights.present.map` (`draw.py`: the
  drawing, the window, the overview, motion and callouts; `state.py`: `MapState`, the keys, the mouse, the motion
  and the held callouts on a clock it is given; `describe.py`: a cell in words). `ui/mapview.py`'s `MapView` is a
  shell over a `MapState` (its fields are the state's, its actions forward, the state's events become its
  callbacks) and re-exports every name of the drawing. A test that patches a motion or callout constant patches
  `fights.present.map.draw`.
- `map_text()` draws the pane; `draw_cell()` draws one cell from a **tile** (`engine/tilesets.py`; `ascii` reads glyphs from the map file because the engine's grid keeps none). A tileset's glyphs must be single-width (wcwidth), which the loader checks.
- Layers, in order: terrain tile, light (a dark map's unlit cells are dimmed, in the fight only; the painter shows them as they are), the ground marks (`ground_marks=`, the state's blood and scorch: a tint, a glyph on bare floor), objects, fighters (a label from the name's first letters), overlays (threat and sight, off by default so the frozen drawing is unchanged), the turn's marks (move path, `to` and `then` destination, shaded cells), the fog (`fog=`, over the content), the cursor and the selection (above the fog). Each layer is a pure function over the grid, so the editor's painter and the onion skin reuse them; the editor passes no ground marks and no fog.
- **Two kinds of marks.** `map_text(marks=)` is the turn's path marks (`preview_marks()`); `ground_marks=` is the state's `marks` (`fights.engine.marks`). The names differ on purpose: the path marks came first and every caller passes them.
- **The fog's clock** (`MapState.fog_clock()`) is a one-shot timer through the map's `set_timer` hook, re-armed by each redraw while `Board.fog_shown()` holds, so it stops by itself when the pane hides or the presenter stops drawing. Tests step it with the harness's clock (`advance()` by `FOG_TICK_S`); a fight on a map with fog always has a timer pending, so a test there can't wait for the clock to run out (`until()` would step the fog forever: wait for a condition). A shot or a test that needs a still fog stops the clock (`fog_clock(on=False)`) and keeps `fog_shown()` False.
- **Motion and callouts are display only.** The engine has already applied the turn. `build_animation()` is given the state before and after and the turn's events (`Moved`, `Fled`, push and landing slides, the move after the action) and returns frames; `callout_specs()` turns the same events into short words, never numbers. Neither may write to the state, and both are skipped on a dry run and when the map isn't showing.
- The `Viewport` is the window: fitted to the pane, refitted on resize, one level at a time on a levelled map. The overview scales through `OvScale`.

## The editor

- **Raw, not loaded.** Every list is read raw into a `Doc`: a `Source` per file (keeps indent, newline style and final newline so a save diffs by the edited lines only), an `Owner` per common file, creature template or sheet, and `MapDoc`, `ScenarioDoc`, `TournamentDoc`, `TilesetDoc` and `ObjectDoc` for the rest. The editor never goes through the engine's loaders, which inject `source` and migrate. Old-format actions and sheets open migrated in memory, marked unsaved with a notice; saving rewrites them.
- **Forms are generated** from `SECTIONS` / `FIELDS` (and the sheet and creature sections): a `Field` is a path, a kind, a label, help and choices. A new field needs a row in the form, help text (the manual's reference is generated from it and fails without), and the schema or the engine does nothing with it.
- **The model out of Textual** (`web-editor-records`, in progress): the documents and loaders (`Source`, `Owner`, `ObjectDoc`, `MapDoc`, ...), the field specs (`Field`, `FORMS`) and the step specs (`step_fields()`, `allowed_kinds()`) live in `fights.present.editor` (`docs.py`, `fields.py`, `steps.py`); `ui/editor/docs.py`, `fields.py` and `steps.py` keep the widgets and re-export every moved name (`tests/test_editor_model.py` checks), so `from fights.ui.editor.docs import Source` still works. A field's value in and out of its widgets is `fights.present.editor.codec` (`to_parts()`, `from_parts()`, `canon()`): `FieldRow.read()`, `write()` and `canon()` only move the codec's parts to and from the widgets, so a new field kind's rule goes in the codec, once.
- **The editor's model** (`fights.present.editor.model.EditorModel`, `app.model`): the records of every kind, the open one (`mode`, `owner`, `action`, ...), the trash, `gen`, the caches and the matchup keys; the lint, `unsaved()`, `blocking_errors()` (every kind's lint on the model, the objects' through `model.lint_hooks`), `save()` (the setting's and the folders' sides through `model.saving`, a `SaveHooks`), `preset_owner()` and `scenarios_naming()`. `EditorApp` reads and sets those attributes through properties (`editor.MODEL_ATTRS`): `app.owners is app.model.owners`, so the map-side forms and the tests read them as before; a new piece of record state goes on the model and into `MODEL_ATTRS`, never on the app. The tree's nodes with stable ids are computed from the model by `fights.present.editor.tree` (held equal to the Textual tree by `tests/test_editor_tree.py`; the Textual editor still builds its own until it runs on the presenter). The step lists' state (`add_step()`, `remove_step()`, `write_list()`, `collect_step()`) and the condition rows (`codec.cond_row_parts()`, `cond_row_entry()`) are pure too; `StepList`, `StepBlock` and `CondRow` run on them.
- **`EditorApp` is a shell over the editor presenter** (`web-editor-records` part 5, `web-editor-scenarios`): a
  `PresenterApp` whose default screen is the editor presenter's (`get_default_screen()`, so `app.query()` and
  `screen_stack[0]` find it as they found the old screen). Every form is the presenter's, drawn by the adapter: the
  record half (the tree, the action, sheet, creature and object forms, the JSON tab, the checks, the figures, the
  folders' tools) and the map side's areas (`ed.areas` by mode: `MapArea`, `TilesetArea`, `ScenarioArea`,
  `TournamentArea`, `CampaignArea`, `WorldArea` in `fights.present.editor`; the last three on
  `fights.present.editor.area.FormArea`, their keys' actions `tn_*`, `cp_*`, `wd_*` run on the area by
  `EditorPresenter.run_action()`; the placers are areas over a `MapState`). There is no native slot, no form
  registry and no hook: an area writes the presenter's state (`problems`, `stats`, `sub_title`, `help`, the tree's
  cursor through `cursor_on()`), the lints are the model's (`blocking_errors()` calls each kind's
  `fights.present.editor.<kind>s.<kind>_problems()`; `lint_hooks` is left for the objects). The one call left to the
  app is `dialog()` (the presenter's `host`): the record half's dialogs are shown in Textual as the editor's own
  screens of the same spec (AskScreen and its New fighter, creature and object kinds, ConfirmScreen,
  FolderPickScreen); every other dialog (the pickers of `fights.present.editor.pick`, New scenario, the legend
  dialog, the map picker) is drawn from its presenter. What the tests and the manual's recipes read of the old forms
  are views (`app.rows`, `app.char_rows`, `app.step_lists`, `app.groups`, `app.maps_node`, an owner's `nodes` and a
  doc's `node` synced after each redraw, `app.records`, `app.object_form`, `app.map_form` and `app.tileset_form`
  in editor.py; `app.scenario_form`, `tournament_form`, `campaign_form` and `world_form` are
  `fights.ui.editor.views.AreaView` kinds in the old modules: `select_<kind>()`, the area's own calls, a placer's
  `MapState` behind `placer()`); an old screen class's name (`PresetPickScreen`, `RoundPickScreen`,
  `MapPickScreen`, ...) is its presenter's class. `tests/editor_harness.py`'s `HarnessEditor` borrows the same
  views. `ui/editor/` holds no editor logic any more: re-exports, those views, Textual's `PickScreen` /
  `DimPickScreen` for FolderPickScreen, `panes.py`'s Esc out of a TextArea; the cut-over deletes it. A new feature
  goes into the presenter, not these views.
- **Pitfalls of the editor on the adapter.** A view built before the presenter's start (the screen's compose)
  has no record open: the action form is empty until `mounted()`. Textual runs every class's `on_mount`, so
  `EditorApp.on_mount` must not call PresenterApp's. A widget's own Changed after the adapter set its value is
  compared with the view (and an Input set by the view is set with its Changed prevented), else every field of a
  newly opened action came back as an edit; an Input is never set back while the user has typed on since the last
  view. App-level priority bindings beat a screen's: ctrl+q is bound on the app too.
- **Effect steps.** The action form's five lists (`before`, `always`, `on_hit`, `on_crit`, `on_miss`) are `StepList`s in `ui/editor/steps.py`: a `StepBlock` per step whose rows come from the step's params model, and a picker offering only the step types the list and the action allow. A list is written back whole when a step changes; an emptied list is removed. A new step type needs no form code, only its model's help strings. A block's title (`EditorPresenter.step_sections()`) is its fold switch: a focusable `Static` with `clickable` (a click is a `Click` in every host: the Textual adapter's `static_class()` posts it, `behave.click()` makes it on the web and in the harness) and Enter or Space bound to `fold_step`; the folded blocks are `folded_steps` (per list, by index, moved by `shift_folds()` when a step is added or removed, cleared when an action opens), never the action's, and a folded block's rows are hidden (`display: none`), not dropped, so folding is a restyle.
- **Saving.** One writer per file, atomic. A common actions or objects file is also written to the skill's mirror folder (`--mirror DIR`, `--no-mirror`); `tests/test_shipped_data.py` checks the mirror matches, so never edit the mirror by hand. A sheet saves the sheet only (a leftover `current_status` is a lint warning).
- **Settings.** The roots are the active setting's `Layers`, never `Path(...)`-wrapped (that drops the inherited
  layers). Each `Source` knows its `origin` (the ancestor it comes from) and `own` (where its override goes); a pool
  file's entries a nearer setting replaces or hides sit in `shadowed`, out of the lists and the lint's siblings.
  `Inherit.before_save()` runs before anything is written: an inherited pool file is diffed against the disk (its
  changed or new entries go to the own `actions.json` / `objects.json` / `creatures.json`, its missing ones into
  `hide`) and is never written itself; an inherited one-file record just changes its path to `own`. After a hide, the
  setting is activated again so the engine's layers see it. Only the base setting (or a flat root) mirrors.
- **Undo in the editor** is per document: maps keep snapshots of the editable keys, scenarios, tournaments and tilesets snapshot the whole record, and `saved` is the record as on disk, so undoing back to it clears the unsaved mark.
- **New, Copy, Delete** go through one dispatch on the kind of the node last highlighted or the record last opened; names are unique in any case, files are new uuid4 names, and a delete asks first.
- **The map painter** is a `kit.Map` with its owner's keys (`MapArea.PAINTER_BINDINGS`) that never draws
  fighters, its overlays `paint_text()` over `map_text()`; shapes use Bresenham lines, the first press sets an anchor. A levelled map is painted from the whole levelled grid, and the scenario placer converts cells with the engine's `to_cell` / `zone_to_cells`, so a level the map lacks is None, not an error.
- **The world placer** (the world area's `kit.Map` over its MapState `wd-placer`, its keys `fights.present.editor.world_placer.PLACER_BINDINGS`, its overlays `world_placer_text()`) follows the scenario placer's pattern: the area answers its keys, the map knows nothing of the world file, and zone marking (two Enters or a drag, Esc) is the area's `marking` state. The picker and the placer number a map's things through the same `Mark` list (`marks_on()`, `mark_numbers()`), so a number on the map, a row of the list and a picker's label always agree. The selection is by ids (`("entry", id)`, `("road", id, end)`, ...), never list indices: an edit that removes or reorders a list can't leave the details on the wrong thing, a stale selection becomes none (`valid_selection()`), and a field that renames the selected thing must move the selection to the new id before its `edit()` runs (the change finds the record by the old id it captured). Delete takes an entry off the map but keeps its place or map, unplaced: places are what NPC homes, arcs and dialogue effects name, and deleting a way down must never delete a subtree of maps; `remove place` is the explicit removal. Making a thing (`p`, `m`, `r`, `g`) is a small state machine (`making`, then the pickers in turn) whose last step applies one `edit()`, so the undo history and the lint see one change.
- **Workers.** Stats and rating run in workers; their results land back on the UI thread; a result for a record no longer selected must be dropped, not shown.

## Pitfalls

- A test that starts an app carries `tui_editor` or `tui_fight` (the conftest guard fails it otherwise).
- Never assert after a bare pause; wait through `tests/tui.py`.
- A rename in the editor must also fix the matchup keys and anything that holds the name; fights hold ids, so a sheet rename no longer loses fight state.
- `F.DELAY` and the other app-level constants stay on the app; area constants live in their module.
- Changing what the screen shows: update the manual page, run `docs/manual/generate.py`, and rerun the screenshots it affects (`docs/manual/screenshots.py --only NAME`).
