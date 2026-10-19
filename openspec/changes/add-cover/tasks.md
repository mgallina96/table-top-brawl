## 1. Data and validation

- [x] 1.1 `engine/schema.py`: `LegendEntry.cover: Literal[1, 2] | None`; a hidden entry with cover is refused
- [x] 1.2 `R.cell_kind()` carries `cover` (0 when absent)
- [x] 1.3 `engine/balance.py` `lint_map()`: warning "cover on an opaque cell never applies"
- [x] 1.4 Maps: bar `T` (`opaque: false, cover: 1`), `B` (`opaque: false, cover: 2`); park `n`, `O`, `R` (`cover: 1`); alley `U` (`opaque: false, cover: 2`); `test_data.py` still passes (maps clean and connected)

## 2. Engine

- [x] 2.1 `cover_of(attacker_cell, defender_cell, grid)`: from `flight_line()`, cells next to the defender and not next to the attacker, highest cover; 0 within distance 1; cached per map
- [x] 2.2 `resolve()`: for the actions `sight_problem()` applies to, the defense `Roll` adds `("behind <name>", cover)` (after cornered, before the stance); record `cover: {cell, name, value}`
- [x] 2.3 `summary()`: words for a hit or a miss with cover (no digits, no "turn")

## 3. AI

- [x] 3.1 `hit_table()` takes the defender's cover (computed in `body()` from the engage cell); `potential()` and the other callers pass it where they judge a shot
- [x] 3.2 `exposure()`: a visible cell within `THROW_RANGE` of a shooter has the shot's threat reduced by `COVER_SHARE * cover` (`COVER_SHARE = 0.25`); out of sight unchanged

## 4. Editor and map pane

- [x] 4.1 `editor.py` legend form: `cover` field (none / 1 / 2) with help text; saved in the file's own layout
- [x] 4.2 `ui/mapview.py` cell description: "low cover" / "high cover"

## 5. Tests

- [x] 5.1 Engine: each grid-movement scenario (bottle across a table on the bar map, behind the bar, cover next to the shooter, not in melee, open ground); the parts sum to the total
- [x] 5.2 Schema: cover 3 rejected, hidden entry with cover rejected; lint warning on an opaque entry with cover
- [x] 5.3 AI: shooting into cover is worth less; the cell behind a bench has the lower exposure
- [x] 5.4 Editor: setting cover on a bench saves only that key; the cell description
- [x] 5.5 `uv run pytest -n auto`

## 6. Docs

- [x] 6.1 `docs/dev/grid.md` (cover, `cover_of()`), `docs/dev/ai.md` (`COVER_SHARE`), `docs/dev/map-drawing.md` if the description changed
- [x] 6.2 Manual: `docs/manual/maps.md` (the field, what it does, a table between two shooters) and `rules.md` (cover in a roll); `uv run python docs/manual/generate.py`

## 7. Batch gates (run once for the batch, see the batch PR)

- [x] 7.1 The strength gate, the timing benchmarks, the `frozen_ai.json` refreeze and the roster rating rerun are run once at the end of the batch (`add-act-then-move`, `add-ai-personalities`, `add-cover`), not for this change alone
