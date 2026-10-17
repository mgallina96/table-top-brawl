## MODIFIED Requirements

### Requirement: Creature templates

The system SHALL accept a creature template with a snake_case `id`, a non-empty `name`, a known `creature_type`
(default humanoid), stats with exactly STR, AGI, END, TEC, WIT, NRV as integers 0-20, own actions with unique
string ids that pass the load-time check, `hp`/`stamina` of at least 1, `initiative` of at least 0, a boolean
`willing_to_yield`, snake_case `tags`, a non-empty `side`, a known `lethality`, a boolean `fixed`, optional prose
`description` and `notes`, and nothing else. A fixed template SHALL have at least one own action; `speed` on a fixed
template SHALL be a lint warning (it is ignored).

#### Scenario: Missing stats

- **WHEN** a template's stats are `{"STR": 5}`
- **THEN** the error says stats must have exactly STR, AGI, END, TEC, WIT, NRV

#### Scenario: Unknown template field

- **WHEN** the wolf template gets `color: "grey"`
- **THEN** the error is `unknown fields ['color']`

#### Scenario: A trap that does nothing

- **WHEN** a template has `fixed: true` and no actions
- **THEN** the creature lint reports the error "a fixed creature needs its own actions"
