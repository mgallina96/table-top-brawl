## ADDED Requirements

### Requirement: Dice are drawn by purpose

The system SHALL draw every die of the rules through one dice object (`fights.engine.dice.Dice`), asking for each
roll by name and by the fighter it is about: `roll(name, who, spec)` for a die or a sum of dice (`"1d10"`, `"2d6"`)
and `tiebreak(name, who)` for initiative's tie-break. The names SHALL be those of `dice.ROLLS`: `attack`, `defense`,
`damage`, `heal`, `nerve`, `pass_out`, `yield`, `hold_damage`, `resist`, `cell_check`, `cell_damage`, `fall_check`,
`fall_damage` and `initiative`; a name outside them SHALL be refused. `resolve()`, `upkeep()`, the CLI, the fight
screen, the rating's duels, `balance.simulate()` and the AI's playouts SHALL all roll through it, and no rule SHALL
call `randint()` or `random()` itself. A `Dice` built on a seed SHALL draw, for each roll, one `randint(1, S)` per
die of its spec from `random.Random(seed)` and, for a tie-break, one `random()`, in the order the rules ask, so that
a seed gives the same fight it gave before rolls had names.

#### Scenario: The same seed, the same jab

- **WHEN** `uv run fights-resolve act "Aida Grassi" jab "Zoie Ross" --seed 3 --dry-run` is run before and after the
  change
- **THEN** the two outcomes are identical, rolls, parts and damage included

#### Scenario: A damage roll is one roll

- **WHEN** a hit with `damage` `"2d6"` is resolved on `Dice(7, record=True)`
- **THEN** the damage die total equals the sum of two `randint(1, 6)` from `random.Random(7)` after the attack and
  defense d10s, and the roll is recorded once, as `damage` for the defender with spec `2d6`

#### Scenario: A misspelt roll

- **WHEN** a rule asks `dice.roll("nerv", t)`
- **THEN** it fails with a `ValueError` naming `nerv`

#### Scenario: Unchanged ratings

- **WHEN** `uv run fights-rating "Zoie Ross" -n 10` is run before and after the change
- **THEN** it prints the same level and range, and `uv run pytest tests/test_frozen_ai.py` passes with its
  snapshots as they were
