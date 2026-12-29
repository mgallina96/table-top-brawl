## Why

A body can be dragged, lifted and thrown over the 3D map (the change `drag-the-fallen`), but it moves as if dry: pulled out of its own pool it leaves the
floor clean. The user wants it to smear.

## What Changes

- **Smears:** a bloody body dragged over the floor leaves a trail as wide as what touches it. The blood is its own (its stains, its stumps) and
  what it picks up from any blood it crosses, in that blood's colour.
- **Pools are used up:** what a body picks up is gone from the pool. It is wiped thin where the body passes, pushed along when the body can take no more, and only a stain is left.
- **It runs out:** the trail starts thick, breaks into streaks and ends after about four cells, until the body crosses blood again. A stump has more to give.
- **Drips:** held in the air, it drips on what is under it, slower and slower.
- **Prints:** landing, it leaves a print, bigger the harder it hits, with drops round a hard one.
- **Furniture and walls too:** trails and prints on the tops it slides over or lies on, prints and streaks on the sides it hits, running down the tall ones.
- **The same in both views:** the flat map and the tactical view show the same smears and the same wiped pools in the same places, in their own characters. Only the walls'
  sides are the 3D view's alone.
- **It only shows,** with `gore` on: like the places of the moved bodies it is the page's, and goes when the page is loaded again or the death is
  undone.

Not in this change: blood picked up showing on the body itself, fighters who walk through a smear tracking it, smears in the save, any rule.

## Capabilities

### New Capabilities
- `map-3d-smears`: what a dragged body has to leave, where and how it leaves it, how it is drawn, how long it stays.

### Modified Capabilities
- `web-map-3d`: the floor's one stain takes the smears and the wiped pools in, and so does the flat map; a top can carry them.
- `map-3d-drag`: a pool no longer stays whole under a dragged body.

## Impact

- Needs `drag-the-fallen`, merged; archive that one first.
- Client: new `map3d/smears.ts`; `map3d/drag.ts` (what touches what), `onepool.ts`, `ground.ts`, `map3d/level.ts`, `map3d/stains.ts`, `map3d/scene.ts`,
  `Map.svelte`, the bundle.
- The manual's `map.md` and `settings.md`; `docs/dev/web.md`.
- No engine change, no save change, no wire change, no new setting, no new dependency.
