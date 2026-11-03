## 0. Before starting

- [x] 0.1 Read `docs/dev/web.md`, `docs/dev/presenters.md`, `src/fights/web/`, `src/fights/present/`,
  `ui/presenter_host.py`, `tests/present.py`, `tests/bench_ui.py` and the client in `web/client/src/`; match this
  change's names to them

## 1. Free of Textual

- [x] 1.1 Move `sheet_options()`, `sheet_card()`, `scenario_entries()`, `map_file()` out of `fights.fight` into a
  Textual-free module, re-exported from `fights.fight`; `fights.present` imports them from there
- [x] 1.2 The fresh-interpreter test (every `fights.present` module, then `fights.web.host` and a start-menu session);
  tests, one per scenario: a presenter that imports Textual (kept), Textual through the back door, a fresh interpreter

## 2. The layout engine

- [x] 2.1 `fights.present.layout`: the style subset into rectangles (flow, `fr`, `%`, `auto`, min and max, margins,
  padding, borders, `align`, `text-align`, `dock`, `display`, scroll panes)
- [x] 2.2 The harness uses it: clicks at a cell, a component's rectangle, a list's page from its height
- [x] 2.3 Tests, one per scenario: the home at three sizes (every start-menu screen compared with Textual's regions at
  160×45, 120×40, 100×30), the buttons centred without Textual, the New menu in the harness (kept)

## 3. The renderer

- [x] 3.1 `theme.py` / `theme.json`: the component variables the default widget CSS uses
- [x] 3.2 `fights.present.render`: panes, buttons, option and selection lists (highlight, focus, hover, disabled,
  ticks, scrollbar), header, footer, static text, a text field with its cursor, toasts, the modal backdrop
- [x] 3.3 The cell parity test's reader of Textual's screen and the comparison with a readable diff
- [x] 3.4 Tests, one per scenario: the Resume list focused and overflowing, a modal over the list, a toast; plus every
  screen the requirement lists (the home, New, the setting picker, the fighter picker, the tournament picker, the
  question box, the keys screen)

## 4. The host and protocol v1

- [x] 4.1 `src/fights/web/host.py`: sessions by id with idle expiry, the context (stack, results, exit, notify, say,
  timers on the loop, workers on threads, keys screen), the router, focus, behaviours, hover and scroll state, draw
  and diff by region and row
- [x] 4.2 Protocol v1 in the server (`hello`, `key`, `text`, `mouse`, `resize`; `view`, `patch`, `exit`, `error`);
  the mouse as Textual answers it; the text input
- [x] 4.3 `fight --web` (with `--port`, `--lan`, `--no-browser`): the `StartMenu` program on the host; the
  not-here-yet notification for every choice that leaves the menu
- [x] 4.4 The replay viewer as `ReplayProgram` on the host; the spike's tests through it
- [x] 4.5 Tests, one per scenario: the home in a tab, not here yet, a worker's result, back where it was, only the
  rows that changed, a click on an option, hovering an option, the same steps on the host

## 5. The client

- [x] 5.1 The region painter (lines of spans per region, the map region on the canvas), patches by region and row,
  `exit`; mouse as cells (moves coalesced per frame), `text` for typed characters; rebuild and commit the bundle
- [x] 5.2 The bars' text: cell-exact regions (no ligatures, contextual alternates or kerning; glyphs on the cell
  grid); test, one per scenario: twelve of twenty (the server's cells, and the browser shot in the side-by-side page)
- [x] 5.3 The key guard: `preventDefault()` for forwarded keys, the guarded set; Vitest for the key names and the
  mouse-to-cell arithmetic

## 6. The key audit

- [x] 6.1 The audit over `generate.py`'s binding tables; second keys for bindings on kept keys (the editor's `ctrl+n`
  first), shown in the key reference (`uv run python docs/manual/generate.py`)
- [x] 6.2 Tests, one per scenario: the editor's New; quick-save stays in the page (`web`, Chromium)

## 7. Parity, speed and docs

- [x] 7.1 The browser smoke test: keys and a click in Chromium (`web`)
- [x] 7.2 `tests/bench_ui.py`: the start menu, Textual against the web (start-up, key to paint on a list), median
  and p95
- [x] 7.3 The side-by-side page for the start menu's screens (home, New, Resume, Load box, keys screen, a toast) and
  the replay's roster bars, at `.scratch/web-shell/parity.html`; say where it is (the user signs it off)
- [x] 7.4 Docs: `docs/manual/command-line.md` (`fight --web`), the key reference's second keys,
  `docs/dev/web.md` (the host, protocol v1, the layout engine, the renderer, the parity tests, the key audit, what
  bit), `docs/dev/presenters.md` (what this wave added), the roadmap's wave 2 row and the start-menu row of the parity
  table
- [x] 7.5 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
