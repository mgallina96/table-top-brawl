## 0. Before starting

- [ ] 0.1 Read what `web-spike` merged (`src/fights/web/`, the replay presenter, `roster_text()`, `docs/dev/web.md`,
  the verdict in `next_features/10_web_v3_roadmap.md`) and match this change's names to it; if the verdict was a
  no-go, stop and report
- [ ] 0.2 Read `ui/fight/start.py`, `ui/fight/saves.py` (the Load screen, `SureScreen`), `ui/panels.py`, `tests/tui.py`
  and the start menu's tests; list every binding, message and result of the start menu's screens

## 1. The framework

- [ ] 1.1 `src/fights/present/`: the kit (`Pane`, `Row`, `Column`, `Static`, `Button`, `OptionList`, `SelectionList`,
  `Header`, `Footer`, a minimal `Input`), the layout style subset, the events, `Presenter`, the context protocol
- [ ] 1.2 `fights.present.behave`: an option list's keys, a selection list's `space`, a button's `enter`, a text
  field's printable keys
- [ ] 1.3 `fights.present.keys` and `fights.present.focus`: binding rows, the router (component, presenter, app),
  Tab order, panel keys (`Panel`, `title_with_key()` moved from `ui/panels.py`, re-exported there), Esc out of a field
- [ ] 1.4 `tests/test_layout.py`: `fights.present` imports neither Textual, `fights.ui` nor `fights.web`; the engine
  imports nothing of it; `tests/select.py` taught the new paths
- [ ] 1.5 Tests, one per scenario: a presenter that imports Textual, thirty options one disabled, ticking a fighter,
  a letter in a text field, a timer that falls due

## 2. The hosts

- [ ] 2.1 `tests/present.py`: the harness (size, keys, clicks, view and find by id, notifications, message line,
  manual clock, workers in step, the screen stack with results)
- [ ] 2.2 `src/fights/ui/presenter_host.py`: `PresenterScreen` and `PresenterApp` (native widgets by id, styles from
  the subset, events forwarded, bindings mapped, redraw by id, push and pop with results, timers through
  `set_timer`, thread workers, the keys screen); a native app pushing a `PresenterScreen`
- [ ] 2.3 Tests, one per scenario: a screen's result, a pane's title, the highlight follows the presenter
  (`tui_fight`), the New menu in the harness

## 3. The start menu on presenters

- [ ] 3.1 `src/fights/present/start/`: the home, the New and Resume lists, the setting picker, the fighter picker, the
  tournament, campaign and world pickers; `StartApp` a `PresenterApp` with its constructor and `run()` unchanged
- [ ] 3.2 The Load screen's presenter and the confirm presenter for the start menu; the native `LoadScreen` kept for
  the world screen and places, on the same helpers
- [ ] 3.3 Move the start menu's tests to the harness (count kept); keep a few `tui_fight` adapter tests; tests, one per
  scenario: focusing the details, nothing to resume, a chronicle's saves from the start menu
- [ ] 3.4 The pictures: `uv run python docs/manual/screenshots.py --only start-menu start-resume`, then the scenario
  the same pictures (a test comparing them with the committed SVGs, ids normalised)

## 4. Docs and finish

- [ ] 4.1 `docs/dev/presenters.md` (new): the model, the context, key routing and focus, why the adapter uses native
  widgets and how the parity tests hold the two behaviours equal, the recipe for moving a screen, what this wave
  added; pointers from `docs/dev/ui.md` and `docs/dev/architecture.md` (module map); CLAUDE.md's layout line and the
  import rule
- [ ] 4.2 `next_features/10_web_v3_roadmap.md`: wave 1's row and the parity table's start-menu row (presenter, tests on
  presenters)
- [ ] 4.3 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
