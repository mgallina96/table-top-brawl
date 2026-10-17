## 1. Places (resolve.py, UI-free)

- [x] 1.1 `load_map()` records `grid["floor"]` (the `.` entry's name, "the floor" by default); `features(grid)`:
  feature cells with name and tags, grouped into 8-connected instances of one name with their anchor (first cell in
  reading order), cached per grid identity
- [x] 1.2 `place_of(cell, grid) -> {rel, name, at}` (by <= 1, near <= 3, middle on the centre cells with nothing near,
  across from the nearest non-wall feature else the nearest, open on a featureless map; ties: not `wall`, legend
  order, reading order) and `where()` giving the words
- [x] 1.3 The article rule: a helper that says a name, turning a repeated "a "/"an " name into "the <rest>" within one
  summary, and "another <rest>" for a second instance in the positions line

## 2. Movement facts and sentences

- [x] 2.1 `describe_move(ev, actor, target, chars, grid, start, t_start, obj)` called where `resolve()` builds
  `moved` today: keeps `from`/`to`/`toward`/`away`/`dragging`, adds `how` (exit, charge, flank, cut_off, close,
  circle, object, back_off, over, drag in that order), `place`, and the row's `feature` / `ally` / `object`; exits
  by the `exit` tag only
- [x] 2.2 `dragged.place` (the actor's end place) and `landed_place` next to `landed`
- [x] 2.3 `summary()`: the move-before slot from `moved` (the table's sentences, the drag sentence), an empty
  move-after slot left for `add-act-then-move`; the flanking clause on the action's sentence; the push sentence ("drives
  X back" + " against <against>") replacing the `driven_back` flag sentence; the landing sentence; the article
  rule; still a pure function of the record
- [x] 2.4 `positions_prose(chars, grid, actor=None)` (horizon `R.THROW_RANGE`, `R.PROSE_SMALL` = 6, clauses with
  down / out cold / locked up with / pinned under / close to; grouped by place instance beyond 6 with relations in
  parentheses and "another")

## 3. Outputs

- [x] 3.1 `resolve.py status --prose [--actor NAME]` (writes nothing; `unknown actor` exits 1)
- [x] 3.2 `fight.py`: `with_positions`, `P` toggle (logged, notified, sub-title "with positions"), `s` copies the
  positions line first (actor = the last played turn's actor). The binding goes in `KEY_GROUPS`' "Fight" group next
  to `s` with `show=False` and a description

## 4. Map names without digits

- [x] 4.1 `balance.map_name_errors(data)`; if `balance.lint_map()` exists (`add-map-editor` landed), add its messages
  to the lint's errors with a test that the editor refuses to save a map with "table 2"; else add a note to
  `openspec/changes/add-map-editor/tasks.md` (1.3) that `lint_map()` must include `map_name_errors()`
- [x] 4.2 `tests/test_data.py`: the shipped maps have no `map_name_errors()`

## 5. Tests

- [x] 5.1 `place_of()` on the arena (1,1 / 2,2 / 4,8 / 4,4) and the warehouse (24,1 / 17,12 / 8,10 / 24,24 / 40,24),
  no middle cell on the warehouse, an all-floor `tmp_path` map is "in the open", the tie rules
- [x] 5.2 One test per row of the movement table with the spec's cells (exit, charge, flank, cut off, close, circle,
  object, back off toward a pillar, back away in the open, over by a pillar, into the middle, drag toward the loading
  door), plus standing still and a pure move without a target; each checks `moved.how` and the sentence
- [x] 5.3 Push against a stack of crates (no duplicate driven-back sentence), landing by a pillar, flanking clause,
  the article rule ("a pillar" then "the pillar"; "the wall" unchanged)
- [x] 5.4 `summary()` on hand-written records gives the same text as the played turn (purity); `upkeep()` records
  no movement facts
- [x] 5.5 Positions line: small (by / near / middle, close to, locked up with, pinned under, down, out cold), the
  actor's horizon, the grouped crowd of seven on the warehouse, unplaced and dead left out
- [x] 5.6 Simulation (`tests/test_simulation.py`): the no-digits / no-"turn" check also removes the map's feature
  names; add a run on the warehouse so its names are exercised
- [x] 5.7 CLI `status --prose` (with and without `--actor`, unknown actor, writes nothing); TUI: `P` toggles the
  sub-title, `s` copies with and without positions, `P` is in the Fight group and not in the footer
- [x] 5.8 Existing tests that assert today's openers ("closes in on", "backs away from", "drags X along",
  "is driven back against") still hold or are updated to the new rows
- [x] 5.9 `uv run python tests/bench_grid.py --check` stays within `TARGETS` (place lookups every turn); `uv run
  pytest -n auto` green (the one miss, camps10 50x50 n=48 deep, misses on main too: 392 ms there, 391 ms here)

## 6. Docs

- [x] 6.1 CLAUDE.md: output contract (places, the movement table and its `how` values, push / drag / landing /
  flanking sentences, the article rule, the new outcome keys, the positions line and its horizon and grouping, the
  no-digits check with feature names removed), `status --prose --actor` in Commands, `P` in the fight screen
  paragraph, `map_name_errors()` in the balance paragraph
