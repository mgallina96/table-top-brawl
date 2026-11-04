> **To rework after `web-dom-client` (2026-11-04).** That change replaces the cell renderer and layout engine with a
> DOM client and removes the cell-parity requirements this change freezes and modifies; its task 6.5 rewrites these
> artifacts (no freezing of the renderer, the gate from the new parity table, the screenshots from the DOM client).

## Why

Wave 8, the last, of `next_features/10_web_v3_roadmap.md`. Waves 2 to 7 (`web-shell`, `web-mapview`, `web-fight`,
`web-campaign-tournament`, `web-world`, `web-editor-records`, `web-editor-maps`, `web-editor-scenarios`) put every
screen on presenters, drew them in the browser cell for cell as Textual draws them, and ran the Textual apps on the
same presenters through the adapter (`ui/presenter_host.py`), so that both front ends were one logic and Textual
stayed the reference. Once every
row of the roadmap's parity table is ticked, the reference has done its job: two front ends cost every feature twice,
and the roadmap's rule is that only one is ever developed further. This change makes the web the only front end, takes
the manual's pictures from it, deletes Textual and everything that existed only to keep it running, and tags `v3.0`.

## What Changes

- **The gate first.** Nothing is deleted until every row of the parity table (start menu; fight, pickers, slots;
  campaign, party; tournament, match; world, place, peace, trade, talk, journal, saves; DM view, DM app; editor) has
  all four columns ticked and the user has signed off each side-by-side page.
- **Textual's look and behaviour frozen.** Before anything is deleted, every parity test of waves 1 to 7 (the layout
  engine's rectangles against Textual's regions, the renderer's cells against Textual's screen, the kit's behaviours
  against Textual's widgets) records Textual's side as a syrupy snapshot in `tests/__snapshots__/`, committed on its
  own. From then on those tests compare the layout engine, the renderer and the behaviours with the snapshots, and an
  intended change to a screen's look refreezes them with one command, as the AI's snapshots are refrozen.
- **The web is the default.** `uv run fight` and `uv run editor` start the server and open the browser, with every
  flag they have today plus `--port`, `--lan` and `--no-browser`; the process ends when its program ends (ctrl+q in
  the tab) or on ctrl+c. `--web` is gone. `fights-web --replay DIR` and the command-line tools are unchanged.
- **The manual's screenshots from the browser.** `docs/manual/screenshots.py` drives each of its 38 recipes through
  the web host in Playwright's Chromium at the recipe's size in cells, on the same fixtures and seeds, and writes PNG
  files; the manual's pages link them; the SVGs go.
- **One theme.** The light theme, the shipped `light` tileset and theme switching go: `--tiles` defaults to `dark`,
  the command palette (ctrl+p) is gone with Textual, `theme.py` (which asked Textual for `textual-dark` at build time)
  is deleted and `theme.json` and `web/client/src/theme.css` become kept sources, checked against each other.
- **Deleted.** `src/fights/ui/` whole (the adapter `presenter_host.py` with `PresenterApp` and `PresenterScreen`,
  `mapview.py`, `panels.py`, `ticks.py`, `ui/fight/`, `ui/editor/`, the re-export modules the waves left), the Textual
  apps in `src/fights/fight.py` and `src/fights/editor.py` (`FightApp`, `ScenarioApp`, `EditorApp`, their screens and
  CSS; the modules keep `main()` and the command line), `FightPresenter.HOOKS`, `FIGHT_STATE` and the forwarding,
  `tests/tui.py` (with `ManualTimers`), `tests/test_tui.py`, `tests/panel_check.py`, `tests/stress.sh`, the remaining
  `tui_fight` and `tui_editor` tests (the adapter's), the markers, the conftest guard on `App.run_test()`, the Textual
  half of `tests/bench_ui.py`, and the `textual` dependency (`rich`, which the presenters' words are built with, is
  declared in its place).
- **The rules that bite, rewritten.** `tests/test_layout.py` checks that nothing under `src/`, `tests/` or `docs/`
  imports Textual and that `src/fights/ui/` doesn't exist; the panel-key and ctrl+q checks run over the presenters;
  `tests/select.py` selects the `web` tests instead of the UI groups; CI installs Chromium so the `web` tests run
  there. CLAUDE.md, `openspec/config.yaml`'s house rules, `docs/dev/ui.md` (now the web's screens), `docs/dev/testing.md`,
  `docs/dev/architecture.md` and the manual say what is true now.
