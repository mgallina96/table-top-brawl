## Why

A fight's floor forgets. A new mark replaces an older one of the same kind on its cell, a cell keeps three smudges
at most, and past 400 records the oldest marks vanish. A long, bloody fight ends up erasing its own history. Nothing
technical needs the cap: it was a guard against `fight.state` growing. The real cost of more marks is elsewhere: the
web map resends its whole `ground` field on every change and recomposes every cluster. Marks that only ever stack make
the list append-only, and an append-only list can be sent and drawn in proportion to what changed, not to the fight's
length.

## What Changes

- **BREAKING (fight.state content):** the engine keeps every mark. `MARKS_MAX`, the same-kind replacement on a cell
  and `SMUDGES_MAX` go: a mark is always appended. A mark made on a cell that already holds one of its kind in the
  same turn gets its own seed, so stacked copies look different.
- Every mark is stamped with the round it was made in (`"round": r`), read from the round the fight screen already
  keeps in the state's scenario progress (`state.scenario["round"]`), 0 without one.
- Web map: a ground entry carries its mark's round in the place of the per-mark `fresh` flag. The node carries
  `round` (the current one) and `fresh_from` (the index of the first mark the change shown made). An entry never
  changes once sent.
- Web wire: a new `ground` op appends the new entries when the old `ground` is a prefix of the new one (same window,
  same level). Otherwise the field is `set` whole, as today.
- Web client: blood ages by rounds. A blood mark is drawn in its settled colour, mixed toward a brown-black by
  rounds ago ÷ 12 (full at 12 rounds and after; it never disappears). The 7 s wall-clock drying stays as the arrival
  animation into the "this round" shade.
- Web client: the settled marks are baked into one image per node, rebuilt once at a new round, a pan, a zoom or a
  level change. Between those, only new and young marks are drawn over it.
- The Textual map is unchanged: a cell draws its newest mark.

## Capabilities

### New Capabilities
- `mark-ageing`: blood marks shaded by the rounds since they were made, in the web map.

### Modified Capabilities
- `map-effects`: marks stack (no replacement, no smudge limit, no cap); the stacking seed; the round stamp.
- `web-mapview`: the ground entry (its round in the place of `fresh`), the node's `round` and `fresh_from`, the
  `ground` append op, the baked floor; the arrival rule reads `fresh_from`.

## Impact

- Engine: `src/fights/engine/marks.py` (`merged()`, `seed_of()`, `_Marks.add()`, the constants, the round stamp).
- Present: `src/fights/present/map/layers.py` (`ground_layers()`, `fresh_flags()` replaced by `fresh_from`).
- Web: `src/fights/web/tree.py` (`diff()`: the `ground` op), `src/fights/web/host.py` (`hold_ground()` with the op),
  `web/client/src/ground.ts`, `web/client/src/gore.ts`, the client's patch handling, the committed bundle.
- Tests: `tests/test_marks.py`, `tests/test_map_effects.py`, `tests/test_web_mapview.py`,
  `web/client/test/ground.test.ts`; `tests/bench_ui.py` gains a many-marks row (on demand).
- Docs: `docs/manual/map.md` (Marks on the ground), `docs/dev/web.md`.
