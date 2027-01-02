# The web front end

Behaviour: the `web-client` spec (protocol v2, a web component per kit kind, the style subset as CSS, colours, focus
and typing, the mouse, sizes, dialogs and toasts, every screen in the DOM), the `web-app` spec (the web as the only
front end: `fight` and `editor` serve in the browser, no Textual, the one theme), the `web-shell` spec (the web
host, sessions, the LAN token, the key audit), the `web-replay` spec (the replay viewer)
and the `web-mapview` spec (the map on a canvas, `play`, the mouse on a map). The plan it serves is
`next_features/10_web_v3_roadmap.md` (done with wave 8, the cut-over). This file holds why it is shaped as it is, how
parity was judged, and what bit.

## Layout

- `src/fights/web/`: `host.py` (the web host: a `Session` per tab running a presenter `Program`, its context, the
  messages in, the trees and patches out), `tree.py` (a view as protocol v2's nodes, the patch between two trees, the
  footer's keys), `server.py` (Starlette on uvicorn: `GET /`, the bundle's files, `/ws`; `serve()` for `fight`, `editor`,
  `fights-web --replay` and `--icons`), `replay.py` (the replay viewer as a `ReplayProgram`), `iconlab.py` (the icon preview, `fights-web
  --icons`), `spans.py` (Rich `Text` to spans and map
  cells), `watch.py` (table play), `theme.json` (the one theme's tokens, which the spans resolve), `static/` (the
  built client, committed).
- `src/fights/present/style.py`: the few look constants both hosts share (`PANE_STYLE`, `PANE_FOCUS_BORDER`,
  `SCROLLBAR_SIZE`, `TOAST_TIMEOUT`, `as_text()`); `style.ts` holds the same values.
