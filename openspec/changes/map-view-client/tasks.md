Read `design.md` first, then `docs/dev/web.md`'s "The map (web-mapview)" and "The 3D view (web-map-3d)" and
`docs/dev/ui.md`'s map section. Tests that press `3` or `N` point the data root at `tmp_path`. No test asserts
wall-clock time: "at once" is tested with a server that doesn't answer. A scenario of the deltas not named below is
unchanged and has its test already: keep it green, adapted to cells in place of text places.

## 1. Draw on change (`present/fight/board.py`, `web/tree.py`)

- [ ] 1.1 Give the board one named tuple of everything `map_text()` and the layers read (design, decision 8), and return
      the kept text, floor and layers while it is equal; frames stay kept per motion
- [ ] 1.2 Build a presenter's `view()` once a message in `Session.frame()` and `motion_messages()`; keep `map_cells()` by
      the `Text` it was cut from
- [ ] 1.3 The same for the replay viewer, the placement screen and the editor's maps where their drawing shows up in a
      profile
- [ ] 1.4 Tests (`tests/test_map_draw.py`): "A step in the action list", "Drawn once" (`map_text()` counted), "Never
      stale" (a scripted fight, each key's sent map beside a fresh drawing)

## 2. The whole level on the wire

- [ ] 2.1 `present/kit.py` `Map`: `origin`, `shade`, `home`, `actor`, `jumps`, `cursor`, `cursor_look`, `look`,
      `elsewhere`, `map_id`, `view_keys`, `tip`, `calls` in both views; `web/tree.py` sends them
- [ ] 2.2 `board.py`, `web/replay.py`, `present/map/view.py`, `web/iconlab.py`, `screens.py` (placement), the editor's
      `mapform.py`, `mappick.py`, `scnform.py`, `wdform.py`: draw `level_window()` always, no padding, no rulers, no
      cursor, no callouts in the text
- [ ] 2.3 `MapState.look(cell, kind)` in place of `centre_on()` and `reveal()`: `turn` and `follow` at a turn's start, `show`
      for a destination and a placed fighter
- [ ] 2.4 Tests: "The whole level" (`tests/test_kit_maps.py`), "A turn appends", "An undo sends it whole" (extend
      `tests/test_web_mapview.py`), the `look` a user's and an AI's turn send (`tests/test_viewport.py`)

## 3. The client's view (`web/client/src/view.ts`)

- [ ] 3.1 `MapView`: the strict and the loose window, `pan`, `page`, `drag`, `zoomStep`, `fit` and back, `recentre`,
      `jump`, `step`, `look`, `resize`; ported from `Viewport` and `MapState` with their numbers (`MARGIN`, `PAN`, `ZOOMS`)
- [ ] 3.2 Views kept by map id outside the components; afresh on a new `map_id`
- [ ] 3.3 Tests (`web/client/test/view.test.ts`), with the cases of `tests/test_viewport.py` and `test_map_state.py` that
      move here: "The pane replaced", "An AI turn while looking elsewhere", "Applied once", "The cursor skips what isn't
      shaded", "Fit and back", "Zoom to fit", "A fixed zoom isn't stepped", "The map's edge", "The cursor scrolls the
      window", "Panning stops at the map's edge", "A small map is shown whole", "A user turn recentres", "Following
during AI turns", "A fitted window", "Zoomed in", "Looking elsewhere during AI turns", "A big map", "Click with an
      offset"

## 4. Drawing through the view

- [ ] 4.1 `kit/Map.svelte`: every layer (text, ground, light, fog, fire, effects, paths, figures) drawn through the view's
      window, zoom and offset; a pan moves the canvases and draws only the cells coming in
- [ ] 4.2 `zoom.ts`'s glide from the view's own layouts; `DragPan`'s queue, the slide and `win` / `reach` go
- [ ] 4.3 `Map3D.svelte`, `scene.ts`: the camera's goal, `tactical` and `flat` from the view; a drag through
      `groundAt()` as now, with no pans sent
- [ ] 4.4 The rulers, the off-screen line, the border's zoom and "off screen (c)" words, the flat map's callouts inside
      the view
- [ ] 4.5 Tests (vitest): "Panned onto them", "Two enemies to the west", "Reading a cell", "At the view's edge", "The
      tactical view's place", "The corners line up", "A smooth zoom", "Zoom keys"
- [ ] 4.6 Tests (`web`): "A pan with a server that doesn't answer", "A pan during a turn", "Looking around", "The same room at every zoom",
      "Drag to pan", "A drag holds the floor", "The camera after a pan", "Past the map's edge", "Every zoom step", "No GPU"

## 5. Keys, cursor and hover

- [ ] 5.1 App.svelte: a focused map's `view_keys` answered by its view before the key is sent, ctrl+plus / minus by the
      screen's one map; a pan or a zoom doesn't settle the motions; the `map_key` message
- [ ] 5.2 The cursor drawn from `shade` and `cursor_look` on the overlay canvas and the 3D floor; the `cursor` message, one a
      display frame, always before the next key or press
- [ ] 5.3 The hovered cell's outline; the mouse sent as cells; `tip` shown only on its own cell
- [ ] 5.4 Host: `cursor`, `map_key`, cells in `map_mouse()`; `pan`, `zoom`, `no3d` and `ack` go
- [ ] 5.5 Tests on the harness: "Picking a cell", "One level", "Up a level", "The cursor told", "A click through the
      window", "Hovering a cell", "Hovering a fighter", "Esc on the map", "The placer's z and v"
- [ ] 5.6 Tests (`web`): "The cursor doesn't wait", "Enter picks what the user saw", "A late tooltip", "A key before the
      focus", "The wheel does nothing", "One cell moved", "The whole map" (replay), "A key mid-way", "A click on a cell" and
      "A click off the window" (3D)

## 6. What goes

- [ ] 6.1 `MapState`: `window`, `pad`, `ruler`, `frame`, `room`, `scene`, `zoom`, `fitted`, `follow`, `ov_*`, `jumped`,
      `cell_at()`; `board.fit_window()`; `overview_text()` and `offscreen()`; `MapZoomed`; the tileset's `overview` and `braille`
      accepted and unread, their fields out of the tileset form
- [ ] 6.2 `z` / `v` bound to `map.fit` ("The whole map"); the editor's placer opening fitted when its map doesn't fit
- [ ] 6.3 `schemas/generate.py`; the harnesses' window helpers (`tests/fight_harness.py`, `editor_views.py`, `present.py`)

## 7. Docs and finish

- [ ] 7.1 `docs/dev/web.md`: who owns what, the order of messages, `look`, the draw key and how to add to it; the slide's,
      the acks' and `cam`'s notes go. `docs/dev/ui.md`: the map package without its window. `docs/dev/presenters.md`:
      `MapState` for a presenter's author
- [ ] 7.2 Manual: `map.md` (moving around while a turn plays), `editor.md`, `command-line.md` (the viewer's `z` and zoom),
      then `docs/manual/generate.py`
- [ ] 7.3 Screenshots: `tileset-editor`, `map-painter`, `scenario-placer`, `editor-world`, `fight`, `levels`, `map-3d`
- [ ] 7.4 `npm test`, `npm run build`, `uv run ruff check .`, `uv run python tests/select.py --run`
- [ ] 7.5 Measure as in the proposal (a cursor step, a pan, a hover, a step in the action list on the warehouse, flat and
      3D) and put the figures in the PR
