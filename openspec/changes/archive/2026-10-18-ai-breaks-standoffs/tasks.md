## 1. Reproduce

- [x] 1.1 `tests/fixtures/standoff_warehouse.json` from `logs/2026-10-17_233507.txt` (11 names and start cells, no
  sides); `tests/bench_quality.py --what standoff` playing it with the fight-screen AI (`FIGHT`, `Repeats`), metrics
  (idle share, longest quiet stretch, rounds to the last fighter standing, worst two-cell streak); record today's
  numbers in design.md ("Before")

## 2. Live enemies

- [x] 2.1 `live_foes()`; the dash's closing-in worth, `advance()` and `suggest()`'s horizon test use it
- [x] 2.2 Tests (`tests/test_ai_grid.py`): no "closer" part toward done-with enemies; a body within the horizon
  doesn't stop the march to a live enemy

## 3. Idle moves and the stall clock

- [x] 3.1 `ai.idle()` (design Decision 2); tests: cover up and sheet variants, wait, a retreat, get up, catch breath
  when spent and when not, opponent actions
- [x] 3.2 `ai.Stall` (`note()`, `quiet`, the gap ratchet); tests: hits and new harmful conditions reset it, back and
  forth stays quiet, full rounds counted by order length, skipped turns counted
- [x] 3.3 `suggest(..., stall=)`: the stalling part on idle moves from `QUIET_ROUNDS`, growing by `STALL_STEP`;
  applied after playouts and before `Repeats.rank()`; a test where two lone fighters 6 apart close in within 4 quiet
  rounds

## 4. Fight screen

- [x] 4.1 `FightApp.stall` noted in `after_turn()` and skipped turns; passed in `think()`; the explanation's part;
  the log line once per step; not saved
- [x] 4.2 Tests (`tests/test_fight.py`, `tests/tui.py` helpers): the clock reaches 2 after two all-cover rounds, the
  log line, a resume starts fresh

## 5. Measure and gate

- [x] 5.1 `--what standoff` with pressure on: targets (idle share ≤ 25%, every seed finished in 200 rounds, no
  two-cell streak over 6 turns); if missed at 1.0 / 2, try 1.5 / 1 and record both; record "After" in design.md
- [x] 5.2 Strength gate: `--what versus --param STALL_STEP=0,1.0 --with-fights` (≥ 150 mirror fights), the interval
  reaching 50%
- [x] 5.3 `tests/test_frozen_ai.py`: refreeze only if the live-enemy fix changes cases, and say which in the commit;
  the roster rating unchanged; `bench_grid.py --check` no worse than main
- [x] 5.4 `uv run pytest -n auto` green

## 6. Docs

- [x] 6.1 CLAUDE.md: AI (live foes, idle, the stall clock and pressure, `QUIET_ROUNDS`, `STALL_STEP`), the fight
  screen's clock and log line, the standoff bench
