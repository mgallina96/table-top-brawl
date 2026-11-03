## Why

Wave 2 of `next_features/10_web_v3_roadmap.md`. Wave 0 (`web-spike`, a go) proved a server, a protocol and a client
on a read-only replay with a one-off presenter; wave 1 (`ui-presenters-core`) moved the start menu onto presenters,
drawn by the Textual adapter. Nothing yet draws a presenter in the browser. This change builds the **web host**: any
presenter program served to a browser tab, laid out and drawn cell for cell as Textual draws it, with keys, mouse,
focus, modals, notifications and the keys screen. The start menu is the first screen at parity, and the spike's replay
viewer moves onto the same host.

## What Changes

- **`uv run fight --web`** serves the start menu in the browser (the same flags as `fight`, plus `--port`, `--lan`,
  `--no-browser`). Picking something whose screen hasn't moved yet (a fight, a scenario, a tournament, a campaign, a
  world, a saved run) says "<what> isn't in the web version yet: run `uv run fight` for it" and stays on the menu.
- **The web host** (`src/fights/web/host.py`): a session per tab running a `Program`, implementing the presenter
  context (the screen stack with results, notifications, the message line, timers on the server's loop, workers on
  threads with their results posted back, the keys screen) and the key router, focus and behaviours of
  `fights.present`. Sessions resume by id on reconnect; `--lan` asks for the token, as the spike's viewer does.
- **The layout engine** (`fights.present.layout`): the kit's Textual CSS subset (sizes in cells, `fr`, `%` and `auto`,
  minimums and maximums, margins, padding, borders, `align`, `dock`, `display`, scrolling) turned into a rectangle per
  component for a size in cells. Held equal to Textual by a test that compares every component's rectangle with the
  region Textual gives its widget, on each start-menu screen at three sizes.
- **The renderer** (`fights.present.render`): each kit component drawn into cells as Textual's default widgets draw
  it under the one theme (`textual-dark`): panes with their round border and title, buttons, option lists and
  selection lists with their highlight, focus and hover styles and their scrollbars, header, footer, static text,
  text fields with their cursor, toasts, and a modal's backdrop over the screen beneath. Held equal to Textual by a
  **cell parity test**: the start menu's screens (and the Load box, the question box, a toast, the keys screen) drawn
  by the renderer and by Textual give the same character, colours and style in every cell.
- **Protocol v1** (replacing v0): the server sends the screen as regions (a component's rectangle with its lines of
  spans, or for a map its cells) and patches by region and row; the client sends keys, mouse presses, releases, moves
  and wheel turns as cells, text typed, and sizes. The client becomes a region painter (HTML lines of spans, a canvas
  for a map), with no knowledge of components.
- **The replay viewer on the host**: `fights-web --replay DIR` becomes a `Program` with a presenter, served by the
  same host and protocol; what it shows and does is unchanged. The text inside the roster's HP and stamina bars is
  fixed to sit and weigh as the terminal draws it (the user's note on the spike's look).
- **The key audit**: every binding of every app checked against the keys a browser tab can't receive (`ctrl+n`,
  `ctrl+t`, `ctrl+w`, `ctrl+shift+n`, ...) or that would otherwise reload or leave the page (`f5`, `ctrl+r`, `ctrl+l`,
  `ctrl+s`), which the client stops from reaching the browser where it can. A binding the browser keeps gets a second
  key, listed in the manual. A test fails on a binding added later on a kept key without a second one.
- **`fights.present` free of Textual, all the way down**: the helpers it borrows from `fights.fight` (sheet options,
  a sheet's card, scenario entries, a map file) move to a Textual-free module, and a test imports the start menu's
  presenters and the web host in a fresh interpreter and finds no `textual` module loaded.
- **The look check and the speed**: a side-by-side page of the start menu's screens (Textual's SVG and the browser's
  shot) for the user's sign-off; `tests/bench_ui.py` gains the start menu (start-up to first paint, key to paint on a
  list) against Textual's.

## Capabilities

### New Capabilities

- `web-shell`: the web host: `fight --web`, sessions, the context, protocol v1, the layout engine and the renderer
  with their parity tests, keys, mouse and text input, modals, toasts and the keys screen, the key audit.

### Modified Capabilities

- `web-replay`: protocol v0 replaced by v1; the viewer served by the web host as a program; the roster bars' text.
- `ui-presenters`: the import rule holds transitively (no Textual loaded by importing a presenter); the harness gains
  the layout engine's rectangles.

## Dependencies

`web-spike` and `ui-presenters-core`, both merged and archived. Comes before `web-mapview` (the map on the host's
canvas regions) and the screen waves.

## Impact

- New: `src/fights/web/host.py`, `src/fights/present/layout.py`, `src/fights/present/render.py` (and the per-component
  drawing it needs), the moved helpers' module, `tests/test_web_shell.py`, `tests/test_layout_engine.py`,
  `tests/test_render_parity.py`.
- Changed: `src/fights/web/server.py` (programs, protocol v1), `src/fights/web/replay.py` (a presenter and program),
  `src/fights/web/theme.py` / `theme.json` (the widget tokens the renderer needs), `web/client/` (the region painter,
  input as cells, the browser-key guard) and the committed bundle, `src/fights/fight.py` (`--web`, the helpers moved
  out and re-exported), `src/fights/present/` (the moved helpers' imports), `tests/present.py`, `tests/bench_ui.py`,
  `tests/test_layout.py`.
- Docs: `docs/manual/command-line.md` (`fight --web`) and `docs/manual/keys.md` or the page holding the key
  reference (the second keys), `docs/dev/web.md` (the host, the layout engine, the renderer, the parity tests, the
  key audit), `docs/dev/presenters.md` (what this wave added), the roadmap's wave 2 row and parity table.
