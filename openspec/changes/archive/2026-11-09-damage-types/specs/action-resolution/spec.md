## MODIFIED Requirements

### Requirement: Stacking conditions

The system SHALL treat `bleeding`, `burning` and `poisoned` (`vocab.STACKING`) alike: each application SHALL be a
separate instance with its own timer (the table's default, or the step's `turns`), stored as a list of remaining turns.
At the end of the bearer's own turn, kind after kind in that order, they SHALL lose 1 HP per instance, of the kind's
damage type and subject to the bearer's resistance and immunity (`damage-types`), through a
`Damaged` whose `cause` is the condition's name, which can down or kill them (a fighter who died of one kind takes none
of the next), and each instance's timer SHALL then tick, except the instances gained during that same turn. A skipped
turn (`upkeep`) SHALL tick them too. `burning` and `poisoned` SHALL have no attack or defense modifier and no other
effect of their own beyond what the requirements below say; `remove` SHALL take all instances of a kind off.

#### Scenario: Two burning instances

- **WHEN** a character with `burning: [2, 4]` ends their turn
- **THEN** they lose 2 HP (a `Damaged` with amount 2, cause "burning" and a fire part of 2) and have `burning: [1, 3]`

#### Scenario: Poison is bleeding under its own name

- **WHEN** a character with `poisoned: [5]` ends their turn
- **THEN** they lose 1 HP (cause "poisoned") and have `poisoned: [4]`

#### Scenario: Fire and a cut

- **WHEN** a character with one burning and one bleeding instance ends their turn
- **THEN** a `Damaged` of cause "bleeding" and one of cause "burning" are emitted, in the order of `STACKING`
  (bleeding, burning, poisoned), 1 HP each

#### Scenario: A fresh burn does not tick

- **WHEN** a character sets themselves alight during their own turn (`burning` gained, default 4 turns)
- **THEN** after that turn they have `burning: [4]` and have lost 1 HP; it ticks to 3 at the end of their next turn

#### Scenario: A downed fighter still burns

- **WHEN** `upkeep()` runs for a downed character with two burning instances
- **THEN** the events are `Skipped` (why "is down") and `Damaged` (amount 2, cause "burning")
