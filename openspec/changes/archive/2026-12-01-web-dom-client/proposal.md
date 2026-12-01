## Why

The roadmap (`next_features/10_web_v3_roadmap.md`) decided on 2026-11-03 that v3 is a real web front end: "real DOM and
canvas in the browser, not a terminal emulated in it", "no xterm.js and no textual-serve: the client is HTML and CSS
for the panels and a canvas for the map". Waves 2 to 7 built something else. The server lays every screen out in
cells with a port of Textual's compositor (`fights.present.layout`, 1,500 lines), draws it into a grid of characters
and colours with a port of Textual's widget rendering (`fights.present.render`, 1,850 lines), cuts the grid into
regions of rows (`fights.web.host`), and the client paints those rows as lines of spans (`Region.svelte`, `text.ts`).
The browser receives no component at all: no button, no input, no list, no tree. It is a terminal emulator under
another name. Its costs are the ones that made us leave the terminal: every look and behaviour is re-implemented by
hand in Python (borders as box characters, scrollbars as eighths, hover and focus as recoloured cells, a dialog's
backdrop blended cell by cell), every key repaints rows the server drew, nothing a browser does well (text input,
scrolling, selection, hover, tooltips, accessibility, layout) is used, and the parity tests hold the emulator to
Textual cell for cell, so every new screen cost a parity suite of its own.

What was right stays: the presenters (`fights.present`) own every screen's logic and describe it as a tree of kit
components (`Pane`, `OptionList`, `Input`, `Tree`, `Tabs`, `Map`, ...) with its layout in a small subset of Textual
CSS, and the Textual adapter draws the same trees. That tree is exactly what a DOM client needs. This change sends it
to the browser, which builds real elements from it, and removes the cell machinery.

The target is unchanged: the web UI looks and behaves like the Textual one (the same screens, panes, titles with their
panel keys, words, colours, glyphs, keys and focus), built from web components, not cells.

## What Changes

- **Protocol v2: the view is the component tree.** The host sends a screen as its kit tree in JSON (each component's
  kind, id, style, classes, parts, tooltip and its own fields; Rich `Text` as spans with colours resolved as today),
  and after an event a patch replacing the smallest changed subtrees by id. The host no longer lays out or draws:
  `Session.draw()`, `regions()`, the grid diffing and the `screen`/region cutting go.
- **A DOM client.** The Svelte 5 client gets a component per kit kind, built from HTML elements: panes as bordered
  boxes with the title and panel key in the top edge, buttons as `<button>`, fields as `<input>`, option and selection
  lists as list elements, a select as a button with its overlay list, a checkbox, a tree, tabs, a switcher, a
  collapsible, the header, the footer's keys as clickable elements, Rich text as spans, logs, dialogs over a backdrop,
  the toast rack, tooltips. The style subset becomes CSS in the client (`style.ts`): sizes in cells (`ch` and the
  line height), `fr` as flex, `%`, `auto`, minimums and maximums, margins and padding, `dock`, `align`, `display`,
  grids, borders by Textual's kinds, `text-style`, colours from the theme's variables.
- **The browser does what it does well.** Typing, the caret and selection in a field are the `<input>`'s (the value
  sent as a versioned edit, as the code editor's already is); wheel scrolling and scrollbars are the element's;
  hover is CSS; a click is sent as the component and option clicked, not a cell; text in a log or a static can be
  selected and copied natively. Keys still go to the server's router (`keys.route()`), so every binding, panel key,
  focus and Esc rule is the presenters' as today; the server's focus is mirrored on the element.
- **Sizes come from the browser.** The client measures the window in cells, and every component that needs a size
  (`report_size`, a list's page, a map's window) by a `ResizeObserver`, and sends them; the host gives them to the
  presenters as `Sized` and the page as today. `screen_layout()`'s arithmetic keeps its cells. The pick preview's
  size (`fights.present.fight.screens`, the one presenter that called the layout engine) becomes a reported size.
- **The map stays a canvas**, now placed by the DOM inside its pane; its cells, patches, `play` and the mouse in map
  cells are as today. The code editor stays CodeMirror, mounted as a component instead of over a region.
