# The web front end

Behaviour: the `web-shell` spec (the web host, `fight --web`, protocol v1, the layout engine and the renderer, the
mouse, the key audit) and the `web-replay` spec (the replay viewer on the host); in the web-shell change until it is
archived. The plan it serves is `next_features/10_web_v3_roadmap.md`: wave 0 (`web-spike`) proved the stack on a
read-only replay, wave 2 (`web-shell`) built the host every later wave moves screens onto. This file holds why it is
shaped as it is, the parity tests, and what bit.

## Layout

- `src/fights/web/`: `host.py` (the web host: a `Session` per tab running a presenter `Program`, its context, the
  mouse, regions and patches), `server.py` (Starlette on uvicorn: `GET /`, the bundle's files, `/ws`; `fights-web
  --replay` and `fight --web`), `replay.py` (the replay viewer as a `ReplayProgram`), `spans.py` (Rich `Text` to spans
  and map cells), `theme.py` (a build-time tool), `theme.json` (its output), `static/` (the built client, committed).
- `src/fights/present/layout.py` (the layout engine) and `src/fights/present/render.py` (the renderer): Textual-free,
  beside the presenters, so the harness lays out and draws too.
- `web/client/`: the client, TypeScript + Vite + Svelte 5. `web/client/src/App.svelte` (the shell: measuring a cell,
  the socket, the regions, the map canvases, keys, the mouse, resizes, reconnecting), `web/client/src/Region.svelte`
  (one region's lines), `web/client/src/text.ts` (a span's CSS, a line's background, a line cut into cells),
  `web/client/src/input.ts` (key names, typed text, the mouse as cells, the browser's kept and guarded keys),
  `web/client/src/grid.ts` (a map's cells and its canvas), `web/client/src/protocol.ts`, `web/client/src/timing.ts`,
  `web/client/src/theme.css` (generated), `web/client/public/fonts/` (Fira Code 6.2 and its licence),
  `web/client/test/` (Vitest).

## Building the client

Node is needed only to work on the client; running the web host never needs it.

```bash
cd web/client
npm install
npm run build          # vite build into src/fights/web/static/, then static/build.json (the sources' hash)
npm test               # Vitest: lines and cells, the map grid, key names, the mouse to a cell
uv run python -m fights.web.theme   # after a Textual upgrade: theme.css and theme.json from textual-dark
```

Commit `src/fights/web/static/` with the sources that made it. `test_web_replay.py` compares `static/build.json` with
a hash of `web/client/src/` (sorted POSIX paths, CRLF read as LF), and fails on a stale bundle.
`test_the_theme_is_textuals` fails when Textual's `textual-dark` variables moved under the generated files.

## The host

- **The server draws every cell; the client paints regions.** A view is laid out (`layout.lay_out()`), drawn into a
  grid of cells (`render.draw_screen()`), and cut into regions: `screen` (the cells no component covers, the rest a
  fixed placeholder), then each component drawn as a unit (the header, the footer, a pane, a button, a text, a list,
  a field) with its rectangle and its lines of spans. A region holding a `kit.MapCells` also carries the map's cells
  for a canvas. Every region is cut from the same grid, so the client's painting order never matters (a toast or a
  dialog's backdrop is in every region it covers). The client knows nothing of components.
- **A patch is rows.** After an event the regions are cut again and compared with those sent: a row of a region goes
  again only when one of its cells changed, a moved or new region whole, the map's changed cells as `[x, y, glyph,
  fg, bg, flags]`. A new screen (a push, a pop) or a new size is a whole `view`. A row whose cells are the last
  frame's reuses its spans (`Session.lines()`), so an unchanged screen costs little.
- **The context on asyncio.** `WebContext` is the host's side of `Context`: the stack with results, `exit` (the tab
  is told the program ended), toasts (`RD.TOAST_TIMEOUT`, as Textual's), the message line, timers
  (loop.call_later), workers (loop.run_in_executor, the result posted back as `WorkerDone` on the loop), the keys
  screen (`KeysPresenter`, drawn as the fight screen's `KeysScreen`). What a timer, a worker or a toast going changes
  reaches the tab through `Session.send` (the socket's queue), with no client message.
- **Keys go through the harness's code**: `keys.route()`, `behave`, `focus`, the same as `tests/present.py`. A
  printable character comes as `text` (the client needs no keyboard layout): into a focused field at its cursor,
  else as its key name. A list's page is its laid-out height.
- **The mouse as Textual answers it.** A press and release on the same component is a click (`behave.click()`: an
  option highlighted and chosen, a button pressed, a pane focused; a footer key runs its binding), a move sets the
  hover the renderer draws (a move that doesn't change the hovered component sends nothing), a wheel turn scrolls a
  list or a scroll pane three lines without moving its highlight. A list follows its highlight as Textual's does.
- **Sessions** are kept by id (the tab's session storage) and dropped after an hour unused, so a reload resumes.
- **`fight --web`** serves `StartMenu(only_menu=True)`: a choice that would leave the menu says "<what> isn't in the
  web version yet: run `uv run fight` for it" (a warning) and stays. A wave that moves a screen narrows that.

## The layout engine and the renderer

- **Ports, not imitations.** `layout.py` is Textual 8.2's arithmetic for the kit's style subset: the vertical and
  horizontal layouts, the box model (Widget._get_box_model), `fr` shares with their minimums and maximums
  (textual._resolve), docks and alignment (textual._arrange), margins collapsing, the compositor placing a
  container's children inside its border, padding and scrollbar. Fractions stay fractions and are floored where
  Textual floors them. `render.py` is the default CSS and render code of Textual's widgets under `textual-dark`:
  a widget's background composed over its ancestors' (DOMNode.rich_style), `background-tint`, `auto` colours
  (contrast), border characters and where each takes its colours (textual._border), the scrollbar's eighths
  (ScrollBarRender), the footer's keys in Textual's order (the focused widget's own keys shadow the screen's), a
  toast in its rack, a dialog's `$background 60%` composed over every cell beneath.
- **The host CSS is shared.** `layout.PANE_STYLE`, `PANE_FOCUS_BORDER` and `SCROLLBAR_SIZE` are the start app's CSS
  (`StartApp.CSS` is made from them), so the two can't drift.
- **The theme's variables are data.** `theme.json`'s `variables` (every CSS variable Textual resolves for
  `textual-dark`) is read by the renderer; `fights.present` reads the file, it imports nothing of `fights.web`.

## The parity tests

- `tests/test_layout_engine.py`: every start-menu screen at 160x45, 120x40 and 100x30 in Textual under the adapter,
  each named widget's region equal to the engine's rectangle for its id.
- `tests/test_render_parity.py`: the renderer's cells equal Textual's screen cell for cell (the Resume list
  overflowing, the Load box over it, a toast, the question box, the keys screen, the pickers, the hover style).
  `tests/parity.py` reads Textual's screen (the compositor's full update with the screens beneath, the strips the SVG
  export prints) as cells; a blank compares by its background (and underline, strike), and a mismatch reports the
  first differing cells with both sides and the rows as text. Written for Textual 8.2.8: an upgrade reruns them.
- The side-by-side page stays for the eye on fonts and pixels: `.scratch/web-shell/parity.html` (Textual's SVG and
  the browser's shot of each start-menu screen and the replay's roster).

## The key audit

A browser tab never receives `ctrl+n`, `ctrl+t`, `ctrl+w`, their shift forms or `ctrl+tab`; `f5`, `ctrl+r`,
`ctrl+l`, `ctrl+s`, `ctrl+p`, `ctrl+f`, `ctrl+z` and `ctrl+y` reach the page only if it stops the browser's own action,
which the client does for every key it sends (preventDefault()). `test_every_binding_a_browser_keeps_has_a_second_key`
reads every binding of every app from the key reference's tables (`docs/manual/generate.py`'s `binding_tables()`) and
fails on a binding on a kept key with no other key for its action: the editor's New is `ctrl+n` or `alt+n`. The
client's `KEPT` and `GUARDED` lists are held equal to the test's.

## Why it is shaped this way (from the spike)

- **Colours are resolved on the server, as Textual draws them.** A named colour goes through `MONOKAI` (Textual's
  dark terminal theme), `dim` blends the colour 66% of the way from the background (truncated as Textual truncates),
  `reverse` swaps. The client paints plain RGB.
- **Borders are characters**, drawn in the font, cell for cell Textual's.
- **A cell is 1ch by 2ch.** Fira Code's advance is 1200/1950 em; a line is twice that (`--line`), the aspect of
  Textual's SVG export, so the parity shot lines up with it cell for cell.
- **A line's backgrounds are one gradient** with hard stops in `ch`, and a line overlaps the next by a pixel: separate
  span backgrounds showed faint seams.
- **A cell-exact region** (class `exact` on a component, and every map region) puts each glyph on its own cell with
  ligatures, contextual alternates and kerning off: the roster's bars ("12/20" bold on the filled part) sit and weigh
  as the terminal draws them; in a plain region Fira Code's contextual alternates joined characters across spans.
- **The map is a canvas**, a cell drawn as its background rectangle (edges rounded to device pixels) and its two
  characters from a glyph cache. A patch redraws only the cells it names.
- **Side colours** are given out as the fight screen gives them at its start, not at the entry shown.
- **`hello` carries the window's size**, so the first view is laid out for it.

## The timing hooks

The client keeps window.__fights (`web/client/src/timing.ts`): `firstPaint` (the first view painted, in
`performance.now()` ms from the navigation's start), `keys` (keydown to the frame after the patch is drawn), `keyFrames`
(to the start of that frame), `resizes`, `views`, `patches`. `tests/bench_ui.py` reads them (`--only start` for the
start menu against Textual's); `?cols=&rows=` in the address fixes the size in cells.

## What bit

- Textual's `%` size parses to a width or height unit, which is_relative_width and is_dynamic_height don't count:
  only `fr` is "relative" (an auto-width column holding a `width: 100%` row shrinks to its widest child).
- WidgetPlacement.get_bounds() and an arrangement's total region include each child's margin: aligning without
  them puts the home's buttons two cells off.
- `run_test()` has `notifications=False` by default: a toast never shows in a headless screen unless asked for.
- The toast rack scrolls (`overflow-y: scroll`) with its own two-cell scrollbar: a toast ends two cells from the edge.
- Rich's `Text("a", style=...)` styles the whole text: a later `append()` inherits it (the New list's details are
  bold throughout, in Textual too).
- Playwright's Chromium is a separate download (`uv run playwright install chromium`); `tests/web_browser.py` also
  finds another Playwright build's Chromium in the browsers folder (PLAYWRIGHT_BROWSERS_PATH), and the `web` tests
  skip when none starts.
- Headless Textual timings from `pilot.press()` plus `settled()` include the polling's sleeps: the benchmark ends a
  sample at the screen's last write (App._display(), hooked).
