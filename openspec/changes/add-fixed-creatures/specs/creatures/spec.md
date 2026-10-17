## ADDED Requirements

### Requirement: Fixed creatures

The system SHALL treat a character with `fixed: true` (from its template, copied to instances, or on a sheet) as a
fixture: its pool SHALL be its own actions only; it SHALL never move (`move_block()` says "fixed") and SHALL never be
moved (a push moves it nothing and reports the whole push as `push_blocked`; a drag or a throw on it SHALL be refused
with "<name> can't be moved"); actions that clinch, pin, hold, submit or drag it SHALL be refused with "<name> can't
be grappled" and compulsions on it with "<name> can't be compelled"; it SHALL hold no zone of control and SHALL not
flank; it SHALL make no low-HP nerve check (no die drawn) and SHALL never want to yield.

#### Scenario: Only its own actions

- **WHEN** the blade trap's actions are listed
- **THEN** they are exactly its own (`swing`), with no common action

#### Scenario: A shove does nothing

- **WHEN** A lands shove on the blade trap
- **THEN** the trap stays on its cell and the outcome reports push_blocked 1

#### Scenario: No grapple

- **WHEN** A tries tackle on the crossbow turret
- **THEN** it is refused with "Crossbow turret can't be grappled"

#### Scenario: Walking past

- **WHEN** A starts next to the blade trap, with no other enemy near, and asks for a cell 3 steps away
- **THEN** the move is legal: the trap holds no zone of control

#### Scenario: No nerve

- **WHEN** the blade trap falls below 30% HP with a scripted RNG
- **THEN** no nerve die is drawn and it doesn't want to yield

## MODIFIED Requirements

### Requirement: Creature types

Every character SHALL have a creature type, `humanoid`, `beast` or `construct`, and a sheet without `creature_type`
SHALL be humanoid. `requires.self_type` and `requires.target_type` SHALL list the types an action is open to, for the
actor and the defender (any of them).

#### Scenario: Default type

- **WHEN** a sheet has no `creature_type`
- **THEN** it is treated as humanoid

#### Scenario: Humanoid-only target

- **WHEN** `arm_bar` (target_type humanoid) is tried on a beast
- **THEN** it is refused ("defender is not humanoid")

#### Scenario: Not on a construct

- **WHEN** `arm_bar` is tried on the blade trap (a construct)
- **THEN** it is refused ("defender is not humanoid")
