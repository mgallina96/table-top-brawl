## ADDED Requirements

### Requirement: Create a fighter

The editor SHALL create a fighter sheet from a name, a tier and a style, with stats at the tier's budget, initiative, HP
and stamina as the character builder computes them, a fresh status and no own actions. It SHALL refuse an empty name, a
name another sheet already uses and a name whose file already exists. The sheet SHALL appear in the tree at once and its
file SHALL be written only on save.

#### Scenario: New fighter saved

- **WHEN** the user creates "Dock Worker" (tier fit, style brawler) and saves
- **THEN** `data/fighters/dock_worker.json` exists, the engine loads it, and the sheet lint reports no errors

#### Scenario: Not saved, not written

- **WHEN** the user creates a fighter and quits discarding changes
- **THEN** no file is written

#### Scenario: Taken name

- **WHEN** the user creates a fighter named like an existing sheet
- **THEN** the dialog refuses it and says why

### Requirement: Create a creature

The editor SHALL create a creature template from an id, a name, a creature type and a target file in the common
creatures folder (an existing one or a new file name), with every stat at 5 and no actions. It SHALL refuse an id that
isn't snake_case or that another creature already uses. The template SHALL be written on save.

#### Scenario: New creature saved

- **WHEN** the user creates `rat_king` in a new file `vermin.json` and saves
- **THEN** the file holds the template, it passes the creature check, and it can be spawned

#### Scenario: Taken id

- **WHEN** the user creates a creature with the id `wolf`
- **THEN** the dialog refuses it

### Requirement: Delete a fighter or a creature

The editor SHALL delete the selected fighter or creature after a confirmation; it SHALL disappear from the tree and the
matchup lists at once, and the file or template entry SHALL be removed only on save. A sheet in the middle of a fight
SHALL need a second confirmation. Cancelling SHALL change nothing.

#### Scenario: Deleted on save

- **WHEN** the user deletes a sheet and saves
- **THEN** its file is gone, and it was still there before the save

#### Scenario: Cancelled

- **WHEN** the user deletes a creature but answers no
- **THEN** the creature is still in the tree and in its file

#### Scenario: Mid-fight sheet

- **WHEN** the user deletes a sheet whose current status differs from its starting status
- **THEN** a second confirmation is asked before it is removed

### Requirement: Duplicate a fighter or a creature

The editor SHALL duplicate the selected fighter (new unique name and file, same stats and actions, fresh status) or
creature (new unique id and name, same file), written on save.

#### Scenario: Duplicate a creature

- **WHEN** the user duplicates the wolf and saves
- **THEN** the file holds a second template with a new id and the same stats and actions

### Requirement: Matchup lists follow the characters

The attacker and defender lists SHALL be rebuilt when a fighter or creature is added, renamed or deleted, and SHALL
identify characters by a stable key so that a selection keeps pointing to the same character; a deleted selection SHALL
fall back to the every-stat-5 opponent.

#### Scenario: Delete keeps the other selection

- **WHEN** Pete is the selected defender and another sheet listed before him is deleted
- **THEN** Pete is still the selected defender

#### Scenario: Selected one deleted

- **WHEN** the selected defender's sheet is deleted
- **THEN** the defender becomes "every stat 5"
