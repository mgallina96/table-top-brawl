## MODIFIED Requirements

### Requirement: Creature templates

Every `.json` file under `data/common/creatures/` (or the path given) SHALL hold a `creatures` list. Each template SHALL be
`{id, name, stats}` plus the optional `creature_type` (default humanoid), `actions` (default none), `description`,
`initiative`, `willing_to_yield`, `hp`, `stamina`, `speed`, `notes`, `tags`, `side`, `lethality` and `fixed`. Templates SHALL be validated on load: a snake_case id unique across
files, exactly the six stats, positive hp/stamina, and initiative ≥ 0. A template's own action SHALL not reuse the id of
a common action its type already has, and SHALL have a description.

#### Scenario: Unknown field

- **WHEN** a template has a `color` field
- **THEN** loading fails with "unknown fields ['color']"
