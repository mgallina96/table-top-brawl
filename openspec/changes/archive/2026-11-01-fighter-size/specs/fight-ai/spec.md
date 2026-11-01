## ADDED Requirements

### Requirement: The AI plans with footprints

The AI SHALL choose a big fighter's moves among the top-left cells its footprint can reach, measure reach, threat,
flanking and zone of control from every cell of a footprint, and never list an action the size rules refuse.

#### Scenario: Around the gap

- **WHEN** an AI cyclops can reach its foe only through a 2-cell-wide opening, with a 1-cell gap nearer
- **THEN** its move goes through the 2-cell opening

#### Scenario: No throwing the giant

- **WHEN** an AI medium fighter is clinched with a large cyclops
- **THEN** none of its listed moves throws, drags, pins or holds the cyclops

#### Scenario: Ganging up

- **WHEN** two AI fighters on one side attack a large cyclops
- **THEN** they may stand on any cells next to its footprint, and both count for flanking it
