## ADDED Requirements

### Requirement: Editing attitudes

The editor's sheet and creature forms SHALL have an `attitude` select (blank for none, then the five attitudes) next to
lethality, and the scenario editor's preset and wave fighter rows SHALL have one too; a blank select SHALL remove the
key on save.

#### Scenario: Making a creature avoid

- **WHEN** the woman's attitude is set to `avoiding` in the creature form and saved
- **THEN** the template in `people.json` has `attitude: avoiding`

#### Scenario: Clearing it

- **WHEN** a preset's attitude select is set to blank and the scenario is saved
- **THEN** the preset has no `attitude` key
