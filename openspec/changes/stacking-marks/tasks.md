## 1. Engine: marks stack, stamped with the round

- [ ] 1.1 `src/fights/engine/marks.py`: `merged()` appends (delete `MARKS_MAX`, `SMUDGES_MAX` and the same-kind replacement); fix the module and function docstrings that describe replacement or the cap
- [ ] 1.2 `_Marks.add()`: the k-th further mark of a kind on a cell within one `stain()` call seeds from `"{no}:{x}:{y}:{kind}:{k}"` (`seed_of()` takes the optional copy index)
- [ ] 1.3 `_Marks`: stamp every mark with `"round"` from `after.scenario["round"]` (int ≥ 1, else 0); `record()` / `from_record()` keep it and read a missing one as 0
- [ ] 1.4 Tests in `tests/test_marks.py`, one per map-effects scenario: "Standing and bleeding" (two records, different seeds), "No cap" (replaces "The cap"), "Smudges stack" (four), "Two of a kind in one turn", "Stamped with the round" (written and read back), "No rounds", "An older fight"; drop the old cap test

## 2. Present: the round and fresh_from on the map node

- [ ] 2.1 `src/fights/present/map/layers.py`: ground entries carry the mark's round as the 9th element in place of `fresh`; the node gains `round` and `fresh_from` (the window entries coming from the marks past `len(marks_before)`); remove `fresh_flags()` and its Counter logic
- [ ] 2.2 Carry `round` and `fresh_from` through `kit.Map` and the web tree, the fight presenter and the replay viewer (its previous step as `before`)
- [ ] 2.3 Tests in `tests/test_web_mapview.py`: "The fields" and "Their own colour on the wire" (the new entry), "Fresh marks" (`fresh_from`), "A pan is no change", "The walk plays first" (the end-of-motion patch appends), "The round on the wire"

## 3. Web wire: the ground op

- [ ] 3.1 `src/fights/web/tree.py` `_diff()`: for a `Map` whose old `ground` is a prefix of the new one, emit `{"op": "ground", "s", "id", "add"}` and drop `ground` from the `set` (as `log_op()` does for `lines`)
- [ ] 3.2 `src/fights/web/host.py` `hold_ground()`: a held `ground` op is held like the field; the end-of-motion patch is an op against what the client holds when that is a prefix, else a `set`
- [ ] 3.3 Client: apply the `ground` op in the patch handling (append to the node's `ground`, then update the map as for a `set`); add it to `protocol.ts`
- [ ] 3.4 Tests: "A turn appends", "A pan sends it whole", "An undo sends it whole" in `tests/test_web_mapview.py` (or the tree tests); "The client's copy" in `web/client/test/`

## 4. Web client: arrival, ageing and the baked floor

- [ ] 4.1 `web/client/src/ground.ts`: freshness from the node's `fresh_from` instead of each entry's flag; `SEEN_MAX`'s comment loses the 400 assumption (eviction keeps every key in the window)
- [ ] 4.2 Ageing (`mark-ageing`): `AGE_ROUNDS = 12`, `AGED = rgb(42,24,16)`; a settled blood-layer mark of material `blood` mixed toward `AGED` by `age ÷ AGE_ROUNDS` after the 7 s drying; not for other materials, scorch, singe, charred, debris; flag on or off (the gore inks in `gore.ts` take the age where they pick the settled colour)
- [ ] 4.3 The baked floor (design 7): a per-node `floor` canvas of the settled marks in list order at their age's shade, rebuilt on a new round, a pan or zoom, a level, the gore flag or liquid cells changing, or a settling mark with a settled one above it; `compose()` draws the floor, then the young marks; the GPU path uploads the floor as it uploads the marks' raster today
- [ ] 4.4 Tests in `web/client/test/ground.test.ts`: the mark-ageing scenarios ("Fresh this round", "Halfway", "Old blood", "Oil doesn't age", "A new round", "Arriving in an old fight") by reading pixels back; "Two on one cell"; "Made earlier, off-screen" with `fresh_from`; a floor test: after a new round only one rebuild happens, and a turn's new mark composes without one
- [ ] 4.5 Rebuild the committed client bundle

## 5. Bench, docs and specs

- [ ] 5.1 `tests/bench_ui.py`: a row for a fight with about 3000 marks (a change's server time with the op, the client's compose after a turn and after a new round), on demand only
- [ ] 5.2 `docs/manual/map.md` "Marks on the ground": marks stack and never go; "A cell shows its newest mark" stays for the terminal; in the browser, blood darkens to brown-black over twelve rounds
- [ ] 5.3 `docs/dev/web.md`: the ground entry is immutable (why: the append op), `fresh_from`, the ground op and the hold, the baked floor and its rebuild triggers, ageing client-side (why not the server); `docs/dev/` wherever `MARKS_MAX` or replacement is mentioned
- [ ] 5.4 Rerun `uv run python docs/manual/screenshots.py --only ground-marks` only if the shot changes (the terminal draws the newest mark, so it shouldn't)
- [ ] 5.5 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` within the budget
