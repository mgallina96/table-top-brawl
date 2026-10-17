## 0. Before starting

- [x] 0.1 `add-grid-terrain` is merged and archived; rebase on main

## 1. Schema

- [x] 1.1 `CellEffect.once`, `CellEffect.avoid_text` (no digits); `LegendEntry.hidden`, `LegendEntry.spent_name`; the
  hidden-entry rule and its message
- [x] 1.2 `balance.lint_map()`: a `once` effect on a `stay` trigger is a warning (it fires once ever on that cell)

## 2. Engine

- [x] 2.1 `R.TRAPS` (`spent`, `revealed`); `open_fight()` / `save_all(pool=True)` / `save_pool()` read and write
  `terrain`; `close_fight()` and `cmd_reset()` clear it
- [x] 2.2 The effect step: skip spent effects; spend `once` effects on trigger; reveal hidden cells on trigger;
  `ev["terrain"]` `sprung`
- [x] 2.3 `shown_entry(grid, cell)` (an unrevealed hidden cell is the floor's entry); `features(grid, revealed)` keyed
  by the revealed set; `place_of()` through it
- [x] 2.4 `HIDE_UNREVEALED` as a `ContextVar`; the effect step ignores unrevealed hidden cells while it is set

## 3. AI

- [x] 3.1 `suggest()`'s playouts and rollouts run under `HIDE_UNREVEALED`, saving and restoring `R.TRAPS`
- [x] 3.2 The hazard term skips unrevealed hidden cells and spent effects

## 4. Screens and narration

- [x] 4.1 `mapview` drawing, legend, overview and the placement screen through `shown_entry()`; the details too
- [x] 4.2 `fight.py`: dry runs save and restore `R.TRAPS`; `use_map()` clears it
- [x] 4.3 Narration: "sets off", the avoid wording; `spent_name` once every once-effect of the cell is spent
- [x] 4.4 Editor: the hidden checkbox (refused per the rule), dimmed hidden cells in the painter, the summary count

## 5. Data

- [x] 5.1 `maps/bar.json`: the hidden pressure plate by the back door as in design.md; lints clean

## 6. Tests

- [x] 6.1 `tests/test_terrain.py`: once per cell (spent on a met check too), another cell of the glyph still live,
  hidden cells drawn and named as floor, revealed on trigger, spent name, the rule's message
- [x] 6.2 `tests/test_fight_state.py`: `terrain` saved, resumed, reset, cleared by a map change
- [x] 6.3 `tests/test_ai_grid.py`: the suggestion on the map with an unrevealed plate equals the one without it;
  revealed and live, the cell scores lower; a playout never reveals or spends
- [x] 6.4 `tests/test_narration.py`: "sets off", "but jumps clear", no trace of the plate before it is revealed
  (positions line, places)
- [x] 6.5 `tests/test_fight.py`: no trace on the pane, legend or details before; a dry run leaves it unrevealed; the
  map picker clears (with `tests/tui.py` helpers)
- [x] 6.6 `tests/test_editor.py`: the checkbox refused on a wall, dimmed cells
- [x] 6.7 The simulation's invariants on the bar map: a spent effect never fires again; a revealed cell stays revealed
- [x] 6.8 `uv run pytest -n auto` green

## 7. Docs

- [x] 7.1 CLAUDE.md: **Grid** (once, hidden, `R.TRAPS`, `shown_entry()`), fight state (`terrain`), the AI's
  `HIDE_UNREVEALED`, the map editor's hidden checkbox
