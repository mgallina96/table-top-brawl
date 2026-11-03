## 0. Before starting

- [ ] 0.1 Read `docs/dev/web.md`, `docs/dev/presenters.md`, `docs/dev/ui.md`, `src/fights/ui/mapview.py`,
  `ui/editor/maps.py`'s `FittedMap`, `ui/fight/map.py`'s `Board`, `fight.py`'s `_finish_action()` and `input_seen()`,
  `src/fights/web/host.py`, `src/fights/present/render.py` and the client's map canvas (`web/client/src/grid.ts`);
  match this change's names to what `web-shell` shipped

## 1. The drawing out of Textual

- [ ] 1.1 Move the drawing half of `ui/mapview.py` (drawing, `Viewport` and the overview, frames and callouts) into
  `fights.present.map`; `ui/mapview.py` re-exports every public name; `describe_cell()` as a pure function there,
  `Board.describe_cell()` delegating
- [ ] 1.2 `tests/test_layout.py`: `fights.present.map` under the presenters' import rule
- [ ] 1.3 Tests, one per scenario: a fresh interpreter draws a map, the old names still work

## 2. MapState

- [ ] 2.1 `fights.present.map.state.MapState`: `MapView`'s fields and actions, `FittedMap`'s flags (keep the cursor
  on blur, drop the anchor on a level change, drags), notices, the motion and the held callouts on a clock it is
  given; `MAP_BINDINGS` with the descriptions the keys screen and the manual show
- [ ] 2.2 `MapView` and `FittedMap` forward to a `MapState` (bindings, callbacks, `notify`, timers unchanged); the
  fight, editor, level, motion, callout and viewport tests green as they are
- [ ] 2.3 The kit's `Map`, the events (`MapPicked`, `MapCleared`, `FighterClicked`, `ZoneMarked`, `CellHovered`,
  `MotionDone`), `behave.map_key()`, the router sending keys to a focused map first; the mouse to a map cell
  (offset, two characters a cell, the overview's cell, the level names' line)
- [ ] 2.4 The harness: mouse press, release, move and wheel at a cell with modifiers; the clock running a motion
- [ ] 2.5 Tests, one per scenario (`tests/test_map_state.py`, on the harness with a fixture presenter holding a map):
  the cursor skips what isn't shaded, one level, up a level, the overview and back, picking a cell, a click two
  characters a cell, the wheel with shift, hovering a cell, from one corner to the other, a press and release in
  place, Esc out of the detail view, Esc out of the overview, a motion on the harness's clock

## 3. The Textual adapter

- [ ] 3.1 `ui/presenter_host.py` draws a `Map` with a `MapView` over the presenter's `MapState`, its events forwarded
- [ ] 3.2 Test (`tui_fight`): a map in Textual

## 4. The renderer and the parity

- [ ] 4.1 `fights.present.render`: a pane holding a map (cells cut by `spans.py`'s cutter, two characters or one),
  Textual's `Tooltip` (its default CSS under `textual-dark`, placed as Textual places it)
- [ ] 4.2 `tests/test_map_parity.py`: the fixture presenter under the adapter and through the renderer, every cell
  compared; tests, one per scenario: shading and the cursor, the overview, a level, a callout, a tooltip

## 5. The host, protocol v1.1 and the client

- [ ] 5.1 `src/fights/web/host.py`: map regions patched by cell (whole on a cell-width or rectangle change); `play`
  (frames drawn with `map_text(frame=...)`, cut to the cells each changes, the after-cells); the motion's timer on
  the session's clock and `MotionDone`; a key or press finishing it first; the callouts' hold timer
- [ ] 5.2 The protocol at "1.1": `play`, the mouse's `shift` / `ctrl` / `alt`
- [ ] 5.3 The client: cell patches on the canvas, one-character cells for the overview in the cell-exact mode, `play`
  on `requestAnimationFrame` (frames dropped on a message touching the region), the mouse's modifiers, the tooltip
  region; Vitest for the frame scheduler and the modifiers; rebuild and commit the bundle
- [ ] 5.4 Tests, one per scenario (`tests/test_web_mapview.py`): one cell moved, a step east, a key cuts it short,
  callouts held then gone, the modifiers reach the server

## 6. The replay viewer

- [ ] 6.1 `src/fights/web/replay.py`: the map as a `Map` with a `MapState` (the actor's free move shaded, the
  fighters in turn order), `m` and a click focusing it, the subtitle's cursor line, the tooltip from
  `describe_cell()`, Esc giving the keys back; `→` onto an `act` entry plays its animation and holds its callouts
  (the outcome kept from the log's re-resolve)
- [ ] 6.2 Tests, one per scenario: into the map and out, hovering a fighter, Aida's step, back is not animated; a
  browser smoke test (`web`, Chromium): `m`, `right`, a hover, `escape`, `right` with its animation's paints

## 7. Speed and docs

- [ ] 7.1 `tests/bench_ui.py --map`: cursor move, pan, overview, the animation's frame intervals, Textual against
  the web, median and p95 beside the budget; record the numbers in the roadmap's wave 3 notes
- [ ] 7.2 The side-by-side page with the map's shots (detail with cursor, overview, the mezzanine, a callout, a
  tooltip) at `.scratch/web-mapview/parity.html`; say where it is (the user signs it off)
- [ ] 7.3 Docs: `docs/manual/command-line.md` (`fights-web`: the viewer's map keys) and
  `uv run python docs/manual/generate.py`; `docs/dev/web.md` (map regions, `play` and the server's clock, what bit),
  `docs/dev/presenters.md` (the `Map` component, `MapState`, the map's events), `docs/dev/ui.md` (the map's logic in
  `fights.present.map`, `MapView` a shell over it); the roadmap's wave 3 row
- [ ] 7.4 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
