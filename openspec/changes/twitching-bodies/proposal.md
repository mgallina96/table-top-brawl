## Why

Since fighters downed alive go limp in 3D as the killed do, the two end in the same frozen pose: beside the name tag nothing
tells an unconscious fighter from a dead one. The user asked for twitching, tuned it on a moving prototype
(`prototype/twitch.html`: open it in a browser) and approved its look and its numbers.

## What Changes

- **The unconscious twitch**, the prone who are awake stir slowly, and the dead twitch for a few seconds after the kill, weaker
  and rarer, then never move again: stillness is what says dead.
- **The damage sets the strength**: the bend of every movement, and how long the dead go on, grow with the share of the max HP
  lost to the blow that caused the state.
- **The pose changes**: each movement starts where the one before left the limb and ends somewhere else.
- **A spine**: the trunk, one stiff piece until now, bends at three nodes and its shoulders shift; the fall leaves a slight curve in it.
- **Killed or dragged from there**: both go on from the pose the body has come to.

Not in this change: any rule or AI decision; the fall's own solver, whose approved end poses don't change; the flat map; fighters
whose portrait has no parts; drift kept over a page reload for the living.

## Capabilities

### New Capabilities

### Modified Capabilities
- `map-3d-ragdoll`: what a fall records and sends (the damage, the state), the spine, the movements of a body at rest.
- `map-3d-drag`: a body is taken in the pose its movements left it in.

## Impact

- Engine: `falls.py` (`share` in `fell`).
- Presenters: `layers.py` and `kit.py` (`twitches` on the map node).
- Client: new `twitch.ts` and `spine.ts` in `web/client/src/map3d/`; `bodies.ts`, `scene.ts`, `drag.ts`, `cards.ts`, `protocol.ts`, `Map.svelte`; the bundle.
- The manual's `map.md`; `docs/dev/engine.md`, `docs/dev/web.md`.
