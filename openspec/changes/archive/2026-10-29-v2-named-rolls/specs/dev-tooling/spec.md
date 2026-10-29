## MODIFIED Requirements

### Requirement: The refactoring changes no behaviour

Moving the code, the ruff fixes and the complexity refactors SHALL change no behaviour:
- the full test suite SHALL pass unchanged, apart from import paths, the layout tests and the commands;
- the AI reference snapshots (`tests/__snapshots__/test_frozen_ai/`) SHALL match without being refrozen;
- the rolls a seeded `Dice` draws SHALL be unchanged, and every scripted test SHALL keep its named rolls;
- ratings for a given seed SHALL be identical;
- shipped data files SHALL be byte for byte what they were.

#### Scenario: The frozen AI

- **WHEN** `uv run pytest tests/test_frozen_ai.py` runs after the change, with its snapshots as they were before
- **THEN** it passes

#### Scenario: Same rating

- **WHEN** `uv run fights-rating data/fighters/zoie_ross.json -n 10` runs before and after the change (ratings are
  deterministic)
- **THEN** it prints the same level and range
