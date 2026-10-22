## MODIFIED Requirements

### Requirement: Condition modifiers

Each condition SHALL carry an attack modifier, a defense modifier and a default duration in the owner's turns, and MAY
carry a speed factor (`CONDITIONS` in `engine/vocab.py` and its speed-factor table). For example:
- dazed −2/−2 for 2 turns;
- pinned 0/−3 until removed;
- down 0/−10 until removed;
- bolstered +2/+1 for 2 turns;
- slowed 0/0, speed ×0.5, for 2 turns;
- rooted 0/0, speed ×0, for 1 turn;
- hastened 0/0, speed ×1.5, for 2 turns.

The modifiers of every condition on a character SHALL add up, and their speed factors SHALL multiply (see grid-movement,
"Speed"). `cornered` SHALL lower defense by 2 only against a defense that uses AGI. Each knockdown SHALL be a permanent
−1 to attack and defense, and 0 stamina SHALL be −2 to both.

#### Scenario: Cornered only against AGI defense

- **WHEN** a cornered defender defends with `STR`
- **THEN** cornered changes nothing
- **WHEN** they defend with `STR|AGI`
- **THEN** their defense is 2 lower

#### Scenario: Out of stamina

- **WHEN** a character has 0 stamina
- **THEN** their attack and defense are both 2 lower

#### Scenario: A leg kick slows

- **WHEN** `leg_kick` hits B
- **THEN** B is slowed for 2 turns, and the narrator line says B is slowed

#### Scenario: A sprint hastens

- **WHEN** A uses `sprint`
- **THEN** A is hastened for 2 turns
