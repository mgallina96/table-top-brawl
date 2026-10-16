# editor Specification

## Purpose

The editor (`editor.py`, Textual) edits the common actions, creature templates and fighter sheets in one app: a
tree of every action by owner and category, a form generated from field specs (with help on every field), a JSON
tab, live lint, balance figures for the open action and a strength rating for the open character. It saves only
what was changed, keeps each file's formatting and never overwrites a running fight's state.
## Requirements
### Requirement: Files are loaded raw and saved in their own format

The system SHALL load every common actions file, creatures file and fighter sheet as raw JSON (not through the
engine's loaders), and SHALL save each file atomically with its own indent, newline style and final newline.

#### Scenario: Round trip

- **WHEN** a file is loaded and saved without changes to its data
- **THEN** its text is byte-for-byte what it was

### Requirement: A tree of actions by owner and category

The system SHALL show common files, creatures and fighters in a tree, each owner's actions grouped by category and
sorted by id, keeping opened categories open after a rebuild and moving an action when its id or category changes.

#### Scenario: Category change moves the action

- **WHEN** an action's category is changed in the form
- **THEN** it appears under its new category node

### Requirement: The form changes only what was touched

The system SHALL build the action form from field specs, one row per schema field with its help as tooltip and in
the help line on focus, and SHALL write a field back only when the user changed it; loading an action SHALL write
nothing. A field emptied, unchecked or set back to its default SHALL be removed, pruning parents left empty (an
emptied `submission` object becomes `true`).

#### Scenario: Browsing changes nothing

- **WHEN** every action is selected in turn without edits
- **THEN** no file is marked unsaved

#### Scenario: Every schema field has a row

- **WHEN** the form is built
- **THEN** every action field and nested key the schema knows has a row with help text

### Requirement: Toggle sections keep their values

The system SHALL show `submission`, `compel` and `interrupt` as sections switched on and off, stash a section's
value when switched off and restore it when switched back on.

#### Scenario: Off and on again

- **WHEN** a compel section is switched off and on
- **THEN** its previous values are back

### Requirement: Condition rows

The system SHALL edit condition lists as rows of condition, margin and turns, and SHALL hide the margin box where no
roll decides (on_miss_self, a hold's conditions, and self_conditions of a self action not rolled against clinchers),
except when a margin is already filled in.

#### Scenario: No margin on a miss

- **WHEN** a haymaker's on_miss_self row is shown
- **THEN** it has no margin box, while its on_hit rows do

### Requirement: JSON tab

The system SHALL show the open action as JSON and replace it in place when applied; for a character it SHALL show
everything but `actions` and `current_status` and keep those two when applied, and for a sheet show
`current_status` below, read-only.

#### Scenario: A sheet's fight state

- **WHEN** a mid-fight sheet is opened in the JSON tab
- **THEN** its current status appears read-only under the editable JSON, which doesn't contain it

### Requirement: Lint blocks saving

The system SHALL show errors and warnings for the open action or character, and ctrl+s SHALL refuse to save while
any changed file has an action or character with errors, listing the first ones.

#### Scenario: Duplicate id refused

- **WHEN** an action's id is changed to an id that already exists in the pool and ctrl+s is pressed
- **THEN** the error "duplicate id" is shown and the file is not written

### Requirement: New, copy and delete

The system SHALL add a new action to the highlighted owner (with the category of the highlighted category node, or
of the action being edited), copy the open action with a unique id, and delete it after confirmation.

#### Scenario: New in a category

- **WHEN** the "grapple" node of the common pool is highlighted and ctrl+n is pressed
- **THEN** a new action with category grapple is added to that file

### Requirement: Sheets keep the fight state on save

The system SHALL re-read a sheet before saving it and write everything the editor holds except `current_status`:
that SHALL become the new starting status when it was still equal to the starting status as loaded or the user asked
for a reset, and SHALL otherwise be kept as found on disk.

#### Scenario: Mid-fight sheet

- **WHEN** a mid-fight sheet's STR is changed and saved
- **THEN** its current status is kept; after "Reset current status" and saving again it equals the starting status

### Requirement: Common files are mirrored

The system SHALL also write each saved common actions file into the mirror folder (the skill's references) unless
mirroring is off, and SHALL make the engine reread the common folders after saving.

#### Scenario: Mirror on save

- **WHEN** a common actions file is saved
- **THEN** the same text is written to the mirror folder

### Requirement: Character forms

The system SHALL edit fighter sheets and creature templates in their own forms, with an explicit true/false field
that has a default when absent, a held object chosen from the common objects or kept as the sheet's own object, and
SHALL recompute a sheet's starting HP and stamina from END when they were the builder's formula. Renaming SHALL
rebuild the matchup lists, keeping their selection.

#### Scenario: END changes HP

- **WHEN** a sheet's END goes from 5 to 6 and its HP was 18 + 2×END
- **THEN** its starting max HP becomes 30

#### Scenario: Rename updates the lists

- **WHEN** a fighter is renamed
- **THEN** the defender list shows the new name and still selects that fighter

### Requirement: Balance figures in the background

The system SHALL compute the open action's figures (against the chosen attacker and defender) in a background
worker 0.3 s after the last edit, one simulation at a time, drop results of older edits, cache peer figures by peer
and matchup, and ignore results that arrive after the screen is gone.

#### Scenario: Results after shutdown

- **WHEN** a stats worker finishes while the app is closing
- **THEN** nothing fails

### Requirement: Strength panel

The system SHALL rate the open character in a background worker 0.6 s after the last edit, showing progress per
rung, caching results by character and pool, aborting stale runs, refusing while the character has errors, and
showing an error message when the duels fail.

#### Scenario: Rating a creature

- **WHEN** a creature is opened and left alone
- **THEN** its strength level, rungs and breakdown appear in the right panel

### Requirement: Quitting with unsaved changes asks

The system SHALL ask for confirmation before quitting with ctrl+q while files are unsaved.

#### Scenario: Unsaved quit

- **WHEN** ctrl+q is pressed with an unsaved file
- **THEN** a confirmation names the unsaved files

### Requirement: Movement fields in the forms

The action form SHALL have a `move` field (enum: none, dash, disengage) and a `push` field (int), and the sheet and
creature forms a `speed` field (int, empty = the AGI formula, whose value is shown in the help). Clearing them SHALL
remove the key. Lint SHALL report the data-validation errors for them.

#### Scenario: Speed left to the formula

- **WHEN** a sheet with AGI 7 has its speed field cleared
- **THEN** the saved sheet has no `speed` key and the help says the speed is 4

### Requirement: Positional fields in the action form

The action form SHALL have `requires.self_near` and `requires.target_near` (csv of tags, warned when no shipped map
has the tag), `drag` (int) and `charge` (bool). Clearing them SHALL remove the key.

#### Scenario: Typo in a feature tag

- **WHEN** `target_near` is set to "wal"
- **THEN** lint warns that no map has a feature tagged wal
