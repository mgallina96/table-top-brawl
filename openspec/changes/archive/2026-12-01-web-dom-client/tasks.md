## 0. Before starting

- [x] 0.1 Check that `web-editor-scenarios` is merged and archived (`openspec list` doesn't show it); if not, stop
  and report
- [x] 0.2 Read `docs/dev/presenters.md`, `docs/dev/web.md`, `src/fights/present/kit.py`, `src/fights/web/host.py`,
  `src/fights/web/spans.py`, `src/fights/present/behave.py`, `tests/present.py` and the client (`web/client/src/`);
  list every use of `fights.present.layout` and `fights.present.render` outside those two modules
  (`grep -rn "present import layout\|present import render\|present.layout\|present.render" src tests docs`), the work
  list for section 5

## 1. Protocol v2 on the host (part 1)

- [x] 1.1 `src/fights/web/tree.py`: a view to JSON (kind, id or derived key, style, classes, parts, focus style,
  tooltip, the kind's fields, children; Rich `Text` as span lines through `spans.py`'s colour resolution with `dim` and
  `reverse` left as flags; a `Map`'s cells as today) and the diff of two trees into `set` and `replace` ops
- [x] 1.2 `Session`: `view` and `patch` from the tree (the modal screens beneath sent with the top one), `focus`,
  `toasts`, the message line, `scroll` from `ctx.scroll_to()`; the client's `click`, `input`, `map`, `sizes` and
  `resize` messages (`behave.click()`, the field edit with versions, `MapView.cell_at()`'s rule on the host, `Sized`
  and the pages); `play`, `copy`, `exit`, `error`, `key`, `text` and the code editor's `edit` as before; the protocol's
  version 2 in `hello`
- [x] 1.3 Delete the host's cell path: `draw()`, `regions()`, `lines()`, `hit()`, `follow_highlights()`, the grid
  diffs, `under_canvas()`, `under_code()`, the cell mouse; `spans.cells()` kept for maps only
- [x] 1.4 `fights.present.fight.screens`' pick preview sized by `report_size` instead of `L.lay_out()`
- [x] 1.5 Tests, one per scenario (`web-client` Protocol v2): the home as a tree, one field changed, a dialog pushed;
  (`ui-presenters` Sizes and scrolling) beside then above on the web host

## 2. The DOM client (part 1)

- [x] 2.1 `web/client/src/protocol.ts` for v2; the tree store (Svelte 5 `$state` keyed by id, `set` and `replace`
  applied in place)
- [x] 2.2 `web/client/src/style.ts`: every key of `STYLE_KEYS` to CSS in cell units (design D3), the theme variables,
  `--bg` set wherever a background is, `dim`, `reverse`, `auto`, tints, the backdrop (D4); Vitest, one case per key
- [x] 2.3 `web/client/src/kit/`: a component per kind (design D2) with `kit.css` mirroring Textual's default CSS for
  `textual-dark` (backgrounds, focus and hover, borders by kind with the pane's title and key and subtitle in the
  edges, scrollbars in cells, the tab underline, the tree's guides and arrows, the checkbox, the select and its overlay,
  the footer's keys, the header)
- [x] 2.4 Focus mirrored (`.-focus`, `.-focus-within`), the DOM focus on fields and code editors; keys as before but a
  focused field's editing keys; `input` edits with versions; suggestions as Textual's suggester (D5)
- [x] 2.5 The mouse (D6): clicks by component, the footer's keys, CSS hover, tooltips after 0.5 s, native scrolling,
  highlighted options and the focus kept in view, `scroll`, the map's mouse and wheel as its text's place, native
  selection and `ctrl+c` to the server only without one
- [x] 2.6 Sizes (D7): the window in cells, a `ResizeObserver` per reporting component, list, tree, log and map,
  batched per frame
- [x] 2.7 Dialogs over the screens beneath, the toast rack, the keys screen (D8); the map's canvas in its pane
  (`grid.ts`, `player.ts` kept); CodeMirror in the `CodeEditor` component (`code.ts` without region offsets, wrapping
  by the component's width)
- [x] 2.8 Delete `Region.svelte`, `text.ts`'s line painting and the cell hit-testing; `npm test`, `npm run build`,
  commit the bundle with `static/build.json`
- [x] 2.9 Tests, one per scenario (`web-client`, Chromium, `web` marker): real elements, a field is an input, cells
  fractions and docks (Vitest), a round border keeps its cells, dim on a panel, a panel key moves the focus, Enter in a
  field goes to the presenter, a name typed, a stale edit, a side suggested, an option clicked, a zone dragged on the
  placer, wheel over a long list, beside then above, a page down, a warning toast; (`web-mapview`) a click two
  characters a cell, the wheel with shift, hovering a cell, one cell moved, the canvas in the pane; (`web-replay`) a
  key in the browser, twelve of twenty

## 3. Every screen in the DOM (part 1)

- [x] 3.1 Go through every program in Chromium (`fight --web` with the start menu and each of its choices,
  `fights-web --replay`, `fight --web --tournament`, `--campaign`, `--world`, `--resume`, `--dm`, `editor --web` with
  every kind, the painter, the placers and the map picker) and fix what doesn't render or behave as in Textual;
  presenter styles that need a CSS special case go in `kit.css` with a comment, not in the presenters
- [x] 3.2 Rewrite the `web` tests (`tests/test_web_*.py`) to read the DOM instead of regions and cells, same names
- [x] 3.3 Tests, one per scenario (`web-client` Every screen in the DOM): a turn in the browser, the editor's kinds, a
  walk in the world; plus one Chromium test per screen group of the requirement not already covered by 3.2 (the
  start menu, the replay, the scenario picker and slots, a cup, a campaign, the DM app)

## 4. The harness without cells (part 2)

- [x] 4.1 `tests/present.py`: `click(id, option)`, `click_node()`, `click_tab()`, `map_mouse()` at a place on the
  map's text, `report(id, w, h)`, the page from `report()` or 10; `rect()`, `click_at()`, `look()` and the cell mouse
  removed; `tests/fight_harness.py`, `tests/editor_harness.py`, `tests/map_fixture.py` to match
- [x] 4.2 Rewrite the tests that clicked at cells, read rectangles or looked at drawn rows on ids, map places, reported
  sizes and the presenters' state, same names and intent
- [x] 4.3 Tests, one per scenario (`ui-presenters` The presenter harness): the New menu in the harness, a click by id,
  a motion on the harness's clock, the editor in the harness; (Sizes and scrolling) beside then above in the harness,
  the placer scrolled to the top (Chromium and the adapter)

## 5. Delete the cell machinery (part 2)

- [x] 5.1 `fights.present.style`: `PANE_STYLE`, `PANE_FOCUS_BORDER`, `SCROLLBAR_SIZE`, `as_text()`, `TOAST_TIMEOUT`
  and whatever else 0.2's list finds the Textual side or the presenters read; their users import it
- [x] 5.2 Delete `src/fights/present/layout.py`, `src/fights/present/render.py`, `tests/parity.py`,
  `tests/test_layout_engine.py`, `tests/test_render_parity.py`, `tests/test_render_editor.py`,
  `tests/test_fight_parity.py`, `tests/test_campaign_tournament_parity.py`, `tests/test_world_parity.py`,
  `tests/test_editor_parity.py`, `tests/test_editor_maps_parity.py`, the renderer half of `tests/test_map_parity.py`
  (its `MapView` half kept if it tests the adapter) and the renderer tests in `tests/test_kit_*.py`
- [x] 5.3 `tests/select.py`'s path tables, `tests/test_layout.py`'s rules and `tests/test_docs.py`'s names follow the
  deletions; `tests/bench_ui.py`'s web rows that read regions removed (it is on demand; no new rows)

## 6. The look and the docs (part 3)

- [x] 6.1 `.scratch/web-dom-client/parity.py` and `parity.html`: each recipe of `docs/manual/screenshots.py` driven
  through the web host in Chromium at its size in cells on its fixtures and seed, its PNG beside the committed Textual
  SVG; say where it is in the report for the user's sign-off
- [x] 6.2 Test, one per scenario (`web-client` The look reviewed side by side): the page made (the script's recipe
  list equals `screenshots.py`'s)
- [x] 6.3 `docs/dev/web.md` rewritten for the DOM client (the tree and patches, the kit's components, `style.ts`'s
  rules and where CSS differs from Textual's arrangement, colours on the client, focus and typing, the mouse, sizes,
  what bit); `docs/dev/presenters.md` (the harness without cells, sizes from the host), `docs/dev/testing.md` (the
  parity files gone, the DOM tests), `docs/dev/architecture.md`'s module map
- [x] 6.4 `next_features/10_web_v3_roadmap.md`: the shape (no layout engine or renderer, the DOM client), the parity
  rule (DOM tests, the side-by-side page signed off; no cell parity), the parity table's Looks column reset to "to sign
  off on the DOM page" for every row, a `web-dom-client` row in the wave table before `v3-cutover`, marked done
- [x] 6.5 `openspec/changes/v3-cutover/`: drop the freezing of the layout engine and the renderer (proposal, design,
  section 1 of tasks, `web-app`'s "Textual's look and behaviour frozen", `web-shell`'s MODIFIED layout engine and
  renderer, the other deltas' "drawn as Textual draws" requirements), the gate read from the new parity table, the
  screenshots taken from the DOM client
- [x] 6.6 `docs/manual/`: the browser lines that speak of the web version's look; `uv run python
  docs/manual/generate.py`; no screenshot changes (the manual's pictures stay Textual's until the cut-over)
- [x] 6.7 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
- [x] 6.8 The test budget: the final selection within five minutes (`tests/select.py --run` not stopped by the budget, exit 0); if not,
  narrow `RULES` for the deleted cell machinery and speed up the slowest tests it prints (`docs/dev/testing.md`, "The
  budget"); the final run's time in the report
