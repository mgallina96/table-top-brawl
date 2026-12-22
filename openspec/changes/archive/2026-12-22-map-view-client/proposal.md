## Why

Panning, zooming, hovering and moving the cursor are display only, yet each one waits for the server, a leftover of the
terminal, where Python drew every character. On the 50×50 warehouse the server takes, before the network and the
paint, 115 ms for a pan or a cursor step in 3D (42-45 ms on the flat map) and 65 ms (26 ms) for a hover; a smooth frame
has 16 ms. The recent fixes (numbered pans, the slide, the zoom's glide) hide the wait and cost code that exists only to
keep two copies of the window in step.

Most of that time is spent drawing the whole map as text, twice a key, to find the one or two cells that changed. Keys
that do need the server (a step in the action list: 79 ms flat, 119 ms in 3D) pay it too.

## What Changes

- **The browser owns the window**: pan, page, drag, zoom, fit, recentre, previous / next fighter and following are
  worked out and drawn there, with no message to the server. The host sends the whole level shown, flat or 3D, and only
  asks for a look at a cell (a turn starts, a destination out of view), which the browser follows or not.
- **The browser draws the cursor and the hovered cell at once.** It tells the server where the cursor is without waiting;
  what depends on it (the words in the pane's border, a drop's cost, the ghost being placed) follows when it arrives.
- **The host draws a map only when what it draws changed**, and once: a key that doesn't change the map redraws nothing.
- **What depends on the window moves with it**: the rulers, the line of fighters off screen, the zoom and "off screen"
  words in the pane's border, the flat map's callouts kept inside the view.
- **BREAKING (keys)**: the overview (one character a cell) goes, everywhere: it was the terminal's way of seeing a big
  map whole. Its key (`z` in the replay viewer, the map painter and the cell picker; `v` on the placers) zooms the map to
  fit instead, and back.
- The replay viewer's and the editor's maps get the same zoom as the fight's, since they share the code.
- Removed: the pan messages with their numbers, answers and slide (`n`, `ack`, `reach`, `win`), `cam`, `tactical`,
  `flat`, `no3d`, and `MapState`'s window, zoom, following and overview.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `web-mapview`: who answers the map's keys and mouse, zoom, what the host sends, when it draws.
- `web-map-3d`: the camera's window, the mouse, the fallback, the handoff and the transition's input.
- `fight-screen`: the map's window, following, the off-screen line.
- `web-replay`: the viewer's map keys.
- `ui-presenters`: Esc and the owner's keys without the overview.
- `web-client`: the mouse on a map is sent as a cell; a map's size stays in the browser.
- `editor`, `web-editor`: the placers open zoomed to fit; the tileset form drops the overview's fields.
- `grid-movement`: the overview is no longer among the places that show a hidden cell as floor.

## Impact

- Python: `src/fights/present/map/` (`state.py` loses most of its view half, `view.py`, `draw.py`'s overview and
  off-screen text), `present/kit.py` (`Map`), `present/behave.py`, `present/fight/board.py`, `logic.py`, `screen.py`,
  `screens.py`, the editor's `mapform.py`, `mappick.py`, `scnform.py`, `wdform.py`, `web/host.py`, `web/tree.py`,
  `web/replay.py`, `web/iconlab.py`.
- Client: a new view module, `kit/Map.svelte`, `Map3D.svelte`, `map3d/scene.ts`, `zoom.ts`; the drag's pan queue goes.
- Tests about the window move from the presenter harness to vitest (`tests/test_viewport.py`, `test_map_state.py`,
  `test_kit_maps.py` and others).
- A first view of a big map grows: the warehouse's cells go from about 46 KB (the window) to about 90 KB (all 50×50),
  once. A flat pan goes from 40-50 KB to nothing.
- The world screen's map is text of its own, not a `kit.Map`: untouched.
- `display-switches-client` builds on this change.
