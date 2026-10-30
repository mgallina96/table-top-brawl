## ADDED Requirements

### Requirement: Step lists in the action form

The action form SHALL edit each step list the action may have (`before`, `always`, `on_hit`, `on_crit`, `on_miss`)
as a list of blocks, one per step: its type, its description as the block's title, a remove button and its params as
field rows generated from the step type's model (nested objects by dotted path, such as `hold.stamina` or
`resist.dc`), with the help text of each param. Adding a step SHALL offer only the types allowed in that list, on
that action's target, and not already present when the type may appear once; the new step SHALL be inserted at its
place in the order steps apply.

#### Scenario: Adding a push

- **WHEN** a push is added to the common jab's `on_hit` with 1 cell and the file is saved
- **THEN** the jab's `on_hit` ends with `{"step": "push", "cells": 1}` and nothing else in the file changed

#### Scenario: Only what fits

- **WHEN** a step is added to the `on_miss` list of the haymaker
- **THEN** the type picker offers only `condition` (on the actor), not `damage` or `push`

### Requirement: Old-format files open migrated

The system SHALL open a file holding old-format actions (common actions, creatures, sheets) with its actions
converted to the step format, mark it unsaved and say so ("old action format: save to rewrite it"); saving SHALL
write the new format in the file's own indent and newline style.

#### Scenario: An old sheet

- **WHEN** a sheet whose own action has `"set_range": "clinch"` is opened and saved
- **THEN** the saved action has `{"step": "clinch"}` in `on_hit` and no `set_range`

## MODIFIED Requirements

### Requirement: The form changes only what was touched

The system SHALL build the action form from field specs, one row per action-level and `requires` field with its help
as tooltip and in the help line on focus, plus the step lists, and SHALL write a field or a step list back only when
the user changed it; loading an action SHALL write nothing. A field emptied, unchecked or set back to its default
SHALL be removed, pruning parents left empty; a step list left empty SHALL be removed.

#### Scenario: Browsing changes nothing

- **WHEN** every action is selected in turn without edits
- **THEN** no file is marked unsaved

#### Scenario: Every schema field has a row

- **WHEN** the form is built
- **THEN** every action field, `roll` and `requires` key the schema knows has a row with help text, and every param
  of every step type has a row with help text in that type's block

### Requirement: Toggle sections keep their values

The system SHALL show `roll` as a section switched on and off (off: the action has no roll), and SHALL stash a step's
params when it is removed from a list, restoring them when a step of the same type is added back to that list in the
same session, as for the `roll` section switched off and on again.

#### Scenario: Off and on again

- **WHEN** a compel step is removed from an action's `on_hit` and a compel step is added back
- **THEN** its previous values are back

### Requirement: Condition rows

The system SHALL show the margin box (`min_margin`) of a step only where a roll decides (`on_hit` and `on_crit` of an
action with a `roll`), except when a margin is already filled in, and SHALL edit a `submission` step's hold
conditions as rows of condition and turns.

#### Scenario: No margin on a miss

- **WHEN** a haymaker's `on_miss` condition step is shown
- **THEN** it has no margin box, while its `on_hit` condition step does

### Requirement: Movement fields in the forms

The action form SHALL offer the `dash` step in `before`, the `disengage` and `push` steps (`cells`) in `on_hit`, and
the sheet and creature forms a `speed` field (int, empty = the AGI formula, whose value is shown in the help).
Clearing `speed` or removing the step SHALL remove the key. Lint SHALL report the data-validation errors for them.

#### Scenario: Speed left to the formula

- **WHEN** a sheet with AGI 7 has its speed field cleared
- **THEN** the saved sheet has no `speed` key and the help says the speed is 4

### Requirement: Positional fields in the action form

The action form SHALL have `requires.self_near` and `requires.target_near` (csv of tags, warned when no map the editor
holds, saved or not, has a feature with the tag), `roll.charge` (bool) and offer the `drag` step (`cells`). Clearing
them SHALL remove the key.

#### Scenario: Typo in a feature tag

- **WHEN** `target_near` is set to "wal"
- **THEN** lint warns that no map has a feature tagged wal

#### Scenario: A tag from an unsaved map

- **WHEN** a legend entry tagged `tree` is added to a map and not saved, and an action's `self_near` is set to "tree"
- **THEN** the action lint has no warning about the tag
