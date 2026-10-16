## MODIFIED Requirements

### Requirement: How a duel ends

The system SHALL play each duel on the default arena between fresh copies of both fighters, placed 4 cells apart on
the centre row with the starting sides swapped every other duel, in initiative order, skipping a fighter's turn
through upkeep when they can't act or are compelled with no way to comply, and cleaning up after every turn. Someone
down, dead or out cold SHALL be a win for the other; the fighter who flees SHALL lose; 120 turns without an end SHALL
be a draw (half a win).

#### Scenario: Baselines finish their fights

- **WHEN** a level-5 baseline is rated
- **THEN** fewer than 20% of its level-5 duels are draws

#### Scenario: Fair sides

- **WHEN** a character is rated with an even number of duels per rung
- **THEN** it starts on the west side in half of them

### Requirement: Calibration

The system SHALL rate a baseline with every stat at N at about N (within 0.6 for 5 and 6), a stronger baseline
higher, and the frail roster sheets below 4.5 with the elite sheet more than 2 levels above them, with duels played
on the arena.

#### Scenario: The ladder rates itself

- **WHEN** baselines 5 and 6 are rated with 40 duels a rung
- **THEN** they rate within 0.6 of 5 and 6, and 6 rates higher than 5
