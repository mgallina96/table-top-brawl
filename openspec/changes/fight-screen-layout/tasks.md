## 1. Layout

- [x] 1.1 The new tree and CSS: the roster on the left, the map with the work row (turn panel and details) under it,
  the log across the bottom; `#left`, `#panes`, the buttons row and `#env` gone (worked out interactively with the
  author, see design.md "As built")
- [x] 1.2 The map window fitted to the pane; `WINDOWS`/fixed sizes removed; a small map gives its spare rows to the
  work row
- [x] 1.3 Narrow and short terminals (map hidden, `m`), the details under the turn panel when narrow, `M`

## 2. Panels

- [x] 2.1 The roster drawn as text: bars with value/max, distance, full conditions wrapped, stripes, the actor's and
  the target's backgrounds, clicks target
- [x] 2.2 One-line selectors for the target (nearest first, `t`, ←/→, clicks, `T` list, map click), the object (`o`)
  and the compel target (`c`)
- [x] 2.3 Blocked actions folded (`h`; `fold_blocked`), the legend replaced by the hover tooltip and the cursor line,
  the `e` dialog, 1-column scrollbars

## 3. Tests

- [x] 3.1 `tests/test_fight.py`: `TestLayout` (sizes at 200×55, 160×45, 120×35, 90×30, 120×25, resize, the arena
  centred, constant height, the tooltip, the overview), `TestTurnPanel` (selectors, `T`, clicks, the roster's lights
  and conditions, folding, the dialog, the object choice, the trap kept hidden); existing tests moved to the roster,
  the selectors and the fitted window
- [x] 3.2 `tests/test_compel.py`, `test_yield.py`, `test_callouts.py`, `test_motion.py`, `test_creatures.py` updated
- [x] 3.3 `uv run pytest -n auto` green; `tests/stress.sh 3`; the frozen drawing and `test_frozen_ai.py` unchanged

## 4. Docs

- [x] 4.1 CLAUDE.md: the layout, the roster, the selectors, `e`, `h`, `T`, the tooltip
