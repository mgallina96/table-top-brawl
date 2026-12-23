# The UI: the web's screens, the fight screen, map drawing, the editor

Behaviour is in `openspec/specs/fight-screen` (map drawing included), `openspec/specs/editor` and the `web-*` specs.
This file holds why the screens are shaped as they are and what bites. The presenters' own rules (the kit, keys,
focus, the context, the harness): [presenters.md](presenters.md). The host, the protocol and the client:
[web.md](web.md). Engine rules: [engine.md](engine.md). Map rules: [grid.md](grid.md). Tests: [testing.md](testing.md).

Since v3 the web is the only front end: the Textual apps ended with v2 (tag `v2-last`; the TUI was frozen at
`tui-last`). What Textual did is kept as syrupy snapshots (`tests/frozen.py`, see [testing.md](testing.md)).

## Structure

- **A presenter per screen.** Every screen is a `Presenter` of `fights.present` (its state, keys and view in plain
  Python); a `Program` chains them (the start menu, a fight, a run, the world, the DM app, the editor). The web host
  (`fights.web.host`: a `Session` per program and tab) runs the program's presenters, sends each view as a component
  tree and its patches, and turns the browser's messages into the presenter's events. The harness
  (`tests/present.py`) runs the same program with no browser: that is where the screens' behaviour is tested.
- **The command lines only serve.** `fights.fight.main()` and `fights.editor.main()` parse the arguments, report a
  setup error on stderr before anything is served, then call `fights.web.server.serve()` with the program the
  arguments name (`serve_start_menu()`, `serve_fight()`, `serve_flow()`, `serve_dm()`). `serve()` prints the address
  (`--port`, a free one by default; `--lan` with a token; `--no-browser`), opens the tab, and returns the program's
  status once every session's program has ended or its tab has been gone past the host's expiry
  (`Server.finished()`; a closed tab is not an ended program, so a reload comes back to it); ctrl+c gives 130.
- **Why the server draws every cell.** The presenters compute the whole view, the map's cells as spans included;
  the client only paints the tree it is sent and reports keys, clicks and sizes. So a screen behaves the same on the
  harness and in the browser, a test needs no browser for what a screen shows, and the client holds no rule.
- **The editor from the DM view.** A tab can't suspend itself as a terminal app did: the world's DM view opens the editor
  as a detached child (`WebContext.launch()`) that serves on its own free port and opens its own tab; the world
  screen stays as it was, says so on its message line (`EDITOR_TAB`), and reads the world again once it is saved.
