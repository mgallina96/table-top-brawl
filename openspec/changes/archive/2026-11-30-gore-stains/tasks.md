## 1. Engine and wire

- [x] 1.1 `marks.py`: the `stain` kind, added on a partial-cover cell ahead of (or under) a new `spray` / `lumps`,
      carrying `blood`, `gore` and the round; never a floor mark; ageing like `blood`
- [x] 1.2 The map node's `living` and `lying` entries carry the material and colour when not plain blood in the
      tileset's colour; the cover cells' stains reach the client (with the marks, as the other kinds do)

## 2. Client

- [x] 2.1 `bloodied.ts`: the stain painter takes the material's palette (blood colour, ichor, oil, bone, ash)
- [x] 2.2 Icons stained over their shape, by the same share; a dead icon fully
- [x] 2.3 Cover glyphs stained from their `stain` marks (count → level, aged), flag off unchanged
- [x] 2.4 The committed client bundle rebuilt

## 3. Docs

- [x] 3.1 `docs/manual/map.md` (stains on fighters of every material, icons, covers); the generated references if a
      mark kind is listed; screenshots only where an affected shot shows gore
- [x] 3.2 `docs/dev/web.md`: the painter's palettes, the stain mark

## 4. Tests

- [x] 4.1 gore-effects scenarios: below half, healthy, dead (still green), a machine leaking oil, an icon bleeds too,
      blood on the sandbags, flag off (client unit tests in `web/client/test/` plus the wire's Python side)
- [x] 4.2 map-effects scenarios: shot behind the sandbags, a plain wall (`tests/test_marks.py`)
- [x] 4.3 ruff, the client's tests, `uv run python tests/select.py --run` green within the budget
