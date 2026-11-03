## Why

The web roadmap (`next_features/10_web_v3_roadmap.md`) keeps every bit of screen logic in Python and lets two front
ends draw it while the migration lasts: Textual, the reference, and the web client. Today that logic lives inside
Textual widgets and screens (`query_one`, reactives, `on_*` handlers), so the web client has nothing to talk to. This
change is wave 1: the **presenter** framework (a screen's state, its keys and what it shows, with no Textual and no
web in it), the Textual adapter that draws a presenter with today's widgets, a harness that tests presenters without
an app, and the first screens moved onto it: the start menu. Nothing a player sees changes.

## What Changes

- **`src/fights/present/`**, a package that imports neither Textual nor the web server:
  - the **component kit**: plain data for what a screen shows (`Pane` with its title and panel key, `Row` / `Column`,
    `Static` with Rich `Text`, `Button`, `OptionList`, `SelectionList`, `Header`, `Footer`), each with an id and the
    layout properties it needs as a small subset of Textual CSS;
  - the **behaviours** of the interactive components (an option list's highlight on `up` / `down` / `home` / `end` /
    `pageup` / `pagedown`, skipping disabled options; a selection list's `space`; a button's `enter`), written once in
    Python for the web client and proven equal to Textual's own;
  - **`Presenter`**: `BINDINGS` and `PANELS` as data, `view()` returning the component tree, `handle(event)` for keys,
    clicks, highlights, selections, timers and finished workers; the **context** a presenter is given by its host
    (push and pop a screen with a result, exit, notify, the message line, timers, workers, the keys screen);
  - **key routing and focus** as Textual does them: the focused component's own keys first, then the presenter's
    bindings, then the app's; Tab and shift+Tab through the focusable components; panel keys (`Panel`, the border
    title with its key, "The <pane> pane isn't shown now"); Esc out of a text field to its panel.
- **The Textual adapter** (`src/fights/ui/presenter_host.py`): `PresenterScreen` and `PresenterApp` draw a presenter
  with the native Textual widgets (so the look is Textual's own, unchanged), forward their events to it and redraw from
  its view; a native app can push a presenter's screen and a presenter can return to the native app with a result.
- **The presenter harness** (`tests/present.py`): runs a presenter with no app at a size in cells, presses keys,
  clicks, reads the view, owns the clock and runs workers in step; tests that use it carry no `tui_*` marker.
- **The start menu on presenters**: the home, the New and Resume lists, the setting picker, the fighter picker, the
  tournament, campaign and world pickers, and the Load screen as the start menu opens it, each a presenter; `StartApp`
  becomes a `PresenterApp`. The world screen keeps opening its Load screen natively until `web-world`.
- **Tests move**: the start menu's tests (`test_start_menu.py`, `test_start_menu_settings.py`, the start-menu parts of
  `test_saves_screens.py` and `test_panel_keys.py`) run on the harness; a few `tui_fight` tests keep proving the
  adapter draws and forwards. The manual's `start-menu` and `start-resume` screenshots must come out identical.
- `tests/test_layout.py`: `fights.present` imports neither Textual, nor `fights.ui`, nor `fights.web`; the engine
  imports nothing of it.

## Capabilities

### New Capabilities

- `ui-presenters`: presenters and their context, the component kit and its behaviours, key routing, focus and panel
  keys, timers and workers, the Textual adapter, the harness, and the rule that a screen moved onto presenters looks
  and behaves as before.

### Modified Capabilities

None: the start menu's requirements (`fight-screen`: the start menu, resuming, a new fight, tournament, campaign or
world from it) are unchanged, and their scenarios now run on the harness.

## Dependencies

`web-spike` merged with a **go** (`next_features/10_web_v3_roadmap.md`, wave 0). Its replay presenter in
`src/fights/web/` is left as it is; `web-shell` moves it onto this framework.

## Impact

- New: `src/fights/present/` (kit, behaviours, presenter and context, keys and focus), `src/fights/ui/presenter_host.py`,
  `src/fights/present/start/` (the start menu's presenters), `tests/present.py`, `tests/test_presenters.py` (the kit,
  the behaviours' parity with Textual, routing, focus, timers, the adapter).
- Changed: `src/fights/ui/fight/start.py` (the screens become presenters, `StartApp` a `PresenterApp`; the run
  functions such as `saved_runs()` stay where they are), `src/fights/ui/fight/saves.py` (the Load screen's logic in a
  presenter, its native screen kept for the world screen), `src/fights/ui/panels.py` (`Panel` and `title_with_key()`
  move to `fights.present.keys`, re-exported), `tests/test_layout.py`, `tests/select.py`.
- Docs: `docs/dev/presenters.md` (new: the model, key routing, the recipe for moving a screen), `docs/dev/ui.md` and
  `docs/dev/architecture.md` (pointers, the module map), CLAUDE.md (the layout line and the import rule); the manual
  unchanged (its start-menu shots rerun, identical).
