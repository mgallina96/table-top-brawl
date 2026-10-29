## MODIFIED Requirements

### Requirement: Sides decide allies and enemies

The system SHALL decide a fighter's side from, in order: the fight's override by fighter id, the sheet's `side`, a
shared `pack:<creature id>` for spawned creatures of one template, and otherwise no side (on their own). Two
fighters SHALL be allies only when they share a non-empty side; a fighter is always allied with itself. Every other
per-fighter map the AI keeps (lethality overrides, the anti-loop history, the recent moves, the stall clock, its
caches) SHALL be keyed by id; ties between fighters SHALL still be broken by name, so no decision depends on ids.

#### Scenario: Override beats the sheet

- **WHEN** a sheet says `side: "bar"` and the fight's overrides map that fighter's id to `"cops"`
- **THEN** the fighter's side is `"cops"`

#### Scenario: Creatures of one template stick together

- **WHEN** two wolves spawned from the `wolf` template have no `side`
- **THEN** both are on side `pack:wolf` and are allies

#### Scenario: No side means everyone is an enemy

- **WHEN** three fighters have no side, no override and no template
- **THEN** each treats the other two as enemies

#### Scenario: Ids don't move a decision

- **WHEN** the same seeded scene is suggested once with sheets whose stems equal their names and once with
  uuid-named copies of them
- **THEN** the ranked moves and their scores are identical
