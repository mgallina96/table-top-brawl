## MODIFIED Requirements

### Requirement: How long tears last

Rips SHALL be saved in `fight.state`, replayed and undone with the fight, and carried with the status wherever HP is carried, without their cell. Healing SHALL leave them as they are. In a tournament they SHALL add up from match to match to its end, in every format, with full recovery too. A night's rest (`rest.slept()`) SHALL take them all off.

#### Scenario: Healed

- **WHEN** a fighter with two rips is healed in full
- **THEN** they still have both

#### Scenario: A night's sleep

- **WHEN** a world's rest gives them their HP back
- **THEN** their status has no `rips`

#### Scenario: Undo

- **WHEN** a hit that tears is undone
- **THEN** the rips, and the picture of the card, are what they were before it

#### Scenario: Into the next fight

- **WHEN** a campaign carries a fighter with a rip into its next fight
- **THEN** they have the same rip there, with no cell

#### Scenario: Through a tournament

- **WHEN** a fighter of a tournament leaves round 1 with one rip and takes another in round 2
- **THEN** they start round 3 with both, with no cell, and with no soil

#### Scenario: Full recovery

- **WHEN** in a tournament with full recovery a fighter ends a match dead, with two rips
- **THEN** their next match starts them at full HP with no condition and the same two rips
