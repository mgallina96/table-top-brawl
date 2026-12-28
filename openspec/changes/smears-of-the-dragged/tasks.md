## 1. What a body carries and touches

- [ ] 1.1 Check that `drag-the-fallen` is merged and read its `web/client/src/map3d/drag.ts`: let a step say what each point touches (floor, top or side, the cell, where from and to, how fast against it), with the drag's own results unchanged
- [ ] 1.2 `web/client/src/map3d/smears.ts` from `prototype/smears.ts.txt`: the loads (own, stumps, picked up), the wiping and pushing of pools, what spends them, the amounts of `design.md` as constants in one place
- [ ] 1.3 Vitest for "The blood a dragged body carries" and "Wiped pools"

## 2. Laying it

- [ ] 2.1 The raster of a level: smears along the way, streaks, prints, the drops' spots; by body, so one's can go
- [ ] 2.2 The drips: falling with the scene's drops (`spurts`), landing on the floor or a low top
- [ ] 2.3 Vitest for "Smears on the floor", "Drips from a lifted body" and "Prints where a body lands"

## 3. Drawing it

- [ ] 3.1 `onepool.ts`, `ground.ts`: the raster read beside the marks in the boxes that changed; in parts it must equal one from nothing, as `onepool.test.ts` asks already
- [ ] 3.2 `level.ts`: the tops, over the cell's drawing on the floor's canvas, inside the top's edges
- [ ] 3.3 `stains.ts`: prints and streaks on the sides, one growing stain a contact, with the splashes' runs
- [ ] 3.4 The flat map, the overview, the tactical view and the 3D view's tactical sheet: the same rasters through `mosaic.ts`, wiped pools included
- [ ] 3.5 Kept in `Map.svelte` with the moved bodies' places; gone with the `falls` entry, with the standing cell, and with the page
- [ ] 3.6 A test hook on the 3D canvas's dataset: `smears` (how many cells of the floor, tops and sides hold some)
- [ ] 3.7 Vitest for "Blood on what a body hits", "The same blood in every view", "How long the smears stay" and web-map-3d's two new scenarios; a browser test (`web`, waiting on `dataset.smears`) for the trail out of a pool, the tactical view and back, and the undo; rebuild the bundle

## 4. Look at it

- [ ] 4.1 In a real fight, beside `prototype/smears.html`: a body pulled out of its pool, one missing a leg, a coat, one lifted and swung, one thrown at a wall, one over a counter; a green and an oily one; on a light and a dark tileset; five trails across the largest map while dragging, with no stutter; the switch of view watched frame by frame, with nothing jumping (write down a frame's cost with and without)

## 5. Docs

- [ ] 5.1 The manual: `map.md` (its gore list and the grab mode's text), `settings.md` (what `gore` turns on)
- [ ] 5.2 `docs/dev/web.md`: the loads, why smears never load a body, laid along the way and not at the points, one state for both views, the `smears` hook
- [ ] 5.3 `uv run ruff format . && uv run ruff check --fix .`, `npm test` in `web/client/`, `uv run python tests/select.py --touched --run`
