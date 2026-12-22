## Why

After `map-view-client`, looking around the map no longer waits for the server. Switching what is on screen still does:
the 3D view, the level shown, the side overlay, the panes (`m`, `M`, `N`) and the focus go to the server, which lays the
screen out again and sends it. Hiding a pane or going back to the actions replaces the whole middle of the screen: 94 KB
on the flat map and 179 KB in 3D on the warehouse, after 88 ms and 149 ms of work. None of it touches the fight.

## What Changes

- **The browser lays the fight screen out** and holds what is shown: the map shown, wide or big, the log shown, on the
  whole screen or hidden. The panes stay in the page and are shown or hidden there. `fight_layout()` moves from Python
  to the client, for the fight and the replay viewer.
- **The browser moves the focus** for the panel keys, Esc and a click, at once, and tells the server, which keeps
  deciding what a key means.
- **The node holds what both map views need**, so `3` switches with no answer to wait for.
- **The node holds every level of a map**, so `<`, `>` and `[` / `]` onto another level show it at once.
- **`S` is the browser's.** The server only says when a target is being picked, which shows the overlay by itself.
- **The server is told what it must remember**: `map_3d` and `hide_log`, written to `settings.json` as today.
- The word that the side overlay is on moves from the screen's sub-title to the map's border, with the zoom.

Keys, sizes, titles and remembered settings stay as they are.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `web-client`: the focus and the layout in the browser; settings sent to the host.
- `web-mapview`: the map's levels held by the client.
- `web-map-3d`: the view switch.
- `side-overlay`: the key and the wire.
- `fight-screen`: a pane's switch never waits; the levels.
- `web-replay`: laid out by the client's layout.

## Impact

- Needs `map-view-client` merged first: the level and the 3D switch rest on the client holding the view.
- Python: `present/fight/layout.py` goes; `logic.py`, `board.py`, `screen.py` lose the pane states, `view3d`, `side_overlay` and
  the level shown; `present/map/state.py` loses its level; `web/host.py` (`focus`, `setting`), `web/tree.py`, `web/replay.py`.
- Client: `layout.ts` and `screen.ts`, `App.svelte`, `kit/Map.svelte`, `Map3D.svelte`.
- Tests: the layout's and the pane keys' move to vitest (`tests/test_fight.py::TestLayout`, `test_panel_keys.py`).
- A map with levels sends each of them: its first view grows with their number. The bare floor and the standing cells are
  sent on the flat map too.