- **The fight is its presenter.** `FightLogic` (`fights.present.fight.logic`) is the turn flow, the order, the AI's
  turns, the roster, the scenario, the settings; `FightPresenter` (`fights.present.fight.screen`) is `FightLogic`
  plus `Presenter`. What the logic touches on a screen goes through the host's side named on `FightLogic`
  (`part(id)`, `later()`, `in_worker()`, the dialogs' `open_*()`); the parts
  (`fights.present.fight.parts`) are what the view reads. Every dialog is a presenter of
  `fights.present.fight.screens` pushed through the context (`ctx.push()`); `FightDialog` draws the fight below it.
  The keys screen is `KeysPresenter` over `FightPresenter.key_rows()`.
- **The runs and the world are flows of presenters.** The bracket (`Bracket`), a match (`MatchFight`), the party
  picker (`Party`), the campaign screen (`Campaign`) and a step (`StepFight`) are in `fights.present.tournament` and
  `fights.present.campaign`, chained by `TournamentFlow` and `CampaignFlow`; the world screen, its places
  (`PlaceFight`, `PeaceFight`), its dialogs and the DM app are in `fights.present.world`. A subclass of the fight
  changes it by overriding the presenter's methods, never by a hook on a host.
- **The map, the log and the strip are in panes**: the border, its title and the focus colour are the pane's
  (`mappane`, `logpane`, `strippane`), the component inside (`map`, `log`, `strip`) has none. The map's state is the
  presenter's `MapState` (`part("map")`: the window, the cursor, the title and the text Board draws). A test that
  patches a moved module's constant patches `fights.present.fight.<module>` (`AUTO_ROUNDS`, `STRIP_KEEP`, the
  board's `map_text`).
- Panel keys (a key on every pane's border; `Panel` and `title_with_key()` live in `fights.present.keys`) are
  described under "Panel keys" below.

## The one theme

One dark theme, Textual's `textual-dark` frozen at the cut-over: its tokens are in `src/fights/web/theme.json` (what
the server's spans resolve) and `web/client/src/theme.css` (what the client paints), kept by hand and held equal by
`test_the_two_theme_files_agree`. There is no light theme and no shipped `light` tileset: `--tiles` is `dark` unless
it names `ascii` or a file, and the fighters' cards have one set of backgrounds (`ROSTER_BG`).

## The fight screen

- **Layout.** The browser lays the fight screen out (display-switches-client): the presenter's view holds every pane,
  with no size, in one `kit.Panes`, whatever shows, and never knows what does but for `whole` and `unseen`.
  `web/client/src/layout.ts` is the arithmetic as plain functions of the window's size and the panes shown, and `web/client/src/kit/Panes.svelte` a grid of its
  tracks; the replay viewer is laid out by it too, by its panes' roles. A pane out of sight keeps its size and stays in the
  page (`visibility: hidden`), so a log keeps its scroll and a map its window; one hidden with `display: none` loses both.
  Which key shows what: [web.md](web.md), "Who answers a key of the fight screen".
- **The fighters' bar.** `roster_cards()` (`fights.present.fight.roster`) makes a `kit.FighterBar`'s cards from the
  fight, for the fight screen and the replay viewer. A card holds icons and a tooltip's lines, both from
  `condition_items()`: a new condition shows there by itself, and `statusicons.ts` draws its icon.
- **The log's visibility** is `hide_log` in the data root's `settings.json` (`SET.hide_log()`), written when `q` or `l`
  in the page hides it or shows it (a `setting` message).
- **The sides' colours** are given out when the turn begins, down the map's rows and then in the turn order
  (`give_colours()`), before anything is drawn: given as things were drawn, they swapped when the drawing's order did.
- **Keys.** Bindings are declared in named groups (`KEY_GROUPS`, `fights.present.fight.keys`), so a new key goes in a
  group. The footer shows only the spec's keys; the keys screen and the manual's key reference are made from the
  groups.
- **The log.** Every log line goes to the fight folder's `log.txt` (never trimmed); the narrator's lines also go to
  `narration.txt` through `NarrationLog`, the one place a narrator line is kept. The big map's strip keeps the last
  200 lines of each kind, each stamped with `session.seq` so an undo can drop what came after the kept entries.
- **Turn bookkeeping.** The order, the actor, the turn number, the round and the scenario's progress are the state's
  `turns` and `scenario`, written by `Undo.sync_turns()` at the top of every `save_settings()`, and with `begin=True`
  when a turn starts. A resume reads them back (no new initiative roll); a fight saved before them is rolled as
  before.
- **Undo** (`u` / `ctrl+z`): the engine takes the last played turn back (`Session.undo_turn()`, see
  [engine.md](engine.md)); the screen then restores what it keeps beside the state: the picks, summaries, the AI's
  notes, the held callouts, the narration file's last paragraph (`NarrationLog.take_back()`, atomic, keeps the
  file's newlines) and the strip's summaries stamped after the kept entries. Refused while the AI is thinking, in a
  recorded tournament match (`FightLogic.undo_refusal()`, which `MatchFight` overrides), and with nothing to take
  back. Auto-play is cancelled first and left paused. Not undone: the delay, lethality, zones, the AI's memory, the
  dice generator, spawned creature sheets.
- **Mid-fight roster.** Leaving takes the fighter off the map and out of the order (the turn index adjusts); a
  joiner rolls initiative and slots in (`slot_in_order()`, also used by a resume that finds someone missing from the
  saved order).
- **The AI plays off the screen's thread.** `think()` runs in a worker and `thought()` lands the result; undo, quit
  and a roster change must cancel or ignore a result that arrives late. On the harness the workers run when the test
  says so, so a test steps them instead of waiting.
- **Tournaments.** The engine side is in [scenarios.md](scenarios.md). On screen, `TournamentFlow` builds a match
  (`MatchFight`) per match from the record (`saved_match()` rebuilds one on resume from the match's recorded
  fighters and sides); a finished match's result is recorded once, which is why undo is refused in it.
- **Levels.** Every level is drawn (`MapState.levels`, `at_level()`); `MapState.level` (None without levels) is the one the
  browser said it shows, for the cursor and the clicks. Every level layer is gated on the map having levels, so a flat map
  draws exactly as before.

## Panel keys

A **panel** is a focusable component that is more than one control (a list, a scroll pane, a map, a code editor, a
log, a tree, a record form); the controls (buttons, inputs, selects, ticks, the one-line selectors, the tab strip)
are reached with Tab inside their panel and get no key. A presenter with two or more panels declares `PANELS` (rows
of `Panel(id, title, key)`) and binds each key; the border title is made from the row (`title_with_key()`), so a
title and its key can't drift apart. A row id may be `a|b` for a key that serves whichever component is shown
(`painter|placer`).

- **Plain letters.** A text field takes printable keys, so a panel key works whenever no field has
  the focus and never steals typing. A focused component's own
  bindings win over the presenter's, so a key must differ from every binding active when no field has the focus:
  that is why the editor's map is `M`, the tiles `T` and the rules `R` (not `m`, `r`, `l`), and why the fight's
  focused map has keys of its own (`FIGHT_MAP_BINDINGS`) with no letter among them but the view's `v`: with the
  map's `h j k l c z` a letter did one thing on the map and another off it. `tests/test_panel_keys.py` and its `_fight` and `_editor` siblings check the tables against the
  bindings on the harness (`tests/panel_check.py`).
- **The fight's three layers** (the openspec capability `keyboard` has the table): lowercase acts or goes, a capital
  edits, ctrl changes the view. The panels' keys are the lowercase letters, so the view's had to go elsewhere, and ctrl
  is the only layer left that needs no second list. A browser keeps some ctrl keys whatever the
  page does (`KEPT` in `web/client/src/input.ts`: ctrl+n, ctrl+t, ctrl+w), and Chromium ctrl+PgUp and PgDn: a new one is
  tried by hand first, since a browser driven by Playwright hands the page keys the browser would have kept. One that
  doesn't arrive goes on the ctrl+k list.
- **A panel's key is idempotent.** It once cycled (focus, maximise, hide), which punished whoever had forgotten where
  the focus was. Now it only goes there; `z`, `q` and `v` act on the focused panel, whose title says so.
- **The ctrl+k list** is made of the bindings whose key is written `ctrl+k o`: no table of its own, so the manual, the
  audit and the keys screen read them as any other. A new rare setting is such a binding, plus its value in
  `more_value()`.
- **The keys screen presses the key** (`ctx.press()`) and never runs an action itself: a page's key, a host's and a
  disabled one then behave as typed.
- **Esc leaves a text field** for the panel that holds it, else the tree (the editor). The roster dialog's Esc leaves
  the path field first, then closes. On the fight screen Esc goes back to the actions from the fighters, details, log
  and selector lines (the map has its own).
- **The log is focusable but not by a click**, so selecting its text never takes the focus from the actions. The
  strip under the big map has a top border for its title, so `strip_rows()` counts `STRIP_BORDER` on top of the
  lines.
- **Levels.** `<` and `>` (ctrl+`,` and ctrl+`.` in a fight) step along `level_order()`, the order the editor's level bar draws the
  levels left to right; change the order there.

## Timers and readiness

- Every timer a presenter makes goes through its context (`later()` on the fight, the map's own timer hook), so the
  harness's clock owns it and a test advances it (`advance()`); `tests/test_layout.py` refuses a test that waits a
  set time.
- A program's first view is its readiness: the harness returns after the first draw, a browser test waits for the
  client's first paint.
- A form that writes on change must not write while it fills itself: the editor's codec compares with the view, so an
  opened record never comes back as an edit.

## Drawing the map

- **Where it lives.** The drawing and the map's logic are in `fights.present.map` (`draw.py`: the drawing,
  motion and callouts; `state.py`: `MapState`, the cursor and what it may stand on, the looks asked for, the mouse, the
  motion and the held callouts on a clock it is given; the window and the zoom are the browser's, `docs/dev/web.md`; `describe.py`: a cell in words). A test that patches a motion or callout constant
  patches `fights.present.map.draw`.
- `map_text()` draws the pane; `draw_cell()` draws one cell from a **tile** (`engine/tilesets.py`; `ascii` reads
  glyphs from the map file because the engine's grid keeps none). A tileset's glyphs must be single-width (wcwidth),
  which the loader checks.
- Layers, in order: terrain tile, light (a dark map's unlit cells are dimmed, in the fight only; the painter shows
  them as they are), the ground marks (`ground_marks=`, the state's blood and scorch: a tint, a glyph on bare floor),
  objects, fighters (a label from the name's first letters), overlays (threat and sight, off by default so the frozen
  drawing is unchanged), the turn's marks (move path, `to` and `then` destination, shaded cells), the fog (`fog=`,
  over the content), the cursor and the selection (above the fog; the editor's only, a screen's cursor is the browser's). Each layer is a pure function over the grid, so
  the editor's painter and the onion skin reuse them; the editor passes no ground marks and no fog.
- **Two kinds of marks.** `map_text(marks=)` is the turn's path marks (`preview_marks()`); `ground_marks=` is the
  state's `marks` (`fights.engine.marks`). The names differ on purpose: the path marks came first and every caller
  passes them.
- **The fog's clock** (`MapState.fog_clock()`) is a one-shot timer through the map's timer hook, re-armed by each
  redraw while `Board.fog_shown()` holds, so it stops by itself when the pane hides or the presenter stops drawing.
  Tests step it with the harness's clock (`advance()` by `FOG_TICK_S`); a fight on a map with fog always has a timer
  pending, so a test there can't wait for the clock to run out (wait for a condition). A shot or a test that needs a
  still fog stops the clock (`fog_clock(on=False)`) and keeps `fog_shown()` False.
- **Motion and callouts are display only.** The engine has already applied the turn. `build_animation()` is given
  the state before and after and the turn's events (`Moved`, `Fled`, push and landing slides, the move after the
  action) and returns frames; `callout_specs()` turns the same events into short words, never numbers. Neither may
  write to the state, and both are skipped on a dry run and when the map isn't showing.
- A `Viewport` is the cells drawn, one level at a time on a levelled map: the whole level (`Viewport.whole()`), but for
  a still of a part of it (the icon preview's strip).

## The editor

- **Raw, not loaded.** Every list is read raw into a `Doc`: a `Source` per file (keeps indent, newline style and final
  newline so a save diffs by the edited lines only), an `Owner` per common file, creature template or sheet, and
  `MapDoc`, `ScenarioDoc`, `TournamentDoc`, `TilesetDoc` and `ObjectDoc` for the rest. The editor never goes through
  the engine's loaders, which inject `source` and migrate. Old-format actions and sheets open migrated in memory,
  marked unsaved with a notice; saving rewrites them.
- **Forms are generated** from `SECTIONS` / `FIELDS` (and the sheet and creature sections) in
  `fights.present.editor.fields`: a `Field` is a path, a kind, a label, help and choices. A new field needs a row in
  the form, help text (the manual's reference is generated from it and fails without), and the schema or the engine
  does nothing with it. A field's value in and out of its components is `fights.present.editor.codec`
  (`to_parts()`, `from_parts()`, `canon()`), so a new field kind's rule goes in the codec, once.
- **The editor's model** (`fights.present.editor.model.EditorModel`): the records of every kind, the open one
  (`mode`, `owner`, `action`, ...), the trash, `gen`, the caches and the matchup keys; the lint, `unsaved()`,
  `blocking_errors()` (every kind's lint on the model, the objects' through `model.lint_hooks`), `save()` (the
  setting's and the folders' sides through `model.saving`, a `SaveHooks`), `preset_owner()` and
  `scenarios_naming()`. A new piece of record state goes on the model. The tree's nodes with stable ids are computed
  from the model by `fights.present.editor.tree`.
- **The editor presenter** (`EditorPresenter`, `fights.present.editor.presenter`) draws every form: the record half
  (the tree, the action, sheet, creature and object forms, the JSON tab, the checks, the figures, the folders' tools)
  and the map side's areas (`MapArea`, `TilesetArea`, `ScenarioArea`, `TournamentArea`, `CampaignArea`,
  `WorldArea`; the last three on `fights.present.editor.area.FormArea`, their keys' actions `tn_*`, `cp_*`, `wd_*`
  run on the area by `EditorPresenter.run_action()`; the placers are areas over a `MapState`). An area writes the
  presenter's state (`problems`, `stats`, `sub_title`, `help`, the tree's cursor through `cursor_on()`); the lints
  are the model's (`blocking_errors()` calls each kind's `fights.present.editor.<kind>s.<kind>_problems()`). Every
  dialog (the pickers of `fights.present.editor.pick`, New scenario, the legend dialog, the map picker, ask and
  confirm) is a presenter pushed on the context. A new feature goes into the presenter or its area.
- **Effect steps.** The action form's five lists (`before`, `always`, `on_hit`, `on_crit`, `on_miss`): a block per
  step whose rows come from the step's params model, and a picker offering only the step types the list and the
  action allow. A list is written back whole when a step changes; an emptied list is removed. A new step type needs
  no form code, only its model's help strings. A block's title (`EditorPresenter.step_sections()`) is its fold
  switch: a focusable static that is `clickable` and binds Enter or Space to `fold_step`; the folded blocks are
  `folded_steps` (per list, by index, moved by `shift_folds()` when a step is added or removed, cleared when an
  action opens), never the action's, and a folded block's rows are hidden, not dropped, so folding is a restyle.
- **Saving.** One writer per file, atomic. A common actions or objects file is also written to the skill's mirror
  folder (`--mirror DIR`, `--no-mirror`); `tests/test_shipped_data.py` checks the mirror matches, so never edit the
  mirror by hand. A sheet saves the sheet only (a leftover `current_status` is a lint warning).
- **Settings.** The roots are the active setting's `Layers`, never `Path(...)`-wrapped (that drops the inherited
  layers). Each `Source` knows its `origin` (the ancestor it comes from) and `own` (where its override goes); a pool
  file's entries a nearer setting replaces or hides sit in `shadowed`, out of the lists and the lint's siblings.
  `Inherit.before_save()` runs before anything is written: an inherited pool file is diffed against the disk (its
  changed or new entries go to the own `actions.json` / `objects.json` / `creatures.json`, its missing ones into
  `hide`) and is never written itself; an inherited one-file record just changes its path to `own`. After a hide,
  the setting is activated again so the engine's layers see it. Only the base setting (or a flat root) mirrors.
- **Undo in the editor** is per document: maps keep snapshots of the editable keys, scenarios, tournaments and
  tilesets snapshot the whole record, and `saved` is the record as on disk, so undoing back to it clears the unsaved
  mark.
- **New, Copy, Delete** go through one dispatch on the kind of the node last highlighted or the record last opened;
  names are unique in any case, files are new uuid4 names, and a delete asks first. The shipped `dark` and `ascii`
  tilesets can't be deleted.
- **The map painter** is a `kit.Map` with its owner's keys (`MapArea.PAINTER_BINDINGS`) that never draws fighters,
  its overlays `paint_text()` over `map_text()`; shapes use Bresenham lines, the first press sets an anchor. A
  levelled map is painted from the whole levelled grid, and the scenario placer converts cells with the engine's
  `to_cell` / `zone_to_cells`, so a level the map lacks is None, not an error.
- **The world placer** (the world area's `kit.Map` over its MapState `wd-placer`, its keys
  `fights.present.editor.world_placer.PLACER_BINDINGS`, its overlays `world_placer_text()`) follows the scenario
  placer's pattern: the area answers its keys, the map knows nothing of the world file, and zone marking (two Enters
  or a drag, Esc) is the area's `marking` state. The picker and the placer number a map's things through the same
  `Mark` list (`marks_on()`, `mark_numbers()`), so a number on the map, a row of the list and a picker's label always
  agree. The selection is by ids (`("entry", id)`, `("road", id, end)`, ...), never list indices: an edit that
  removes or reorders a list can't leave the details on the wrong thing, a stale selection becomes none
  (`valid_selection()`), and a field that renames the selected thing must move the selection to the new id before
  its `edit()` runs (the change finds the record by the old id it captured). Delete takes an entry off the map but
  keeps its place or map, unplaced: places are what NPC homes, arcs and dialogue effects name, and deleting a way
  down must never delete a subtree of maps; `remove place` is the explicit removal. Making a thing (`p`, `m`, `r`,
  `g`) is a small state machine (`making`, then the pickers in turn) whose last step applies one `edit()`, so the
  undo history and the lint see one change.
- **Workers.** Stats and rating run in workers; their results land back on the screen's thread; a result for a record
  no longer selected must be dropped, not shown.

## What bit in the cut-over

- **The off branch of a host flag.** Where the Textual path and the web path differed by a flag, the web's behaviour
  was kept and the other branch deleted. `FightLogic.streams` stays: a bare `FightLogic` (the reference tests') plays
  the AI turn by turn, the presenter streams it.
- **A test seam per host.** Tests that ran an app now run the program on the harness: `served_fights()`
  (`tests/fight_harness.py`) replaces `serve_fight()` so a command line's fight is recorded, `served()`
  (`tests/loop_scripts.py`) replaces `serve()` and drives each screen of a flow with a script.
- **A closed tab is not a quit.** The server ends when every program has ended, or a tab has been gone past the
  host's expiry; before that a reload finds the session again.

## Pitfalls

- A screen's test runs on the harness; a test that drives the browser takes `chromium` and carries `web` (the
  conftest guard fails it otherwise), and waits on the client's paints, never a bare pause.
- A rename in the editor must also fix the matchup keys and anything that holds the name; fights hold ids, so a sheet
  rename no longer loses fight state.
- Changing what the screen shows: update the manual page, run `docs/manual/generate.py`, and rerun the screenshots it
  affects (`docs/manual/screenshots.py --only NAME`).
