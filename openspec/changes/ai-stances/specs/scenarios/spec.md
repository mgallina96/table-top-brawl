## ADDED Requirements

### Requirement: Attitude of presets and wave fighters

A scenario preset and a wave fighter SHALL accept an optional `attitude` (one of aggressive, defensive, passive,
avoiding, follow); scenario setup SHALL put it in the fight's attitude overrides for that fighter. An unknown value
SHALL be a lint error naming the five.

#### Scenario: A hostage to lead out

- **WHEN** a scenario's preset `hostage` is the `woman` creature with `attitude: follow` on the players' side
- **THEN** once the fight starts the hostage's attitude reads as `follow`

#### Scenario: A typo

- **WHEN** a preset says `attitude: scared`
- **THEN** the scenario lint reports an error for it
