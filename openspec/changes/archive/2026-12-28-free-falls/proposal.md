## Why

A body killed standing in 3D is thrown about a cell by a heavy blow, and the card is dragged back by exactly as much, so that
its middle ends on its cell: the fall looks like a rubber band. It also ignores a blow from above or below, which only
throws it left or right. The user asked for a body that falls the way the blow sends it, tuned it on a moving prototype
(`prototype/dismemberment.html`: open it in a browser, Overkill at 0; "Falls: as today" compares) and approved its look.

## What Changes

- **No slide back:** the foot stays where it stood, and the body lies where the blow threw it, about a cell away for a
  heavy one.
- **The blow's whole way:** struck from above, below or a corner, a standing body also goes down or up the map.
- **Walls stop it:** a body no longer kept on its cell could end inside a wall, so a death records how much room
  there was on each side, and the body stops there or slumps against it.

Not in this change: bodies killed while lying (they never slid back), knockdowns, parts coming off (`dismemberment`, built on this),
any rule. The body still counts on the cell it died on, and a click on it is still a click on that cell.

## Capabilities

### New Capabilities

### Modified Capabilities
- `map-3d-ragdoll`: what a death records and sends, the fall from standing, where the body ends.

## Impact

- Engine: `falls.py` (`room` in `fell`).
- Presenters: `layers.py` (`falls_of()`).
- Client: `ragdoll.ts`, `bodies.ts`, `scene.ts`, the bundle.
- The manual's `map.md`, `docs/dev/engine.md`, `docs/dev/web.md`.
