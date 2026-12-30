## 1. The rules' record

- [x] 1.1 Check that `real-backs` is merged and archived; read "What changed in practice" in its design if it has one
- [x] 1.2 `engine/rips.py`: a rip, its seed, its part from the aim or by chance, growing the last one, the cap; called in `resolve.py` where `SOIL.soil()` is; `rest.slept()` mends; `state.py`'s copy; `at` dropped when a status is carried to another fight
- [x] 1.3 `settings.py`: `tearing` and `shoes_slip`; `layers.py`, `kit.py`: the rips on the `living` and `lying` entries, the settings in the map's fields, in the fight and in the replay
- [x] 1.4 Tests for "Hits leave rips", "Where a hit tears", "How long tears last" and "The settings"; the frozen AI snapshots unchanged

## 2. The layers

- [x] 2.1 `portraits.py`: `layers`, `shoes`, 62 colours, read, checked and sent; `cards.ts`'s `digitOf` for them; the same in `schemas/generate.py` (rerun it: real-backs forgot, and only the shipped portraits showed it)
- [x] 2.2 `portraitparts.py`, `portraiter.py`: `--layer`, the hints, what each garment covers, the pose's joints, from `prototype/layers.py.txt`
- [x] 2.3 Tests for "Portrait files" and "Layers from more pictures", on drawn figures

## 3. The tears

- [x] 3.1 `map3d/tears.ts` from `prototype/tears.ts.txt`: the table of `design.md` as constants, the holes, the edges, the marks
- [x] 3.2 The body: `bodies.ts` and `dragpicture.ts` with the torn pieces, holes in what hangs, what a skirt hides of the legs shown through them
- [x] 3.3 The card: `cards.ts`, the pose brought to the T-pose; the border, the rim and the click as they were
- [x] 3.4 Vitest for "What a rip tears", "What shows through" and "The same tears everywhere"

## 4. The shoes

- [x] 4.1 `map3d/shoes.ts` from `prototype/shoes.ts.txt`: knocked off by a hit, on the living and the dead; the flight, the bounce, the rest; loosened in the hand (`hand.ts`)
- [x] 4.2 Vitest for "Shoes come off" and "A loose shoe"
- [x] 4.3 Test hooks on the 3D canvas's dataset: `torn` (each key and the share of each garment that is gone) and `shoes` (each loose one's place); a browser test (`web`, waiting on them) of a hit that tears a card, the death after it, the undo; rebuild the bundle

## 5. The fighters

- [ ] 5.1 Import Daisy Murray (2 layers) and Marie-Claire Girardot (3) from `image_sets/`, L2 and L3 as they are, previews shown to the user first; the pictures themselves aren't committed

## 6. Look at it

- [x] 6.1 In a real fight, beside `prototype/turnover.html`: every kind of damage on both, light and heavy, the face, a dress over a leg, both turned over, a shoe knocked off alive and one shaken off dead, a hit on the bare foot; soaked and clean; `gore` off; `tearing` at 0, 2 and 3; the cost of a hit with twelve fighters

## 7. Docs

- [ ] 7.1 (all but the screenshot, which needs 5.1's portraits) The manual: `map.md` (torn clothes, shoes), `settings.md` (the two settings), `command-line.md` (`--layer`, its hints, how to export a set of pictures), with a screenshot of a torn fighter as a new recipe of `docs/manual/screenshots.py`; `uv run python docs/manual/generate.py`
- [x] 7.2 `docs/dev/engine.md`: why the rips are a list and where the seeds come from; `docs/dev/web.md`: every place a pixel of the T-pose, the order of a hit's places, the shoe's line and who is under it, the approved numbers, the hooks
- [x] 7.3 `uv run ruff format . && uv run ruff check --fix .`, `npm test` in `web/client/`, `uv run python tests/select.py --touched --run`
