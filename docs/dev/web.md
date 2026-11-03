# The web front end (spike)

Behaviour: the web-replay spec (the replay viewer; in the web-spike change until it is archived). The plan it serves is `next_features/10_web_v3_roadmap.md`:
this is its wave 0, a read-only replay of a fight folder that proves the stack. Everything here is spike code that
waves 1 to 3 reshape (`ui-presenters-core`, `web-shell`, `web-mapview`); this file holds why it is shaped as it is and
what bit.

## Layout

- `src/fights/web/`: `server.py` (Starlette on uvicorn: `GET /`, the bundle's files, `/ws`; the `fights-web` entry
  point), `replay.py` (the presenter: `ReplayData` reads a folder once, a `Replay` is one tab), `spans.py` (Rich `Text`
  to spans and map cells), `theme.py` (a build-time tool), `theme.json` (its output for the server), `static/` (the
  built client, committed).
- `web/client/`: the client, TypeScript + Vite + Svelte 5. `web/client/src/App.svelte` (the shell: measuring a cell,
  the socket, keys, resizes, reconnecting), `web/client/src/Pane.svelte` (one pane), `web/client/src/text.ts` (spans
  into a pane's lines, borders and titles), `web/client/src/grid.ts` (the map's cell grid and its canvas),
  `web/client/src/protocol.ts`, `web/client/src/timing.ts`, `web/client/src/theme.css` (generated),
  `web/client/public/fonts/` (Fira Code 6.2 and its licence), `web/client/test/` (Vitest).

## Building the client

Node is needed only to work on the client; running the viewer never needs it.

```bash
cd web/client
npm install
npm run build          # vite build into src/fights/web/static/, then static/build.json (the sources' hash)
npm test               # Vitest: spans into lines, borders, the cell grid, the key names
uv run python -m fights.web.theme   # after a Textual upgrade: theme.css and theme.json from textual-dark
```

Commit `src/fights/web/static/` with the sources that made it. `test_web_replay.py` compares `static/build.json` with
a hash of `web/client/src/` (sorted POSIX paths, CRLF read as LF, so a Windows and a Linux checkout agree), and fails on
a stale bundle. `test_the_theme_is_textuals` fails when Textual's `textual-dark` tokens moved under the generated
files.

## Why it is shaped this way

- **The server owns the screen.** The client draws what a view says and sends keys, clicks and sizes; every decision
  (layout, colours, what a step shows) is in Python. The layout is `screen_layout()`, the roster `roster_text()`, the
  map `map_text()`: the Textual screen's own functions, so the two can't drift. `fights.web` imports neither Textual
  nor the apps (`theme.py` aside); it may import `ui/mapview.py` and `ui/fight/roster.py`, whose drawing functions
  still sit beside widgets (`tests/test_layout.py`).
- **Colours are resolved on the server, as Textual draws them.** A named colour goes through the `MONOKAI` terminal
  theme (what Textual's dark mode uses, not Rich's default), `dim` blends the colour 66% of the way from the
  background (Textual's `DIM_FACTOR`, truncated as it truncates), `reverse` swaps, and a default colour is the pane's
  (the theme's foreground and background). So the client paints plain RGB and a span never needs the theme.
- **Borders are characters.** A pane's border is drawn with Textual's own box characters (`╭─ Title ─╮`) in the
  font, not as a CSS border: cell for cell the same characters as the terminal.
- **A cell is 1ch by 2ch.** Fira Code's advance is 1200/1950 em; a line is twice that (`--line`), the aspect of
  Textual's SVG export (12.2 x 24.4 px), so the parity shot lines up with it cell for cell.
- **A line's backgrounds are one gradient** with hard stops in `ch` (lineBackground() in text.ts), and a line overlaps the
  next by a pixel: separate span backgrounds and line boxes at fractional device pixels showed faint seams of the
  page's colour between them.
- **The map is a canvas**, a cell drawn as its background rectangle (edges rounded to device pixels) and its two
  characters from a glyph cache keyed by glyph, colour and flags. A patch redraws only the cells it names.
- **Side colours** are given out as the fight screen gives them at its start (the first state with a turn order:
  the map row by row, then the roster), not at the entry shown, so a long replay keeps the live fight's colours.
- **The log** shows the narrator's line of each played turn (re-resolved from the entry with its recorded dice),
  wrapped by Rich to the pane's width and cut to its end, as the fight screen's RichLog shows it. `say` entries go to
  `narration.txt`, not the log.
- **`hello` carries the window's size**, so the first view is laid out for it (one view on load, not two).

## The timing hooks

The client keeps window.__fights (`web/client/src/timing.ts`): `firstPaint` (the map's first paint, in `performance.now()`
ms from the navigation's start), `keys` (keydown to the frame after the patch is drawn: `requestAnimationFrame` then
a zero timeout, so the stamp is after the paint), `resizes`, `views`, `patches` and `entry`. `tests/bench_ui.py`
reads them; `?cols=&rows=` in the address fixes the size in cells (the parity shot, the benchmark's key runs).

## What bit

- Rich's `Text("a", style=...)` styles the whole text: a later `append()` inherits it. Build a `Text()` and append.
- Rich's default terminal theme is not what Textual uses for named colours; `MONOKAI` (rich.terminal_theme) is.
- Starlette's test client wants `httpx2` (the dev group has it); plain `httpx` warns.
- Headless Textual timings from `pilot.press()` plus `settled()` include the polling's sleeps (about 15 ms each on
  Windows): the benchmark ends a sample at the screen's last write (`App._display()`, hooked) instead.
- Playwright's Chromium is a separate download (`uv run playwright install chromium`); the `web` tests skip without it.
