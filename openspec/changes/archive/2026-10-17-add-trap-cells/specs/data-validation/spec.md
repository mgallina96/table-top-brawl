## ADDED Requirements

### Requirement: Trap fields

The system SHALL accept on a cell effect `once` (a boolean) and `avoid_text` (a non-empty string without digits), and
on a legend entry `hidden` (a boolean) and `spent_name` (a non-empty string). A hidden entry SHALL be rejected unless it
doesn't block, has no cost above 1, isn't opaque and has at least one effect, with "legend '<glyph>': a hidden entry
must look like floor (no blocks, cost or opaque)".

#### Scenario: A hidden wall

- **WHEN** a legend entry has `hidden: true` and `blocks: true`
- **THEN** the map is rejected with "legend 'p': a hidden entry must look like floor (no blocks, cost or opaque)"

#### Scenario: A hidden nothing

- **WHEN** a hidden entry has no effects
- **THEN** the map is rejected, since a hidden entry needs an effect
