# ai-attitudes Specification

## Purpose
TBD - created by archiving change ai-stances. Update Purpose after archive.
## Requirements
### Requirement: An attitude per fighter

The system SHALL give every fighter an attitude, one of `aggressive`, `defensive`, `passive`, `avoiding` and
`follow`. The attitude SHALL be read from the fight's override (by fighter id), else the sheet's `attitude`, else
`aggressive`; an unknown value SHALL read as `aggressive`. An attitude SHALL only shape the AI's picks (auto turns,
suggestions and playouts), never which moves the rules allow.

#### Scenario: No attitude is aggressive

- **WHEN** a sheet has no `attitude` and the fight sets none
- **THEN** its attitude reads as `aggressive` and the AI's ranked moves for it are the same as before this change

#### Scenario: The fight's override wins

- **WHEN** a sheet says `attitude: passive` and the fight's override for that fighter is `defensive`
- **THEN** its attitude reads as `defensive`

### Requirement: Harmful and harmless moves

The system SHALL count a move as harmful when its action targets an enemy with category strike, grapple, dirty or
improvised, or is an area action whose area holds an enemy. Every other move SHALL be harmless, among them
`break_free`, `back_off`, `help`, `shake_awake`, `pull_off` against someone holding an ally, and every self action.

#### Scenario: Breaking free is harmless

- **WHEN** a passive fighter is clinched by an enemy
- **THEN** `break_free` is among the AI's moves for them and no jab is

### Requirement: Passive

A passive fighter SHALL never be offered a harmful move or `flee` by the AI. It SHALL be offered an intent that walks
away from the enemies within reach. When a hit lands on a passive fighter who is cornered or pinned, they SHALL want
to yield at once, with no nerve roll.

#### Scenario: A bystander covers up

- **WHEN** a passive woman stands next to an aggressive thug and it is her turn
- **THEN** the AI picks a harmless move for her (cover up, back off or a step away) and never a slap

#### Scenario: Cornered and hit

- **WHEN** a passive man backed against a wall (cornered) is hit by a jab
- **THEN** he wants to yield, without a nerve roll

### Requirement: Avoiding

An avoiding fighter SHALL be offered only harmless moves and `flee`, and an intent that walks towards the nearest
exit away from the enemies (the safest cell on a map with no exit). When `flee` is legal, the AI SHALL pick it.

#### Scenario: Running for the door

- **WHEN** an avoiding woman stands on an exit cell of the Arena with no enemy in reach
- **THEN** the AI picks `flee` for her and she leaves the fight

#### Scenario: Heading for the door

- **WHEN** an avoiding woman is five cells from the Arena's door and an enemy is three cells away on the other side
- **THEN** the AI's move for her ends nearer the door than she started

### Requirement: Defensive

A defensive fighter SHALL be offered a harmful move only against an enemy within reach (striking or clinch) or one
in its `provoked_by`. The AI SHALL NOT offer it a move that ends nearer an enemy who is not in its `provoked_by`.

#### Scenario: Holding its ground

- **WHEN** a defensive fighter has an enemy four cells away who has never attacked it
- **THEN** none of the AI's moves for it ends nearer that enemy

#### Scenario: Answering an attack

- **WHEN** an enemy throws a bottle at a defensive fighter from four cells away, then it is the defender's turn
- **THEN** the AI's moves for the defender include closing in on that enemy

#### Scenario: In reach is enough

- **WHEN** an enemy who has never attacked a defensive fighter stands next to it
- **THEN** the AI's moves for the defender include a jab at that enemy

### Requirement: Follow

A following fighter's leader SHALL be the nearest fighter on the map on the follower's side whose attitude is
`aggressive` or `defensive`, ties broken by id. A follower SHALL be offered only harmless moves and an intent that
ends next to its leader. When the leader has run for it, the follower SHALL also be offered `flee`. With no leader on
the map, the follower SHALL play as avoiding.

#### Scenario: Staying with the rescuer

- **WHEN** a following woman is four cells from her aggressive ally and no enemy is in reach
- **THEN** the AI's move for her ends next to that ally

#### Scenario: Out with the rescuer

- **WHEN** her leader has run for it from the door and she stands on the door with nobody in reach
- **THEN** the AI picks `flee` for her

#### Scenario: Nobody to follow

- **WHEN** a following fighter has no ally on the map who is aggressive or defensive
- **THEN** the AI plays them as avoiding

### Requirement: Who attacked them

The system SHALL keep in each fighter's status `provoked_by`, the ids of the fighters who made a rolled attack
against them this fight (an opponent action, or an area action whose area held them), hit or miss, in the order they
first did, without repeats. A fixture (a trap or a turret) SHALL never be added. `provoked_by` SHALL be saved with the
fight's state and rebuilt by a replay.

#### Scenario: A miss still counts

- **WHEN** A jabs B and misses
- **THEN** B's `provoked_by` is `["a"]`

#### Scenario: A trap is no grudge

- **WHEN** a blade trap strikes B
- **THEN** B's `provoked_by` stays empty

