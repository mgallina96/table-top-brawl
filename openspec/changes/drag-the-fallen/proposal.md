## Why

The bodies on the 3D map go limp when they die, and then nothing can touch them. The user wants to pick them up: drag them
over the floor, lift them, swing them, drop them over a counter. The feel was tuned on a moving prototype
(`prototype/drag.html`: open it in a browser) until the user approved it, numbers included.

## What Changes

- **A grab mode:** `g` on the fight screen turns it on and off over the 3D map; Esc leaves it. While it is on the left button
  takes bodies and never plays the fight.
- **Two gestures:** a drag slides a body over the floor by the part taken; with Shift held it is lifted and dangles. Letting go
  drops it, or throws it if it was moving.
- **A body with weight:** it swings, bends at the waist, falls over furniture and rests on it, draped or on top, and never goes
  into a wall. Its garments go with it.
- **What a kill took off** is taken and dragged the same way, each piece by itself.
- **It only shows:** the body still counts on the cell it died on. The host is told nothing; the places last until the page is
  loaded again or the death is undone.

Not in this change: blood smeared by a dragged body, places kept in the save, dropping a body through open air or carrying it to
another level, living fighters, bodies whose portrait has no parts, any rule.

## Capabilities

### New Capabilities
- `map-3d-drag`: the grab mode, the two gestures, how a held or dropped body moves, how it is drawn, how long it stays.

### Modified Capabilities
- `keyboard`: `g` among the fight screen's map keys, and Esc leaving the mode first.
- `web-map-3d`: the left button in 3D while the mode is on.
- `map-3d-ragdoll`: a body at rest stays as the fall left it until it is taken.

## Impact

- Client: new `map3d/drag.ts` (the solver) and `map3d/hand.ts` (the mode's mouse); `bodies.ts`, `scene.ts`, `Map3D.svelte`, `Map.svelte`,
  `screen.ts`, `App.svelte`, the bundle.
- Presenters: `present/fight/keys.py` (the key, answered in the browser).
- The manual's `map.md`, `fight-screen.md` and the generated `keys.md`; `docs/dev/web.md`.
- No engine change, no save change, no new dependency.
