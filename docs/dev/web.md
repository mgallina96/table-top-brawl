# The web front end

Behaviour: the `web-shell` spec (the web host, `fight --web`, protocol v1, the layout engine and the renderer, the
mouse, the key audit), the `web-replay` spec (the replay viewer on the host) and the `web-mapview` spec (the map in
the browser: map regions, `play`, the mouse on a map); in the web-mapview change until it is archived. The plan it serves is `next_features/10_web_v3_roadmap.md`: wave 0 (`web-spike`) proved the stack on a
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
- **`fight --web`** serves the play loop (`fights.present.loop.PlayLoop`): the start menu, then what it chose in the
  same tab (a new fight with its map picker and placement, the scenario picker and its slots, a fight folder's
  resume), then the menu again, read afresh, an error on its message line (`Program.next()`: the session swaps its
  stack for the next screen when the screens end). A tournament or a campaign (new, or its folder resumed) is a flow
  of its own (`TournamentFlow`, `CampaignFlow`: `run_flow_for()`), which the loop hands over to (`PlayLoop.run_of()`)
  and asks on every exit until it gives None, its app-level keys taken on at each screen (the party picker has the
  "Party picker" ctrl+q and `?`, the others their own); a setup error, or one a flow raises later (a campaign's
  `--auto` name), is the menu's note. A world (new, or a chronicle resumed) is `WorldFlow` (`fights.present.world.loop`), handed over to
  the same way; since `web-world` the loop refuses nothing (`PlayLoop.playable()` answers None). `StartMenu(only_menu=True)` (`server.start_menu()`) is the
  menu alone, for a host with no loop. The loop's app-level keys follow where it is: the menu's ctrl+q quits the
  program, a fight's closes the fight (its own binding) and brings the menu back.
