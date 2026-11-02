## MODIFIED Requirements

### Requirement: Common data folders

The system SHALL load the common actions, objects and creatures from a folder (or a single file) by reading
every `.json` file under it, subfolders included, in path order, skipping hidden files and folders. Each file
SHALL be an object holding the list (`actions`, `objects` or `creatures`) plus only `_`-prefixed notes. A file
that isn't valid JSON, lacks the list, or has another top-level key SHALL stop loading with an error naming the file.
An entry that repeats an entry (action id, object name ignoring case, creature id) already seen in the same setting's
own folder, in the same or another file, SHALL stop loading with an error naming the file or files; an entry that
repeats one of an ancestor setting SHALL replace it (settings: inheritance). Validation errors SHALL name the file the
entry came from.

#### Scenario: Duplicate across files

- **WHEN** two files under one setting's `common/actions/` both define the id `jab`
- **THEN** loading fails with `duplicate 'jab' in <first file> and <second file>`

#### Scenario: Same id in a parent

- **WHEN** base's `common/actions/` and the child setting's `common/actions/` both define the id `jab`
- **THEN** the child loads with its own `jab`, and no duplicate is reported

#### Scenario: Notes are allowed

- **WHEN** a file has `{"_doc": "...", "actions": [...]}`
- **THEN** it loads

### Requirement: Skill mirror stays equal

The system SHALL keep the brawl-character skill's `references/common_actions/` and `references/common_objects/`
identical, file for file, to the base setting's `data/settings/base/common/actions/` and
`data/settings/base/common/objects/`, and the data tests SHALL fail when they differ. Other settings' common files
SHALL not be mirrored.

#### Scenario: Editor save mirrors

- **WHEN** a common action file of the base setting is saved in the editor
- **THEN** the same file is written to the skill's mirror folder and the mirror test passes

#### Scenario: Another setting's actions

- **WHEN** a common action file of modern-city's own folder is saved in the editor
- **THEN** the mirror folder is unchanged
