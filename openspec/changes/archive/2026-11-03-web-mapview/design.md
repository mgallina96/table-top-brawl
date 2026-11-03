## Context

Wave 3 of `next_features/10_web_v3_roadmap.md`, after `web-shell`. What exists:

- `src/fights/ui/mapview.py` (2,561 lines): the map's drawing (`map_text()`, `draw_cell()`, the looks, lights,
  levels, overlays, `ruled()`, `legend_text()`, `offscreen()`, the overview's `overview_text()` with half blocks or
  braille, `Viewport`), the motion (`Frame`, `Animation`, `build_animation()`), the callouts (`callout_specs()`,
  `place_callouts()`, `callout_frames()`) and the widget `MapView(Static)`: its `BINDINGS` (arrows and hjkl, H J K L
  and shift+arrows by `PAN` = 4, PgUp / PgDn, Enter, Esc, `c`, `[` / `]`, `<` / `>`, `z`), its state (`grid`,
  `window`, `shade`, `cursor`, `home`, `follow`, `overview`, `ov_cursor`, `ov_scale`, `frame`, `pad`, `ruler`,
  `budget`, `hover`, the animation and the held callouts) and its owner's callbacks (`redraw`, `pick`, `clear`,
  `blurred`, `actor_cell`, `fighter_cells`, `on_z`, `describe`, `pick_fighter`). The drawing half imports nothing of
  Textual; the module does (`Static`, `Binding`), so `fights.web.replay` loads Textual today.
- `FittedMap` (`ui/editor/maps.py`): the editor's map (painter, scenario placer, world placer, map picker): the window
  fitted to the widget, the cursor kept on blur, a drag from one cell to another picking both corners (`drags()`).
- `Board` (`ui/fight/map.py`): the fight screen's use of it: what it draws (`refresh_map()`), the shading, the hover
  text (`describe_cell()`), the subtitle, and the motion (`fight.py`'s `_finish_action()`: `build_animation()`,
  `callout_frames()`, `view.play(anim, done)`, `hold_callouts()`; `input_seen()`: a key or a mouse press finishes
  the motion and clears the callouts).
- `web-shell`: the host (sessions, the context, timers on the loop), protocol v1 (regions; a map region's cells on the
  canvas), the layout engine and the renderer, both held to Textual by parity tests; the replay viewer as a
  `ReplayProgram` whose map region is drawn but does nothing.

## Goals / Non-Goals

**Goals:**

