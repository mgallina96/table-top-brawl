## 1. The portrait's back

- [x] 1.1 Check that `drag-the-fallen` and `smears-of-the-dragged` are merged; read "What changed in practice" in their designs
- [x] 1.2 `portraits.py`: `parts.back` (pieces, garments, hair) read, checked and sent; tests for "Portrait files" and "Portraits sent with the map" with a fixture portrait that has a back
- [x] 1.3 `portraitparts.py`, `portraiter.py`: `--t-pose-back` and the hints' `t_pose.back`, from `prototype/layers.py.txt` (mirror, fit piece by piece, the hair and what it hid); the palette from both pictures; the preview with the backs
- [x] 1.4 Tests for "The back from a second T-pose" and the changed scenarios of "The portrait importer", on drawn figures

## 2. The solver

- [x] 2.1 `drag.ts` from `prototype/rag.ts.txt`: the side, how it is held, the turn, the roll on the floor, never end on, the damping; the table in `design.md` as constants; nothing changed for a body with no back
- [x] 2.2 Vitest for "The two sides of a body", from `prototype/sim.tpl.txt` and `hold.tpl.txt`; the `drag*` tests as they are, unchanged, for portraits with no back; `DRAG_FULL=1` once

## 3. The picture

- [x] 3.1 `bodies.ts`, `dragpicture.ts` from `prototype/pic.ts.txt`: each side's ink, the order from behind, the hair, a coat's outside
- [x] 3.2 The stains and the raw ends on the back
- [x] 3.3 Vitest for "The back drawn" and the changed scenarios of "How a dragged body moves" and "A dragged body is drawn"

## 4. The key

- [x] 4.1 `App.svelte`, `screen.ts`, `hand.ts`: `f` turns over the body held, and opens the Fighters panel otherwise; the grab mode's notice as it is
- [x] 4.2 The `dragged` hook gets each body's side (`front` or `back`); a test for the keyboard's scenario and a browser test (`web`, waiting on the hook) of a body lifted, turned over with `f` and let go; rebuild the bundle

## 5. The fighters

- [ ] 5.1 Import Daisy Murray and Marie-Claire Girardot from `image_sets/` (the `_L1` pictures), previews shown to the user first; the pictures themselves aren't committed

## 6. Look at it

- [x] 6.1 In a real fight, beside `prototype/turnover.html`: both fighters held by each part, still and swung, turned over in the air and on the floor, beside a wall and on a table; one soaked in blood; one missing a leg, one its head; a fighter with no back, as before; write down a frame's cost

## 7. Docs

- [x] 7.1 The manual: `command-line.md` (`--t-pose-back`, its hints, what makes a good picture from behind), `map.md` (turning a body over), `fight-screen.md` (`f` in the grab mode), `uv run python docs/manual/generate.py`; no screenshot changes, the grab mode is off in all of them
- [x] 7.2 `docs/dev/web.md`: one side as a state and why, the turn that is moved and not pushed, why never edge on or end on, the approved numbers, the hook
- [x] 7.3 `uv run ruff format . && uv run ruff check --fix .`, `npm test` in `web/client/`, `uv run python tests/select.py --touched --run`
