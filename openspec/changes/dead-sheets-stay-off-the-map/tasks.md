## 1. Engine

- [x] 1.1 `needs_cell(c)` in `resolve.py` (`position(c) is None and not dead(c)`)
- [x] 1.2 `place_problem()` returns "<name> is dead" first for a dead fighter
- [x] 1.3 `set_range()` raises `ValueError("<name> is dead")` when either fighter is dead, before moving anyone
- [x] 1.4 `cmd_act()` and `cmd_options()` list unplaced fighters with `needs_cell()`

## 2. Fight screen

- [x] 2.1 `FightApp.start()` and `after_placement()` use `needs_cell()`: the dead are neither on the placement screen
  nor auto-placed, nor in the "On <map>:" line
- [x] 2.2 `--place NAME=X,Y` naming a dead fighter exits with "<name> is dead"

## 3. Tests

- [x] 3.1 `tests/test_grid.py`: `needs_cell()` for placed, unplaced, dead and down fighters; `place()` and
  `set_range()` refuse the dead and change nothing
- [x] 3.2 `tests/test_cli.py`: `act a.json jab b.json --with dead.json` is not refused as "not placed"; `place
  dead.json 3,4` exits 1 with "Dario is dead" and writes nothing; `range` with a dead sheet exits 1
- [x] 3.3 `tests/test_fight.py`: a fight started with a dead sheet (with `died_at` 5,5): no placement screen entry for
  them, no cell after the start, the body drawn at 5,5, the log line without them; with `placement=False` too; the map
  picker clears `died_at` and they're not drawn
- [x] 3.4 `uv run pytest -n auto`

## 4. Docs

- [x] 4.1 CLAUDE.md: `needs_cell()` (Grid), placement skips the dead (fight screen), `place` refuses the dead (CLI)
