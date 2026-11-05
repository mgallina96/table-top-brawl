## Why

On the map, a fighter on the ground is told apart only by a dimmed label, and a body by a grey, struck-through one.
The browser draws every cell itself on a canvas, so it can do better: a fighter who goes down tips over onto their
side, and gets back up when they stand. It's a display touch only, like the ground marks (`web-ground-layers`).

## What Changes

- In a `layers` web session (the browser client), a detail-view `Map` node carries `lying`: the label cells of the
  fighters lying down (prone, down, unconscious, asleep, and the dead on their `died_at` cell), each with a stable key
  for the fighter and the side they fall to.
- A fighter falls away from whoever put them down (the actor of the turn that laid them, left or right of them on the
  map); with no one to fall away from (a fall, waking from nothing, a fight resumed) they fall to the default side,
  to the right (clockwise).
- The client draws a lying fighter's label turned 90° about its cell's centre, toward their side. When a fighter
  starts lying while the map shows, the label tips over (about 0.3 s, eased, with a small settle); when they stand
  up, it turns back upright. A fighter already lying when the map is first drawn, scrolled back into view, or shown
  on another level is drawn lying, without the animation.
- Big fighters (large, huge) turn the label on their top-left cell the same way; their footprint's other cells don't
  change.
- The terminal, and a web session without `layers`, are unchanged (the dimmed label, the grey body).

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `web-mapview`: the ground layers gain `lying`, and the client draws lying labels on their side, animated when a
  fighter goes down or gets up.

## Impact

- `src/fights/present/map/layers.py` (`ground_layers()`: `lying`), `src/fights/present/kit.py` (`kit.Map` field), the
  fight presenter and the replay viewer (the side a fighter falls to), `src/fights/web/tree.py` (the node field).
- `web/client/src/grid.ts` (a lying label drawn rotated), a small module for the angles on the client's clock, the
  `Map` node (`kit/Map.svelte`, `protocol.ts`), the committed bundle.
- Docs: `docs/dev/web.md`, `docs/manual/map.md` (the browser paragraph).
