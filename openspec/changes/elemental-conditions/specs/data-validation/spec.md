## MODIFIED Requirements

### Requirement: Objects

The system SHALL accept an object (common objects, the ground pool, `--object` JSON, held objects) with a
non-empty `name`, string `tags`, `requires` mapping stats to 1-10, `damage` dice from d4/d6/d8/d10/d12, a
`damage_stat` stat spec, a boolean `bleeds`, an `inflicts` list of condition entries and a `range_mod` mapping ranges to integers from -10 to 3, and SHALL
reject any other key.

#### Scenario: Inflicting an unknown condition

- **WHEN** an object has `inflicts: ["singed"]`
- **THEN** it is rejected with a message naming the unknown condition

#### Scenario: A die off the ladder

- **WHEN** an object has damage `1d7`
- **THEN** it is rejected with a message that damage must look like 1d8

#### Scenario: Unknown object key

- **WHEN** an object has `weight: 3`
- **THEN** the error is `unknown fields ['weight']`
