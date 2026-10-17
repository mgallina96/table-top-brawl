## MODIFIED Requirements

### Requirement: Sheets checked at two levels

The system SHALL, when loading a sheet, require `name`, `stats`, `actions` and `starting_status`, each of the six
stats present as an integer 0-20 (extra stat keys tolerated), own actions that pass the load-time check, a known
`creature_type`, snake_case `tags` and a valid `side`/`lethality`, while leaving prose keys free; a `current_status`
SHALL be optional. For the editor and the data tests the system SHALL additionally require exactly the six stats, a
non-empty name, unique own action ids, an integer `initiative` if present, a boolean `willing_to_yield`, statuses with
hp, max_hp, stamina, max_stamina, conditions, range, holding, pinned_by, submission_progress and low_hp_checked,
stamina between 0 and max_stamina, hp not above max_hp, only known conditions, ranges that are apart/striking/clinch, a
valid held object, and a fresh starting status (full HP, no conditions). Status keys the engine adds during a fight
(knockdowns, submission_hold, compelled, ...) SHALL be allowed. A sheet that still has a `current_status` SHALL get
the warning `current_status is left over from before fight states: only resuming an old fight reads it`, and the data
tests SHALL require that no shipped sheet has one.

#### Scenario: Load messages

- **WHEN** a sheet file is `{}`
- **THEN** loading fails with `missing 'name'`

#### Scenario: Stat out of range at load

- **WHEN** a sheet's STR is 21
- **THEN** loading fails with `stat STR must be an integer 0-20, got 21`

#### Scenario: Load stays lenient

- **WHEN** a sheet has an extra stat `LCK` and an unknown condition in its starting status
- **THEN** it loads, but the editor's check reports `unknown stats ['LCK']`

#### Scenario: Not a fresh start

- **WHEN** a sheet's starting status has hp 10 of 20
- **THEN** the editor's check reports `starting_status must be fresh (full HP, no conditions)`

#### Scenario: No current status

- **WHEN** a sheet has no `current_status`
- **THEN** it loads and the editor's check reports nothing about it

#### Scenario: A leftover current status

- **WHEN** a sheet still has a `current_status` with `knockdowns` and `submission_hold`
- **THEN** the editor's check has no error and warns that the current status is left over

### Requirement: Readable messages

The system SHALL report errors as one-line messages in the project's wording: the field's dotted path followed
by what is wrong (`cost must be an integer >= 0`), a list field's name followed by a colon for a problem in one
of its entries (`on_hit: unknown condition 'x'`), `missing '<path>'` for a required field, and unknown keys
grouped per object.

#### Scenario: Missing nested field

- **WHEN** a starting status lacks `low_hp_checked`
- **THEN** the message is `missing 'starting_status.low_hp_checked'`
