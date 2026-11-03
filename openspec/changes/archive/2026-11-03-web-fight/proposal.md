## Why

Wave 4 of `next_features/10_web_v3_roadmap.md`. `web-shell` (wave 2) serves any presenter program in the browser,
laid out and drawn cell for cell as Textual draws it; `web-mapview` (wave 3) gives presenters the map (`MapState`, the
kit's `Map`, animation on the client). The start menu is the only screen on presenters, and every choice that leaves
it says "isn't in the web version yet". The game's heart is still Textual: `FightApp` and its screens in
`src/fights/fight.py` (4,840 lines) and its areas in `src/fights/ui/fight/` (`actions.py`, `auto.py`, `log.py`,
`map.py`, `roster.py`, `undo.py`, `panes.py`, ...), driven by 415 `tui_fight` tests. This change moves the fight
screen, its modal screens, the scenario picker, the slot screen and the free fight's path onto presenters, runs the
Textual versions on them through the adapter, and plays them in the browser.

## What Changes

- **The fight screen on a presenter** (`fights.present.fight`): `FightPresenter` holds what `FightApp` holds (the
  session, the order, the selection, auto-play, the log and strip, undo, the map's `MapState`) and shows the header,
  the roster, the map pane, the log strip, the turn panel, the details, the log and the footer, laid out by
  `screen_layout()` as today. Its areas keep their names and methods (`board`, `actions`, `roster`, `log_strip`,
  `autoplay`, `log_strip.undo`) as Textual-free controllers. `KEY_GROUPS`, `FIGHT_PANELS` and every message,
  toast, log line and result are unchanged.
- **The fight's other screens on presenters**: the map picker, placement, the roster dialog, the sides screen, the
  add-object screen, the target list, the scene tags, and the keys screen (the existing `KeysPresenter` with the
  fight's groups and the map's keys).
- **The scenario picker and the slot screen on presenters**; `ScenarioApp` a `PresenterApp` with its constructor and
  `run()` unchanged, and the campaign's use of the slot screen through `screen_for()`.
- **The Textual fight on the presenters.** `FightApp` becomes a `PresenterApp` running the fight presenter with its
  constructor, attributes and `run()` unchanged, so both front ends run one logic. The tournament's, campaign's and
  world's fight apps (`MatchApp`, `StepApp`, `PlaceApp`, `PeaceApp`) keep their code: `FightApp` forwards the
  presenter's state to them and the presenter calls their overrides (a named set of hooks). Their own screens stay
  native until wave 5.
- **The fight's setup free of Textual**: the command line's and the menu's paths to a fight (`_main_fight()`,
  `run_scenario()`, `scenario_setup()`, `load_settings()`, `misfits()`, the scenario's map and briefing, ...) move to
  `fights.present.fight.setup` and `fights.present.scenario`, re-exported from `fights.fight`.
- **New kit components**, each with its behaviour held equal to Textual's by a parity test and drawn by the adapter
  and the web renderer: `Select` (a closed line and its open overlay list, a prompt, blank allowed or not, compact),
  `Checkbox` (drawn as `Tick` draws it, `[x]` / `[ ]`), `Log` (Rich lines appended, wrapped as `RichLog` wraps them,
  a line limit, following the newest line only at the bottom, text selected with the mouse, focus not taken by a
  click), and `Selector` (the turn panel's one-line choice: `◂ label ▸  1/4 (t)`, `left` / `right` and a click on
  either half). Also a focus style on any component (`:focus`, as `Selector:focus` and `#strip:focus` use), the
  style keys the fight's CSS needs, a notification's timeout and a copy to the clipboard in the context.
- **The fight in the browser**: `uv run fight --web` plays a fight of the sheets given, `--resume` of a fight folder
  and `--scenario`; from the web start menu New fight, New scenario and Resume of a fight run open their screens, and
  ctrl+q on them comes back to the menu. Tournaments, campaigns, worlds and chronicles still say "isn't in the web
  version yet".
- **Protocol v1.2**: `copy` from the server (the text for the clipboard: `s` and ctrl+c on the log's selection).
- **Parity**: the layout and every cell of the fight screen and its screens equal Textual's at three sizes; the
  manual's thirteen fight shots unchanged under the adapter; the side-by-side page for the user's sign-off; a browser
  smoke test; `tests/bench_ui.py --fight` against the Textual fight screen. The tests move to the presenter harness,
  counted per screen before and after.

## Capabilities

### New Capabilities

- `web-fight`: the fight screen, its screens, the scenario picker and slot screen in the browser (`fight --web` with a
  fight, the start menu's choices, back to the menu), the fight's setup and logic free of Textual, the AI's worker and
  auto-play on the host, the clipboard, the fight's cell parity, the tests counted, the fight at parity.

### Modified Capabilities

- `ui-presenters`: the kit's `Select`, `Checkbox`, `Log` and `Selector` and their behaviours, focus styles and the
  style keys; the context's notification timeout and `copy()`; the harness drives them; a program goes on after a
  screen ends.
- `fight-screen`: the fight screen and its screens, the scenario picker and the slot screen run on presenters, as
  before (every key, message and result unchanged; the shots unchanged).
- `web-shell`: the start menu's fight, scenario and resume choices open in the browser; protocol v1 at "1.2" with
  `copy`.

## Dependencies

`web-shell` and `web-mapview`, merged and archived before this one is. Comes before `web-campaign-tournament` and
`web-world` (wave 5), which move the screens of `MatchApp`, `StepApp`, `PlaceApp` and `PeaceApp` onto the fight
presenter's hooks and reuse every component this change adds; the editor waves (6, 7) reuse them too.

## Impact

- New: `src/fights/present/fight/` (the presenter and its areas, the modal screens' presenters, the setup, the keys),
  `src/fights/present/scenario.py` (the picker and the slot screen), `src/fights/present/loop.py` (the web's play
  loop), `src/fights/ui/widgets.py` (the adapter's widgets for `Selector` and `Log`), `tests/test_fight_screens.py`
  and the moved tests, `tests/test_fight_parity.py`, `tests/test_web_fight.py`.
- Changed: `src/fights/fight.py` (the apps as presenter shells, the setup moved out and re-exported),
  `src/fights/ui/fight/` (`actions.py`, `auto.py`, `log.py`, `map.py`, `panes.py`, `roster.py`, `undo.py`, `text.py`,
  `layout.py`, `keys.py`: their logic moved, names re-exported), the fight-app parts of `campaign.py`,
  `tournament.py`, `world.py`, `peace.py` and `saves.py` (only where they reach a widget the presenter now draws),
  `src/fights/present/` (`kit.py`, `events.py`, `behave.py`, `presenter.py`, `layout.py`, `render.py`),
  `src/fights/ui/presenter_host.py`, `src/fights/web/host.py`, `server.py` and `replay.py` (no `fights.ui` imports
  left), `web/client/` (`copy`) and the committed bundle, `tests/present.py`, `tests/bench_ui.py`,
  `tests/test_layout.py`, `tests/test_fight.py` and the other fight test files (moved to the harness),
  `docs/manual/generate.py` (`FIGHT_MODULES`, `FIGHT_OTHER`).
- Docs: `docs/manual/command-line.md` (`fight --web` with a fight), `docs/dev/presenters.md`, `docs/dev/ui.md`,
  `docs/dev/web.md`, `docs/dev/testing.md`, the roadmap's wave 4 row and the parity table's fight row.
