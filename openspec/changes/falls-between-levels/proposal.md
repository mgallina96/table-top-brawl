## Why

A fighter who goes over an edge in 3D drops to the level below as a stiff card, in 0.15 s, and goes limp only once there: the most dramatic
fall of the game is the one with no ragdoll in it.

## What Changes

- **Limp from the edge:** a fighter who falls through open air and ends the turn lying (prone, out or dead) goes limp at the edge, tumbles
  down and lands on the cell the rules chose. Several levels are one fall.
- **On their feet, as now:** one who passes the AGI check stays a card and lands standing.
- **Their own jumps too:** one who jumps down and ends prone falls the same way; today they tip over like one lying down with care.
- **Only real falls:** a body knocked down near an edge still stops there. Nothing but a fall in the rules takes a body down a level.
- **The way of the blow:** the push recorded for one who fell compares cells of two levels, which makes its row meaningless. It now
  comes from the edge they went over.

Not in this change: the grab mode, where open air still stops a dragged body (a change of its own, after this one); any rule, die, damage or
landing cell; the tactical view.

## Capabilities

### New Capabilities

### Modified Capabilities
- `map-3d-ragdoll`: what a fall between levels records and sends, and how it looks.
- `web-map-3d`: who falls as a card between levels, and who limp.

## Impact

- Engine: `falls.py` (`drop` in `fell`), `session.py` (the turn's falls handed to it).
- Presenters: `layers.py` (`falls_of()`).
- Client: `ragdoll.ts`, `bodies.ts`, `bleeding.ts`, `moves.ts`, `scene.ts`, `Map.svelte`, the bundle.
- The manual's `map.md`, `docs/dev/engine.md`, `docs/dev/web.md`.
- Saves: a fight from before has no `drop`, and its bodies lie as they did.
