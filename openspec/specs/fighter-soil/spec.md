# fighter-soil Specification

## Purpose
TBD - created by archiving change soiled-fighters. Update Purpose after archive.
## Requirements
### Requirement: Damage soils a fighter by its type

Every `Damaged` part a fighter actually takes (after immunity and halving) SHALL add its amount to the fighter's
status `soil` under the part's look (`vocab.SOIL_LOOKS`: `blunt`, `slashing`, `piercing` and `bleed` to `blood`,
`fire` to `burnt`, `acid` to `acid`, `poison` to `poison`), each look capped at the fighter's max HP. Untyped HP
costs (a `self_damage` step, an object's `hurt`) SHALL add nothing. A status without `soil` SHALL read as clean.
Soil SHALL change no rule, no roll and no AI decision.

#### Scenario: A cut and a burn

- **WHEN** a fighter takes a hit of 5 slashing damage and then 3 HP from a burning tick
- **THEN** their soil is `{"blood": 5, "burnt": 3}`

#### Scenario: What was taken, not what was rolled

- **WHEN** a fighter resistant to fire takes a hit rolled as 6 fire damage
- **THEN** their soil's `burnt` grows by 3

#### Scenario: Immune stays clean

- **WHEN** a fighter immune to acid steps into acid and fails the check
- **THEN** their soil has no `acid`

#### Scenario: A price is not dirt

- **WHEN** an actor pays `{"step": "self_damage", "hp": 2}`
- **THEN** their soil is unchanged

#### Scenario: Capped

- **WHEN** a fighter of 20 max HP with `{"blood": 18}` takes 5 piercing damage
- **THEN** their soil's `blood` is 20

#### Scenario: Same dice

- **WHEN** a seeded fight is played with soil being kept
- **THEN** it draws the dice it drew before this change

### Requirement: Healing cleans at random

Every HP a fighter gets back through `restore_hp()` SHALL take one point of soil off one look, picked at random with
weights the looks' current amounts, until the HP or the soil runs out. The picks SHALL come from a generator seeded by
the fighter's id, their soil before and the amount, never from the fight's dice, so a replay cleans the same looks.
A rest (`rest.slept()`) and a tournament's recovery between rounds, with full recovery or without, SHALL
leave the fighter clean.

#### Scenario: A small heal

- **WHEN** a fighter with `{"blood": 6, "burnt": 2}` is healed 3 HP
- **THEN** their soil totals 5, each look is at most what it was, and replaying the fight gives the same soil

#### Scenario: More heal than dirt

- **WHEN** a fighter with `{"acid": 2}` is healed 7 HP
- **THEN** their soil is empty

#### Scenario: A night's sleep

- **WHEN** a world's rest gives a soiled fighter their HP back
- **THEN** their status has no soil

#### Scenario: Between matches

- **WHEN** `recover()` gives a fighter of 20 max HP with `{"blood": 14, "burnt": 3}` 10 HP back
- **THEN** their status has no soil

### Requirement: Soil is carried like HP

Soil SHALL be saved in `fight.state`, replayed and undone with the fight, and carried with the status wherever HP is
carried (a campaign's next fight, a world's chronicle); a tournament's next round starts clean ("Healing cleans at random").

#### Scenario: Undo

- **WHEN** a session plays a hit that soils a fighter and then undoes it
- **THEN** the fighter's soil is what it was before the hit

#### Scenario: Into the next fight

- **WHEN** a campaign carries a soiled fighter into its next fight
- **THEN** the next fight's opening status has the same soil

