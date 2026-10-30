## ADDED Requirements

### Requirement: The manual covers fire, water and poison

The manual's rules page SHALL list `burning`, `wet` and `poisoned` in its condition table and explain the cancel rule,
putting out, the spread in a clinch and slippery in a short passage; the objects page SHALL describe `inflicts` and the
new objects; the maps page SHALL name the fire and wet cells; the creatures page the burns and poisons; the fight
screen page the roster example and the marker colours. The generated object-field and step references SHALL list
`inflicts` and the condition help.

#### Scenario: The generated sections are current

- **WHEN** `docs/manual/generate.py` runs after this change
- **THEN** the object fields include `inflicts` and `tests/test_manual.py` passes

#### Scenario: The table

- **WHEN** a reader looks up `burning` in `docs/manual/rules.md`
- **THEN** the row says 4 turns, 1 HP per instance, and the passage after the table says how to put it out