- **`v3.0`.** `pyproject.toml`'s version becomes `3.0.0` and the merge commit is tagged `v3.0`.

## Capabilities

### New Capabilities

- `web-app`: the programs in the browser by default (start, address, end, no `--web`), no Textual anywhere, one
  theme, Textual's look and behaviour frozen as snapshots, a browser smoke test per screen.

### Modified Capabilities

- `web-shell`: the start menu served by `uv run fight`, every choice opening its screen; the layout engine and the
  renderer held to the frozen references; the start menu's parity requirement removed.
- `web-mapview`: the map held to the frozen references; no re-exports from `fights.ui.mapview`.
- `web-fight`: the fight played by `uv run fight`; held to the frozen references; no re-exports; the parity and the
  counted-tests requirements removed.
- `web-campaign-tournament`: the same for tournaments and campaigns; the compatibility layer removed.
- `web-world`: the same for the world and the DM app; `E` in the DM view starts the editor's own server.
- `web-editor`: the editor served by `uv run editor`; held to the frozen references; the parity requirements removed.
- `ui-presenters`: the Textual adapter and the start menu's "as before" requirement removed; the kit and the context
  without the adapter; the import rule banning `fights.web`, `fights.fight` and `fights.editor`; the behaviours held to
  frozen traces; the editor launched as a web program.
- `fight-screen`, `campaigns`, `tournaments`, `chronicles`, `editor`: their "run on presenters, as before" requirements
  (the Textual apps on the adapter) removed; `fight-screen`'s tileset default, footer and keys screen without the
  light theme and the command palette.
- `dm-tools`: the DM app served by `uv run fight --dm`.
- `user-docs`: the screenshots are PNGs from the browser; the tested recipe carries `web`.
- `test-suite`: the TUI waits, `ready` and the stress run removed; markers, selection and CI for `web`; the panel-key
  and ctrl+q checks over the presenters.
- `resolve-cli`: the code layout without `fights.ui`.

## Dependencies

Every earlier wave merged and archived: `web-shell`, `web-mapview`, `web-fight`, `web-campaign-tournament`,
`web-world`, `web-editor-records`, `web-editor-maps` (wave 7a) and `web-editor-scenarios` (wave 7b). The parity table in
`next_features/10_web_v3_roadmap.md` fully ticked and signed off by the user.

## Impact

- Deleted: `src/fights/ui/`, the Textual classes of `src/fights/fight.py` and `src/fights/editor.py`,
  `src/fights/web/theme.py`, `data/settings/base/tiles/1ff25f5b-332c-4f91-b57f-6dfd22a86070.json` (`light`),
  `docs/manual/images/*.svg`, `tests/tui.py`, `tests/test_tui.py`, `tests/panel_check.py`, `tests/stress.sh`, the
  adapter tests.
- Changed: `src/fights/fight.py` and `src/fights/editor.py` (`main()` and the parsers only, serving their programs),
  `src/fights/web/server.py` and `host.py` (the programs' entry), `src/fights/engine/tilesets.py` (`TILESETS`),
  `src/fights/engine/settings.py` (no `fights.ui.mapview` or `fights.editor` location to set), `pyproject.toml`
  (dependencies, version, markers), `uv.lock`, `tests/conftest.py`, `tests/select.py`, `tests/test_select.py`,
  `tests/test_layout.py`, `tests/test_panel_keys*.py`, `tests/test_manual.py`, `tests/test_docs.py`, `tests/bench_ui.py`,
  every parity test file (`tests/test_render_parity.py`, `test_layout_engine.py`, `test_map_parity.py`,
  `test_fight_parity.py`, `test_campaign_tournament_parity.py`, `test_world_parity.py`, `test_editor_parity.py`,
  `test_editor_maps_parity.py`, `test_presenters.py`), every test importing `fights.ui`, `docs/manual/screenshots.py`,
  `docs/manual/generate.py`, `.github/workflows/tests.yml`.
- Docs: CLAUDE.md, `openspec/config.yaml`, `docs/dev/ui.md`, `docs/dev/architecture.md`, `docs/dev/testing.md`,
  `docs/dev/web.md`, `docs/dev/presenters.md`, `docs/manual/README.md`, `docs/manual/getting-started.md`,
  `docs/manual/command-line.md`, `docs/manual/map.md`, `docs/manual/maps.md`, every page with a screenshot, the
  roadmap (wave 8 done).
