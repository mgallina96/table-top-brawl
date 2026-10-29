## MODIFIED Requirements

### Requirement: States in bands

The system SHALL describe each side's state with raw numbers (hp, max_hp, stamina, max_stamina, knockdowns,
bleeding stacks, conditions, holding, range, pinned_by, dead) and with bands a narrator can use: `hp_band` is
`dead`, `down` (HP 0 or less), `fresh` (above 75% of max), `hurt` (above 45%), `badly hurt` (above 20%) or
`barely standing`; `stamina_band` is `fresh` (above 60%), `tiring` (above 25%) or `exhausted`. `range` and
`pinned_by` SHALL be derived from the fight state when the record is made: `range` maps each other fighter within
reach to `striking` or `clinch` (a fighter left out is apart), `pinned_by` is the holder of the pin on them or null,
and `conditions` includes `pinned` while a pin holds them.

#### Scenario: Badly hurt

- **WHEN** a fighter has 6 of 20 HP
- **THEN** their `hp_band` is `badly hurt`

#### Scenario: Locked together

- **WHEN** A lands `grab` on B, and C stands four cells from both
- **THEN** the target state's `range` has A as clinch and no entry for C, and the summary says "they are locked
  together"
