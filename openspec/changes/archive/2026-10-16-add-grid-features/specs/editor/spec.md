## ADDED Requirements

### Requirement: Positional fields in the action form

The action form SHALL have `requires.self_near` and `requires.target_near` (csv of tags, warned when no shipped map
has the tag), `drag` (int) and `charge` (bool). Clearing them SHALL remove the key.

#### Scenario: Typo in a feature tag

- **WHEN** `target_near` is set to "wal"
- **THEN** lint warns that no map has a feature tagged wal
