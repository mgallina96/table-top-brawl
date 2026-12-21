## Why

The fight map has two views, and `3` swaps them in one frame: the slanted 3D scene, then the flat grid with its
rulers, at another scale, in another place. The eye loses every fighter at each swap. The flat map is worth keeping as
what it is good at, a top-down board for planning moves (the "tactical view"), and the way between the two should show
that they are the same place: the camera comes down onto the board and the board is there.

## What Changes

- **The flat map becomes the tactical view** in what the player reads: the notice on `3` ("3D view", "Tactical
  view"), the key's description ("3D / tactical view") and the manual. The setting keeps its name, `map_3d`; the code
  keeps calling the flat layers the flat map.
- **A transition, both ways.** Over 480 ms on the display's clock the camera tilts from its 38 degrees to straight
  down and pulls back while its field narrows (a dolly zoom), until every cell lies exactly where the tactical view
  draws it: the same pixel rectangle at the map's zoom, behind the same rulers and padding. Standing cells flatten onto
  the floor, cards fold down onto their cells, name tags and callouts fade, and the level beyond the window fades to
  the map's background. The last 100 ms hand over: the tactical view, already painted under the 3D canvas, shows
  through as that canvas fades, and only what differs (a fighter's card and their label, the rulers) changes. Going
  back to 3D plays the same backwards.
- **Interruptions.** Pressing `3` again mid-way reverses the transition from where it is. Any other key, a press or a
  wheel turn on the map, or a turn arriving to play, ends it at its destination at once, then does what it does
  there. The pointer's hover is not sent while it runs.
- **The host tells the client where the tactical view draws the window** (`tactical`: the window's first cell's place
  on the flat map's text, its rulers and padding counted) and which key switches views (`view_key`), so the client can
  aim the camera before the flat map is drawn, and can tell a reversing `3` from any other key.
- **No transition** where there is nothing to morph: without WebGL2 (the flat map, as before), entering or leaving the
  overview (`z`), and the view a fight opens in.
- The flat map stops idling for the whole transition toward the tactical view (it is painted, under the 3D canvas, from
  its start); toward 3D its look is kept as a still picture until the 3D view covers it.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `web-map-3d`: "The view switch" (the words, the transition instead of a hard switch, the overview's switch at once)
  and "The flat map idles in 3D" (painted during a transition toward the tactical view, a still picture toward 3D)
  are modified; new requirements: the transition and its timing, the handoff matching the tactical view to the pixel,
  the host's `tactical` and `view_key`, input during the transition, where it doesn't run.

## Impact

- Client (`web/client/`): a new `src/map3d/morph.ts` (the transition's clock and the camera's poses, no three.js), the
  scene's camera set from a pose (pitch, distance, its own projection), the solids', cards', fog's and labels' fold;
  `kit/Map.svelte` holds the last scene through a transition toward the tactical view, keeps a still picture of the flat
  map toward 3D, and passes the key's name to `settleMaps()` (`maps.ts`); `Map3D.svelte` (the canvas's fade and its
  pointer events). The committed bundle is built again.
- Python: `present/fight/board.py` (`tactical`, `view_key` in the 3D fields), `present/kit.py` and `web/tree.py` (the
  fields), `present/fight/logic.py` (the notice), `present/fight/keys.py` (the description). No change to the rules,
  the AI, the host's drawing of either view, or the settings.
- Docs: `docs/manual/map.md` (the tactical view, the transition), `docs/manual/settings.md` (`map_3d`'s words),
  `docs/manual/keys.md` (regenerated); `docs/dev/web.md` (the transition's shape, test hooks, pitfalls).
- Tests: `tests/test_map_3d.py` (host fields, notices), `web/client/test/morph.test.ts` (the poses), browser tests in
  `tests/test_web_map_3d.py`.
