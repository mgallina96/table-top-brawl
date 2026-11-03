## Context

Wave 2 of `next_features/10_web_v3_roadmap.md`. What exists:

- `src/fights/web/` (wave 0): a Starlette server, a one-off replay presenter, protocol v0 (panes of spans and a map of
  cells), `spans.py` (Rich `Text` to spans, colours resolved as Textual resolves them: `MONOKAI`, `dim` at 66%),
  `theme.py` / `theme.json` (Textual's `textual-dark` tokens, generated at build time), the Svelte client in
  `web/client/` (panes of HTML spans in Fira Code at 1ch by 2ch cells, borders as box characters, the map on a
  canvas), its committed bundle with a source-hash test, `tests/bench_ui.py`.
- `src/fights/present/` (wave 1): the kit, events, behaviours (held equal to Textual's by parity tests), the key
  router, focus and panel keys, `Presenter`, `Program`, the context protocol, the start menu's presenters, the Load
  and question presenters; the Textual adapter (`ui/presenter_host.py`); the harness (`tests/present.py`), which has
  no layout yet (a list's page is the rows less five). `fights.present` still imports four helpers from
  `fights.fight`, which loads Textual.
- The start menu's look check already exists in Textual terms: `test_the_same_pictures` (the `start-menu` and
  `start-resume` shots).

## Goals / Non-Goals

**Goals:**

- One web host that serves any `Program`, so each later wave only moves screens.
- Cell parity proved by tests, not only by eye: the layout and every cell of the start menu equal Textual's.
- The start menu at parity in the browser (look, behaviour, speed), and the replay viewer on the same host.
- The browser's own keys dealt with once, for every app.

**Non-Goals:**

- The fight, world, campaign, tournament and editor screens (their waves).
- Animation and the map's own interactions (`web-mapview`).
- Tooltips on hover (no start-menu widget shows one; they come with the first screen that has them).
- A desktop window; v3.x images or layers.

## Decisions

**The server draws every cell; the client paints regions.** Two ways to draw a component in the browser: Svelte
components that imitate Textual's widgets in HTML and CSS, or Python drawing each component into cells as Textual
does and the client painting them. The second keeps every decision in Python (the thin-client rule), lets a test
compare the result with Textual's own screen cell for cell, and keeps the client small; the spike already worked this
way for its panes. So the renderer draws, the protocol carries regions (a component's rectangle and its lines of
spans; a map's cells for a canvas), and the client paints them, knowing nothing of option lists or buttons. Later
layers (v3.x images over cells) attach to region ids.

**The layout engine is Textual's layout for the subset, checked against Textual.** `fights.present.layout.lay_out(
view, cols, rows) -> {id: Rect}` implements the style keys the kit allows (`STYLE_KEYS`, grown here only as the start
menu needs: vertical and horizontal flow, `fr` shares rounded as Textual rounds them, `%`, `auto` from content,
min and max, margin collapsing as Textual does it, padding, a pane's border, `align` of the children, `dock`
top and bottom for the header and footer, `display: none`, a scroll pane's virtual size). The parity test runs the
start menu in Textual under the adapter at 160×45, 120×40 and 100×30 and compares each widget's `region` with the
engine's rectangle for its id. Where Textual's arithmetic is subtle (fractional `fr` remainders), the test is the
specification and the engine follows it.

**The renderer mirrors Textual's default widget CSS under `textual-dark`.** `fights.present.render.draw(view, rects,
state) -> Grid` draws each component: Textual's `DEFAULT_CSS` for Button, OptionList, SelectionList, Header, Footer,
Toast, Input, ModalScreen and the scrollbar gives the colours (through `theme.json`, which `theme.py` now also fills
with the component variables those rules use: `$block-cursor-*`, `$footer-*`, `$scrollbar-*`, `$button-*`,
`$surface`, `$panel`, ...), the borders and the paddings. State it needs beyond the view: the focused id, the hovered
cell, each list's scroll offset, the toasts. Colours are resolved exactly as `spans.py` resolves them. The modal
backdrop blends the screen beneath with the modal screen's background alpha, as Textual's compositor does.

**The cell parity test reads Textual's screen as cells.** The test runs a screen in Textual headless at a size,
takes the compositor's rendered lines (`app.screen._compositor.render_update(full=True)` or the export's segments;
the implementer picks the stable one) and resolves each segment's style to (character, fg, bg, bold, italic,
underline, strike) with the same resolver, then compares with the renderer's grid. A mismatch reports the first
differing cells with both sides. This is the look check that runs on every change; the side-by-side page stays for
the user's eye on fonts and pixels.

**The host implements the context on asyncio.** One `Session` per tab: the program, the presenter stack, the focus,
hover and scroll state, the toasts (with their timeouts, as Textual's: about 5 s for a warning), the timers
(`loop.call_later`, cancellable by name), the workers (`loop.run_in_executor` on a thread pool; the result posted back
as `WorkerDone` on the session's loop), the last drawn grid (to diff). After each event: handle, lay out if the view's
structure or the size changed, draw, diff by region and row, send. Sessions live in a dict by id with an idle expiry
(an hour), so a reload resumes. The same host serves `fight --web` (the `StartMenu` program) and `fights-web
--replay` (a `ReplayProgram`).

**Mouse as cells.** The client turns a mouse event into a cell (from the measured cell size) and sends it; the host
finds the topmost component at that cell from the rectangles (a modal's first), and answers as Textual does: down and
up on one component is a click (an option `Selected`, a button `Pressed`, a pane focused), a move sets the hover, a
wheel turn scrolls three lines. Move events are coalesced by the client to one per animation frame.

**Text input.** A focused text field gets printable characters as `text` messages (so the client needs no keyboard
layout knowledge: it sends `event.key` when it is one character) and editing keys as `key` (`backspace`, `delete`,
`left`, `right`, `home`, `end`). The kit's `Input` behaviour grows what that needs (a cursor position); the start
menu's only field is in the question box's absence, so the field is exercised by the routing tests.

**The browser's keys.** The client calls `preventDefault()` on every keydown it forwards except when the key is one
the browser keeps anyway. The audit lists every binding from the manual's key reference source (`generate.py`'s
tables) and checks it against two sets: **kept** by the browser (never delivered: `ctrl+n`, `ctrl+t`, `ctrl+w`, their
shift forms, `ctrl+tab`) and **guarded** (delivered only if prevented: `f5`, `ctrl+r`, `ctrl+l`, `ctrl+s`, `ctrl+p`,
`ctrl+f`, and `ctrl+z` / `ctrl+y`, which the client must prevent outside a text field). A binding on a kept key gets a
second binding (the editor's `ctrl+n` New gains one, picked so it is free in the editor; `alt+n` if free, else the
implementer picks and records it), and the key reference shows both. A test fails on a kept key with no second
binding.

**The replay viewer becomes a program.** `ReplayProgram` with a `Replay` presenter whose view is a `Root` of regions:
the header and footer as kit components, the roster, log, turn and details as panes of `Static` text, the map as a
`MapRegion` component (cells from `map_text()`, drawn by the client's canvas). Its own layout stays `screen_layout()`
(the fight screen's arithmetic): the presenter gives each region explicit sizes in cells, so the layout engine just
places them. The spike's tests keep passing through the host.

**The bars' text.** The spike draws the roster in HTML spans; the bar's text is per-character spans of bold dark text
on a coloured background. Likely causes of "a bit off": Fira Code's contextual alternates or kerning joining
characters across spans ("12/20"), the font's vertical metrics (the text a pixel high in its cell), or the bold face's
advance. The fix draws each character of a region's line at its own cell (the client's line painter sets
`font-feature-settings: "liga" 0, "calt" 0, "kern" 0` for regions marked as cell-exact, which the roster and bars are,
and places glyphs on the cell grid), checked against the Textual shot in the side-by-side page.

**Moving the helpers.** `sheet_options()`, `sheet_card()`, `scenario_entries()` and `map_file()` move from
`fights.fight` to `fights.present.start.data` (or the engine where they are pure data: the implementer picks by what
they import), re-exported from `fights.fight`. The fresh-interpreter test (`subprocess` with `python -c`) imports every
module of `fights.present` and `fights.web.host`, runs a start-menu session to its first draw, and asserts no
`textual` module was loaded.

## Risks / Trade-offs

- [Reimplementing Textual's layout and widget drawing is the biggest piece] → limited to what the start menu uses;
  the parity tests make every gap visible at once; later waves add what their screens use, each with the same tests.
- [Textual's internals (compositor) used by the parity test change with an upgrade] → the test is ours to adapt; it
  pins the Textual version it was written for in its docstring, and a Textual upgrade reruns it.
- [Python drawing every cell is slow for big screens] → the start menu is small; the diff sends only changed rows;
  `bench_ui.py` measures key to paint against the one-frame budget; caching of unchanged regions comes when a wave
  needs it.
- [A second key for `ctrl+n` changes the editor's documented keys] → listed in the manual; the old key keeps working
  in the terminal.
- [Hover adds traffic] → coalesced per frame on the client; the host ignores a move that doesn't change the hovered
  component.

## Migration Plan

None for data. The Textual start menu stays the default (`uv run fight`); `--web` opts in until the cut-over.

## What changed in practice

- **The helpers' module** is `fights.engine.fightfiles` (they are pure data: a fight folder's settings, a sheet's
  name and card, the sheets and scenarios a folder offers, a file as a picker shows it, and the constants they share
  with the fight screen), re-exported by `fights.fight`. Its `FOLDER_OPTIONS` points the fighters folder at
  `fights.engine.resolve` (the start menu's setting picker no longer reaches into `fights.fight`); `fights.fight`
  keeps its own table, so `--fighters` still defaults through `F.FIGHTERS_PATH`.
- **Regions** are the screen's own cells (`screen`: what no component covers) plus each component drawn as a unit
  (the header, the footer, a pane, a button, a text, a list, a field), all cut from one drawn grid, so overlaps (a
  toast, a dialog's backdrop) need no painting order. A map rides on the region of the pane that holds it
  (`kit.MapCells`, its cells for the canvas). A row whose cells didn't change keeps its spans.
- **The keys screen**: `KeysPresenter` now draws as the fight screen's `KeysScreen` (the hint, a block per group, in
  a scroll box on `$surface`), so the web keys screen equals what `StartApp` shows (`F.KeysScreen`). `StartApp` keeps
  its native keys screen.
- **Not here yet** is `StartMenu(only_menu=True)`: Menu.action_open() says so for the five New entries (so New fight
  doesn't open its picker, as the scenario says), and Picker.exit() for any Choice that would leave the menu (a saved
  run, a chronicle loaded from its Load box). The Textual menu passes nothing and behaves as before.
- **The command palette's key** (`^p palette`) is drawn in the footer as Textual's start menu draws it (the cells
  must match); `Program.PALETTE` turns it off (the replay has none). Pressing it in the web does nothing yet.
- **Typed text**: the client sends every printable character as `text` and the host gives it to a focused field at
  its cursor, else turns it into its key name; the host keeps each field's cursor (the kit's `Input` didn't need a
  field for it).
- **Replay**: the presenter keeps its `view()` for the entry and size shown (the host asks for it more than once per
  event and `map_text()` is the cost); the footer comes from its bindings (`←` Back, `→` Forward, `home` Opening, `end`
  Last, as the spike's), the program has no app keys.
- **Chromium**: Playwright's own build wasn't downloadable in the cloud VM; `tests/web_browser.py` falls back to
  another Playwright build's Chromium in the browsers folder, so the `web` tests ran there.
- **Speed** (`tests/bench_ui.py --only start`, the cloud VM): start-up met; key to paint 15.4 ms median, 23.3 ms p95,
  over one frame at p95 on that machine, where the spike's own replay also read about twice its Windows numbers. The
  server's share is 3.4 / 4.0 ms; recorded in the roadmap's "Wave 2: the numbers" to measure again before the cut-over.