- **`fight --web` with a fight** (`web-fight`): `run_web()` builds the fight's setup once from the command line
  (`web_setup()`: its errors are `p.error()`'s, before anything is served) and serves `FightProgram`; the first tab
  gets that setup, every other tab a new one (its own fight folder), so two tabs never share a session. A scenario
  with slots left serves `ScenarioFight` (its slot screen, then the fight; `SlotsToFill` from `web_setup()`). A
  tournament or a campaign serves its flow (`serve_flow()`; each further tab a new run, a new folder; a resumed
  folder is resumed by every tab, as two terminals would). A world or a chronicle's folder serves its
  `WorldFlow` the same way (each tab of a chronicle sits at its table); `--dm DIR` serves `DMProgram` on a server
  of its own (`serve_dm()`).
- **An unattended tournament with no tab** goes on: a web session runs while the server does, so an all-AI
  tournament with auto-play on keeps playing its matches (the countdown and the match's return are the session's
  timers) after its tab is closed, as a terminal left open does; a tab that reconnects sees it where it got to. The fight's
  ctrl+q is its own `close_fight` (the log file closed, the round written to narration.txt), not the hosts' `quit`.

## Table play (web-world)

- **A session per tab, nothing shared but the files.** Each tab runs its own program with its own `Chronicle` on the
  folder, as each terminal does; sessions meet only through `chronicle.commands` (under its lock and `seq` check),
  `chronicle.state`, the heartbeat `chronicle.dm` and the saves. So a session that writes can't leave another's
  state half-made, and terminals and tabs mix at one table.
- **The watch.** A presenter watches files through its context (`ctx.watch(paths, name)`: `fights.present.watch`'s
  `Watches`, a file's size and mtime). Each session looks at its watched files after each of its events
  (`Session.look()`); the server's `ChronicleWatch` (`src/fights/web/watch.py`) then has every other session look at
  once and sends a frame to those that changed (another tab's move on the next frame), and looks for all sessions
  once a second (`tick()`) for writers in other processes. The world screen reads the log only when it changed.
- **The DM's server.** `fight --web --dm DIR` is a server of its own (its own port and LAN token): the players never
  see the DM's address, with no role in the protocol. `DMWorld` beats the heartbeat while its session has a tab:
  the server sends `Attached(False)` when the session's last tab goes and `Attached(True)` when one comes
  (`Session.tab_attached()`), and calls `server_stopped()` on every session's program when it stops (the heartbeat
  removed).
- **`E` on the web host**: a tab can't be suspended. `WebContext.launch()` starts the editor in a console of its own
  on Windows (False: not waited for) and elsewhere starts nothing (None): the world screen says the command and
  copies it (`ctx.copy()`). The `"world"` watch reads the world again once saved.
- What bit: a worker started from `view()` (the danger overlay, as `draw()` started it in Textual) never starts on
  the harness, which draws only when asked: the world screen starts it after every event (`after_event()`). Esc in
  a field moves the focus to its pane in the kit's router (the start app's rule), but a dialog whose field has no
  pane of its own (the save-as name, the count, the DM form) goes back with Esc in Textual: their presenters'
  `leave_field()` runs their Esc action. A styled `Row`, `Column` or `Static` needs an id for the adapter's
  stylesheet (the DM form's lines, the trade panel's columns).
- **The world screen's view is asked for four times a key** (the router's focus twice, the action, the drawing), so
  it keeps its texts (`WorldScreen.memo()`) while what they read holds: the chronicle's state, world and last entry
  (each replaced on a change, never changed in place, so a key of them compares by identity first), the party's
  sheets' mtimes for the party lines. The map is drawn without its cursor once per chronicle and overlay, and the
  cursor put on it per move (`text.with_cursor()`: the world map has no fighters, so the cursor only changes its
  cell's background; a fogged cell stays blank). A cursor move costs the host a third of what it did; the rest of
  Chromium's key to paint is the whole screen drawn again (the renderer) and the wait for the display's frame.

## The map (web-mapview)

- **A `kit.Map` is a map region.** The presenter draws the map (`fights.present.map.view.map_component()` over its
  `MapState`), the host cuts the text into cells (`spans.cells()`, two characters a cell, one in the overview:
  the region's `map.width`) for the canvas, and blanks the map's content in the region's rows (`under_canvas()`):
  the canvas covers it, so a map change touches no row and a patch's map part is its changed cells only. A change
  of `width` or of the frame sends the region whole.
- **The tooltip is a region of its own** (`tooltip`), cut last from the grid so it is painted over the canvas. The
  renderer places it as Textual 8.2's Tooltip (`render.tooltip_box()`: under the mouse, `offset-x: -50%`, `constrain:
  inside inflect`, at most 40 columns, `$panel`), held to Textual by `tests/test_map_parity.py`.
- **`play`: the client plays, the server keeps the clock.** When a map's state starts a motion (`MapState.play()`,
  `whole_motion` on a presenter: one timer for the total) its `kit.Map` carries the frames drawn; the host sends one
  `play` (each frame as the cells it changes from the one before, the first from the cells the client holds, its ms;
  `after`: the cells after the last) before the patch, and takes the map's cells out of that patch. Its timer on the
  session's loop ends the motion (MotionDone to the presenter). A key or a press first ends every motion
  (`Presenter.input_seen()`, as the fight screen's input_seen()), and the next patch then holds every cell the
  frames touched, since the client may still show one. The client (`web/client/src/player.ts`) paints a frame at
  the first display frame after its predecessor's ms, and on any message holding cells for that map (or replacing
  it) paints the rest at once, then the patch.
- **The replay viewer's map** (`Replay`, `MAP_ID`): `m` focuses it (a focus panel action, `show=False`), Esc
  (MapCleared) gives the focus back. Its state is set again only when the entry or the size changes (the window the
  keys moved is kept until then). A step forward's frames keep the shading the entry before showed
  (`frame_shade`), so each frame changes the movers only.

## The clipboard (web-fight)

- **`copy` (protocol 1.2)**: a presenter's `ctx.copy(text)` queues `{"type": "copy", "text": ...}` with the `play`
  messages, sent before the frame. The client (`web/client/src/clipboard.ts`) writes it with
  the Clipboard API in a secure context, else (a `--lan` page over plain http) through a hidden text
  area and execCommand("copy"); when both are refused its status line says "Copy failed: the browser
  refused the clipboard" (the client has no toast of its own: the server draws them).
- `ctrl+c` is a guarded key now (the log's selection is copied by the server's presenter, not the browser).
- A log region (`kind` `log`) is cut like a list's; its selection is drawn by the renderer on
  `$screen-selection-background` over the screen's background, the text keeping its colour.

## Code regions (web-editor-records)

- **The one region the client edits.** A `kit.CodeEditor` (the editor's JSON tab) is cut as a region of its own
  (kind `code`) whose `code` (protocol 1.3) carries where the text starts in the region and its size in cells, the
  text and its version, whether it has the focus, the keys it sends on (`keep`: Esc and the program's and the
  presenter's priority bindings) and its colours, read from the drawn cells (the text's, the cursor line's
  `$boost`). The text's cells go blanked (`under_code()`: the background kept), so a typed character changes no row;
  a patch carries `code` only for a region whose `code` changed.
- **The server owns the text.** The client (`web/client/src/code.ts`, CodeMirror 6: `@codemirror/state`, `view`,
  `commands`) mounts an editor there (Fira Code, a line per row, a character per cell, no wrapping, no gutter, the
  cursor line as Textual's TextArea draws it) and sends `edit` (the version it edited, the changes `[from, to,
  inserted]` each against the text before it, CodeMirror's order) after each transaction; the host applies them
  (`apply_changes()`) and gives the presenter `Changed(id, text)`. Apply JSON reads the presenter's text. A new text
  from the presenter raises the version: the client replaces its document, and an `edit` of an older version is
  dropped. A focus inside the editor sends `focus` (the presenter's focus moves there); the server's focus moving
  away blurs it. A kept key is sent as a `key` and kept from the editor; the others are the editor's (undo,
  selection, copy and paste included), never the page's.
- **The bundle** grew from 50 kB to 313 kB (105 kB gzipped) with CodeMirror's state, view and commands.
- Tests: `tests/test_web_editor_code.py` (the region, an edit, a stale edit, a new version, the client's focus; in
  Chromium, a punctuation key typed into the editor and each line's characters on the region's cells), Vitest's
  `web/client/test/code.test.ts` (the edits' encoding, the kept keys).
- **A wrapping region (protocol 1.4, web-editor-scenarios).** A `CodeEditor` with `soft_wrap` (the scenario's
  briefing; the JSON tab too, as Textual's `TextArea()` always wrapped it) carries `wrap`: the width in cells its
  lines wrap at, Textual's (`render.wrap_width()`: the text's width less the cursor's cell). The client turns on
  CodeMirror's `lineWrapping` with the content `wrap` characters wide and `white-space: break-spaces` (`web/client/src/code.ts`):
  no space hangs past the edge, so a word and the spaces after it move down together, as Textual's
  `compute_wrap_offsets()` moves a chunk; a word wider than the line folds (`overflow-wrap: anywhere`). The renderer
  wraps the same way (`render.wrap_breaks()`, held to Textual's own function in `tests/test_kit_scenarios.py`, and
  the browser's visual lines to it in Chromium). Pitfall: Textual's `wrap_width` is the scrollable content's width
  less one, so a TextArea's border and padding (2 + 2 cells) come off first; and its cursor line is every row of
  the wrapped first line.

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
- **Laid out again only when something moves** (web-editor-records). The host keeps each screen's last layout
  (`layout.LayoutCache`): `layout_key()` is the view without what is only drawn (`VOLATILE`: a field's text, a
  tick, a tree's cursor, a code editor's text but its line count, a choice's value while its picked look is only
  colours); an equal key, size and scroll reuse the layout with its nodes pointed at the new components (the two
  views list their components place for place). A new layout measures each box model once (`_MEMO`), the style
  texts are parsed once (`functools.cache`), and a drawing computes the focus path and each node's rules once.
  A layout that does start anew keeps what didn't change from the ones before (the sixth pass): a container's
  content height (`_HEIGHTS`) and its whole placement (`_PLACED`, relative to its region, its `Laid` made anew for
  the new nodes by their walk order) are cached across layouts by its kind, part, `layout_key()`, size, clip and
  scrolls, so a new action or an opened section measures and places only the sections that changed. The keys are
  made once per layout (`_KEYS`, seeded by `LayoutCache`'s own key), a tree is keyed by its shown lines' widths
  (not the nodes it holds), a Rich `Text` by its plain text, a dataclass (an option, a tree node) by its fields.
  The module's measures are global: `_LAYING` (an RLock) keeps one layout at a time, since a server's threads and a
  test's may lay out together. The drawing composes each node's colours once over its parent's and skips a node
  wholly outside the screen or its clip. The editor at 200x50 on this VM, the host's share of a key (median / p95):
  the tree's cursor 21 / 35 ms, a typed character 21 / 28, a section 19 / 336 (its tail: the first opening in a
  fresh session, nothing cached), the largest sheet 21 / 32, a tab 21 / 45 (`bench_ui.py -n 30 --editor`).
- **A pitfall the cache relies on.** `layout_key()` must hold everything a node's size depends on: a component field
  that changes a size but is listed in `VOLATILE` (or a `Text` whose styles change its width) would reuse a stale
  height or placement. A new component kind's fields are keyed by its instance's attributes, so a new field counts unless it is
  skipped on purpose.

## The parity tests

- `tests/test_layout_engine.py`: every start-menu screen at 160x45, 120x40 and 100x30 in Textual under the adapter,
  each named widget's region equal to the engine's rectangle for its id.
- `tests/test_render_parity.py`: the renderer's cells equal Textual's screen cell for cell (the Resume list
  overflowing, the Load box over it, a toast, the question box, the keys screen, the pickers, the hover style).
  `tests/parity.py` reads Textual's screen (the compositor's full update with the screens beneath, the strips the SVG
  export prints) as cells; a blank compares by its background (and underline, strike), and a mismatch reports the
  first differing cells with both sides and the rows as text. Written for Textual 8.2.8: an upgrade reruns them.
- `tests/test_map_parity.py`: a pane holding a `kit.Map` (tests/map_fixture.py's `MapFixture`) under the adapter (a
  `MapView` over the presenter's `MapState`) and through the renderer: shading and the cursor, the overview, the
  mezzanine of the two-level loft, a held callout, a hovered fighter's tooltip.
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
(to the start of that frame), `resizes`, `views`, `patches`, `frames` (the intervals between a motion's painted frames). `tests/bench_ui.py` reads them (`--only start` for the
start menu against Textual's); `?cols=&rows=` in the address fixes the size in cells.

## What bit

- Textual dispatches a message to every class of a widget's MRO that defines the handler: FittedMap's own
  `on_blur` ran before MapView's, so the editor's maps dropped their cursor on blur too. MapState keeps
  `keep_cursor` for a presenter that wants it; FittedMap leaves it off, as it behaved.
- `diff()` gives every map region a `cells` entry, empty when nothing changed: the client finishes a motion only on a
  non-empty one, else the server's own end-of-motion patch cut every animation short.
- `fights.ui.mapview` re-exports the drawing module's names by copying its namespace: an `EV` imported there after
  the copy would shadow the drawing's (the engine's events); the widget imports the kit's events as `PEV`.
- `run_test()` has `tooltips=False` by default, like notifications: the tooltip parity test asks for them.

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
- The map side on the presenter (web-editor-maps): every frame drew the whole screen again, so the painter's cursor
  spent most of its time turning the same Rich lines into cells; `render.text_cells()` keeps its answers (by the
  text's plain, spans and style, the look and the width; a new list each time) and a presenter keeps its
  size-reporting ids per view (`size_ids()`): the cursor's host share went from 26 / 40 ms (median / p95) to about
  16 / 25.
