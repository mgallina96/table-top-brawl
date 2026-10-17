## 0. Before starting

- [x] 0.1 `add-grid-terrain` is merged and archived; rebase on main

## 1. Schema and vocabulary

- [x] 1.1 `vocab.CREATURE_TYPES` gains `construct`; `schema.CreatureTemplate.fixed`, `LoadSheet` / `Sheet` `fixed`
  (bool); `creature_sheet()` copies it
- [x] 1.2 `balance.lint_creature()`: a fixed creature with no own actions is an error ("a fixed creature needs its
  own actions"); `speed` on one is a warning; `lint_sheet()` the same for a fixed sheet

## 2. Engine

- [x] 2.1 `fixed(c)`; `_all_actions()` returns only own actions for a fixed character
- [x] 2.2 `move_block()` "fixed" first; `push()` moves nothing (push_blocked = N, no driven_back); drags and throw
  landings on a fixed target refused in `why_not()` ("<name> can't be moved")
- [x] 2.3 `why_not()`: set_range clinch, `target_pinned_by_self`, submission, drag on a fixed target → "can't be
  grappled"; compel → "can't be compelled"; `apply()` never pins a fixed character
- [x] 2.4 `enemies_adjacent()` and `flank_ally()` leave out fixed characters
- [x] 2.5 `hurt()` skips the low-HP nerve check for a fixed character (no die); never `want_to_yield()`; the
  `ScriptedRNG` docstring notes it

## 3. Screens, rating, AI

- [x] 3.1 `fight.py`: end checks and the start refusal count non-fixed fighters; the roster offers no leave for fixed
  ones; the status table shows "fixed"
- [x] 3.2 `rating.py`: `rate()` returns the reason for a fixed character; the CLI prints it and goes on; the editor's
  strength panel shows it
- [x] 3.3 `ai.exposure()`: a fixed enemy threatens only the cells its actions reach from its cell (range, and sight
  for ranged ones)

## 4. Data

- [x] 4.1 `common_creatures/traps.json`: `blade_trap` and `crossbow_turret` as in design.md (mirror in the skill if
  creatures are mirrored); `tests/test_data.py` lints them clean

## 5. Tests

- [x] 5.1 `tests/test_creatures.py`: only own actions; never moves; shove blocked; drag/throw/tackle/pin/compel
  refused with the reasons; no zone of control; no flanking; no nerve die (ScriptedRNG); `construct` target gates
- [x] 5.2 `tests/test_fight.py`: the fight ends with a trap still standing; one sheet + a trap refused; no leave for a
  trap; "fixed" in the status table (with `tests/tui.py` helpers)
- [x] 5.3 `tests/test_rating.py`: the refusal; `test_every_creature_rates` skips fixed templates
- [x] 5.4 `tests/test_ai_grid.py`: exposure next to a blade trap counts only adjacent cells; a turret's threat needs
  sight
- [x] 5.5 The simulation spawns a blade trap in one brawl (invariants: it never moves, never pinned, never clinched)
- [x] 5.6 `uv run pytest -n auto` green; `tests/test_frozen_ai.py` unchanged

## 6. Docs

- [x] 6.1 CLAUDE.md: **Creatures** (fixed, `construct`), **Creature types**, the fight-end note, the rating's refusal,
  the dice-order note (no nerve die for fixed)
