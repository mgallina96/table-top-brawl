## 1. The record and the wire

- [x] 1.1 `session.py`, `falls.py`: the turn's `Fell` events handed to `recorded()`; `drop`, the side and the push from the edge cell, all keys for whoever lies after a fall; `stood` and `drop` in `after`; the module's docstring
- [x] 1.2 `layers.py`: `falls_of()` sends `drop` eighth and the `after`'s own `stood` and `drop`; entries with no drop unchanged
- [x] 1.3 Tests for each new scenario of "A fall is recorded" and "Falls sent with the map", on `two_level_loft.json` or a fixture; undo and replay give the same `drop`; the AI's frozen snapshots don't change

## 2. The fall

- [x] 2.1 A prototype page in the change's `prototype/`: a drop of one, two and four levels from standing and from lying, both sides, face up and down, with the air's numbers to hand; pictures of it for the user
- [x] 2.2 `ragdoll.ts`: the time in the air before the floor (no weight in the plane, limbs trailing, the turn to the side), then the fall with the landing's speed; its chances from a generator of their own; `FallEntry`'s eighth item
- [x] 2.3 `bodies.ts`, `bleeding.ts`: the drop in the fall's cache; the pieces fall along, the blood waits for the landing
- [x] 2.4 `moves.ts`, `scene.ts`, `Map.svelte`: the coming entries read from the `play`'s `rest`, the body started at the drop's frame, its height and its way across; light, ghost and silhouette by the level it is at; the card's slide kept for who stands or has no parts
- [x] 2.5 Vitest for the solver's scenarios of "A fall between levels" (held together, the same in any steps, killed near the edge, old poses unchanged)
- [x] 2.6 Browser tests (`web`) for the others and for "Limp from a ghost", waiting on `dataset.falls` and `dataset.places`; rebuild the bundle
- [x] 2.7 Look at it in real fights: shoved off the Mezzanine Bar's edge, down The Tower, a jump that ends prone, a landing beside a counter, a kill beside a hole that stays up; pictures in the PR (looked at; the pictures are in `.scratch/`, as nothing but a commit or an upload puts one in a PR)

## 3. Docs

- [x] 3.1 The manual's `map.md` (the fall on levels, the fallen in 3D); `docs/dev/engine.md` (`drop`, why relative and from the event), `docs/dev/web.md` (the air, the start at the drop's frame); no screenshot changes
- [x] 3.2 `uv run ruff format . && uv run ruff check --fix .`, `npm test` in `web/client/`, `uv run python tests/select.py --touched --run`
