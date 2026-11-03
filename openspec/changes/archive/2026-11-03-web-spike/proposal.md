## Why

The web roadmap (`next_features/10_web_v3_roadmap.md`) moves the game from Textual to a real web front end, under one
rule: v3.0 looks and behaves exactly like the Textual version and is at least as fast. Before eight waves are built on
it, the approach has to be proven on one real screen: a Python server that owns the screen, a protocol, a TypeScript
client drawing panels in HTML and the map on a canvas, a bundled font and Textual's theme. And we need today's speed
measured, so "at least as fast" is a number. This change is wave 0: a read-only replay of a fight folder on the fight
screen, the Textual baseline benchmarks, and a go or no-go.

## What Changes

- **A replay viewer in the browser**: `uv run fights-web --replay DIR` starts a local server, opens a browser tab and
  shows the fight in `DIR` as the fight screen draws it: the header, the roster sidebar, the map pane,
  the turn panel and the details as their bordered panes, the log and the footer. `←` / `→` step one entry of the
  fight's command log back and forward, `home` / `end` go to the opening and the last entry; nothing is ever written
  to the folder. `--lan` lets other devices on the network open it with a token; the default binds to localhost.
- **The pieces the roadmap needs, at spike size**: `src/fights/web/` (the server: Starlette, uvicorn, websockets; one
  session per tab), protocol v0 (a whole view on connect, then patches; keys, clicks and resizes back), a replay
  presenter in Python built from the engine's replay and the fight screen's drawing functions, and the client in
  `web/client/` (TypeScript, Vite, Svelte 5) whose built bundle is committed under `src/fights/web/static/`, so
  running it never needs Node.
- **The look**: Fira Code bundled (the user's terminal font), one theme (`textual-dark`, the `dark` tileset), layout in cells (the client measures how many fit the window and the server lays
  them out with `screen_layout()`), Textual's theme tokens exported to CSS variables, borders and border titles as
  Textual draws them, the map drawn cell by cell on a canvas from the same `map_text()` output the Textual map shows.
- **A first presenter seam**: the roster's lines become a pure function of the fight (`roster_text()`), which the
  Textual `RosterPane` and the replay presenter both call, so the two can't drift.
- **The baseline and the measurements**: `tests/bench_ui.py` (on demand) times the Textual fight screen headless
  (start-up to ready, a map cursor move, an undo step) and the web viewer (server: event to patch; browser, through
  Playwright: key to the next paint, start-up to first paint, a resize).
- **The parity check**: the manual's `fight` screenshot recipe makes a fight folder in Dogs in the Alley; the same
  folder is shot in the web viewer at the same 160×45 cells, and a side-by-side page (`.scratch/web-spike/parity.html`)
  puts the two next to each other for the user's sign-off.
- **The verdict**: a go or no-go against the criteria in design.md, with the numbers, written into the roadmap; the
  roadmap's open questions (framework, font, committed bundle) closed or reopened.

## Capabilities

### New Capabilities

- `web-replay`: the browser replay viewer: starting it, what it shows, stepping through a fight, never writing, the
  LAN token, the protocol's messages, reconnecting.

### Modified Capabilities

None: the Textual fight screen draws exactly as before (the roster's lines move into a function, unchanged).

## Dependencies

None open. Wave 0 of `next_features/10_web_v3_roadmap.md`; `ui-presenters-core` and `web-shell` come after its
verdict.

## Impact

- New: `src/fights/web/` (server, protocol, replay presenter, static bundle), `web/client/` (TypeScript sources,
  `package.json`, Vite config), `tests/test_web_replay.py`, `tests/bench_ui.py`, a `web` pytest marker (the browser
  tests, skipped when Playwright's Chromium isn't installed).
- Changed: `src/fights/ui/fight/roster.py` (`roster_text()`), `pyproject.toml` (starlette, uvicorn with websockets;
  playwright in the dev group; the `fights-web` script; the marker), `tests/select.py` (the new paths),
  `tests/test_layout.py` (the web package never imports Textual itself; it may import `ui/mapview.py` and
  `ui/fight/roster.py` for their drawing functions, which still live beside Textual widgets until `ui-presenters-core`).
- Docs: `next_features/10_web_v3_roadmap.md` (the verdict and numbers), `docs/manual/command-line.md` (`fights-web`),
  `docs/dev/web.md` (new: how the spike is put together, how to build the client, what bites).
