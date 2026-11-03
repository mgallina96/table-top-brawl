## 0. Before starting

- [x] 0.1 Read `session.replay()` / `apply_entry()`, `ui/fight/layout.py`, `map_text()` / `draw_cell()` and the colour
  helpers in `ui/mapview.py`, `RosterPane` in `ui/fight/roster.py`, how `FightApp` picks the tileset and gives out side
  colours, and the manual's `fight` recipe; match this change's names to them

## 1. The roster seam and the presenter

- [x] 1.1 `roster_text()` in `ui/fight/roster.py`, pure; `RosterPane.refresh_roster_text()` calls it (the Textual
  output unchanged)
- [x] 1.2 `src/fights/web/spans.py`: Rich `Text` to spans and the map `Text` to cells, colours resolved through Rich's
  truecolor table
- [x] 1.3 `src/fights/web/replay.py`: the replay presenter (states per entry, entry shown, size, tileset, side colours;
  `view()` with the header, roster, map, turn and details panes, log, footer; `handle()` for `left`, `right`, `home`,
  `end`, resize, click; patches with changed panes and changed cells)
- [x] 1.4 A fixture fight helper for the tests (Dogs in the Alley from the fixture data in `tmp_path`, four entries)
- [x] 1.5 Tests, one per scenario: the same roster as the fight screen (`tui_fight`), the map cell by cell, back and
  forth, only what changed, read only

## 2. The server and the protocol

- [x] 2.1 Dependencies: `starlette`, `uvicorn[standard]`; `playwright` in the dev group; the `fights-web` script;
  the `web` marker; `tests/select.py` and `tests/test_layout.py` taught the new paths and rule
- [x] 2.2 `src/fights/web/server.py`: `/` and the static files from `src/fights/web/static/`, `/ws` with protocol v0
  (`hello`, `key`, `resize`, `click`; `view`, `patch`, `error`), sessions by id kept while the server runs, the LAN
  token (close 4401)
- [x] 2.3 `src/fights/web/__main__.py` / `main()`: `--replay DIR`, `--port`, `--lan`, `--no-browser`; the printed
  address; the engine's message for a folder with no log
- [x] 2.4 Tests, one per scenario (Starlette's test client): serving a fight, no fight there, the wrong token, laid
  out for the window, a message it doesn't know, reloading the page

## 3. The client

- [x] 3.1 `web/client/`: Vite + TypeScript + Svelte 5 project; `npm run build` writes `src/fights/web/static/` and
  `static/build.json` (the sources' hash); the bundle committed; a test that the hash matches `web/client/src/`
- [x] 3.2 Fira Code (the woff2 from the tonsky/FiraCode release, not a system copy) and its licence in the bundle,
  ligatures on in the panes; `src/fights/web/theme.py` writing `theme.css` from Textual's
  `textual-dark` variables
- [x] 3.3 The shell: measure a cell, send the size on load and resize, place the panes in cells, borders and border
  titles as Textual's, spans as `<span>`s, keys sent (with the browser's own left alone), the session id in session
  storage, reconnect
- [x] 3.4 The canvas map: the cell grid, patches applied cell by cell, the glyph cache, the device pixel ratio
- [x] 3.5 The timing hooks (keydown and next-frame stamps, exposed for the benchmark)
- [x] 3.6 Vitest for the spans and the cell grid; the browser test, one per scenario (`web`, skipped without
  Chromium): a key in the browser

## 4. The measurements and the parity check

- [x] 4.1 `tests/bench_ui.py`: the Textual baseline (start-up, cursor move, undo step) and the viewer (server step,
  resize, serialise; browser start-up, key to paint, resize), median and p95 over 50 runs, a JSON of the results
- [x] 4.2 The parity page: run the manual's `fight` recipe, open its fight folder in the viewer at 160×45 in
  Playwright, shoot it, write `.scratch/web-spike/parity.html` with the Textual SVG and the web PNG side by side
- [x] 4.3 Run both; send the parity page to the user for sign-off (look); record the numbers (the page is written;
  the sign-off itself is the user's, pending)

## 5. The verdict and docs

- [x] 5.1 The go or no-go against design.md's five criteria, with the numbers, in design.md ("What changed in
  practice") and in `next_features/10_web_v3_roadmap.md` (the wave 0 row, the open questions closed or reopened)
- [x] 5.2 `docs/manual/command-line.md`: `fights-web` and its flags; `docs/dev/web.md` (new): the layout of
  `src/fights/web/` and `web/client/`, building the client and committing the bundle, the timing hooks, what bit
- [x] 5.3 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
