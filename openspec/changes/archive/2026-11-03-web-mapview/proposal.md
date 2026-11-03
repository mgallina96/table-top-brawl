## Why

Wave 3 of `next_features/10_web_v3_roadmap.md`. `web-shell` (wave 2) gives the browser a host, a layout engine and a
renderer with cell parity, and the start menu; its map region is still the spike's: cells painted on a canvas, read
only. Every screen left to move (the fight, the world, campaigns, tournaments, the editor's maps, scenarios and
worlds) is built around one widget, `MapView` (`src/fights/ui/mapview.py`): the cursor over the shaded cells, the
window that follows it, pans and pages, the overview, the levels, the jumps between fighters, hover and click, a drag
that marks a zone, a turn's motion and its callouts. That widget's logic lives in a Textual `Static`, so no presenter
can use it. This change moves it out of Textual once, draws it in the browser cell for cell, and plays a turn's
animation on the client, so waves 4 to 7 only move screens.

## What Changes

- **The map's drawing free of Textual**: `map_text()`, `draw_cell()`, `Viewport`, the overview, the legend, the
  off-screen counts, `build_animation()` and the callouts move from `src/fights/ui/mapview.py` to the Textual-free
  package `fights.present.map`, re-exported from `ui/mapview.py` (every `M.` and `F.` name the code and the tests use
  keeps working). The fight screen's `describe_cell()` (what a cell is, for the hover tooltip and the cursor's line)
  becomes a pure function there.
- **`MapState`**: the widget's state and keys as plain Python (`fights.present.map.state`): the cursor stepping
  through the shaded cells, the window following it, H J K L and shift+arrows panning, PgUp / PgDn, `c` recentring,
  `[` / `]` the fighters, `<` / `>` the levels, `z` the overview, Enter and Esc, the mouse (a click, the wheel, a
  hover, a drag marking a zone), the held callouts and the motion's frames. Its answers are events (`MapPicked`,
  `MapCleared`, `FighterClicked`, `ZoneMarked`, `CellHovered`). `MapView` and the editor's `FittedMap` keep their
  names, keys and callbacks but delegate to a `MapState`, so the fight screen and the editor behave as before (their
  tests unchanged).
- **The `Map` component** in the kit: the map as a presenter shows it (its drawn cells, the window, the padding and
  rulers before the first cell, the overview's scale, a tooltip, the animation to play), focusable, inside a `Pane`
  for its border and titles. The Textual adapter draws it with a `MapView`; the web renderer as cells.
- **The map in the browser**: the map region painted on the canvas at two characters a cell (one in the overview),
  patched by cell; the mouse's cell turned into a map cell as `MapView.cell_at()` does; the map's tooltip drawn as
  Textual's tooltip. A **cell parity test** holds the renderer's map equal to Textual's `MapView`: the detail view
  with shading and the cursor, the overview, the upper level of a map with two, a held callout, a tooltip.
- **Animation on the client**: a turn's frames (cut by the server into the cells each frame changes, with their
  durations) are sent once in a `play` message and played by the client on `requestAnimationFrame`; the server keeps
  the clock (the turn's `done()` runs when the frames' time is up, or at once on a key or a click, as on the fight
  screen), and holds the callouts for `CALLOUT_HOLD` after.
- **Protocol v1.1**: `play` from the server; the mouse's `shift`, `ctrl` and `alt` from the client (the wheel with
  shift pans sideways).
- **The replay viewer's map comes alive**: `m` focuses it; the cursor moves over the actor's free move with the map's
  keys and the mouse, the window pans and pages, `z` opens the overview, `<` / `>` change level, hovering a cell says
  what it is; Esc gives the keys back to stepping; `→` onto a played turn plays its animation and holds its callouts.
- **Speed**: `tests/bench_ui.py` gains the map (key to paint on a cursor move and a pan, the overview's toggle, the
  frame intervals of an animation), the web against the Textual fight screen.

## Capabilities

### New Capabilities

- `web-mapview`: the map's logic free of Textual (`MapState`, the drawing functions), the `Map` component in both
  hosts, the map region in the browser with its cell parity, the mouse on the map, a drag marking a zone, animation
  and callouts played on the client.

### Modified Capabilities

- `web-shell`: protocol v1 gains `play` and the mouse's modifiers.
- `web-replay`: the map focusable and interactive (cursor, keys, mouse, overview, levels, hover), and a step forward
  animated with its callouts.
- `ui-presenters`: the kit's `Map` component and its events; the harness drives a map (keys, clicks and drags at a
  cell, the clock running the animation).

## Dependencies

`web-shell` (the host, protocol v1, the layout engine and the renderer), merged before this one is implemented and
archived before this one is. Comes before `web-fight` (wave 4) and `web-editor-maps` (wave 7a).

## Impact

- New: `src/fights/present/map/` (the drawing functions, `MapState`, `describe_cell()`), `tests/test_map_state.py`,
  `tests/test_map_parity.py`, `tests/test_web_mapview.py`.
- Changed: `src/fights/ui/mapview.py` (the widget over a `MapState`, the rest re-exported), `src/fights/ui/editor/maps.py`
  (`FittedMap`'s drag through the state), `src/fights/ui/fight/map.py` (`describe_cell()` delegating),
  `src/fights/present/kit.py`, `events.py`, `behave.py`, `src/fights/present/render.py` (the map and the tooltip),
  `src/fights/ui/presenter_host.py` (the `Map` component), `src/fights/web/host.py` (`play`, the animation's clock),
  `src/fights/web/replay.py`, `web/client/` (the canvas's cell patches, one-character overview cells, `play`, the
  mouse's modifiers) and the committed bundle, `tests/present.py`, `tests/bench_ui.py`, `tests/test_layout.py`.
- Docs: `docs/manual/command-line.md` (`fights-web`: the viewer's map keys; `uv run python docs/manual/generate.py`),
  `docs/dev/web.md` (the map region, `play`, the animation's clock, what bit), `docs/dev/presenters.md` (the `Map`
  component and `MapState`), `docs/dev/ui.md` (where the map's logic lives now), the roadmap's wave 3 row.
