> Part of V2 (see `docs/v2/plan.md`, row 2): based on and merged into the branch `v2`, not `main`.

## Why

Every die in the game is an anonymous `rng.randint(a, b)`: 11 call sites in `src/fights/engine/resolve.py` (attack
and defense in `_attack_side()` / `_defense_side()` and twice more in `contest_clinchers()`, the nerve d10 in
`hurt()`, pass-out and yield in `submit()`, the resist d10 in `resist_compulsion()`, a cell effect's check in
`apply_effect()`, the fall's AGI d10 in `fall()`, every NdS through `roll()`), plus initiative in `cmd_initiative()`,
`FightApp.roll_initiative()` and `rating.duel()` (`randint` then `random()` for the tie-break).

So a test can only script dice by position. `ScriptedRNG` (`tests/conftest.py`) pops values in the order
`resolve()` happens to draw them, an order that `docs/dev/testing.md` and the class's docstring describe in one long
sentence (cell effects entered before the action, attack, defense, damage, heal, nerve, pass-out, yield, the slip-away's
cells, the move after, shoved and stay effects with their own checks and nerve dice, a fall in the middle, the hold,
the resist). A test reads `ScriptedRNG(6, 5, 3, 2)` and the reader has to replay that sentence to know the 2 is a
nerve die. A refactor that draws in another order breaks tests that test nothing about order. 485 test functions in
21 files build one (584 constructions), and V2's later changes (`v2-fight-state-value`, `v2-effect-steps`) will move
draws around.

The AI has the same blindness: its `Dice` wrapper only counts draws, and the parked `exact-chance-playouts` had to
guess which positions are the attack pair (`balance.rolls(a)`) and thread a `need=` keyword through the checks.

## What Changes

- **A `Dice` object asked by purpose.** New engine module `src/fights/engine/dice.py`: `Dice(source)` with
  `roll(name, who, spec="1d10")` and `tiebreak(name, who)`. Every rule that rolls says what the roll is for (`"attack"`,
  `"defense"`, `"damage"`, `"nerve"`, ...; the vocabulary is `dice.ROLLS`, 14 names) and whose it is. `resolve()`,
  `upkeep()`, `end_turn()` and every helper take `dice: Dice` where they took `rng: random.Random`; `R.roll()` and
  `ai.Dice` go (`Dice` counts its draws, which the playouts' "nothing was rolled" shortcut reads).
- **Seeded fights don't move.** A `Dice` on a seed draws, for each roll, exactly the `randint(1, sides)` calls the old
  code made, in the same order, and `tiebreak()` is the old `random()`. The same seed plays the same fight, the AI
  reference snapshots match without a refreeze, and the roster ratings are unchanged.
- **Tests script rolls by name.** `dice.Scripted({"attack": 6, "defense": 5, "damage": 3})` (re-exported by
  `conftest.py` as `ScriptedDice`): a damage or heal roll is scripted as its total; a roll drawn several times takes a
  list (`{"nerve": [3, 8]}`); a roll for one fighter takes a qualified key (`"defense:C"`); `always(v)` repeats. A roll
  the script doesn't name fails the test (`UnscriptedRoll`), unless the test passes `otherwise=` (a `Dice` or a fixed
  face). A typo in a key fails at construction. `asked` records every roll (name, who, spec, value), replacing
  `ScriptedRNG.calls`.
- **The migration is mechanical, then the old class goes.** A temporary positional mode replays the old scripts while
  recording which roll each value fed; a throwaway rewrite script turns each literal `ScriptedRNG(...)` into its named
  script; the rest (spreads of constants such as `HIT = (6, 5)`, computed values, the 7 hand-written rng stubs) is
  converted by hand. `ScriptedRNG`, the positional mode and the draw-order prose are deleted in this change.
- **Not dice:** the tournament's draws and coins (`T.State.rng()`), the fight screen's varied pick (`ai_rng`) and
  `tests/invariants.py`'s chooser stay plain `random.Random`: they choose, they don't roll for a rule.

No player-visible change: the log, the outcome JSON, the CLI and the files are the same.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `action-resolution`: every die is drawn through `Dice` by purpose, with the same draws for a seed.
- `test-suite`: scripted dice name their rolls; unscripted rolls fail.
- `dev-tooling`: the refactoring requirement's "`ScriptedRNG` draw order" bullet becomes the seeded dice.

## Impact

- New: `src/fights/engine/dice.py` (`Dice`, `Scripted`, `always()`, `ROLLS`, `UnscriptedRoll`).
- `src/fights/engine/resolve.py`: the 11 roll sites, `roll()` removed, `rng` parameters (29 annotated
  `random.Random`) renamed `dice`; `cmd_act()` and `cmd_initiative()` build `Dice(args.seed)`; `upkeep()` /
  `end_turn()` / `stay_effects()` default to `Dice()` instead of the `random` module.
- `src/fights/engine/ai.py`: `Dice` class removed, `lookahead()` uses `dice.Dice(seed + i)`, `play_turn()` and the
  picker protocol take `dice`.
- `src/fights/engine/rating.py` (`duel()`'s initiative and turns), `src/fights/engine/balance.py` (`simulate()`),
  `src/fights/fight.py` (`FightApp.rng` becomes `FightApp.dice`, `roll_initiative()`).
- Tests: `conftest.py`, the 21 files that script dice, the 7 rng stubs (`test_ai.py`, `test_ai_hazards.py`,
  `test_fight.py` x2, `test_invariants.py`, `test_motion.py`, `test_properties.py`), `tests/invariants.py`, the
  `random.Random` handed to the engine in tests and benches; new `tests/test_dice.py`.
- Docs: `docs/dev/testing.md` (the draw order goes), `docs/dev/engine.md`, `docs/dev/ai.md`, `docs/dev/cli.md`,
  `docs/dev/grid.md`, CLAUDE.md's test paragraph. No manual page, no screenshot.
- No AI snapshot refreeze and no rating rerun (checked, not assumed: see tasks).
