## 1. The solver

- [ ] 1.1 `web/client/src/map3d/drag.ts` from `prototype/sim.ts.txt`: the approved numbers as constants (the table in `design.md`), typed, without the checks' `skip`; what stands from a level's `solids`, open air, stairs and edge
- [ ] 1.2 Bodies that lost parts and the pieces themselves, `half` included, as the same solver with fewer points
- [ ] 1.3 Vitest for "The hand", "How a dragged body moves" and "What stands in the way", from `prototype/check.ts.txt` and `seen.ts.txt`; `prototype/drags.json` goes to `web/client/test/` with the portraits' parts it needs as fixtures of its own (never read from `data/`). Fewer seeds than the prototype's if the file takes over 20 s, never fewer parts

## 2. The picture

- [ ] 2.1 The drawing from `prototype/draw.ts.txt`, sharing `bodies.ts`'s pieces, inks, rim and shadows; the soil and the raw ends on their places
- [ ] 2.2 `scene.ts`: a taken body's mesh on its bent net, its shadow, light, fog and border; stepped only while awake; dropped with its `falls` entry
- [ ] 2.3 Vitest for "A dragged body is drawn"

## 3. The mode

- [ ] 3.1 `present/fight/keys.py`: `g` in the Map group, answered in the browser; `screen.ts` and `App.svelte`: the state, the notices, Esc, off with the view or the map
- [ ] 3.2 `web/client/src/map3d/hand.ts`, `Map3D.svelte`, `Map.svelte`: the press, the drag, Shift, the release, the pointer's shapes, the border's "grab"; no press or release sent; the places kept outside the scene
- [ ] 3.3 A test hook on the 3D canvas's dataset: `dragged` (`key:x,y,z,held|moving|rest` of each moved body or piece)
- [ ] 3.4 Vitest for "The grab mode" and the keyboard's scenario; browser tests (`web`, waiting on `dataset.dragged`) for "What can be taken", "Where a moved body is", the click in the mode and the turn meanwhile; rebuild the bundle

## 4. Look at it

- [ ] 4.1 In a real fight, beside `prototype/drag.html`: the same feel; a body in a coat; one missing a leg; an arm, a head and a half dragged by themselves; a map with levels; five bodies thrown one after another on the largest map, with no stutter

## 5. Docs

- [ ] 5.1 The manual: `map.md` (the mode, the gestures, that the body still counts on its cell), `fight-screen.md` (the key), `uv run python docs/manual/generate.py` for `keys.md`; no screenshot changes, the mode is off in all of them
- [ ] 5.2 `docs/dev/web.md`: why a second solver, what must be remembered and not worked out afresh (the twitching), the approved numbers not to be tuned without looking, the `dragged` hook
- [ ] 5.3 `uv run ruff format . && uv run ruff check --fix .`, `npm test` in `web/client/`, `uv run python tests/select.py --touched --run`
