## 1. Server

- [x] 1.1 Build the turn's fire effects from the outcome's `AreaStruck` events whose action is fiery (`marks.fiery()` on the state before the turn and the command's action):
  - origin, cells and aim in the map node's cell grid, with cells one round the window kept;
  - `at` at the end of the move before the action.
  Only for a layers session.
- [x] 1.2 In `build_animation()` (`src/fights/present/map/draw.py`), or where the board builds `motion_frames()`, hold the last frame `FIRE_MS` (900 ms) after a fiery area. Decide whether the hold also applies without layers, and record the choice in the design.
- [x] 1.3 `src/fights/web/host.py`: send the effects with the `play` (`PlayMessage.effects`). The motion's end, and the held-back `ground`, come after the hold.
- [x] 1.4 Tests in `tests/test_web_mapview.py` / `tests/test_web_fight.py`, one per server scenario:
  - The dragon breathes (use a fixture dragon or a `make_char` creature with a cone action that gives `burning`)
  - A firebomb's burst
  - Not fiery, no flames
  - An old client

## 2. Client

- [x] 2.1 `web/client/src/protocol.ts`: `PlayMessage.effects`. `player.ts` starts each effect at its `at` from the first frame's paint, and drops it when a key ends the motion.
- [x] 2.2 New `web/client/src/fire.ts`:
  - per-cell start delays proportional to the distance from the origin;
  - flare and die-down of about 450 ms a cell;
  - tongues along `aim - origin` for a cone or a line, outward for a burst;
  - additive blobs from a cached sprite, clipped to the effect's cells (feathered at most a quarter of a cell);
  - seeded from the effect;
  - lighting the fog over it;
  - the canvas cleared at the end.
- [x] 2.3 An effects canvas in `web/client/src/kit/Map.svelte`: over the map, under the fog, `pointer-events: none`, sized and zoomed with the map canvas.
- [x] 2.4 `web/client/src/ground.ts`: the scorch of a run sharing an origin is drawn as one stain over the run's own cells, darker toward the origin, streaks pointing away, feathered at most a quarter of a cell. A `scorch` with no origin keeps the small burst.
- [x] 2.5 Client tests (Vitest, real canvas through `@napi-rs/canvas`):
  - The fire spreads from the mouth
  - Not behind the wall
  - A cone's scorch is a wedge
  Also: the canvas is clear after the effect.
- [x] 2.6 Run `npm install`, `npm test` and `npm run build` in `web/client/`; the bundle is committed.

## 3. Docs and wrap-up

- [x] 3.1 `docs/dev/web.md`: the effects on `play`, the effects canvas's place between the map and the fog, and why the flames are clipped to the area's cells.
- [x] 3.2 Look at a Dragon's breath and a firebomb in Chromium, and save before and after screenshots of the scorch, plus a frame mid-flame.
- [x] 3.3 Run `uv run ruff format . && uv run ruff check --fix .`, then `env -u NO_COLOR uv run python tests/select.py --run -n 8` (within the five-minute budget).
