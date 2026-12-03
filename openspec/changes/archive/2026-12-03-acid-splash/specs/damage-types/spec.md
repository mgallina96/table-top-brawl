## MODIFIED Requirements

### Requirement: Damage types

The system SHALL know the damage types `blunt`, `slashing`, `piercing`, `fire`, `poison`, `bleed` and `acid`, in the
single table `vocab.DAMAGE_TYPES`, with `blunt`, `slashing` and `piercing` physical. A type outside the table SHALL be
rejected wherever data names one.

#### Scenario: An unknown type

- **WHEN** a damage step has `"type": "sonic"`
- **THEN** it is rejected, naming the accepted types

#### Scenario: Acid is a type

- **WHEN** a damage step has `"type": "acid"` and hits a fighter with `"immune": ["acid"]`
- **THEN** the action validates and the fighter takes no damage and no `Damaged` is emitted

#### Scenario: Acid is not physical

- **WHEN** a fighter is shoved onto a soft cell whose `shoved` effect deals `"damage": "1d4", "damage_type": "acid"`
- **THEN** the acid part is not softened