- **Removed:** `fights.present.layout` and `fights.present.render` (the few constants the Textual apps' CSS and the
  adapter read, `PANE_STYLE`, `PANE_FOCUS_BORDER`, `SCROLLBAR_SIZE`, `as_text()`, the toast timeout, move to a small
  `fights.present.style`), the host's region and grid code, `spans.cells()` for anything but a map, the client's
  `Region.svelte` and line painting, the cell-parity tests (`tests/parity.py`, `test_layout_engine.py`,
  `test_render_parity.py`, `test_map_parity.py`'s renderer half, `test_fight_parity.py`,
  `test_campaign_tournament_parity.py`, `test_world_parity.py`, `test_editor_parity.py`,
  `test_editor_maps_parity.py`, `test_render_editor.py`, the renderer tests of `test_kit_*.py`) and the requirements
  that held the renderer to Textual.
- **The harness without cells.** `tests/present.py` clicks by id (and option), moves the mouse on a map in map cells,
  and is given the sizes a browser would report (`h.report(id, w, h)`, a list's page from its height or a default);
  the tests that clicked at a cell or read a rectangle are rewritten on ids and state, same names.
- **How parity is judged now.** Per screen: the same structure and words (Playwright tests in Chromium reading the
  DOM: the panes with their titles and keys, the focused pane, the highlighted option, the field's value, the
  footer's keys), the same behaviour (the presenter tests, unchanged, and a browser smoke test per screen), and the
  same look by eye: a side-by-side page of the manual's screenshot recipes, Textual's SVG beside the browser's shot at
  the same size, signed off by the user. Pixel and sub-cell differences are accepted; a missing pane, word, colour,
  key or focus is not. No benchmarks in this change (the user, 2026-11-04).
- **The roadmap and the cut-over follow.** The roadmap's decisions, shape, parity table and wave list say what is
  true; `v3-cutover`'s artifacts lose the freezing of the renderer and the layout engine (nothing left to freeze) and
  take the manual's screenshots from the DOM client.

## Capabilities

### New Capabilities

- `web-client`: the DOM client: protocol v2 (the tree and its patches), a component per kit kind, the style subset as
  CSS, the theme and font, focus mirrored, typing in native fields, native scrolling, hover and selection, clicks by
  component, sizes reported from the browser, dialogs, toasts and tooltips, the map and code editor as components,
  the DOM tests and the side-by-side review.

### Modified Capabilities

- `web-shell`: the layout engine, the renderer, protocol v1, the cell mouse, code regions and the start menu's cell
  parity removed (the web host's program, sessions, LAN and key audit unchanged).
- `web-mapview`: the map placed by the DOM, its cells and patches as before; the renderer comparison and the speed
  requirement removed.
- `web-replay`: the viewer drawn by the DOM client; the roster's bars as their characters with no ligature.
- `web-fight`, `web-campaign-tournament`, `web-world`, `web-editor`: their "drawn as Textual draws it" and "at parity"
  requirements removed in favour of `web-client`'s per-screen requirement.
- `ui-presenters`: the harness without cell geometry; sizes reported by the host from the browser.

## Impact

- Code: `src/fights/web/host.py` (much smaller), `src/fights/web/spans.py`, `src/fights/web/server.py` (protocol v2),
  `src/fights/present/` (`layout.py` and `render.py` deleted, `style.py` added, `fight/screens.py`'s preview),
  `src/fights/ui/presenter_host.py`, `src/fights/fight.py`, `src/fights/ui/fight/start.py` (their imports), the
  client `web/client/src/` (rewritten around components; `player.ts`, `grid.ts`, `code.ts`, `clipboard.ts`,
  `input.ts`'s key names kept), the committed bundle.
- Tests: the seven cell-parity files and `tests/parity.py` deleted; `tests/present.py`, `tests/fight_harness.py`,
  `tests/editor_harness.py`, `tests/map_fixture.py` and the tests using cells rewritten; the `web` tests rewritten on
  the DOM; Vitest for `style.ts` and the patching.
- Docs: `docs/dev/web.md` rewritten, `docs/dev/presenters.md`, `docs/dev/testing.md`, `docs/dev/architecture.md`, the
  roadmap, `v3-cutover`'s artifacts, the manual's browser lines.
- Not touched: the engine, the presenters' logic and views (but the preview's size), the Textual apps and the adapter,
  the data, the manual's screenshots (still Textual's until the cut-over).
- Order: after `web-editor-scenarios` is merged and archived (it still adds to the renderer), before `v3-cutover`.
