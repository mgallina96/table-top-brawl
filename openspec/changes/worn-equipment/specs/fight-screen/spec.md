## ADDED Requirements

### Requirement: Gear on the fight screen

The fight screen SHALL show, wherever it shows what a fighter holds and carries, what they wear ("wearing: motorcycle
helmet, leather jacket"), and the roll parts in the details and the log SHALL name the pieces that changed a roll.
Highlighting `wear` SHALL list the equipment in the pack (pieces whose slot is taken dimmed) and `take_off` the worn
pieces, passing the chosen index as the command's `item`.

#### Scenario: Dressed on the line

- **WHEN** the fighter whose turn it is wears a motorcycle helmet and a leather jacket
- **THEN** their line shows "wearing: motorcycle helmet, leather jacket"

#### Scenario: Knuckles in the odds

- **WHEN** the fighter wears brass knuckles and a jab is highlighted
- **THEN** the details' attack parts include "brass knuckles +1"
