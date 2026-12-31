## 1. The record and the wire

- [ ] 1.1 `falls.py`: `share` in `fell` when thrown, on a death and in `after`; rewritten alone when one lying awake goes `down` or `unconscious` on a later turn; the module's docstring
- [ ] 1.2 `layers.py`, `kit.py`: `twitches` (`twitches_of()`), held back with `falls` while a motion plays, and in the `rest` of a `play`; the share by `force` for a save without one
- [ ] 1.3 Tests for "A fall is recorded" and "Twitches sent with the map" (`tests/test_falls.py` and the layers' own); the AI's frozen snapshots don't change

## 2. The movements and the spine

- [ ] 2.1 `spine.ts` from `prototype/spine.ts.txt`: the three nodes, the shoulders, the thighs with their garments, the hem; nets with rows and columns of their own in `garments.ts` and `bodies.ts`, the torso on one of 12 x 6
- [ ] 2.2 `twitch.ts` from `prototype/twitch.ts.txt` with the numbers in `design.md`: the `Mover`, offsets handed over, a change of state, the room, the parts lost
- [ ] 2.3 Vitest for "The spine", "The downed move" and "The last twitches of the dead" (`prototype/check.ts.txt` has the measures; few seeds, short times: the whole file in seconds)

## 3. The scene

- [ ] 3.1 `bodies.ts`: a `Body` draws the fall's curve as it falls and a due movement at rest, `still` and `limp` unchanged; stains and rips on the bent torso
- [ ] 3.2 `scene.ts`, `cards.ts`, `protocol.ts`, `Map.svelte`: `twitches` read; one redraw a frame, only on a level drawn; nothing rendered between movements; the offsets kept over new stains, a kill and a rebuild of the card; `data-twitches` (`key,pictures` of each)
- [ ] 3.3 `drag.ts` and `scene.ts` (`lying3d()`): a body is taken as it is drawn, its joints, its garments and its blood; one that was taken moves no more by itself
- [ ] 3.4 Vitest for "The ragdoll in 3D", "What the movements cost" and "Taken as it lies"; a browser test only where the scene's harness can't; rebuild the bundle
- [ ] 3.5 Look at it in a real fight with the shipped portraits: a knockdown, an unconscious fighter for a minute, a light and a heavy kill, one downed then killed, a skirt, a coat, a body beside a wall, one dismembered, one dragged after twitching

## 4. Docs

- [ ] 4.1 The manual's `map.md` (who twitches, who stirs, who lies still, and that it is only to look at); `docs/dev/engine.md` (`share`), `docs/dev/web.md` (a layer over the fall, beside the entry, `still`, what a reload loses, `data-twitches`); a screenshot only if one shows a body
- [ ] 4.2 `uv run ruff format . && uv run ruff check --fix .`, `npm test` in `web/client/`, `uv run python tests/select.py --touched --run`