- `web/client/`: TypeScript + Vite + Svelte 5. Under `web/client/src/`: `web/client/src/App.svelte` (the shell: measuring a cell,
  the socket, the screens, keys, clicks, tooltips, the toast rack, resizes, reconnecting), `store.svelte.ts` (the
  tree held, patched in place), `kit/` (a component per kit kind, `kit.css`), `style.ts` (the style subset as CSS),
  `colour.ts` (Textual's colour arithmetic over the theme's tokens), `border.ts` (Textual's border kinds in
  CSS), `text.ts` (a span's CSS, a tree's lines, a suggestion), `sizes.ts` (the sizes the browser reports),
  `input.ts` and `keys.ts` (key names, the field's own keys), `grid.ts` and `player.ts` (a map's canvas and its
  motions), `ground.ts`, `onepool.ts`, `fog.ts` and `fire.ts` (the ground layers, the 3D floor's blood and the flames), `gpu.ts` (the GPU's mosaic pass), `code.ts` (CodeMirror), `clipboard.ts`, `overlay.ts` (a choice's open list), `timing.ts`, `protocol.ts`,
  `theme.css` (the one theme, Textual's `textual-dark` frozen at the cut-over; kept by hand);
  `web/client/public/fonts/` (Fira Code 6.2 and its licence), `web/client/test/` (Vitest).

## Building the client

Node is needed only to work on the client; running the web host never needs it.

```bash
cd web/client
npm install
npm run build          # vite build into src/fights/web/static/, then static/build.json (the sources' hash)
npm test               # Vitest: the style subset, colours, a dim span, key names, the map grid, the player, CodeMirror
```

Commit `src/fights/web/static/` with the sources that made it. `test_web_replay.py` compares `static/build.json` with
a hash of `web/client/src/` (sorted POSIX paths, CRLF read as LF), and fails on a stale bundle.
`test_the_two_theme_files_agree` fails when `src/fights/web/theme.json` and `web/client/src/theme.css` differ on a
token: change both together (there is no generator since Textual left).

## The tree and its patches (protocol v2)

- **The browser gets the components.** A `view` is the top screen's tree, and the screens beneath while it is a
  dialog (a `Root` whose presenter is `MODAL`), each node its kit kind (`k`), its key (its id, else `parent/2`), its
  style, classes, parts, focus style, tooltip, `rs` (it reports its size), `f` (it takes the focus) and its kind's
  fields (`tree.Serializer`). A tab set, a switcher and a section send only what they show. Rich `Text` is lines of
  spans with only what the text sets (`fg`, `bg` through MONOKAI, `b i u s d r`): the colours it doesn't set, and
  `dim` and `reverse`, are the client's, since only the client knows the background beneath.
- **A patch is ops on nodes by key** (`tree.diff()`): `set` (a node's changed fields), `replace` (a node whose
  children changed in number, kind or key, sent whole), `log` (a log's texts are kept by their index, so a write is
  "drop n lines, add these"), `cells` (a map's changed cells). A new screen, a new size or a reconnect is a `view`.
  `focus` rides every patch, `toasts` when they changed. The ops carry the screen's index (`s`): explicit ids may
  repeat across the screens of a dialog.
- **The store** (`store.svelte.ts`): each node in a NodeBox whose fields are one raw value; a `set` swaps it, so
  only that node's component draws again. Map cells are written in place and handed to the canvas (onCells), never
  through Svelte.
- **The host lays nothing out.** What a presenter needs to know of sizes comes from the browser (below); a list's
  page is its reported height.

## The client's components

- **One component per kind** (`kit/Node.svelte` dispatches): `Container` (Root, Row, Column, Grid, a pane that
  isn't a list, a switcher: docked children in grid areas around the rest), `Pane` (a pane holding one list, tree,
  map or code editor is that component with the pane's border and title, as Textual draws it), `Static` (and
  `Selector`), `Log`, `Button`, `OptionList` (and `SelectionList`), `Input`, `Select`, `Checkbox`, `Tree`, `Tabs`,
  `Collapsible`, `CodeEditor`, `Header`, `Footer`, `Map`. Every one is a `Frame`: the element (its size, margin,
  background, its border's cells as padding), its border's pieces and the pane's title in the edges, and its content
  element (layout, scrolling). The scrollbar sits inside the padding, as Textual's does.
- **Textual's default CSS is data in `style.ts`** (DEFAULTS, PARTS: the table the old layout engine held), so a
  component's rules are its widget's defaults, the hosts' (`.pane`, one-cell scrollbars), its own style and the
  pseudo-classes in force (rulesOf(): focus, focus within, a variant, `-invalid`), as Textual cascades them.
- **Characters Textual draws stay characters**: a tree's guides and arrows, a selection list's `[x]`, a tick box's
  `[x]` / `[ ]` (the editor's Tick, not Textual's `▐X▌`), a select's `▼`, the footer's keys, the header's `⭘`.
  Borders, the tab underline and scrollbars are CSS.

## The style subset as CSS (`style.ts`)

- A cell is `var(--cell)` wide and a line `var(--line)` high, both measured from Fira Code in pixels at start-up.
- Sizes: cells and lines; `fr` along the parent's layout is `flex: N 1 0` (with `min-*: 0`), across it a stretch;
  `%` is `%`; `auto` is the content's (`fit-content` across). An unset size along the layout fills (Textual's
  `None`). An `auto` height holding a fraction fills what its parent leaves (grows()): Textual resolves an `fr` in
  an auto container against the space above it, CSS would give it nothing.
- Margins between siblings collapse to the larger (collapses(): each child takes only what is over the previous
  one's touching margin). Docks are grid areas. `align` is the container's `justify-content` / `align-items`;
  `content-align` and `text-align` the text's.
- Borders (`border.ts`): every kind takes one cell a side; `round`, `solid`, `heavy`, `double` are a line through
  the middle of the edge's cells (rounded when all four are round); `tall` is an eighth at the top and the bottom and
  a quarter-cell bar on each side, the widget's background stopping three quarters into the side cells, as the
  block characters draw it; `thick`, `outer`, `hkey`, `vkey` the parts of their cells their characters fill. The
  title sits two cells in (after the corner and one line), the subtitle as far from the right.
- Colours (`colour.ts`): every element works out its opaque background (its own composed over the one beneath, a
  tint over that) and its colour (`auto` is Textual's contrast rule on that background), and gives both to what is
  inside (its ink). A span's `dim` blends 66% from that background, `reverse` swaps; CSS gets concrete colours. A
  dialog's backdrop is the one translucent colour, painted over the screens beneath.
- Legible as the terminal draws it (inkOn(), inkHex() for the map's cells): Windows Terminal with
  `adjustIndistinguishableColors: always` lightens or darkens a foreground under an Oklab distance of 0.5 from its
  background (ColorFix::GetPerceivableColor()), so the TUI shows `$secondary` borders as `#5f9ad4`, not `#004578`,
  and muted or dim text lighter. The client does the same to every foreground it draws, as the last step after
  composing; the background is never changed. `?contrast=0` (setContrast(false)) draws Textual's own colours: the
  parity tests used it, since Textual's SVG had none of it.

## Focus, keys and typing

- **The server owns the focus**, but on the fight screen. Each component reads `ui.focus` and `ui.path` (the ids
  holding it) for its looks; a field or a code editor takes the browser's focus when the server gives it the focus (its
  text selected when Textual would select it).
- **On the fight screen the page moves the focus first and tells the host** (display-switches-client): `focus`, with
  the id, a number `n`, what has the whole screen and which panes are hidden. The host's router, the footer and the map's
  border read the focus, so it needs it; it needs the rest because only a map that shows is animated, and Tab skips a
  hidden pane. Every answer carries the last `n` the host took, and the page drops the focus of an answer older than
  its own last move. That is why the message goes *before* any later key and why `setting` takes its number from the
  same count: an answer to either is as new as the page. A focus the host moves (a dialog, a turn's start) comes with
  the page's latest number and holds. A dropped answer's map `cursor` is dropped with it (`stale()`): the page has
  already put the cursor where the host will (MapView.focus()), so a step typed at once moves it.
- **Keys**: every key goes to the router as before (`input.ts`'s names, `KEPT`, `GUARDED`), but a field holding the
  browser's focus keeps typing, the caret's and the selection's moves, deleting, the clipboard and undo
  (`keys.ts`); Enter, Esc, Tab, up, down, bindings and function keys still go. An edit is an `input`: the field's
  id, the version it edited, the value. The host applies it as Textual's Input would (`max_length`, an integer
  field's pattern; a refused value raises the version, so the field shows the presenter's again) and drops an older
  version's. A value the presenter sets raises the version (`Serializer.field`: the value the client holds is kept).
- **A suggestion** shows its rest after the value, dim, while the caret is at the end; `right` there takes it (the
  client works it out from the field's `suggestions`, as Textual's suggester).
- **Selection and copy**: text in a static or a log is the browser's to select and copy; ctrl+c goes to the server
  only when nothing is selected, or when the selection is in a selectable log (the client reports it as `select`, a
  TextSelected, and the presenter's copy binding copies it and says "Copied", as in Textual).

## Who answers a key of the fight screen

- **The switches are the page's.** `kit.Panes` carries `switches` ({key: action}, made from the presenter's bindings, so
  the keys screen, the manual and the page read one table), `acts` (the keys that act: they give the panes back first)
  and the ids and names the notices need. `web/client/src/screen.ts` is the machine: what a panel's key, `z`, `q`, ctrl+i, `g`, `v` on the map and
  Esc do to `{full, map, hidden, sides, view3d, grab}`, pure, tested in `screen.test.ts`. No other place may hold a copy: the
  host keeps only `whole` and `unseen`, told by the `focus` message, and `Panes.back`, a counter it raises when a pick or
  an act gives the panes back.
- **One side answers a key**, or it is done twice: the page answers those of `switches` and the map's view keys, the host
  every other. One of the page's that reaches the host (typed before the page had the view) is handed back as a
  `map_key` play. `test_every_key_has_one_side` walks every binding. A typed character reaches `web/client/src/App.svelte` as text:
  a new switch on a punctuation key needs its name in `web/client/src/input.ts`, or it quietly goes round by the server.
- **The story is the host's.** It opens beside the fight or over it, outside what the page lays out, so there `z` and `q`
  go to the host: `keeps_switch()` stops the host from handing them back.
- **Keys typed at a dialog that isn't there yet.** ctrl+k and `o` typed fast must not press the screen's own `o`, nor `f`
  move the focus. `Panes.opens` names the keys that open one: after such a key the page answers nothing by itself until
  the answer to it is in (the key message carries a number, `n`, as the focus does), and sends every key on.
- **The host may press keys** (a `press` play, from the keys screen): the page takes them one by one through the same
  door as a typed key, each after the answer to the one before.
- **`setting`** writes `map_3d` or `hide_log`, nothing else of `settings.json` (`host.SETTINGS`); the first view carries both.
- **Testing "at once"**: with a server that doesn't answer (`silent()` in `tests/web_browser.py`), never with a clock. A
  switch that still waits shows only there.
- **The page's own notices** (`doing.note`) go in the server's rack with negative numbers.

## The mouse and sizes

- A press and release on one component is a click, sent as its id (with the option's index, a tree node's id, `>`
  and the id for its arrow, a tab's id, an overlay's value, a selector's half); the host runs `behave.click()`. A
  footer key is sent as its key. Hover is CSS (`:hover`), a button's is its component's (its edges change colour).
- Scrolling is the element's own: the wheel and the scrollbars scroll without a message; a list keeps its highlight
  in view, a tree its cursor (reveal(): the least move, within that element only); a focus moved by a key is
  centred when it was out of view; `ctx.scroll_to()` reaches the client as `scroll` (its `lines`, [first, count],
  revealed as a span of the element: the line height times them).
- Tooltips: half a second under the mouse, the nearest component's or option's, at most 40 cells, on `$panel`. A
  map's tooltip is the presenter's text for the hovered cell, looked for again after each patch. It follows the mouse
  by the moves that reach the page: nothing under it stops a `mousemove` (the 3D canvas did: no tooltip there, or one
  left where the flat map's last was).
- Sizes (`sizes.ts`): a ResizeObserver on every component that reports its size, every list, tree and log, sent
  as one `sizes` message a frame with only what changed; the host gives them to the presenter as `Sized` and keeps
  the pages. Until a size comes a presenter draws with its defaults (the map picker's preview guesses its pane).

## The map (web-mapview)

- **The host sends the level, the browser owns what shows of it (map-view-client).** A map node holds the whole level
  shown (its `cells`, two characters a cell, and its layers), drawn with no cursor, no callouts, no rulers and no
  padding. The window, the zoom, whether it follows, the drag and the cursor's steps are `web/client/src/view.ts`'s
  (MapView: no DOM, no Svelte), so no gesture waits for the server; a server-side window made every pan a redraw of the
  map (44 ms on the 50 by 50 warehouse, 115 in 3D). The server keeps what the rules know: `shade` (where the cursor
  may stand), `home`, `actor`, `jumps`, the level, the cursor last told. A new gesture belongs in `view.ts` with a test
  in `view.test.ts`; a new thing the rules must say is a field of `kit.Map` read by its take().
- **Views outlive their component.** viewOf() keeps one by map id: a pane replaced (the big map, a layout) must not
  lose the player's place. A new `map_id` (another fight, another record in the editor) starts afresh.
- **Every level is in the page.** A map with levels has a `Level` child for each (its own cells, layers and frames), and
  which one shows is `view.ts`'s (`level`); a map with one is its own level, with no child. The host is told the level with the
  cursor (`level` on the `cursor` message; `look`: only turned to, so the motion plays on), because the cursor's words, a click and the next `home` need it.
  The first view carries the level the host wants seen and `Session.rest()` the others right after: a level asked for
  before it is in waits in `view.ts` (`asked`). A cell in a message is the map's own (the engine's rows, the levels one
  under the other); `Level.origin` turns it into the level's. The pane's title holds `LEVEL_MARK` where the
  page writes the level's name.
- **Each level has its own draw key** (`Board.level_key()`): the map's key cut to what shows on that level, its own
  cells, the ground seen through open air, and the arrow of someone overhead. What a level gains from another must be
  in it, or that level goes stale while the other is drawn ("Never stale" runs on a mezzanine for that).
- **A motion plays on every level it touches** (`frames[].levels`), so turning to another mid-way shows it there.
- **`look`: the host asks, the browser decides.** `MapState.look(cell, kind)`: `turn` always centres, `follow` (an
  AI's turn) only while the map follows, `show` scrolls the least. Each is numbered on one counter for every map, and
  the client applies a number once: the node is sent again for a hundred other reasons, and each would take the view
  back from the player. A look that comes before the pane has a size, or for a level not in yet, waits. A
  placed cursor (`cursor`) is numbered likewise, so the answer to an old step never moves the cursor back.
- **The messages keep the player's order.** A step moves the cursor at once and is told as `cursor`, at most one a
  display frame; whatever is sent next (a key, a press) flushes it first, so Enter picks the cell the player saw. A
  step ends a motion, as a key does (the player is taking their turn); a pan, a zoom or a jump leaves it playing.
- **View keys.** `view_keys` (the focused map's) and `free_keys` (the zoom's, which need no focus) are the bindings the
  client answers itself, sent with the node so a presenter's own binding on the same key still wins. A key pressed
  before the page knows of the new focus goes to the host, which gives it back as a `map_key` play. A focus that is
  a component without a node of its own (the fight's map pane) needs its `view_keys` on `focused_component()`.
- **The mouse on a map** is sent as the map cell under it (none off the map): press, release, move and leave, never the
  middle button's drag, never the wheel, which does nothing over a map. The hovered cell's outline is the client's;
  the words (`tip`) carry their cell and show only while the mouse is still on it.
- **Drawn on change (`fights.present.fight.board.MapKey`).** The fight draws its map again only when the key differs:
  everything `map_text()` and the layers read, the state and the grid by identity. An input either gains must go in
  the key, or the map goes stale: "Never stale" (`tests/test_map_draw.py`) compares each message with a fresh
  drawing. A test that patches a drawing function has to empty `Board.drawn` and `Board.laid` itself.
- **What is painted.** The canvas is the window's cells; a drag gives it a few cells more on each side and slides it.
  The cursor and the callouts are looks put over cells as they are painted (`dressing` in `kit/Map.svelte`), so
  neither is in the grid that patches and motions write to; the rulers and the off-screen line are the page's text.
- **A zoom step glides** (`zoom.ts`): `kit/Map.svelte` keeps a picture of the flat map before its canvases take the new
  window, then animates both from the old cells' places to the new ones. The map's height is the pane's at every zoom:
  a new height resizes the 3D canvas, and its camera then jumps instead of gliding.
- **`play`: the client plays and ends the motion (animation-pace).** A map's new motion goes as one `play` (its `motion`
  number, each frame the cells it changes from the one before, its ms; `after` empty; `speed` when not 1) before the
  patch, and its cells are taken out of that patch. The client keeps the last frame until the patch the motion's end
  brings: the cells drawn when the motion started still hold the turn just played's selection, and painted at the end
  they showed it again for a moment before the next turn's. The tree held for the client takes the last frame's cells,
  so that patch holds every cell that differs. A key or a press ends every motion first; the next patch then holds every
  cell the frames touched. The client (`player.ts`) plays the frames on a motion timeline (steady-motion): the motion
  time `t` starts at 0 on the display frame that paints the first frame and moves by each display frame's gap, at most
  STALL_MS (50 ms); frame *k* is painted on the first display frame where `t` plus half the display's interval (the
  median of its recent gaps within 4..50 ms, 60 Hz's before any) reaches the frames' ms before it, so a duration is
  rounded to the nearest display frame and an on-time frame never moves the ones after it. One frame a display frame: a
  frame painted more than half a display frame late, or with its own end reached too (the frame after it due as well),
  sets `t` back to its start, so the motion waits for its frames (a slow display, a hitch) and never catches up;
  `played` goes out on the first display frame where `t + half` reaches the total. Pitfall: never time a frame from its
  own paint (`dueAt = now + ms`, animation-pace's): each frame then grows by up to a display frame, by how the vsync
  times' sub-millisecond jitter falls (50 ms flipped between three and four 60 Hz frames), and the motion drifts. A
  catch-up (painting the frames already due together, to keep the server's pace) read as a stutter, and a server's clock
  that ended the motion cut its tail. A frame's `ops` (the kit Map's `beside`: the fighters' cards per frame, so its hit
  flash shows with the map's) are applied in that same paint; `Session.beside()` takes them out of the patch and holds
  the last frame's, as for the cells. Never sync another component to a motion with server timers: the client's display
  frames drift from them.
- **The camera of a turn is a shot over the view, never a change of it (follow-camera).** The host says what matters at each frame
  (`focus_of()` in `draw.py`, the `play`'s `focus`), `follow.ts` picks the boxes for now and a little ahead (the glide lags a walk
  otherwise), and MapView.frame() turns them into a window that layout() alone reads. The player's zoom and place are never
  written, so going back is dropping the shot; the next `look` drops it, or RELEASE_MS with none (the replay asks for none).
  Its beat before the turn is a frame put before the others, the effects shifted, so cuts and clocks need nothing new. The flat map gets one box for
  the whole motion: each zoom draws its canvases again.
- **The wait for a falling body is the motion's tail (map-3d-ragdoll).** The falls came with the patch after `played`, which also began the next turn. Now
  the `play` brings the same fields (`rest`, falling_ops()), a client in 3D applies them in a last frame of 0 ms, and the player holds
  `played` back while the scene says a body is limp. The closing patch sets them once more: a fall is the same while its entry is, so nothing falls
  twice. Blood is not waited for: it spreads for seconds after.
- **What may end a motion early: only this client's input and a new view.** settleMaps() (`web/client/src/maps.ts`) ends
  every map's motion on a key this client sends (App.svelte's keydown and a footer key's click: reason `key`; of the keys the map's view
  answers, only a cursor's step), a press
  on a map (`press`, the Map's mousedown) and a `view` (`view`), before the message goes: the server ends its motions
  before it answers a key or a press, and its patch's `cells` must find the frames ended. Anything else that reaches a
  playing map waits or redraws (MapMotion, `web/client/src/motion.ts`): a `cells` op and a new whole `cells` of the same
  shape are appended to the after-cells (Player.defer()); a change of the offset, `cw`, `bg`, the measured box,
  `autoW`/`autoH`, the zoom or the device-pixel ratio draws the frame on show again from the grid (it holds the frames
  painted so far) and the motion plays on. Why a redraw must not end it: a pane's sub-title changing the map's box, a
  focus change's `bg`, a ResizeObserver tick each cut motions (a turn rushed, its shots and gore gone), and each new
  field was another way in; `hold_playing()` and `hold_ground()` stay on the server, a second line of defence and the
  end patch's diff. Only whole cells of another shape (another map) end it, as `stale`. A motion ended by anything but
  this client's key or press (a view, a new `play`, the Map torn down by a `replace`) still sends `played`, or the
  server would wait out MOTION_SLACK.
- **Who ends a motion.** The client: once the last frame's time ran out, `Player`'s `onPlayed` and the Map component
  sends `{"type": "played", "id", "motion"}`; `Session.motion_played()` hands it to `MapState.motion_played()`,
  which ends that motion if it still plays (a stale number, a motion a key already ended, does nothing). The host
  marks a map whose `play` it sends to a client `host_paced` (`Session.client_paced()`, only with a `send`): its timer
  is then a fallback, the frames' total plus MOTION_SLACK (3 s) from when the frames went out, for a hidden tab (no
  display frames) or one gone. A session with no client (the tests' `Session`s, the presenter harness) is never
  `host_paced`: the clock ends the motion at the frames' total, as before, so their timings hold.
- **The replay viewer's map** (`Replay`, `MAP_ID`): `m` focuses it, Esc gives the focus back; a step forward's frames
  keep the shading the entry before showed (`frame_shade`).

## Ground layers (web-ground-layers)

- **The handshake.** The client's `hello` carries `layers: 1`; `Session.set_layers()` keeps it and draws every map
  again (the first screen was pushed before the hello was read). Presenters read it as `Presenter.layers` (the
  context's `layers`; the harness's has none). For such a session the fight's map, the placement map
  and the replay viewer's map are drawn with `map_text(ground_marks=(), fog=None, floor_flag=True)` and their
  `kit.Map` carries `ground`, `raised`, `living`, `fog`, `mark_style` (`fights.present.map.layers.ground_layers()`),
  in the text's own cells: the level's, from its first. `Board.fog_shown()` is
  false there, so the server's fog clock never runs. Without `layers` (an old bundle) nothing
  changes. The editor's maps draw neither marks nor fog, so they send no layers.
- **The FLOOR flag.** `map_text(floor_flag=True)` puts `FLOOR_META` in a bare floor cell's style (its tile's own glyph,
  no content: the cells `_cell_look()` calls bare); `spans.cells()` turns it into flag 16. The client paints a cell in
  passes (MapCanvas.drawCell() in `grid.ts`): the background, a FLOOR glyph, the cell's slice of the marks' image, any other
  glyph, the slice of the light image (added, `lighter`). Patches and `play` frames paint the same way.
- **The SOLID flag** (128, `SOLID_META`): a living fighter's cells (`ctx.at`: a label, a big one's other cells, a
  figure's footprint). The user's layers are the floor, its marks, the fighter's background, the fighter, then the
  air (the flames' and the fog's canvases), so a SOLID cell's background is painted again after the marks (and a
  body's slice) and it gets no light slice. Bodies and objects stay on the floor: the light still goes over them.
  The flag is per cell, so it follows a motion's frames with no client bookkeeping.
- **The TOP flag** (256, the client's alone, in `grid.ts`): a callout's cells (placeCalls() in `view.ts`). They are painted
  last, background and glyph, so a callout stays readable over a figure: without it the cell had no FIGURE flag and
  the figure's slice was drawn over the text in the figure's own colour (a solid block on a reversed actor). The light
  layer leaves these cells alone.
- **A map node's `cells` follow the frames.** The player writes each frame's cells into the node (keepCells() in
  `store.svelte.ts`, as a `cells` op does), so the node holds what the server's held tree holds; a canvas drawn again
  from it (the box resized, a zoom) used to bring back the cells from before the motion. A canvas not sized yet composes no marks
  (drawImage() of a 0 x 0 image throws, and the effect that threw left the map blank).
- **`ground` held back during a motion.** While a map's `frames` play, `Session.hold_ground()` takes `ground` out of
  the patch (its `set` and its `ground` op) and keeps the client's in the tree held for it, with the node's `round`
  and `fresh_from` (`HELD_LAYERS`), so the patch the motion's end brings holds the change, diffed against what the
  client holds: the walk plays, then the drips land (the state has them as soon as the turn resolves).
- **Marks laid hit by hit (web-hit-by-hit).** A hit's marks are the exception (an area's, a multi-hit action's, and
  a single hit's strike: its spray and blood land on its flash, not after the push, the beat and the step after it):
  `marks.mark_hits()` tells which hit each new mark belongs to (counting `HitBegins`), `build_animation(mark_hits=)`
  puts a `release` (how many of the turn's marks are laid by then) on each hit's flash frame, `layers.ground_frames()`
  turns that into the node's entry count per frame, and `Session.laying_ground()` (after `hold_ground()`) puts a
  `ground` op in those frames (a `set` of `fresh_from` and `round` before the first), so a shell's scorch lands with
  its flash and flames. What no frame released still comes with the motion's end.
- **The motion's clock starts when its frames are drawn.** `FightPresenter.motion_frames()` draws every frame for the
  `play` (a map redraw each), which takes a while on a big map; a clock started at `MapView.play()` would count that
  time against the client. `MapState.clock_from_now()` starts it again once they are drawn, and again when the `play`
  goes out (`Session.client_paced()`), now with MOTION_SLACK.
- **The effects keep to the frames: one clock.** The flames, the gore bursts, the shots and the flames' light run on the
  player's effect clock (`Player.clock()`, each layer's `clock`, the light's `effectClock`), not on `now - t0`: while a
  motion plays it is `startedAt + speed * t`, the motion time, continuous between display frames and paused only where
  the timeline pauses, so a shot never lands before the frame that shows the hit. `t` for a wall time is what the
  display frame at that time settles it to (a pure function of the frames seen, `settle()`), committed once per display
  frame by the player's tick: a layer whose requestAnimationFrame callback runs before the player's reads the same value
  as one after it. While a motion plays it runs `speed` times as fast (the `play`'s `speed`, the motion speed), and the
  player scales the effects' `at` and `ms` by it: the frames come divided by the speed from `build_animation()`, but a
  flame's own FIRE_MS, a crack's CRACK_MS and dust's DUST_MS are the client's, so the clock scales them instead. Between
  motions it runs at 1 (the standing flames' pulse).
- **A ground entry never changes once sent (stacking-marks).** The engine only appends marks (no replacement, no
  cap), and an entry depends only on its mark, the window and the level: its ninth element is the mark's round, not
  a per-change `fresh` flag (which flipped back to 0 on the next change and made every entry change). So when the
  old `ground` is a prefix of the new one, `tree.ground_op()` sends `{"op": "ground", "add": [...]}` with the new
  entries only (as `log_op()` does for a log), and a turn costs the wire its own marks, not the fight's length. A
  pan, a level shown and an undo change the prefix, and `ground` goes whole in the `set`. The prefix check is a list
  comparison on the server, O(window marks), cheap next to building the entries.
- **`fresh_from` instead of a fresh flag.** The node carries the index in `ground` of the first entry the change
  shown made (`layers.ground_layers()`: the marks past `len(Session.marks_before())`, exact now that the list only
  grows; the replay viewer's entry before), the length of `ground` when none. The client animates an entry at or past it that
  it never drew.
- **Ageing is the client's (mark-ageing).** The node carries `round` (`marks.round_of()`: the scenario progress's
  round, 0 without one) and each entry its mark's round; `ground.ts`'s ageOf() mixes a blood mark's settled colour
  toward AGED by the rounds between them over AGE_ROUNDS (12), after the 7 s drying (the mix is scaled by how far it
  has dried). The server sending each mark's age would change every entry every round and defeat the append op. A
  round-0 mark on a node of round 1 or more is an older fight's and shows fully aged. Only blood ages: another
  material (`gore`), scorch, singe, charred and debris keep their look; the age is in a shape's signature, so its
  cached characters change with it.
- **The baked floor (stacking-marks).** `Ground.compose()` lays a per-node floor first: the head of the list whose
  shapes are all settled (under- and over-parts), drawn once onto two canvases of the map's size and laid with
  `copy` (a plain draw rounds faint pixels' colour), then the rest of the list over it as before. A shape settling
  at the floor's end is added to it; one whose box (cells grown by REACH) meets a shape the floor holds bakes it
  again from nothing, as does a new key (its size, place, look, gore flag, round, raised or liquid cells) or a head
  that no longer matches (a pan, a level, an undo): baked together, overlapping shapes are one cluster, as a pan's
  or a round's rebuild clusters them, so their cached characters are found again (adding them apart left a pan
  rastering a cluster nobody had cached). A round costs one rebuild; between rebuilds a compose is a blit and the
  young marks. `floorBuilds` and `floorHolds` are the tests' hooks.
- **Per-run layers, newest on top** (`ground.ts`): the shapes are built per mark from mulberry32 of its seed, in cell
  units; an area's scorch (consecutive scorch marks with one origin) is one stain over the run's own cells (web-fire-areas),
  darker toward the origin, clipped to the cells feathered by a quarter cell: a round burst round a cone's origin
  charred the floor behind and beside the dragon. A run of
  consecutive shapes of one layer (blood: drip, spray, blood, pool; soot: scorch, singe) is drawn into a scratch
  canvas, so its drops merge, cut away on `raised` with `destination-out`, then laid on the under-image at the
  tileset's opacity (blood × 0.92). A tileset's `blood` and `scorch` shift the prototype's colours by their distance
  from the defaults.
- **Marks and flames as characters (mosaic-effects).** The shapes are drawn as the figures are, but through a colour
  mosaic of their own (`mosaic.ts`): icons.ts's markOf() reads a white silhouette and thresholds coverage at a half,
  which turns a soft stain into solid blocks, so here the alpha is the shade (full block over SOLID, a quadrant block
  on a clean edge, braille on anything ragged or faint) and each character's ink is the alpha-weighted mean colour.
  The raster is RX x RY (64 x 64) samples a cell whatever the zoom, so the characters are the same at every zoom and
  the cache survives one. A run is rastered by clusters (its shapes whose boxes, cells grown by REACH and clipped to
  the canvas's cells, overlap), not over the window: a whole window at 64 samples a cell is millions of samples a
  frame. The settled marks (older than YOUNG_S) and the young ones are clustered apart, the young drawn after them:
  clustered together, one fresh drop on a bloody floor made one big young cluster rastered on every display frame for
  ten seconds (130 ms a compose on the lair: every animation lagged and the server's clock ended some unpainted). A
  settled cluster keeps its characters (a cache keyed by the style, the box's size, the raised cells and the shapes
  where they lie in it, with signatures from their first cell: a pan keeps them) and their drawing at the place (an
  image per cluster, keyed by where the box lies), both cleared past CACHE_MAX, so a repaint blits it. A young
  cluster is rastered again at most every YOUNG_FRAME_MS (80 ms), at half the samples (4 x 8 a character): the
  mosaic arrives in steps, slightly coarser until it settles. Young and settled are per part (SETTLE): a stain and
  its over-image (glow, sparks, sheen) settle apart, so a breath's soot is rastered for its 0.35 s of spreading and
  then only its sparks are, for GLOW_S (a cone's whole stain every step cost 50 ms). The map repaints only the
  cells of `Ground.changed()` on a young step (this step's young boxes and the last's), not the whole map. The
  characters go on each cell's own rounded edges, as paintFigureCell() does. Pitfall: drawMarks() sets a block's
  alpha to its shade, so the layer's opacity scales only the braille dots; that is the prototype's look, the one the
  user picked (`openspec/changes/archive/2026-11-07-mosaic-effects/prototype/`), and the blood × 0.92 goes into the raster's alpha
  instead.
- **Arrivals** are keyed `kind:seed` (counted, for two copies): the seed hashes the map cell, so panning shifts every
  column and the window's place isn't needed. Only the window's marks are sent, so a `Ground` remembers every key it
  has drawn for the component's life (SEEN_MAX keys past every key in the window, the oldest not shown dropped
  first), not just the last list: a mark scrolled out and back, or a level shown again, keeps its first arrival. And
  a key arrives (born now) only when its entry is at or past the node's `fresh_from` (the marks beyond the ones
  before the change shown, `Session.marks_before()`: the state before the newest entry that isn't a `say` or a
  `turn`; the replay viewer's entry before), so a mark made off-screen turns ago is there as it is when first scrolled
  to. The marks at a component's first draw are there from the start (born at -Infinity). While one is younger than
  YOUNG_S (10 s) the component repaints when the young marks' characters step (YOUNG_FRAME_MS), and on every display
  frame while a label turns, and then only the cells that change (repaintSome(): `Ground.changed()`'s boxes and the
  turning fighters' cells, a figure's whole footprint, this frame's and the last's): a whole repaint on every frame
  showed the same characters for ten seconds after every hit, and took the display frames the next turn's motion
  needed; `window.__fights.arrivals` counts the marks that
  arrived.
- **The fog** is `fog.ts`'s FogLayer on a second canvas absolutely placed over the map's (`pointer-events: none`),
  sized to it and clipped to the cells; it draws on display frames while there is fog and skips frames while
  document.visibilityState is `hidden`. A fresh burst's glow (Ground.glows()) lights it.
- **The side overlay (side-overlay)** is the topmost canvas (`canvas.sides`, `sideoverlay.ts`): the map's, the
  effects', the bursts', the acid's, the shots', the fog's, the light's two, then it (the icon preview's guides
  above). The principle it serves: diegetic layers may hide a side, the player's knowledge on demand must not. It is
  drawn whole after every paint of the map's canvas (MapCanvas.onDrawn, coalesced in a microtask), never on a clock
  of its own: the controls are copies of the map canvas's pixels, so they must follow every frame and young-mark step.
  Why the controls are drawn twice: the map's canvas still draws them below (the motion, the marks' slices and the
  stains all live there), and the copy on top is identical in place, so it shows only where the fog, a flame or the
  dark covered it; a bare floor control (the aim) is copied at CONTROL_FLOOR_ALPHA, so a fogged aim shows through
  without wiping the fog off it. The actor (ACTOR cells) is copied only while the overlay shows: with it off the
  actor is the world's, shaded and fogged (only an AI's turn: the player's picks turn the overlay on); on the map's
  canvas drawCell() paints an ACTOR cell's background again after the floor's layers and their light, so the highlight
  is over the marks, and draws its glyph or figure without its stain. A keyline round the glyph was tried and
  dropped: stroked under the fill it broke the font's shapes at the map's size.
  A control cell holding a fighter (CONTROL and SOLID: the actor, the cursor's target)
  gets no overlay label: the reversed label's background is the side colour, and a glowing label on it was unreadable;
  for the same reason `aim_controls()` leaves the caught fighters out of the aim's controls. Labels follow a motion by
  their two characters (labelCell()), since `living` is only sent with the motion's end. A figure's overlay is the
  icon's smooth silhouette (its body shapes), not the mosaic's mask: dilated round braille dots, the mosaic gave every
  dot a ring. Its edge and keyline are grown by whole pixels, or the 1 px keyline came out half transparent. Pitfall:
  the Skia canvas the Vitest tests draw on showed no shadow for the glow, so the glow is judged in a browser.
- **No reduced motion on purpose.** The client never reads `prefers-reduced-motion` (`matchMedia`): the user's Windows
  has animation effects off and they still want these. `ground.test.ts` checks the sources never call it.
- **Fire effects (web-fire-areas).** A turn's fiery areas (`marks.fire_areas()`: each `AreaStruck` whose action
  `marks.fiery()` calls fiery, its aim from the command) go into `build_animation()` (its `fire`) only for a layers session:
  a Frame of FIRE_MS carrying them follows the move before the action and a throw's flight (an area's: each hit's
  flames start with its flash, held to FIRE_MS before the next hit), so the motion waits for the flames. `layers.fire_effects()` turns the frames into
  the `kit.Map`'s `effects` (`at` the ms of the frames before, cells in the node's grid, one cell round the window
  kept) and the host puts them on the `play`. The TUI and an old client get neither the effects nor the hold: a hold
  for flames nobody draws only slowed the turn.
- **The flames' steps.** A step of the flames (the tongues rastered, their characters picked and painted, the glow
  blurred) costs about 20 ms at a dragon's breath's peak, so FireLayer.draw() draws one at most every FIRE_STEP_MS
  (40 ms, unless another effect has caught) and leaves the canvas as it is in between. drawInked() batches the
  characters by ink and alpha (one path and one fill each).
- **The effects canvas** (`fire.ts`'s FireLayer) sits between the map's canvas and the fog's (`pointer-events: none`,
  `mix-blend-mode: screen`, so the additive flames light the map under them); it runs its own display-frame clock
  while an effect burns and is cleared when the last dies down. The player starts the effects at the first frame's
  paint and drops them when a finish comes well before the frames' end (a key's cut, CUT_SLACK_MS); the motion's own
  end lets them die down. The flames are clipped to the effect's exact cells (no feather): the cells an area leaves out
  are the ones behind a wall it stopped at and the attacker's own, and a glow spilling there read as fire through the
  wall. The burning cells light the fog over them (FogLayer.glows). The tongues are rastered every frame (they move)
  over the burning cells' box at the mosaic's resolution; the canvas gets that raster scaled at GLOW_ALPHA, blurred
  by GLOW_BLUR of a cell (`filter`; none where it isn't supported), then its characters added, both clipped to the
  cells. FireLayer's `mosaic` field holds the last frame's characters for the tests.
- **The GPU mosaic (gpu-mosaic).** `gpu.ts` is why the flames can run on every display frame and why a young mark's
  step costs no read back: a field (RX x RY samples a cell, premultiplied) goes through one shared WebGL2 pass
  (MosaicPass) that picks each character in the fragment shader, with `mosaic.ts`'s thresholds and `icons.ts`'s DOT_R
  built into its source (mosaicSource()), so the two pickers can't drift. **A new effect plugs in** by writing a
  field (its own pass, or an upload of a canvas) and calling MosaicPass.draw().
  - The contexts: a browser keeps about 16 live and silently drops the oldest, so a map makes at most two (the flames'
    on their canvas, an offscreen one for the marks and the treatments), each the first time it has something to
    draw (`Gpu.can()`), each given back with `WEBGL_lose_context` when the component goes. `failIfMajorPerformanceCaveat`
    sends a software renderer to the canvas path.
  - The GL flames have a canvas element of their own (`canvas.effects-gl`): a canvas that gave out `webgl2` can never
    give `2d`, and the fallback must be able to take over after a lost context. FireLayer asks `Gpu.can()` on every
    draw, from the same plan and clock, so a loss mid-burn goes on on the 2D canvas from the same moment.
  - The marks and the treatments keep their Canvas 2D shapes: the raster is uploaded (`texSubImage2D`) in the place of
    `getImageData`, `mosaicOfImage` and `drawInked`, and the characters reach `under` and `over` by a `drawImage` of the
    offscreen canvas **in the same task** (so no `preserveDrawingBuffer`), onto a per-cluster image that later composes
    blit. MapCanvas.drawCell() and the slices don't change. A treatment's source is uploaded once; READS_A_STEP and
    the cached characters are the canvas path's only. Marks' shapes in shaders and stacked canvases are not here on
    purpose.
  - Two paths, one look: `?gpu=0` turns the GPU path off for the page; a `web` test compares the characters
    (window.__fights.compareMosaics(), with `?perf`). Vitest has no WebGL: `fire.test.ts` and `ground.test.ts` stay
    on the canvas path, and `gpu.test.ts` holds the path choices against a fake context (`test/fakegl.ts`), which sees
    calls, not pixels. The first flame on a page compiles the shaders (about 170 ms the very first time, on an M1;
    the browser's program cache spares the next pages).
- **Testing the shapes.** Vitest draws them on a real canvas, `@napi-rs/canvas` (a dev dependency, prebuilt Skia):
  `ground.ts` and `fog.ts` take a canvas maker (MakeCanvas), so the tests read pixels back.
- **Lying labels (web-lying-labels).** `ground_layers()` also gives `lying`, `[col, row, key, side]` per fighter
  lying down (`layers.lying_cells()`: the prone, which counts the down and the unconscious, the asleep, and the bodies
  `draw.bodies()` draws unless a fighter stands on one), and `living` entries carry the fighter id as a third element:
  the client needs it to find a fighter who stood up. The key is the fighter id, never the cell, so a lying fighter
  moved (a drag, a push) doesn't fall again, and a fighter dying while down (prone, then a body, maybe on another
  cell) keeps their angle. The side is worked out on the server, not stored: `layers.remember_sides()` keeps
  `{fighter id: side}` on the fight board (`Board.sides`) and on the replay viewer (`Replay.sides`, cleared by
  a jump of more than one entry); a fighter lying with no side yet who wasn't lying before the change shown
  (`Session.last_change()`, the state before the newest entry that isn't bookkeeping) falls away from that entry's
  command actor, and everyone else on 1. A resumed fight, whose earlier states aren't in memory, lays everyone on 1.
  `lying` is held back during a motion with `ground` (`HELD_LAYERS` in `host.py`), so a fighter tips over after the
  blow. On the client, `lying.ts`'s `Lying` turns keys: one the node drew standing in its cells (in `living`, inside
  the grid) tips over in TIP_S (an accelerating swing OVERSHOOT past the rest, then a settle back), one leaving
  `lying` for `living` in view turns back upright and is forgotten, and anything else (the first draw, a pan, a
  level) is at rest at once; `living` holds the fighters of the level's rows whatever their column, so the in-grid
  check is what keeps a fighter who fell off-screen from falling again when panned to. MapCanvas's `tilts`
  (`"col,row"` to radians) turn a non-FLOOR glyph about the cell's centre, clipped to the cell; the map repaints those
  cells on every display frame while Lying.turning() lists them. The terminal and a session without `layers` draw lying fighters as before.
- **Move previews as lines (web-path-lines).** `ground_layers(paths=)` sends the board's previews as `paths`,
  `[{kind, cells}]` (`move`, `then`, `line`), each from its start cell; `Board.previews()` works them out once
  (`draw.Previews`), and `Previews.marks(arrow_only=)` gives the text a `layers` session draws: only a push's arrow,
  which stays a glyph. A path is sent whole, never cut to the window: a line leaving it still points the right way
  (the canvas clips it). A line goes to the target when it is in sight (`R.sees()`), else to the last cell of
  `sight_line()` (where it stops at what blocks sight). While a motion plays the board sends none of its own; the
  turn's paths (`Board.turn_paths`, do_action(): `layers.walked_paths()`, the moves from the outcome, the aim
  from the previews taken before the state moves the actor: an action that walks on its own, the AI's closing
  step with no destination, previews no move) go in its frames instead (`layers.path_frames()`, `Session.moving_paths()`: the moves on every frame, the aim on the
  action's), and the patch sent with the `play` loses its `paths` set: applied at the motion's start, it would clear the
  previews while the turn plays. Their colours
  are the terminal marks' (`draw.PATH_COLORS`, from `PATH_MARK`, `THEN_MARK`, `LINE_MARK`), sent in
  `mark_style.paths`, so the client has no copy. On the client `paths.ts` draws them on an image of their own, not on
  the ground's over-image: MapCanvas adds that one `lighter`, which would wash out the lines' dark outline; the paths'
  image is laid with `source-over` after it, in each cell's slice like the others, so a patched cell keeps its piece
  of the line. Sizes are in a cell's smaller side, so the dots and the ring stay round on a cell that isn't square.
  A node with paths and no marks still gets `canvas.ground` (an empty under-image): the layered passes look the same
  as the plain ones then.
- **Figures (creature-icons, glyph-icons).** A fighter whose sheet names a valid icon (`draw.has_figure()`) is, in a
  `layers` session, blank cells in their label's look in `map_text(floor_flag=True)` (the label's style plus the
  label cell's flash, marker and selection spread to the whole footprint by `_feet()` and `_spread_flash()`; FIGURE
  flag, no LABEL flag) and a `figures` entry from
  `layers.figures_of()`: `[col, row, size, key, icon, colour]`, the bodies first. `floor_flag` is what switches it
  on, so every `map_text(floor_flag=)` caller must pass `ground_layers(look=)` too, or the fighter vanishes.
  `icons` carries the shapes (`fights.engine.icons.load()`: a restricted SVG read with ElementTree after refusing a
  DOCTYPE; the client never sees markup). A motion's frames get `figure_frames` (one list per frame, the frame's
  `fighters` positions), which `Session.moving_figures()` turns into a `set` of `figures` in each frame's `ops`, so a
  figure walks; the patch's own `figures` set goes, like `beside()`'s texts. The client tells a body from the living
  by `living`: a body's figure is drawn on the ground images' fallen layer (under the glyphs: a fighter standing on a dead
  dragon shows), the living on `figures` (over the glyphs, under the paths, except on `underPaths`: the footprint a
  path starts in). A figure turns by its key's angle (lying.ts, by key); its key is left out of the label tilts
  (`angles(now, skip)`), so a fighter standing on a dead figure's corner cell isn't turned. A dead figure stays in
  `lying` even when someone stands on its cell (`lying_cells(figured=)`). Shapes are drawn in the file's order
  (the cyclops's pupil is a `body` over a `cut`) into a raster the mosaic is read from.
- **The mosaic (glyph-icons).** Why the ink is per cell: the server already resolves `reverse`, flashes and markers
  into each cell's fg/bg, so the client draws each cell's own mosaic characters in that cell's ink in
  MapCanvas.drawCell() (icons.ts, paintFigureCell()), and every label effect comes free; only the rim (colour-blind) and a
  lying figure (one ink: the top-left cell's) are an image the cells slice. A body uses a FIGURE cell's ink only when
  no living figure covers that cell. mosaicOf() caches the marks per icon (its shapes' JSON), size and shift (the
  shift depends on the ascent, so a zoom or a font change makes a new entry; the cache is cleared past 256). The
  raster is shifted, not the character grid: the characters stay on the cells, so a cell owns its characters
  exactly. The tests read a FIGURE cell's ink through inkHex(), which may lift a dark red on a dark floor.

## Gore (gore-effects)

- **Marks always, drawing on the flag.** `marks.stain()` makes the gore kinds and fields whatever `data/settings.json`
  says, so a fight's state never depends on a viewer's preference (a replay with the flag flipped is the same
  state). Only the client reads the flag (`kit.Map.gore`, from `settings.gore()`), and only the presenters read it
  for the bursts. With it off, ground.ts must draw exactly today's shapes: `shapes()` skips a gore kind and never
  reaches goreShape(), and a plain mark under gore (no material, not by a fire or on the ice) still takes today's
  path (goreShape() returns undefined), so the off look and most of the on look share one code path.
- **The wire.** The ground entry's 11th element is an object of the gore fields (`layers.GORE_FIELDS`), `{}` without
  any: a positional slot per field would shift the format again for every new one. An old server's ten-element
  entry reads as `{}` (gore.fieldsOf()). The `living` entries' 4th element is the fighter's soil (fighter-soil:
  `{look: share}`, `layers.soil_shares()`), the `lying` entries' 5th, after the side; a test matching an entry by
  its first three (four) elements must slice it.
- **Overkill is past the death line.** The engine kills below `-max_hp / 2` (`R.dead()`), so "past zero" in the
  design means past that line: `_damaged()` keeps the hit that crosses it, `_died()` turns its overkill into lumps and
  the spray's `over`. A share from HP past 0 would make every one-hit kill a crushing one.
- **A blow's blood grows with its weight.** A spray carries `share` (damage over max HP): the client's heavy scale
  (`gore.ts`) keeps a quarter of max HP and less at the base look and scales a cast-off's swooshes, splats and drops, a
  stab's spurts and every cone up from there. The extra swooshes and splats are drawn from the seed after the base ones,
  so a light blow stays drop for drop what it was. A cut (slash, stab) lies over a cone of its own seed, and its drops
  are CUT_FAT (2) times the prototype's: alone at the prototype's size, a light slash inked a quarter of a blunt hit's
  pixels once rastered into the mosaic and a stab a seventh, most of their drops under a braille dot's threshold, so the
  bloodiest blows looked the cleanest (invisible, in fact).
- **Raised caps, not other curves (overkill-unbound).** `gore_overkill` only swaps CAPS for RAISED (`gore.ts`): the
  same expressions, the same draws from the seed in the same order, another bound on each factor, so a mark under
  today's caps can't change with the flag, and a spray past one factor's cap grows by that factor alone. Keep it so: a
  new term or an extra random draw for big kills would move the small ones' drops. Past CONE_FLAT (the scale at today's
  caps) the count goes on with the scale but the reach only with its cube root (coneReach()): the two factors
  multiply, and a reach in step with the count would cross the map. The boxes (sprayReach(), lumpReach()) come
  from the flattened reach: from the count's scale they would be twice as wide, and every young cluster that much
  slower to raster. Looked at with twelve such kills landing at once on a laptop's GPU: one frame in twenty over 40 ms
  while they land (over 25 to 30 with the flag off), the worst single one about 110.
- **Bursts ride with the motion's effects.** `marks.bursts()` → `build_animation(gore=)` puts each on a frame (the first
  ACT frame, or the last) → `layers.gore_effects()` turns them into `effects` beside the flames, with their `at`.
  The client hands every effect to the fire layer, the burst layer (`bursts.ts`) and the shot layer (`shots.ts`);
  each keeps its own kinds. A key cutting the motion short drops them all (the player's `onDrop`).
- **Flights along the line (web-shot-lines).** For a layers session `build_animation(fly=True)` makes a flight one
  Frame of the cells' flight time carrying its two ends (`shot`: the thrower's cell next to the first cell flown over,
  the target's cell or the shell's origin, or where it stopped), no glyph on the cells; `layers.shot_effects()` sends
  it as a `shot` effect and `shots.ts` flies the glyph along the straight line between the centres, the line the
  preview draws. The terminal still steps it cell by cell: a straight line can't be drawn there. One frame instead of
  one per cell also spares the server a map redraw per cell.
- **The cache key carries the scene.** A cluster's characters are cached by the style and the shapes' signatures;
  with gore on, the heat and cold cells change how a mark dries, so Ground.goreKey() joins the style's part of the
  key and the dirty check: flipping the flag or a fire starting redraws, never reuses a stale cluster.
- **Slow drying keeps a cluster young.** A blood shape on the ice gets its own `settle` (the drying time over the
  rate), so it stays young (rastered every YOUNG_FRAME_MS) until it has dried; young() keeps the map repainting.
- **Pools by the water never settle.** A source's clouds are worked out from the clock alone (gore.cloudsAt()), so
  a step at any time draws the same; while one exists young() is true and the map repaints every frame, rastering
  the clouds at most every YOUNG_FRAME_MS. The mask fill must be opaque: a `destination-in` fill in the last cloud's
  faint ink wiped the clouds out.
- **Soiled labels are glyph bitmaps.** `MapCanvas.stains` names the label cells and their stain (a coat per look of
  soil, each its level, in SOILS order); the stain is drawn `source-atop` on the glyph's own cached bitmap
  (`bloodied.ts`), keyed by its stain key (the coats, the blood look, the floor's tone), so it can never touch the
  cell's background. The dead are drawn from their `lying` entry's soil (a living entry of the same fighter wins).
  Each coat is seeded by the fighter's key and its look, so a heal that takes a look down thins that coat's own
  blotches and leaves the others as they were. The acid coat takes the floor's tone from the `wet` field's `light`
  (always sent) and the puddles' inks (`acid.ts`'s INK, RIM, GLOW). The material rides on the entries' last element
  (`layers.stain_look()`: `"oil:#1a4fd0"`, absent for plain blood in the tileset's colour, so old entries and plain
  fighters read as blood); `paletteOf` turns it into the blood coat's inks and form (runs, bone's chips, ash's
  smudges, oil's gloss). The tests read the painter's pixels, so a change of palette
  shows there (`test/bloodied.test.ts`).
- **A figure's stain is a separate image.** A figure's cells draw their mosaic straight on the map canvas, so a
  `source-atop` on a bitmap isn't possible: drawFigures() draws the figure's marks opaque on a mask and
  `stainShape` keeps the stain `destination-in` that mask. An upright figure's stain goes on the layer's `stains`
  image (each cell slices it after its parts); a turned one's is drawn on its own image before the turn. icons.ts
  takes the stain as a function (Map.svelte builds it from `figureStains`), so it never imports bloodied.ts:
  bloodied → ground → gpu → icons would be an import cycle, and gpu reads icons' constants at load.
- **The `stain` mark.** The engine adds it on a partial cover (`cover_cells`) a spray or lumps lands on or points at
  (`marks._Marks.cover()`), even on a blocking cell (the only kind allowed there). It is a gore kind for the floor:
  goreShape() returns null, so it never draws there, and with the flag off it is skipped as the others. The cover's
  glyph is stained from `coverStains` (count → COVER_LEVELS, the newest's material, ageOf() in quarters); Map.svelte
  repaints the whole map when that set changes, since the mark has no floor shape to mark its cell dirty.

## Liquids (liquid-surfaces)

- **A flag for the drawing, a field for the marks.** WATER and LAVA (`LIQUID_META`) are only on a *bare* liquid cell:
  the client draws the loop in the place of its glyph, so a cell with a chair or a body keeps its plain look. The
  node's `liquid` lists every liquid cell whatever is on it, because a pool under a body must still be cut there. The
  rules never read a tile's `liquid`.
- **A square that repeats.** The first version rastered every liquid cell for every frame: 0.35 s for 30 cells, and a
  lake would have frozen the tab. `liquid.ts` makes one 8 x 8 square per kind in `liquid.worker.ts` (about half a second
  each, once a tab), its noise wrapping at the square's edges, so the cost doesn't grow with the map; the periods are
  whole numbers of lattice units (a scale that isn't one shows a seam). `?worker&inline` plus the build's
  `inlineDynamicImports` keeps the committed bundle one script; where there is no Worker (Vitest) the loop is built at
  once.
- **Tones, not inks.** A loop's characters hold a tone (it rides the raster's red channel, the mosaic averaging it) and
  the ink is worked out per cell from what the server sent, so one loop serves any tileset, light, fog or selection.
  The inks are quantized so a lit map stays at a few fills.
- **Paths per frame, an image per step.** LiquidLayer builds a frame's batches the first time it is shown and keeps them
  until the flagged cells, their colours or the place change; a step fills them on one image (`GroundImages.liquid`),
  which each flagged cell slices in the FLOOR glyph's pass, so the light, the marks and the labels keep their passes.
- **Its own clock.** LiquidClock steps when the loop's frame index changes and repaints the flagged cells only, without
  a compose (a step reuses the marks' images as they are); it is apart from the young marks' clock and skips while the
  tab is hidden.
- **Marks.** Ground takes the node's `liquid` (setLiquid()), cuts the under-image on those cells as on `raised` and
  the over-image too, so nothing settles there. An arriving mark that reaches a liquid gets its Treatment(s) (cloud,
  steam, sizzle: TREATMENTS): its shape at its landing age, kept on that liquid's cells, is read back once at a quarter
  of the samples, then every step works on the arrays (a canvas read each step cost about 3 ms a treatment), and at
  most READS_A_STEP sources are read in one compose, so a turn with many marks doesn't stall a frame. The `treatments` getter
  shows them to the tests.

## Shallow wet floors (wet-surfaces)

- **`wet`, not `liquid`.** A tile's `wet` (`water`, `oil`) is a puddle that keeps its floor and its stains; `liquid`
  is deep (marks cut and dissolved, a looping glyph, pools feeding clouds). Nothing that reads `liquid` reads `wet`,
  and a tile is never both. Display only: no rule reads it.
- **The floor under it is the legend's, never the neighbours'.** For a layers client `map_text(floor_flag=)` draws a
  wet cell with the tile its entry names in `under` (`draw.under_tile()`, else the tileset's `floor`), FLOOR when bare,
  through the cached `tile_at()` (so joins see the floor too). A puddle across two floors is two entries. The user
  rejected guessing the floor from the neighbours: a puddle would change surface cell by cell. `under` has to reach the
  grid: `R.cell_kind()` copies it, like `tile`.
- **The field on the wire.** `layers.wet_cells()` sends `{water, oil, fg, shift, light}`: the cells (window and SPILL),
  the inks of the film, the node's shift from the map's cells, and whether the floor is light (`light_floor()`: the
  stains' diluted inks are the light or the dark tileset's). The client seeds the ragged edge and the oil's bands by
  the map's cells (node less `shift`), so a pan keeps the edge; the clusters' cache keys add WetSurface.keyOf() (the
  box's corner in map cells and the wet cells round it), so a pan still finds their characters.
- **A still film, paid once.** `wet.ts`'s WetSurface rasters the field over the wet cells' box (one cell round) at the
  mosaic's half samples, cell by cell and only for the liquids within two cells (about 13 ms for the grocery store),
  and its film's characters once; Ground blits its drawing at FILM over the under-image after the marks, the clouds and
  the treatments (drawFilm()). It never asks for a frame: young() doesn't look at it. Map.svelte calls setWet()
  with every marks update; the same key keeps the surface, a new one repaints the whole map.
- **The film goes over the floor glyph.** A cell paints its FLOOR glyph before the under-image, so the film lies over
  the floor's dots at 0.32 and they show through, as in the prototype (the design's "under the glyphs" is the other
  cells' glyphs: labels, objects).
- **Stains: cut along the film, treated, then settled.** drawShapes() cuts every layer but the grit with the film's
  soft mask (maskOf(), cached per box), not the cells. A shape whose box reaches a liquid gets a WetFx per liquid
  (wetTreat(), on every update and setWet()): its shape at LANDING_S read once at quarter samples, masked by that
  liquid, then bloomed (water, WET_LIFE 3 s) or beaded (oil, 0.7 s), stepped every YOUNG_FRAME_MS while young. A shape
  is not settled (settledHead()) until its treatment is done, so the floor bakes it with its treated part at `k = 1`
  (drawWet() after drawList() in bake() and compose()); the settled characters are cached in `wetDone` by the
  shape's sig, the liquid, the look and keyOf(), under CACHE_MAX. The beads' noise is by the map's cells and the
  marks' seed (seedOf()), never the clock: a reload draws the same drops. The treatments are drawn on the canvas path
  even when the clusters go through the GPU.
- **Test hooks.** Ground.wetSurface (its `rasters` count, `at()`, maskOf()), `wetTreatments` (each part's liquid,
  box and characters), `filmed`.

## Acid (acid-splash)

- **The field on the wire.** `layers.spill_cells()` sends `spills` `{kind: [[col, row, left, turns]]}` inside the
  ground block; `host.HELD_LAYERS` holds it back until the motion ends, so the puddle appears when the spray lands, not
  before the ghoul spits. An old client ignores the field.
- **The spray is a frame of its own.** `draw._strikes()` adds a SPRAY_MS frame carrying `Frame.spray` before the hit's
  flash; `layers.spray_effects()` turns it (and `Frame.puffs`, the burns, put on the frame showing the fighter on the
  cell) into `{kind: "acid"}` and `{kind: "acid_puff"}` effects. `acid.ts`'s AcidLayer draws them on its own canvas;
  the splats linger SPLAT_MS so the film's fade-in (400 ms) takes over from them without a gap.
- **The film is a WetSurface with its own ink** (AcidSurface), drawn by Ground after the water's film, at
  ACID_FILM times its strength (`0.5 + 0.5 * left / turns`: it thins as it dries). It is made once per field; only the
  bubbles move, stepped every FIZZ_MS (120 ms) from fizzAt(now) and seeded by the cell, so young() asks for frames
  while any acid is shown but changed() repaints only its box. A cell that dries crossfades out over FADE_OUT_MS over
  the etch the same update brings.
- **The etch** is a mark (`marks.ETCHES`), drawn on the soot layer like scorch and shifted by the tileset's scorch;
  it doesn't age. Test hooks: Ground.acidSurface (its rasters), planAcid(), dropAt(), AcidLayer.active().

## Light (web-dynamic-lighting)

- **One model, two traversals.** The engine's `fights.engine.light` is the rules (`R.lit_cells()`); the client's
  shader in `light.ts` draws the same falloff and the same grid traversal, with the numbers sent as `light.model`
  (layers.light_field()). Change a number in `light.py` only. The shader's trace and `light.between()` skip the
  two end cells, and a ray exactly through a corner passes as well as the clearer of the corner's two cells lets it
  (the shader: `tMax.x` and `tMax.y` within 1e-5); keep them alike, or the rules and the picture disagree there.
- **An object doesn't shade itself.** `resolve.cover_groups()` numbers the objects (edge-joined cover cells of one name
  and cover: a row of freezers is one); `visibility()` and the shader (`light.ts`, its passAt) let a cover cell of the
  traced cell's own object pass all of the light. The number goes out as the fourth field of `light.cover` and into the
  grid texture's alpha (1..255, wrapping). Without it a shallow ray along a row of cover cells was dimmed once per
  neighbour, in bands where it dropped out of the row (the Grocery Store's freezers under the red lamp).
- **Soft shadows: a light is a disc.** One ray per sample to the light's centre made every shadow edge a hard step
  at the samples' spacing (a quarter of a cell), so a diagonal edge was a staircase and overlapping lamps stacked
  their steps (the Grocery Store's shelves). The shader's soft trace averages the traces to SOFT_TAPS (the centre and two
  rings, SOFT = 0.4 of a cell): every tap stays in the light's own cell, so the traversal's end cell (skipped, as the
  engine's) is the same for all of them. The rules still trace the centre; only the picture is soft.
- **Where it sits.** The darkness (`multiply`) and glow (`screen`) canvases come after `fog` and before `guides`: the
  fog and the flames are lit and darkened like the floor (a fog over the darkness showed its pale area as a box in
  the dark, in the prototype), and the guides never are. The map's text holds no light for a `layers` session
  (`map_text(floor_flag=True)` bakes neither light_map() nor the unlit shade); the terminal keeps both.
- **Where lights come from.** layers.light_field() sends three sources in one `lights` list: a cell's legend
  entry (as the fight shows it), else its tile, then the ceiling lights of the level shown (ceiling-lights,
  `grid["ceiling_lights"]`, kind `fire`, `steady` or `blink`). The cache key needs nothing new: the ceiling is part
  of the grid. The terminal's light_map() takes the same three. A ceiling light has no glyph anywhere in a fight;
  only the editor's ceiling layer marks it (maps.ceiling_marks()).
- **The blink is spread, not drawn per slot.** flicker() picks, for a `blink` light, one failing slot in every
  BLINK.every (6) of 0.5 s, rather than odds of one in six for each slot: independent odds gave a lamp in a few
  hundred a near-steady half-minute or one dark half the time (the spec's 5% to 35% dark failed for about one seed in
  150); one per run keeps every seed's dark share between about 8% and 31%. A failure reaches back up to three slots (1.2 s), so
  blinkDark() looks at the slots since then. The flashes of a stutter are 70 ms, longer than the flicker's 50 ms
  step, so each one is drawn.
- **The UI is in the dark too, but not the callouts.** The selection's shading, the cursor and the paths lie under the
  darkness on purpose (the user's choice): a pitch-black area is as hard to read for the player as for the fighter. The
  callouts (the cells flagged TOP, the light view's unshaded cells in `light.ts`) are cut out of both light canvases
  after each render (white on the darkness, nothing on the glow): shaded, they were often unreadable. In 3D nothing is
  cut out: the callouts float over the canvas, and a cut-out showed as a lit patch of floor under them.
- **The eye shuts fast, opens slowly** (`eye.close_s` 0.15 s, `eye.open_s` 0.8 s): a flash reads as a flash.
- **The look is data, the model is code (lighting-config).** A setting's `lighting.json` (settings.lighting(), merged
  key by key up the chain over `DEFAULT_LIGHTING`) reaches the client as `light.look` (the eye, the ambient, the glow,
  the tint; layers.light_field() puts it in the cache key, so a changed file resends the node) and, through each fire
  effect's `light`, as the flames' brightness, colour and radius (the action's own `light` over the setting's
  `effects`; layers.effect_light()). The constants in `light.ts` (KEY, AMBIENT_DARK, GLOW, TINT, FLAME...) are only
  the fallbacks for a node or an effect without them; change the look in base's `lighting.json`, and keep
  `DEFAULT_LIGHTING` and those fallbacks equal to it. The glow and the tint are uniforms (not inlined into the
  shader), so a new look needs no recompile. The rules' numbers (`light.model`) stay out of the file on purpose: a
  setting would light cells differently for the rules with nothing on screen saying so.
- **An action's light is found as fiery() finds it.** marks.fire_areas() reads the `light` of the command's action
  (marks.action_of(), the actor's own or the common pool's), also when only the held bottle makes it fiery: a
  firebomb's light is `lob_firebomb`'s, never the object's.
- **A brighter effect reaches farther.** transientsOf() gives a flame cell the radius `radius × √brightness`, so the
  shader's reach and core (both proportional to the radius) stretch by √brightness, as an inverse-square light that
  much brighter would carry; the peak is × brightness. No shader change, and brightness 1 is the old flame exactly.
  Map lights keep `LIGHT_REACH × N`. A big map light (`light: 20` reaches 70 cells) costs the rules' light_levels()
  about 0.3 s on a big open map, once per map; FALLOFF_FLOOR skips shares under LIT_LEVEL / 50 untraced.
- **One more context.** A LightLayer owns a Gpu on a detached canvas, made when the node first has `light` (the
  editor's maps never get one) and given back when the map goes: one beside the mosaic's two.
- **Renders only on change.** frame() builds a key (the place, the size, the data's version, the fighters' cells,
  the flicker's step while a light flickers, the exposure while it moves); the clock stops when nothing moves, and
  set() / poke() (a patch's cells, a motion's frame, the fog's effect) start it again. A steady light on a settled eye
  draws nothing.
- **The eye's readback is rate-limited.** readPixels of the meter target cost about 3 ms of CPU a render in the
  prototype; it is read at most every METER_MS (200 ms), in a render that happens anyway.
- **Flames light the map.** FireLayer.onBurn hands each motion's fire effects to the light layer, which makes up to
  FLAME.cells transient lights timed on fire.ts's front; they go first in the lights texture so none is dropped.
- **Test hooks.** The darkness canvas's dataset: `mode` (`gl`, `flat` without WebGL2 or with `?gpu=0`, `off`),
  `renders`, `exposure`, `place` (a cell's size and the first cell's corner, device pixels).
  tests/test_web_light.py reads both canvases' pixels at cell centres.

## The 3D view (web-map-3d)

`web/client/src/map3d/` draws the fight map in three.js while the page's 3D view is on (`screen.ts`: the fight screen's `v` on the map,
remembered in the data root's `settings.json`). Its shape, and why:

- **The scene is the level; the window is the camera's.** The scene holds the whole level the node sends, and the camera
  glides to the view's window, so a pan builds nothing again. A scene of the window alone was rebuilt at every pan,
  jumped, and had nothing beyond its edges (the first version did that). In 3D the window is loose (`view.ts`): the
  pane's cells at the zoom, not cut to the map, its middle cell on it. Cut to the map, a border fighter couldn't be
  centred and zoom steps past the map's size gave the same camera. The camera frames `ViewLayout.look`, the pane's room
  to the fraction of a cell: framing the window's whole cells made close steps uneven or none. A drag works on the floor's points under the mouse,
  in cells (`grab.ts`): the camera follows the mouse itself (`Scene3D.hold()`), the window behind it. Counting cells by a
  size in pixels read off the gliding camera fed back on itself: dragging down, every pan made the next one bigger.
  Where the client can't draw 3D its view is strict and flat, on the same node; the host isn't told.
- **The floor is a second set of cells.** `map_text(..., bare=True)` draws the map with no fighters, no bodies, no
  figures, and the standing cells as their own tiles; the callouts are never in it (the scene floats them as
  tags, from `calls`: the cell each is about, `layers.calls_of()`; read off the flat map's places, free cells beside
  the fighter, they stood lifted over someone else). The host sends it as `floor` and patches it with its own op kind `floor` (the same cell diff as `cells`; kept
  apart so the motion code, which filters `cells` ops, is untouched). It is the texture of the floor and of the
  standing cells' tops: the flat `cells` are never drawn in 3D (their callouts showed twice, once painted on a shelf).
  Both are sent whichever view shows, when the client draws the layers, so the view key asks for nothing: a fight on the flat map
  pays for them (the floor drawn beside the cells: twice the drawing of a changed level).
- **The textures are the flat layers' canvases.** MapCanvas (floor and tops), Ground's marks, the liquids, the paths,
  LightLayer and FogLayer draw on their own canvases as for the flat map, and the scene uploads a canvas again only when
  it changed (`renders` counters, a dirty flag). Nothing is drawn twice in two ways; a new flat layer shows in 3D once it
  draws on one of these canvases.
- **The light at 16 px a cell, over the whole text grid.** One raw ShaderMaterial lights everything: the darkness
  canvas multiplied (as the page's `multiply` blend), then the glow screened, read at the point's place on the floor
  (`lit`, in cells). A side reads its light half a cell out in front of it, so a wall's face toward a lamp is lit as
  the floor before it and its back isn't. Colours go in and out as display values (textures in three.js's NoColorSpace, no tone
  mapping): three.js's colour management would wash the flat map's colours out.
- **Cut-away near walls.** A cell at least 0.8 tall whose north neighbour in the level is lower is drawn 0.28 tall; the
  level's first row is never cut (the arena's north wall stays whole).
- **Sharp: no resampling, a mip bias, text as the page's.** A canvas whose buffer is a fraction of a pixel off its box
  has the page resample the whole picture (the canvas used to be 100% of a fractional box): it is sized to whole device
  pixels and shown at that size, its box watched on the parent. The floor's text is minified about three times at the
  usual zoom and the GPU's mip choice blurred it: the shader reads with a negative bias. The name tags and callouts were
  96-pixel pictures shown 12 pixels wide, unreadable however filtered: they are the page's elements over the canvas
  (`map3d/labels.ts`), placed after each render at their anchors, by their measured size on whole pixels (centring
  with a -50% translate lands odd sizes on half pixels and blurs the text again).
- **A card is lit where it is.** Its `lit` attribute is written again whenever the card moves (each display frame's pose); built once
  with the card, it kept the light of the cell the fighter started on (a fighter who left a red room kept blinking
  red).
- **Motions play in 3D (map-3d-motion).** The host puts every fighter's place into the frames as `set` ops of `living`
  where it changes (`moving_field()`, from `layers.living_of()` with each frame's `fighters`), the 3D floor's changed
  cells as a `floor` op in the frame's `ops` (`moving_floor()`: each frame's bare floor, drawn with the frame's
  flashes, glyphs and callouts), and a hit's `strike` and `flash` beside its `ms` (`layers.strikes_of()`); the held
  tree takes the last frame's of each, so the motion's end brings the rest. `living` and `floor` are held in
  `hold_playing()` like the figures. The client builds the cards' moves from the frames at `play` (`map3d/moves.ts`,
  no three.js: slide, hop, lunge, flash) and places them on the player's motion time each display frame; no motion
  playing, the cards stand where the node has them (a key that ends the motion has painted every frame already).
- **A strike comes from a flash.** A frame of phase ACT whose full flash (a colour, not a fade's `(colour, share)`)
  covers a cell another fighter stands on is the actor's strike; the actor is the session's last change's (the turn
  playing). An action with no flash shows no lunge; the fade frames don't lunge again.
- **The 3D floor draws only what changed.** The cost of a floor step is the cells it draws (on a 48 x 24 map: 100 cells
  60 fps, all of them 30), not the compose nor the texture's upload. So a new node owes its changed cells
  (owe(): the grid's, the marks' `Ground.dirty()`, the paths' boxes) and a young mark's step the marks'
  (`Ground.changed()`), drawn by stepFloor(); drawFloor() draws the whole floor only for a new size, a style, the
  liquids, the raised cells or a new round's marks. Every compose adds its `Ground.changed()` to the owed boxes: it
  remembers two composes only, and the cursor's are between two steps. Sizing the canvas clears it: never per node.
- **A dropped material outlives the next render.** three.js deletes a shader with the last material that uses it, so
  dropping the old cards before the new ones are drawn compiled the shaders again (over 100 ms, most turns).
  `Scene3D.drop()` keeps the materials for `sweep()`, after the render.
- **Cards keep their meshes.** A card is built again only when its looks change (cards.looksOf(): its key, label,
  colour, size, icon, tag, its stain's key; and the side overlay), never for its cell, its lying or its being the
  actor: pose() places it, turns it between standing and lying on
  the lying labels' clock (Lying.keyAngles(), a slerp between the two poses), lunges it and tints it on every frame.
- **The cards are the world's; the ring and the tag the player's (map-3d-cards).** A card's picture carries the
  fighter's soil from a painter of its own (`cardsoil.ts`; the coats and inks are `bloodied.ts`'s). It had the flat
  map's, whose round opaque blots are sized for a label's glyphs: on a card they were smooth over a mosaic, and hid the portrait. Now
  whole mosaic pixels are recoloured, each keeping its lightness; the pixels are taken in the order a seeded field reaches them,
  so the cover has an exact limit and more soil grows the same stains. Pitfall: the face is spared by its distance
  from the head, not by height, which cut the stains straight across the shoulders. Its label is printed on the chest
  (chestLabel(): a dark plate and the text, `source-atop`, sizes in cells so a dragon's is a person's) inside the
  picture on purpose: it then takes the light, the fog and the fall with no code of its own (the soil leaves its
  plate clean: it must be read), unlike the tags, which are the page's text. The pictures are the mosaic's own size (a person's 192 px, about
  132 px a cell): the design's CARD_SCALE 3 was sized for a 48 px picture that never was. Nothing assumes a
  one-colour picture (the plate and the stains go over any ink): portraits are multicolour. The side ring and the
  tag anchor are built only with the side overlay on (it is in the rebuild key); the dark disc at the feet always.
- **A raised arm doesn't count in a fighter's height.** A portrait's `raised` rows are above the head (the importer's
  `crown` hint): bodyRows() and cardSide() (`cards.ts`) size the card and its fall by the rest, so the picture stands
  taller than the card and every body is as tall.
- **A portrait is indexed pixels, and its features are never drawn (fighter-portraits).** `portraits/<name>.json` holds
  a digit a pixel (`0`-`9`, then `a`-`v`: 32 colours, and a hex file still reads the same) and its palette: the engine checks it with the standard library, it diffs, and it goes in the
  node as it is (some 30 to 50 kB with its parts, kept by the tree's patches like the icons' shapes), where a PNG would need a decoder in the engine or a route of
  its own. It is a field apart from `icon` because the flat map's cells are too small for one; an icon then only gives
  the card its size. `cards.ts` fills two canvas pixels a side for each (128 rows: a person's 256 px), never scaling. It has
  no chest label: the plate hid a slim body's waist, and a small tag at the feet, tried next, hid a foot and was too
  small to read. The fighter is known by their looks, and the side overlay's tag still names them.
  That overlay doesn't fill a portrait either (`sideInk` on the picture would hide it): borderCanvas() is its shape
  grown past the rim, on a mesh just behind the card and its child, the only part drawn unlit in the side's colour.
  The importer (`src/fights/portraitmaker.py`, its numbers tuned by eye on one render, in `portraiter.py`'s command)
  draws no eye, brow or mouth: painted ones, however small, read as a cartoon smile and were rejected; soft skin tones
  from the render's own shading suggest a face. For the same reason a pixel is face or hair, never the blend of the
  two a plain reduction gives. Skin and pale cloth can't be told apart by colour, hence the hints, kept in the file's `source` so a
  portrait can be made again. A tan coat is skin all over by colour: the hint `skin` turns the question round, and only then
  are tints evened among like colours (by lightness alone a red jumper goes as brown as the coat). Without it the
  importer works as it did, or approved portraits would move. 128 rows is the most that stays a mosaic: 192 starts to
  show eyes and a mouth. Look at `--preview` after touching any number: no test can say it looks right.
- **A face has features, where a portrait has none (fighter-faces).** At 56 pixels a side the eyes and the mouth are the render's
  own, not painted ones, and the bar shows it pixel for pixel. What was rejected on the way, so don't go back to it: a plain reduction (averages read as a low-resolution photo:
  hence few flat tones per kind of part, and the median tone of each 8 x 8 block); wounds laid over the whole figure alike (they ignored
  the hair and the neck: hence `parts`, worked out once by the importer, since the client couldn't from 24 colours); one flat tone for a
  closed lid (hence `closed`, modelled with a crease, a lit ball and a curved lash line); runs of blood that moved as damage grew. The renders' lens leaves blue and orange along the hair, so red and blue are moved
  onto green before anything else: reduced, that fringe is a whole line of coloured pixels. How far is measured on the
  eyes, the nose and the mouth, where the fringe is up to twice that of the head's edge; the lips have tones of their
  own, or their red lands under the nose, as if it bled.
  `portraitface.py`'s numbers were tuned on the twelve renders; `SEED`s are fixed and k-means keeps the best of several tries, because with one the tones
  depended on the draw. After touching a number make the twelve again and look at their parts.
  `faces.ts` draws each wound, and each run of it, from a generator of its own, seeded by the fighter, the look and the wound's name: one shared generator would
  move every later wound when one grows. The invariant the tests hold at each step of 0.05: a pixel changed by a share is changed by every larger one. A new wound therefore grows from a
  fixed centre and adds, and nothing in it may be drawn at a place that depends on the share. A card's wounds are worked out from the status
  ([engine.md](engine.md)) and never saved; the picture is painted when faceKey() changes (the canvas's `data-face`, for tests). The
  cheek that acid is on is the barer one, by the parts and not by the seed.
- **A face's looks are patches, and its flinch an event (fighter-faces).** Six full grids would be six times the same hair, and with one palette for
  them all no tone flickers from one look to the next. Only what moved may differ: a few changed pixels by themselves are
  the tones' doing, and portraitlooks.py drops them. Every look is cut, shifted and outlined as the neutral picture is. In `faces.ts` a wound's place is asked of the neutral
  face's parts, whatever the look: ask it of the look's and a cut jumps when the jaw drops. What was added for the looks (the other eye's tint, the whites
  through a bruise) is kept from faces without them, which draw to the pixel as before.
  The resting look is a function of the state (`roster.look_of()`), so the viewer and a reload agree; a flinch is not, and isn't worked out from HP falling
  in the client, where an undo would wince. Its value carries the turn, so the same card painted again is no news. 900 ms is the client's own clock: a hit's flash is too short to read a face.
  Nothing shows before the flash: when a motion starts the cards are already the turn's end, so `roster.held()` gives the faces back their old look until the frame that lights them.
  One who is dead on the card but has neither `limp` nor `shock` is such a face, and isn't painted grey yet.
- **An open eye is found the same way (fighter-faces).** Pale lids are as light as the white of the eye, and taken for it they hid the iris of half-shut eyes. The white is bluer than the
  skin under that eye and ends at the lash line; pale skin goes on out of the eye. All round the opening is skin, tinted and toned as skin. It is looked for before the `tones`, which bring the skin's hue close to the white's. On a skin paler than the white
  (`PALE`) the order turns: the iris by its hue first, then the white beside it. Deep shadow on closed lids is lifted, and lipstick deepened again after the gamma that opens the shadows.
- **An open mouth is found by what is in it (fighter-faces).** Teeth (greyer than skin), the dark and the tongue; the opening is what those span, as a
  mouth has no dents. Thresholds on the skin's tones alone took the lower lip with it. A thin dark line with no teeth is a mouth that is shut, and must give no `m`:
  the client bloodies whatever is `m`. Nothing in the importer may go by who it is; a dark skin's wider light and shade comes in by degrees with its
  tone. `tones` move the median and keep light and shade as they are: scaled, black hair loses its strands.
- **A death goes limp in the client (map-3d-ragdoll).** The wire says how each body fell (`falls`: side, force, seed,
  push, `stood`, room), never a pose: `ragdoll.ts` works it out, with no clock and no `Math.random`, counting fixed steps, so a slow page, a
  reload and another tab end in the same pose. The solver's numbers were approved by eye against
  the prototype pages kept with the changes: don't tune them without looking.
  Pitfall: a joint limit is put right by moving all three points by their masses. Moving only the far one adds momentum
  every step, and the body slides off or takes off. For the same reason the throw of a death with no blow has its
  mean taken off, or it drifts.
- **Half the falls end face down, and the solver doesn't know (map-3d-ragdoll).** faceDown() in `ragdoll.ts` asks the seed. Such a fall is
  solved front up to the other side, in a mirrored room, and way() says where that plane is on the card: turned over about the trunk
  as the card tips, a plain mirror at rest. So its points, its pose and its nets are the solver's places: whoever wants the card's
  or the map's (the picture, the blood, the hand) goes through way() or place().
- **Nothing drags a body back to its cell (free-falls).** The card tips about its foot, which stays where they stood; it
  used to slide so that the body ended on its cell, and the fall looked like a rubber band. The solver's plane has only
  the columns and the height, so the blow's share over the rows moves the whole card instead (`carry`), faster to the
  south, as the tip alone already lays a body to the north. The body still counts, and is clicked, on its cell; it lies a hair
  lower than a living card (`scene.ts`), or the two would flicker where they overlap.
- **What is solid round the cell is held in the solver**, each round, not put right after it. Pitfall: to the north a
  standing body must slide down the wall, its feet going out (`lean()` in `ragdoll.ts`): holding its points there instead
  stretches the bones, and more rounds only make it slower. Its points are pressed only when the south is shut too, and the bones give a little
  in a dead end or a cell shut on every side. No side holds a point nearer than it was before the blow: a standing figure is as wide as its
  cell, a lying one wider. The garments' points are held too, or a hem goes into the wall.
- **What a kill takes off flies in the same solver (dismemberment).** `lost` is the engine's, and the client works the rest out:
  the pieces, their raw ends and the blood on the floor. The throw is the pieces' alone: a body's fall is the same
  whatever it is, so the body is held where it rested while a piece still flies, and `lean()` and the middle of the body skip the pieces' points.
  With nothing lost the solver takes no other path and no other chance; keep it so, or every old body moves. A half cut is
  at a waist above every garment's top (waistOf() in `ragdoll.ts`), so no garment is cut; the torso stays with the legs, and the upper half
  is a part the portrait doesn't have (`HALF`), its picture the torso's again. A whole leg under a garment comes off
  at the knee (partsOff()): the net hangs on both thighs.
- **A piece has a canvas of its own** (`bodies.ts`) that follows it over the body's grid by whole mosaic pixels: on the body's canvas,
  three cells away, it would be cut. In the scene it is a child of the body's card, a hair over it, so light, fog, levels and a click reach
  it with the body. The raw ends (`wounds.ts`) are stains, painted once on the parts.
- **The pools are worked out again, never kept** (`bleeding.ts`): a step of their own at a fixed rate that asks the fall for later and later
  times, so a body drawn at rest at once has the blood it had. Pitfall: anything that asks for a time by the frame, or for a chance
  outside the steps, breaks that. The scene hands them to the level each frame (its `bled`), which draws
  them into the floor's one stain (`onepool.ts`); they are not ground marks: the fight's record doesn't have them. A body counts as running in `dataset.falls` until its blood is still too.
- **The body's mosaic is drawn again for each pose, never turned** (`bodies.ts`): turned mosaic pixels tear. The parts have twice the detail; a
  pixel is drawn when two of its four samples hit, in their commonest colour. Its canvas is much larger
  than a card (290 x 210 mosaic pixels at 96 rows, in proportion at others): thrown arms reach that far, and a tighter one cut hands off in a few seeds in a
  hundred.
- **A garment is a bent picture (fighter-garments).** A skirt cut as legs splits between them. `garments.ts` hangs a net of points from
  the torso and the thighs, softer toward the hem, and `bodies.ts` draws the picture over its triangles. The net takes its
  chances from a generator of its own, so the body's stay what they were: a fall with no garment ends to the
  fourth decimal where it did before (`ragdoll.test.ts` pins some). Only a `closed` one acts back on the body, by
  holding the knees. The part of a thigh a closed garment covers is not drawn at all: hidden by draw order alone, a few of its
  pixels showed beside the skirt. How much is left out follows how far down the skirt goes.
- **A shadow keeps its tint** (darkerOf() in `bodies.ts`): with 32 colours, the nearest darker one to a white was a hair's highlight.
- **Soil is stained on the parts once, at the start.** Painted over each pose it would slide over a moving body. The
  card's own painter stains the starting pose and each stained pixel is carried back onto the part under it, so the
  first frame has the card's stains and new soil on a body at rest is drawn in the same pose. A garment has no one turn
  to undo, but each of its triangles has: a drawn pixel remembers its facet, and the facet's inverse finds its place on the picture.
  What a garment hides at the start stays clean, by choice.
- **One downed alive goes limp the same way**, but stays in `living`: their tag and clicks are their cell's, the hand can't
  take them, and out of `falls` their card is drawn whole on their cell, on the lying clock that ran beside the fall. The fall's clock (`ragdoll.ts`)
  keeps a start per entry, not per fighter, or a death right after would be drawn at rest at once.
- **The downed twitch and the dead soon stop (twitching-bodies): a layer over the fall, never in its solver.** `twitch.ts` works out offsets of
  the joints from the resting pose and `spine.ts` bends the pose by them, with a spine and shoulders the solver doesn't have: in the
  solver they would have changed every approved fall. The numbers were tuned with the user on the change's prototype.
  - The state and the share are sent beside the entry (`twitches`). Pitfall: in it, passing out would be another fall, and they would
    drop again; in a card's looks, it would be built again.
  - A body that twitches is at rest: `still`, `limp` and `dataset.falls` don't know of it, or the turn and the camera would wait for ever.
    So the scene is not idle with someone downed: a browser test waits on `falls`, never for `renders` to stop.
  - The movements depend on all those before them, so time only goes forward, in whole pictures. The page keeps them (`Twitches`, lent to each scene as
    the hand is), and a kill goes on from the pose as drawn. A reload loses a living one's drift, and a kill's with it; the dead's end is
    worked out again.
  - A part cut off a drifted body keeps the place it had (castOf()), or it would jump at the blow.
  - The torso needs a net of its own (12 x 6): a garment's is too coarse to curve. A straight one is read as any part, so with no bend
    the picture is the fall's to the pixel.
- **Killed as they lay thrown, the second fall works out the first** (`after`, the entry's last): it starts from the first's end, its
  points moved to a flat card's plane, and keeps its nets, so nothing jumps and a reload ends alike. Their stains are painted on the first
  fall's figure, or they would change at the death. Such a body's canvas is larger: it may be thrown twice.
- **A fall starts when the client saw the fighter alive on its last update** (in `ragdoll.ts`); a body first seen dead is
  drawn at rest. A turn's end brings `living`, `lying` and `falls` in one patch: sending them apart would show the body
  whole, or upright, for a frame.
- **A fall between levels is the same fall with a time in the air first (map-3d-ragdoll).** The solver works out the pose, still in its plane,
  and the scene the height and the way across (droppedAt() in `moves.ts`), both from the entry. What is only the air's is DROP and AIR_S in
  `ragdoll.ts`, tuned on a page (`build.sh` of the change falls-between-levels). With no drop no step or chance is added.
  - It starts at the motion's frame that has them below, not with the last one, or the actor's walk after a shove would leave them
    hanging: the scene reads in the `play` how the turn ends (comingOf()) and lays that one body early. Until the closing patch has the same entry, the scene's own stands.
  - The time in the air is a frame of the motion too (`FALL_AIR` in `draw.py`, equal to AIR_S and not divided by the motion's speed: the body's clock isn't), so the flash comes as they land; a frame without
    it follows, as the last one is held while a body moves. All who fall in a turn leave together. With motion off a body starts as the turn's end comes.
  - One from lying tips up on the way (DROP's `pitch`), about the card's middle; one limp already goes on from the pose they lay in (`after`, its seed from its own `at`).
  - Where a slab's edge hides them, they show through it as themselves (THROUGH in `levels.ts`), not as a silhouette.
  - While in the air they are drawn from the level they are at, a ghost if over the one shown, dead or alive; the blood's clock starts at the landing.
  - A face-down one starts mirrored over its trunk, so a stance that isn't straight would jump: face() puts it back, as in every fall. Turned far in the air its arms would reach into a wall, so way() keeps it off.
- **A dragged body has a solver of its own (map-3d-drag).** `drag.ts` is not `ragdoll.ts` made bigger: the fall lives in the
  picture's plane, and its results are pinned (a body never taken must lie as it always did); a hanging body needs depth. It
  starts from the fall's pose at rest. The feel was approved by eye on the change's prototype page, after many rounds: the numbers at the top of `drag.ts`, the
  steps, the rounds and their order are one thing. Don't tune or simplify any of it without looking at a body in the hand.
- **What twitched was always a way worked out afresh.** Three ways are remembered from step to step and turned at a
  limited pace: the way a knee or an elbow faces, kept in the terms of what the limb hangs from; the way each part's picture looks;
  and which side of a closed garment is left. Each has a pose where the fresh answer is a coin toss (a straight leg, a part seen end on,
  crossed legs), and a still body then flips between two answers. A new thing derived from the pose needs the same care.
  `drag_recorded.test.ts` plays the drags that showed it. The `drag*` tests run a few seeds; `DRAG_FULL=1 npx vitest run test/drag.test.ts` runs the prototype's all (about three minutes): do it after touching the solver.
- **A body's side is a state, not worked out from its pose (real-backs).** With a back to show, the first version let a body turn
  freely: edge on it looked awkward, it seemed to reverse as it turned, and it spun in a still hand. So `Rag.shows` says which side it is on, the solver
  holds it there, and one thing alone changes it: a turn, by the key or by a hard pull along the floor.
  Never let a pose past edge on or end on switch it by itself. The limbs' pictures follow the trunk's side, for the same reason. The pull to its side never ends for a body lying across the hand, so damping alone leaves it turning: a still hand also takes spin off at a fixed pace (`STILL`).
- **A turn is moved, not pushed.** Torques threw the limbs about and took longer the harder the hand pulled. `rolls()` turns every
  point by the same angle, speeds left alone, quickest at edge on, and isn't over until the picture has passed edge on too. On the floor the
  body is raised as it goes, and the hand with it: a hand left low held the trunk down and the turn failed one time in four.
- **Pitfall, lowering:** with the mouse still the hand moves over the floor as it goes up or down, since the mouse's point is taken at its height. Its speed is a pull only once it is down (URGE's reader).
- **Never end on either:** a trunk along the camera's way has no side to speak of, all is foreshortened, and past it front is back.
- **A back is in the front's own places.** The importer mirrors the picture from behind and cuts it along the front's outlines, so
  one skeleton, one net for each garment and one set of cuts serve both; `Cut.back` differs in its inks and its order alone. A body with
  no back takes none of these ways, and `dragnoback.test.ts` holds it to where the solver had it before backs came. After a change that is meant to
  move it, record `fixtures/drags_noback.json` again with `replay()`.
- **Pitfall, speed:** the vector helpers of `drag.ts` are fast while every array handed to them is made as a literal of three numbers. One made by
  `map` or read from JSON slows every step three times, for all the bodies.
- **The hand outlives the scene.** Map.svelte owns it (`hand.ts`) and lends it to each scene, since a scene goes with every switch to the
  tactical view. A place is forgotten by its cause, the body's `falls` and `lost` entries: an undone death goes, new soil doesn't. Nothing
  of it is ever sent, and `pick()` answers a moved body with its card's own cell.
- **The blood of the dragged (map-3d-smears).** `map3d/smears.ts` watches the solver after each of its steps and never touches it: the
  drag must stay the same to the bit with the gore on and off. Its amounts, at the top of the file, were approved by eye on the change's prototype page; like the
  feel, don't tune them without looking. What isn't plain from the code:
  - A smear never loads a body, only the fight's pools do: a body going to and fro over its own trail would feed on it for ever.
  - It is laid along the way from one step's touch to the next, not at the touches: at 480 steps a second a fast body leaves gaps otherwise.
  - Each point has its own luck and lane, given once: chances drawn anew at each step make dust, not streaks.
  - One state, two drawings. The hand owns it, as it does the places, so it outlives the scene; the 3D floor reads it beside the marks, the flat
    map and the scene's tactical sheet through `smearlayer.ts`. Anything kept in one of the views would jump at the switch.
  - The marks are never changed. A body keeps the share of their blood it left on each pixel, so forgetting the body brings
    it back whatever the others did; and wipes belong to an epoch, which ends when a mark comes, so that a later mark is whole.
  - A thing the flat map keeps between paints (the baked floor, the clusters' characters) has the wiping in its key.
- **Torn clothes (torn-clothes).** `map3d/tears.ts` works a fighter's `rips` out into pixels, `shoes.ts` says when a shoe comes off and how
  it flies, `loose.ts` draws it on the floor. The numbers at the top of the first two were approved by eye (the change's `design.md` has the table): don't tune
  them without looking. What isn't plain from the code:
  - **Every place is a pixel of the T-pose**, the front's for both sides. The pieces are cut from it, so the fall and the drag need nothing more, and
    the card's pixels are brought there along the bones, by the portrait's `pose`. It is approximate on a bent arm; that was seen and accepted.
  - **A hit's places come in one order**, drawn from its seed alone, and its HP and `tearing` say how many of them give: that is why more of either
    only adds to a hole. A slit's shape grows with its HP, so for it the smaller hits' places come first in the order.
  - **The limits are in the model and once more on the card.** No garment loses more than `MOST` of a side of the T-pose, and the innermost has nowhere to be torn. The card shows
    only part of a side, and that part could be the torn one, so its own pixels are counted too.
  - **The shoes' line.** Below it the first layer is the shoe. A rip knows from its number in the list whether the shoe was on when it came: if so it marks the shoe,
    and the mark goes with it; if not, it tears what is on the foot. Forgetting the second half was the prototype's bug.
    An open shoe's picture has the foot in it too, so a loose one leaves out the patches in the next layer's own inks (`shoeOnly`), but not one that reaches the toe's end: a white
    shoe over a white sock is all shoe.
  - **A skirt hides what is under it**, in the portrait's file too: there the first layer's thighs are the next layer's, and `bodies.ts` keeps them as the
    `veiled` rows, drawn only through a hole.
  - **A portrait with no `layers` takes none of these ways**, and must be drawn to the byte as before: clothesOf() is null for it.
  - The outline, the rim and the border stay the whole clothes', even on a foot without its shoe, so a tear changes neither what a click hits nor the height.
  - The clothes, whole, are worked out once a portrait (about 40 ms), a rip's order once a rip; a card is made again only when its own rips change. A hit among twelve torn
    fighters costs a frame or two.
  - A knocked off shoe's flight is made of the rip's seed and of what stands there, with no clock, so it lies at the same place after a reload. One shaken off in
    the hand is the hand's, as the body's place is, and forgotten with it.
- **The actor's marker is a control.** A white ring (`ACTOR_RING`, MeshBasicMaterial, `renderOrder` 7, depth-tested,
  no depth written) on every card's body, shown only on the actor's: drawn after the fog planes (5) and the effects'
  meshes (6), so neither covers it, while a wall or a card in front still does. The actor is read from the cells'
  ACTOR flag, and a new turn's flag arrives as a cells patch, not a new node: Scene.cells() runs setCards() again
  when a patch touches an ACTOR cell, and cardsOf() reads the patched grid (its level's), never `d.cells` (which a
  patch doesn't replace). The actor's card keeps its soil (the flat map's label is drawn clean, the card isn't), so a
  new actor rebuilds no picture for the soil.
- **Effects are the scene's own pieces, from the flat plans (map-3d-vfx).** `map3d/vfx/` (no three.js but
  `draw.ts`) writes every effect at a display frame as mosaic pieces (tongues, glows, cubes, specks, trail specks)
  into one `Pieces` pool made once (Float32Arrays a kind, a count each, MAX_VFX together, refused past it in plan
  order), from the plan its flat layer draws from (`fire.plan()`, planStanding(), planBurst(), planAcid(),
  shotAt()/tailAt(), the gore marks' plans): one seed, one plan, so a cube lands on its stain and a tuning shows
  in both views. `draw.ts` hands the pool's arrays to four instanced meshes (InstancedInterleavedBuffer over them, the
  written range sent, hidden when empty; the glows ride in the tongues' buffer). The motion's effects run on the
  effect clock and go with a key (`Vfx.drop()`); the burning tiles and the gore flights don't. With no flat layer in
  the scene, `effects()` tells the LightLayer of the fires itself (`fireLit`). A crack is a sprite over the held
  fighter with the flat drawCrack()'s lines drawn once. Embers stay `embers.ts`'s Points cloud.
- **Gore flies on the marks' clock.** The 3D Ground is `airborne`: a fresh mark's flying pieces (gore.ts drawings'
  `airborne` flag) are drawn on the floor only from their landing; `Ground.arrivals()` gives each fresh mark's
  `born`, and `vfx/gore.ts` flightsOf() flies them from the same plans on that clock (the wall clock the floor ages
  marks on), so a cube lands in the frame its stain can appear (it lingers 80 ms, the floor's young step). A drop the
  floor stops at a wall ends on its wall splash (`stains.ts` sprayWalls()/splashY(), lumpWalls()/lumpY(),
  which placeStains() uses too): a second copy of the wall's draws would drift. Pitfall: the flights need the built
  sides, so they are planned after setStains().
- **Stained sides from the floor's own geometry (map-3d-wall-stains).** `map3d/stains.ts` places the walls' stains
  from `ground`, `spills` and `raised` alone, by the functions that draw the floor: a wall splash is a drop the floor
  stops at that wall's edge (sprayDrops()'s walls(), the cone from sprayCone(), the stream goreShape() uses,
  the crossing from `gore.ts` edgeOf()), so the floor's flattened drop and the wall's splash meet at its foot; a
  lump's splat is one whose lumpPlan() landing lies in a raised cell. What only the wall needs (heights, specks,
  drips, scrapes, a ragged char top) comes from rng(seed ^ WALL_SALT): a draw from the floor's own stream would
  change the floor. Only the sides buildSolids() builds hold stains (builtSides(), keyed `x,z,face`). The host
  computes nothing: a second copy of the drop geometry in Python would drift. The covers' tops are the floor canvas's
  `coverStains` (as Map.svelte gives the flat MapCanvas), drawn with the floor.
- **One stain canvas, read under a define.** StainAtlas paints each stained side on a slot (STAIN_PX a cell, a
  GUTTER round it for the mip bias, shelves 2048 wide, every slot as tall as the tallest shape) and repaints a slot
  only when its stains' signature changes or a fresh one still lands, runs or dries (every YOUNG_FRAME_MS, the
  floor's step; blood dries over 7.5 s, as on the floor). The sides' geometry carries `suv` (each corner's place on the
  canvas, `(-1, -1)` unstained), rewritten only when the slots move; the sides' material alone has the STAINS
  define and the `stains` sampler, added (premultiplied) to the face's colour before the light. So no draw call is
  added, nothing z-fights, and a stain is lit, shaded and footed as its face; overlay quads would have needed a third
  mesh, a polygon offset and the lighting attributes copied, and the face atlas is per shape (a stain there is on
  every wall).
- **One pool of blood** (`onepool.ts`; the 3D view's alone, `Ground.pooled`). The user's pick: coarse characters on the floor under the
  bodies' fine pixels looked like two drawings. The marks' own shapes are rastered at POOL_PX a cell (blood, flesh, solids and grit
  apart), and `toned()` picks each pixel's tone from the blurred cover, so overlaps merge. PooledFloor keeps the settled marks' rasters
  and works out only the boxes that changed, a cell's margin round them (the blur reaches that far): a floor worked out by
  parts must equal one from nothing (`onepool.test.ts`). Pitfalls: a new round ages every mark, so the whole floor is worked
  out again (about 0.2 s on 50 x 50 cells with 400 marks): the loops over pixels make no arrays; and a lump's colours are left out of the
  mean ink, or it glows pink. Water, lava and puddles keep the flat map's treatments.
- **The walls' stains are drawn the same way**: a slot is one raster through `toned()`, on the canvas path: it is small and settles. The rows
  of pixels stand on the foot, not the top. A drip is DRIP_W wide and the specks SPECK_FAT times bigger, so neither falls between pixels.
- **The level shown is `y = 0`; the building moves (map-3d-levels).** The camera, the drag, the zoom, the fit and the
  transition's last frame all work on that plane, so none of them knows of levels: `levels.ts` says where each level
  stands from the one shown, and the turn to another glides that number. A Level3D (`map3d/level.ts`) per level at or below the one
  shown; one cut away rests (no light, no fog, no effects) and keeps its canvases, so turning back draws no floor.
- **A hole is missing geometry, but the floor's texture keeps its cells.** The dimmed picture of the level below in
  `floor`'s open-air cells isn't used by the 3D floor; the tactical sheet needs it at the transition's end, and it
  covers the hole there. Nothing stands on open air: `solid_field()` leaves those cells flat, as the tile drawn there
  is a railing's and would stand up in the hole.
- **The walls change height at the end of the turn the slab hides.** A wall under a drawn floor is a storey tall, else
  cut. During a turn the walls are as at its lower end, where the slab is opaque when they change.
- **The cards belong to no level.** A fighter crosses them, so the scene keeps the cards and lights each by the level it
  is on, or nearest to. A silhouette is a second mesh of the card with the depth test turned round, drawn before the
  cards so only floors and standing cells count as in front of it. A ghost's level is cut away and lights nothing:
  a ghost has no light.
- **One WebGL context for every level's light.** Browsers keep about 16 and throw the oldest away. Ground makes none in
  the scene (it is never told to use the GPU), so the LightLayers are the ones that share a `Gpu`; its owner releases it.
- **Every level's node has every shot.** The level it leaves is the one whose own rows hold its `from`; only that one
  has `to_level`. The scene hands the shot to that level, or to the one it ends on when the first isn't drawn.
- **Hooks for the levels**: `levels` (`0:-1.600;1:0.000`), `floorDraws` (`level:draws`), `ghosts`, `silhouettes`,
  `turning`. The other hooks are the level shown's. A slab's edge stands 0.005 out of the walls under it: on the same
  plane they fought for the pixels.
- **The flat map idles.** While the 3D view draws, Map.svelte's canvas is a PausableCanvas (`map3d/idle.ts`) that paints nothing; its
  grid, player and ground still follow every patch. The flat effect layers get no effects, the light, the fog and
  the standing flames are given nothing, and the side overlay's canvas is cleared. Back to flat, it paints at once.
  Nor are its layers composed: skipping the last draw alone left a pan in 3D baking the marks at every cell it crossed.
- **What a card's looks name, makes it again.** looksOf() (`map3d/cards.ts`) is the rebuild key, and a body made again
  works out its fall and its stains (a tenth of a second or more), so it names only what shows: a portrait's body leaves
  out its cell's colour and label, which change with the cursor over it.
- **The transition is the client's (map-3d-tactical-transition).** The page switches at once; the client
  morphs between the two nodes. Toward the tactical view Map.svelte keeps Map3D mounted on the last SceneData it had
  (it stops making one) and the flat map paints from the first frame under it; toward 3D a pre-effect (before the
  flat canvases take the 3D node and repaint idle) draws a still of the flat map as the page shows it, each flat
  canvas at its place with its blend as the composite operation, dropped when the 3D canvas is opaque. The view's
  layout says where the flat map will be: `tactical` (the padding and the rulers before the window's first cell) and
  `flat` (its strict window: the camera's may reach past the map, the flat map's never does). A switch is
  the page's own and settles nothing, so `v` mid-way reverses the move, while a key for the host ends it. The poses are `map3d/morph.ts` (no three.js, unit tested): a dolly zoom whose straight
  down end is affine, so the last frame is the flat map's metrics without an orthographic camera; the camera's
  orientation is a rotation about x, never lookAt() (straight down, lookAt's up vector is degenerate). The poses are
  computed from the current layout on every frame, so a resize mid-way is followed.
- **The handoff is pixel for pixel.** A 3D end frame that only projects the same corners is not enough: the floor's
  texture is minified three times, so its glyphs come out blurred and half a pixel off. So the window's bare floor is
  drawn by its own MapCanvas with the flat map's zoomed metrics (the sheet: the flat canvas's characters and lines,
  its own Ground and LiquidLayer, stepped on the liquids' clock), on a quad over the floor that fades in with the outside mix, read texel for pixel (nearest) at
  the morph's end and filtered before. Two placements matter: the 3D canvas sits on a whole device pixel (Map3D nudges
  it inside its box: WebGL at a fraction of a pixel is resampled by the page) and is shown pixelated; and the flat
  canvas's box (flatBox(), the still's box toward 3D) is taken as the page shows it, measured in Chromium at ratios 1
  to 2: across from its left edge rounded to its right edge rounded (the buffer stretched over that, so a canvas a
  fraction of a pixel narrower than its buffer drops a column), down from its top's pixel to its bottom's, floored.
  The pixel test holds the end (holdMorph) on a plain room at ratio 1: 99.9% of the samples equal.
- **The default.** A missing `map_3d` reads as `settings.MAP_3D_DEFAULT` (true); the tests' conftest makes it false
  (every fight test would otherwise build the floor and lay the 3D canvas over the flat map), and a test of the
  default takes the `shipped_3d_default` fixture. The screenshot recipes shot without the GPU open their fight with
  `opened_with()`, which also puts it in the page's first view, so the manual's map pictures stay flat without writing any settings.json.

Pitfalls found: the camera's distance is searched with a far plane larger than any candidate (a far plane shorter than
the distance projects every point past `z = 1` and nothing fits); `failIfMajorPerformanceCaveat` makes a software
renderer count as no WebGL2 (the flat map, "3D needs WebGL2"); headless Chromium on this machine does make a WebGL2
context, but the browser tests still skip when the 3D canvas's `mode` isn't `gl`. Test hooks on the 3D canvas's
dataset: `mode`, `renders`, `window` (`col,row,cols,rows`), `solids` (tops, sides), `cards`, `fog` (planes), `view`
(the projection x view matrix, to project a scene point onto the page); map-3d-motion's: `places` (each card's
`key:x,y,z,turn,flash`, its turn signed by the side), `sides`, `tags` (the cards whose name tag shows), `callouts`, `shots` (`x,y,z` of each flying, then `|x,y,z` of each trail speck), `embers`
and `embersMax`, `fireLit` (fires the light was told of); map-3d-vfx's: `vfx` (`tongues,glows,cubes,specks,trail`
drawn), `vfxMax` (the most pieces at once), `airborne` (gore pieces in the air), `planes` (effect planes: 0),
`cracks`; map-3d-tactical-transition's: `morph` (`toward,p` while a transition runs, `tactical` or `3d` with `p` to
three places; empty at rest), `sheet` (the tactical sheet's characters and lines) and, on the still canvas, `still`
(the flat canvas's `draws` when it was taken), with `window.__fights.holdMorph = true` holding a transition at its
end pose (the 3D canvas opaque) until set false; map-3d-cards': `soil`
(`key=stainKey` of each soiled card), `chest` (`key=label` printed), `actor` (the marked card's key), `rings` (the
cards whose side ring shows), `borders` (the portraits bordered in the side overlay); map-3d-ragdoll's: `falls` (`key,running` or `key,rest` of each
body in parts) and `twitches` (`key,pictures`: how many its own movements drew); dismemberment's: `lost` (`key=part,part` of each body with a piece off); map-3d-drag's: `dragged` (`key:x,y,z,held`, `moving` or `rest`, then `front` or `back`, the side it shows, of each body the hand moved, its middle in cells over its level's floor; a piece's key is `key/part`); map-3d-smears': `smears` (`floor,tops,sides`: how many cells of the level shown hold some of what the dragged bodies laid) and `wiped` (cells whose pools they wiped or pushed blood on), neither said before the first; torn-clothes': `torn` (`key=front|back` of each card whose clothes tear: the share of each garment that is gone, outermost first) and `shoes`
(`key/left@level:x,y,z,rest` or `flying` of each loose one); map-3d-wall-stains': `stains` (`sides,slots`), `stainSides` (`x,z,face:count`, sorted),
`stainUploads` (stain texture sends), `covers` (`col,row=stainKey` of each stained cover top), `calls` (the last
render's draw calls); and on the flat map's
canvas `paused` and `draws`. Browser tests record a hook on every display frame (`test_web_map_3d.record()`), since a
motion's middle is gone by the time a poll from Python looks.

## The icon preview (icon-preview)

- **A real state, not a drawing of its own.** `IconLab` builds a `FightState` on every control change (the map, one
  fighter at the free fit nearest the middle, the states as the fight's own inputs: the actor, `auto`, a bleeding
  condition, prone, a body at `died_at`) and draws it with `map_text(floor_flag=True)` and `ground_layers()`, so a
  change to the fight's look shows in the preview with no code of its own to follow it. It always draws for a
  layers client: a client without layers isn't a bundle the preview is for. The Hit and Crit buttons are
  `build_animation()` of an `Outcome` whose actor and target are the fighter: the fight's own flash frames, sent as
  `play` like a turn's.
- **The watch is a timer, the drawing borrows the read.** WATCH every WATCH_S `stat()`s the file; a new
  `(mtime_ns, size)` is read with `icons.parse_icon()` (for a setting's icon too: the file is what is edited). The
  last good read is lent with `icons.lent()` while the view is drawn, so `has_figure()`, `ground_layers()`'s `icons`
  and `baselines` all see it: a broken save keeps the last good figure (stale), and a path outside any setting draws
  under its file's stem. A file missing at one look (an editor saving by rename) changes nothing; the next look sees
  it back with a new stamp.
- **A 4-cell size the engine hasn't got.** `vocab.FOOTPRINT` stops at 3 (huge); the size override's 4 is a reserved
  size, `iconlab.BIG`, that `footprints()` adds to the table only while the state is built and drawn. Nothing else
  sees it, and the engine's rules never do.
- **`fixed_zoom` and `guides`** are `kit.Map` fields sent only when true. A fixed map's zoom is the presenter's (the
  zoom strip's five maps); the zoom keys (ctrl+plus / minus) are IconLab's bindings, on the main map only. The guides are a canvas
  of their own over the map's (`pointer-events: none`, like the fog's), drawn by drawGuides() in `grid.ts` from the
  cells' place and baselineY() in `icons.ts` (the bottom row's top plus the ascent: where shiftOf() puts
  `data-baseline`), so a patched cell never paints over them.
- **Tests** (`tests/test_web_iconlab.py`): a session with no loop sets no timer, so a test fires WATCH by hand and
  bumps the file's mtime on each save (os.utime()), whatever the clock's grain.

## The host

- **The context on asyncio.** `WebContext` is the host's side of `Context`: the stack with results, `exit`, toasts
  (`TOAST_TIMEOUT`), the message line, timers (loop.call_later), workers (loop.run_in_executor, the result posted
  back as `WorkerDone` on the loop), the keys screen, `copy` and `scroll` before the next frame. What a timer, a
  worker or a toast going changes reaches the tab through `Session.send`. A frame due within `WORKER_GRACE` of a
  worker's start waits for it while it runs (`Session.changed()`): an AI pick in a few milliseconds goes out with the
  turn's start as one update, not a frame of "choosing" for one display frame; a slower one shows it after the grace.
  Answers to the tab's own messages are never held.
- **Keys go through the harness's code**: `keys.route()`, `behave`, `focus`. A printable character with no field
  holding the browser's focus comes as `text`: into the server's focused field (the version raised: the client
  didn't type it), else as its key name.
- **Sessions** are kept by id (the tab's session storage) and dropped after an hour unused, so a reload resumes.
- **`fight`** serves the play loop (`fights.present.loop.PlayLoop`): the start menu, then what it chose in the
  same tab, then the menu again. A tournament, a campaign or a world is a flow of its own (`run_flow_for()`), handed
  over to by the loop. `fight` with a fight, a scenario, a run or `--dm DIR` serves that (`server.serve_fight()`,
  `serve_flow()`, `serve_dm()`), the first tab the setup built from the command line, every other tab a new one.
- **An unattended tournament with no tab** goes on: a session runs while the server does.
- **When the server ends.** `serve()` returns once every session's program has ended or its tab has been gone past
  the host's expiry (`Server.finished()`, polled; the exit message gets `LAST_WORD` to reach the tab first); ctrl+c
  returns 130. A closed tab alone ends nothing: a reload resumes the session.

## Table play (web-world)

- **A session per tab, nothing shared but the files.** Sessions meet only through `chronicle.commands`,
  `chronicle.state`, the heartbeat `chronicle.dm` and the saves.
- **The watch.** A presenter watches files through its context (`ctx.watch(paths, name)`); each session looks after
  its events (`Session.look()`); the server's `ChronicleWatch` (`src/fights/web/watch.py`) has every other session
  look at once and once a second.
- **The DM's server.** `fight --dm DIR` is a server of its own; `DMWorld` beats the heartbeat while its session
  has a tab (`Session.tab_attached()`), and `server_stopped()` removes it.
- **`E` on the web host**: `WebContext.launch()` starts `editor` as a detached child that serves on a free port and
  opens its own tab; the world screen says so (`EDITOR_TAB`) and reads the world again once it is saved.
- What bit: a worker started from `view()` never starts on the harness, which draws only when asked: the world
  screen starts it after every event (`after_event()`). A dialog whose field has no pane of its own goes back with
  Esc: their presenters' `leave_field()` runs their Esc action.

## The clipboard (web-fight)

- **`copy`**: a presenter's `ctx.copy(text)` queues `{"type": "copy", "text": ...}` with the `play` messages, sent
  before the frame. The client (`web/client/src/clipboard.ts`) writes it with the Clipboard API in a secure context,
  else (a `--lan` page over plain http) through a hidden text area and execCommand("copy"); when both are refused its
  status line says so.

## The code editor (web-editor-records)

- **The server owns the text.** A `kit.CodeEditor` is CodeMirror 6 in its component's box (`web/client/src/code.ts`:
  Fira Code, no gutter, the cursor line as Textual's TextArea draws it), which sends `edit` (the version it edited,
  the changes `[from, to, inserted]`) after each transaction; the host applies them (`apply_changes()`) and gives the
  presenter `Changed`. A new text from the presenter raises the version, and an older version's `edit` is dropped.
  A kept key (Esc, the priority bindings) is sent as a `key`; the others are the editor's.
- **A soft-wrapped one** (`soft_wrap`) wraps at its box's width less the cursor's cell, a word and the spaces after it
  moving down together, as Textual's soft wrap does (held to Textual's wrap starts, frozen, in Chromium:
  `tests/test_kit_scenarios.py`).

## How parity was judged

Until the cut-over the web had to match Textual; since v3 there is no Textual to match, and these are the references
that stay:

- **The behaviour** is the presenters' (their tests, on the harness) and the frozen snapshots of Textual's widgets
  (`tests/frozen.py`, [testing.md](testing.md)).
- **The structure and the words** are DOM tests in Chromium (`web` marker, `tests/web_browser.py`, the per-screen
  tests in `tests/test_web_client.py` and the `test_web_*.py` files): the panes with their titles and keys, the focus,
  the highlighted option, a field's value, the footer's keys, read from the elements.
- **The look** was a side-by-side page for the user's eye (each manual recipe in Chromium beside the committed
  Textual SVG), signed off per screen group in the roadmap's parity table; the page and its script went with Textual.
  The manual's screenshots are now PNGs from Chromium (`docs/manual/screenshots.py`), so a change to a screen shows
  in their diff.
- **The speed**: the Textual figures measured before the cut-over (the roadmap's table, `tests/bench_ui.py`'s
  history) stay the bar: start-up no slower than Textual's, a key to its paint within a frame at p95.

## The key audit

A browser tab never receives `ctrl+n`, `ctrl+t`, `ctrl+w`, their shift forms or `ctrl+tab`; `f5`, `ctrl+r`,
`ctrl+l`, `ctrl+s`, `ctrl+p`, `ctrl+f`, `ctrl+z` and `ctrl+y` reach the page only if it stops the browser's own action,
which the client does for every key it sends (preventDefault()). `test_every_binding_a_browser_keeps_has_a_second_key`
reads every binding of every app from the key reference's tables and fails on a binding on a kept key with no other
key for its action. The client's `KEPT` and `GUARDED` lists are held equal to the test's.

## The timing hooks

The client keeps window.__fights (`web/client/src/timing.ts`): `firstPaint`, `keys`, `keyFrames`, `resizes`,
`views`, `patches`, `frames`, and the motion's pace (steady-motion): `late` (each painted frame's paint time minus
its due time on the timeline, ms), `stalls` (display-frame gaps over STALL_MS during a motion) and `cuts` (`{reason,
left}` for each motion ended early: `key`, `press`, `view`, `stale`, with its frames' ms left). They are kept for measuring later, on demand; nothing asserts them (no benchmarks while
the client is rebuilt). `?cols=&rows=` in the address fixes the size in cells.

`?perf` in the address turns on the frame-time readout (`web/client/src/perf.ts`): each map `play` starts an
episode that runs to TAIL_MS (1.5 s) past the motion and records every gap between display frames (over BUDGET_MS,
20 ms, counts as dropped), the browser's long tasks, and the time of each piece of work wrapped in measure():
`marks`, `paths`, `figures` (the map's layers), `redraw` (a whole map's cells), `cells` (a frame's or a patch's),
`frame ops`, `flames`, `fog`, `patch` and `render <section>`, and the pace: frames late by more than half a display
frame, stalls and the cuts by reason (a `pace:` line); with `?perf` a patch's ops are applied by section
(the nearest Pane holding each op's node, else its top-level node) and each flushed at once (flushSync), so
Svelte's update is timed per section; `render` alone is what is left for the awaited tick. The overlay in the
corner shows the newest episodes; a click copies them all as JSON (also in window.__fights and the console).
Off, measure() only calls its function. It needs a visible tab with real display frames: the desktop app's hidden
browser pane starves requestAnimationFrame, so an episode there never ends (nor does a motion's player).

## What bit

- Svelte 5 drops the whitespace at the start and end of an element's text: a padded label (" New ") goes as an
  expression (``{` ${label} `}``).
- A flex column stretches its children across unless told otherwise, and centring shrinks them: a kit node with a
  fraction (or no size) across sets `align-self: stretch`, so a centred container leaves it full width as Textual
  does, while plain elements (a text's lines) keep the stretch by default.
- `display: flex` with `align-items` on every content element shrank a component's own lines to their text: only
  an explicit `align` sets it.
- Keys typed between a server's focus move and the patch that brings it go to the server as `text` (no field holds
  the browser's focus yet); the server types them and raises the field's version, and the field then shows them.
  A browser test waits for the field's `<input>` to hold the focus before typing (`field_focused()`).
- The map's canvas is sized to its box's content in cells (its own ResizeObserver), not to the map: the empty part
  is the pane's background, as Textual's padding round a small map.
  An `auto` width or height is the cells' own on that axis (the canvas is what gives the box its size there; sized
  to the box it stayed 0 by 0: the placement dialog's empty map).
- The map's block elements (U+2580..U+259F, a sofa's `▄▄`) are rectangles on the canvas (grid.ts's BLOCKS),
  exact to the device pixels as Windows Terminal's builtin glyphs: the font's own blocks stop short of a line (taller
  than the font) and show a seam between cells and rows. The shades (`░▒▓`, a window's `░░`) are dots as Windows
  Terminal's renderer draws them (grid.ts's SHADES, shadeLit(), dotSize()): a pattern anchored at the canvas's
  corner, not the cell's, so rows carry on one diagonal lattice and cells meet with no seam (the font's dots lined
  up in columns and showed a seam; flat fills lost the dots).
- The map's box-drawing lines (walls' `══`, a joined counter's heavy `┏━┳━┓`) are rectangles too (grid.ts's LINES,
  lineWidth()), as Windows Terminal's builtin glyphs: a light line round(width / 6) device pixels, heavy twice that, a
  double two light lines a light width either side of the centre, reaching the character's edges so neighbours join
  (the font's lines left a mark where two characters met). A character not in LINES is the font's.
- An option of two lines (Resume's runs) is a flex item of a scrolling column: unless it is `flex: 0 0 auto` the
  browser shrinks every option to its one line's minimum and the lines overlap.
- Every component's content element is `position: relative; z-index: 1`, a stacking context: a choice's open list inside
  one was painted under the form's later rows whatever its own z-index (its options looked overlapped, and the rows took
  their clicks). The list is a manual popover in the top layer (`overlay.ts`), still in the DOM where it was, so the
  page's clicks, keys and CSS variables reach it.
- A CPU-bound worker in a thread (a scenario's rating) kept the GIL a whole switch interval after every system call of
  the loop's thread: a frame's path lookups took seconds. The host lowers the interval to `WORKER_SWITCH` when a worker
  starts.
- A `play` lasts only while nothing redraws the map whole: the Map component draws again only when its cells, offset,
  cell width, background or frame really change (values, not the node), so a `set` of another field (a tooltip)
  leaves the frames going. An effect that draws reads derived values only, never a field of `n` or `lv` itself: each
  `set` makes a new node object, and one `lv.id` there drew the whole map at every hovered cell. A presenter whose
  map plays a motion gives the `K.Map` its `frames` and `motion` (the fight screen draws each frame through its board
  once per motion, `motion_frames()`); without them no `play` goes.
- Playwright's Chromium is a separate download (`uv run playwright install chromium`); `tests/web_browser.py` also
  finds another Playwright build's Chromium in the browsers folder, and the `web` tests skip when none starts.
