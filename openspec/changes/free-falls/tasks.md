## 1. The record and the wire

- [ ] 1.1 `falls.py`: `room` in a death's `fell`, from the cells of their level with `R.blocking()`; a body of a big creature from the cell in `died_at`
- [ ] 1.2 `falls_of()`: the push for the ones who stood too, `stood`, `room` (all 3 without one)
- [ ] 1.3 Tests for "A fall is recorded" and "Falls sent with the map"; the AI's frozen snapshots don't change

## 2. The fall

- [ ] 2.1 `ragdoll.ts`, from `prototype/patch.py.txt` (its last section, "the fall itself"): the way split, the carry, the walls at the room's distance; the fall's cache key in `bodies.ts` has the new inputs
- [ ] 2.2 `scene.ts`: `collapse()` with the foot planted and the carry; the border, the shade and the click follow the body where it lies; a living card is clicked before a body
- [ ] 2.3 Vitest for "The fall", among them walls 1 cell away (`prototype/check.ts.txt` has the measures); garments in the same falls
- [ ] 2.4 Tests for "The ragdoll in 3D" and "A fallen body is a card", the browser ones waiting on `dataset.falls`; rebuild the bundle
- [ ] 2.5 Look at it in a real fight: a heavy kill from each side, one beside a wall, one beside a hole

## 3. Docs

- [ ] 3.1 The manual's `map.md` (a body lies where the blow threw it, and still counts on its cell); `docs/dev/engine.md` (`room`, why recorded), `docs/dev/web.md` (the planted foot, the carry); a screenshot only if one shows a body
- [ ] 3.2 `uv run ruff format . && uv run ruff check --fix .`, `npm test` in `web/client/`, `uv run python tests/select.py --touched --run`