- One implementation of the map's behaviour, used by the Textual widget now and by every presenter from wave 4 on.
- The map drawn in the browser cell for cell as Textual draws it, proved by a test.
- Animation smoother than Textual's (frames on the client), with the turn's flow unchanged (the server's clock).
- The replay viewer as the first screen whose map is interactive in the browser.

**Non-Goals:**

- Moving the fight screen's `Board` (wave 4: `web-fight`) or the editor's painter and placers (wave 7). Their logic
  that isn't the map widget's stays where it is.
- Smooth motion between cells, images, layers (v3.x).
- The big map (`M`) and the rulers' toggle (`R`) as keys: they are the fight screen's; the `Map` component only
  carries the ruler and the padding its owner sets.

## Decisions

**Move the drawing, then the widget's logic, then wrap.** Three steps, each leaving the tests green: (1) the drawing
half of `mapview.py` moves to `fights.present.map` (split into modules by subject: `draw.py`, `window.py` for
`Viewport` and the overview, `motion.py` for frames and callouts; the implementer picks the cut), and `mapview.py`
re-exports every public name it held (a test lists them, so `M.map_text` and `F.MapView` don't break); (2) the state
and the action methods of `MapView` become `MapState`, a plain class with the same field names and one method per
action (`step(dx, dy)`, `pan()`, `page()`, `recentre()`, `jump()`, `level()`, `z()`, `pick()`, `clear()`, `focus()`,
`blur()`, `click(cell)`, `wheel(step, shift)`, `hover(cell)`, `press(cell)` / `release(cell)`, `play()`,
`next_frame()`, `finish_motion()`, `hold_callouts()`, `clear_callouts()`); (3) `MapView` keeps its `BINDINGS` and
callbacks and forwards each action to its `MapState`, its timers and `notify` through two hooks the state is given.
`FittedMap`'s drag moves into the state behind `drags`. No behaviour changes, so `test_viewport.py`,
`test_levels.py`, `test_motion.py`, `test_callouts.py` and the fight and editor tests that drive the map are the
proof.

**`MapState` answers with events, not callbacks.** For a presenter the owner's callbacks become events on the
presenter: `MapPicked(target, cell)` (Enter or a click on a shaded cell), `MapCleared(target)` (Esc out of the
detail view), `FighterClicked(target, cell)` (a click on a cell the cursor can't go to), `ZoneMarked(target, a, b)`
(a drag, or both corners in the editor's two-Enter way stays the owner's), `CellHovered(target, cell)` (only when the
hovered cell changes; None on leaving), `MotionDone(target)` (the last frame's time is up, or a key finished it).
The data the callbacks gave (`actor_cell()`, `fighter_cells()`, `describe`) the presenter sets on the state before
its view (`actor`, `fighters`, and the tooltip text it answers `CellHovered` with). `MapView` turns the same events
back into its callbacks, so `Board` and `FittedMap`'s subclasses don't change. A "redraw" is implicit on a presenter:
any handled map key marks the view dirty.

**A notice instead of `notify()`.** `MapState` gives its messages ("This map has one level", "No level above the
mezzanine") back as a notice the host shows as a toast (the presenter's `ctx.notify`), and `MapView` as
`self.notify()`; the severity stays (a warning for one level, information for no level beyond).

**The `Map` component carries what is drawn, not the state.** `K.Map(id, cells: Text, cell_width: 2 | 1, offset,
tooltip, animation, focusable=True)`: the presenter draws its text with `map_text()` (or `overview_text()`) from the
state and passes it; `offset` is the padding and rulers before the first cell (`MapView.pad` + `ruler`), so the host
can turn a mouse cell into a map cell exactly as `cell_at()` does (`x // 2` in the detail view, `overview_cell()` in
the overview, a first line of level names on a map with levels). Keeping drawing on the presenter's side keeps the
fight screen's `refresh_map()` arithmetic (frame, legend lines, the off-screen line) where it is.

**Keys to a focused map go through `behave`.** `behave.map_key(state, key)` answers the keys of `MapView.BINDINGS`
(the same table, moved to `fights.present.map` as `MAP_BINDINGS` with Textual's key names and descriptions, so the
keys screen's Map group and the manual's key reference read one source); the router sends a key to the focused map
before the presenter's own bindings, as Textual's focused widget's bindings come first. A key the map doesn't take
falls through (in the replay viewer, `home` and `end` still step).

**The renderer draws a map region as Textual's `MapView` shows its text.** A map region is a `Static` showing Rich
text: the renderer cuts it into cells with `spans.py`'s cutter (the one the spike proved against `map_text()`), the
pane draws its border, title and subtitle as for any pane. The tooltip is Textual's `Tooltip` (its default CSS
under `textual-dark`: the `$panel` background, padding 1 2, at most 60 columns wide, placed under and right of the
mouse and kept on screen), drawn by the renderer over everything but a modal. The map's cell parity test runs a
fixture presenter showing a pane with a `Map` under the Textual adapter (a `MapView`) and through the renderer, and
compares every cell, as `web-shell`'s parity tests do.

**Patches by cell for a map region.** After an event the host diffs a map region's cells (character pair, colours,
flags) against the last sent and patches the changed ones, as the spike did; a change of `cell_width` (into or out
of the overview) or of the region's rectangle sends the region whole.

**The client plays the animation; the server keeps the clock.** When a presenter starts a motion
(`MapState.play(frames, done)`), the host draws each frame with `map_text(frame=...)` as `Board` does, cuts it into
the cells that differ from the frame before it (the first from the cells on screen), and sends one `play` message:
the region, the frames as `[{ms, cells}]` and the cells to show after the last. The client paints them on
`requestAnimationFrame`, a frame shown from the time its predecessor's `ms` ran out, so a frame is never shorter
than the display's, and paints the after-cells once the total has passed. The host starts a timer for the total
(`Animation.duration`) on the session's clock; when it fires, the state's `finish_motion()` runs and the presenter
gets `MotionDone` (where the fight screen calls `after_turn()`). A key or a mouse press during the motion: the host
finishes it at once (as `input_seen()` does) before routing the input, sends the after-cells as a patch, and the
client drops what was left of its frames on any message touching that region. The held callouts are ordinary cells
(drawn by `map_text(callouts=...)`) cleared by a host timer after `CALLOUT_HOLD`. The harness owns the clock, so a
test advances it past the total.

**Protocol v1.1.** `play` added from the server; `mouse` gains `shift`, `ctrl` and `alt`. The version in `hello` and
`view` goes to "1.1"; the client and the server ship together, so there is no negotiation.

**The replay viewer's map.** The map pane takes the focus with `m` (the fight screen's map panel key) or a click on
it; then the map's keys move the cursor over the actor's free move (the shading the viewer already draws), the
subtitle shows the cursor's cell and what it is (`describe_cell(short=True)`, as the fight screen's), hovering a
cell shows the long description as a tooltip, `z` opens the overview, `<` / `>` change level, and Esc (Esc out of the
overview first) gives the keys back to the viewer, whose `←` / `→` step again. Enter on a cell does nothing (the viewer
never writes). `→` onto an `act` entry plays that turn's animation (`build_animation()` from the state before the
entry to the state after, with the outcome re-resolved from the recorded dice, as the log's line already is) and
holds its callouts (`callout_specs()`, the hit in the actor's side colour) as the fight screen does with callouts on;
`←`, `home` and `end` never animate. A step during a motion finishes it first.

**`describe_cell()` becomes pure.** `fights.present.map.describe_cell(grid, cell, chars, ground, traps, side_label,
*, short)` holds the body of `Board.describe_cell()`; the board passes its fight's fields. The viewer passes the
state's.

## Risks / Trade-offs

- [Moving 2,500 lines touches every map test's imports] → `ui/mapview.py` re-exports every name, a test pins the
  list; the tests' own imports move later, with their screens.
- [Delegating `MapView` to `MapState` could change a subtle behaviour (blur, focus order, level change while a zone is
  being marked)] → no behaviour changes in this step; the existing fight, editor, level and motion tests are the gate,
  and `FittedMap`'s overrides (keep the cursor on blur, drop the anchor on a level change) become the state's flags.
- [Frames timed on the client drift from the server's clock] → only the look depends on the client's timing; the
  turn's flow depends on the server's timer alone, and a key always finishes both.
- [A big map's frames are heavy to send] → frames carry only the cells that change from one frame to the next (a
  walk moves one fighter one cell); the bench measures the `play` message's size and the frame intervals.
- [Braille overview cells in Fira Code] → the overview's region uses one-character cells in the cell-exact mode of
  `web-shell`'s client (no ligatures, glyphs on the grid); the parity test compares the characters, the side-by-side
  page shows the pixels.

## Migration Plan

None for data. The Textual widgets keep their behaviour; the web viewer's map gains its keys.

## What changed in practice

- **One drawing module, not three.** The drawing half of `ui/mapview.py` is mutually dependent (map_text() needs the
  Viewport and the callouts, the overview needs the side colours, the callouts need the Viewport), so it moved whole
  to `fights.present.map.draw`; `state.py` holds `MapState` and `MAP_BINDINGS`, `describe.py` `describe_cell()` (with
  `out_label()` and `risk_text()`, re-exported by `ui/fight/text.py`), `view.py` `map_component()` (a MapState drawn
  as a `kit.Map`, a motion's frames drawn once). `ui/mapview.py` re-exports by copying the drawing module's
  namespace, private names included (`M._mix`).
- **Patched constants.** `test_motion.py` and `test_callouts.py` patched `MOVE_STEP`, `FLASH`, `CALLOUT_HOLD` ... on
  `fights.ui.mapview`; they now patch `fights.present.map.draw`, the module that reads them (the house rule in
  `docs/dev/ui.md`). Their assertions are unchanged.
- **FittedMap's blur.** Textual runs a handler of every class in the MRO, so FittedMap's `on_blur` was followed by
  MapView's: the editor's maps did drop their cursor on blur. `MapState.keep_cursor` exists for presenters, and
  FittedMap leaves it off to keep its behaviour. The anchor is dropped on every level change (a MapView that isn't
  a FittedMap never sets one), so no flag is needed for it.
- **Events through an outbox.** MapState gives its events to `emit` (by default its `outbox`); a presenter drains its
  maps' outboxes (`Presenter.drain_maps()`) after a key, a mouse event or a map timer. Its timers go through the
  context as `Timer("map:<id>:<kind>")`, so the harness's clock and the web loop run them unchanged.
- **The tooltip's width.** Textual 8.2's Tooltip has `max-width: 40`, not 60.
- **`Pane.subtitle`** was added to the kit (the map's cursor line is the pane's border subtitle, right-aligned as
  Textual draws it), drawn by the renderer and set by the adapter.
- **`Presenter.focused` is a property**: a map focused or left by any path (a click, Tab, a panel key, a hook)
  runs MapState's focus() / blur(), as MapView's on_focus / on_blur.
- **A motion's after-cells.** The server sends `play` before the patch and takes that map's cells out of the patch.
  The cells the frames touched are sent again only when a key or a press cut the motion short (a motion that ends
  on its timer leaves the client on its after-cells already); the client finishes a motion only on a message with
  non-empty cells for that map (every patch carries an entry per map region, empty when nothing changed).
- **The viewer's frames keep the shading of the entry before**, so each frame changes the walker's cells only; the
  after-cells bring the new entry's shading.
