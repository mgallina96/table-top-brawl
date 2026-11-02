## MODIFIED Requirements

### Requirement: Common files are mirrored

The system SHALL also write each saved common actions file of the base setting's own folder into the mirror folder
(the skill's `references/common_actions/`) and each saved common objects file of it into its sibling
`references/common_objects/`, unless mirroring is off; a common file saved into another setting's own folder SHALL not
be mirrored. It SHALL make the engine reread the common folders after saving, and SHALL remove a mirrored file whose
base source was deleted.

#### Scenario: Mirror on save

- **WHEN** a common actions file is saved with the base setting active
- **THEN** the same text is written to the mirror folder

#### Scenario: Objects mirrored

- **WHEN** base's objects file is saved after an edit
- **THEN** the same text is written to `references/common_objects/objects.json`

#### Scenario: Not from another setting

- **WHEN** an action is saved with modern-city active
- **THEN** nothing is written to the mirror folder

## ADDED Requirements

### Requirement: The editor works in a setting

`uv run editor` SHALL open the active setting (`--setting NAME`, else as every program chooses it), and its header
SHALL name it. Every list SHALL show the setting's merged library; a record that comes from an ancestor SHALL be dimmed
and say which setting it comes from ("from base"), and an own record that replaces an inherited one SHALL say
"overrides base". A new record SHALL be saved into the active setting's own folder.

#### Scenario: Inherited actions

- **WHEN** the editor opens modern-city and the actions list shows `jab`, which only base defines
- **THEN** `jab` is dimmed and marked "from base"

#### Scenario: A new sheet

- **WHEN** a new sheet is created and saved with modern-city active
- **THEN** its file is in `data/settings/modern-city/fighters/`, and base is unchanged

### Requirement: Saving an inherited record overrides it

Saving an inherited record SHALL write it into the active setting's own folder and leave the ancestor's file as it
was: a one-file record with the same file name in the same relative subfolder; a common pool entry into the setting's
own pool file of that kind (`common/actions/actions.json`, `common/objects/objects.json` or
`common/creatures/creatures.json`, created when missing). The record SHALL then be marked as overriding.

#### Scenario: Changing a base action in a child

- **WHEN** with modern-city active, `jab`'s cost is changed and saved
- **THEN** `data/settings/modern-city/common/actions/actions.json` holds the new `jab`, base's `jab` is unchanged, and
  `jab` is marked "overrides base"

#### Scenario: Changing a base map in a child

- **WHEN** with the child active, a map inherited from `base/maps/<uuid>.json` is edited and saved
- **THEN** the child has `maps/<uuid>.json` with the edit, and base's file is unchanged

### Requirement: Deleting an inherited record hides it

Deleting an own record that overrides an inherited one SHALL remove the own copy, and the inherited record SHALL show
again. Deleting an inherited record SHALL ask "Hide <name> in this setting?" and, when confirmed, add its
`<kind>/<key>` to the active setting's `hide` in `setting.json` (keeping the file's indent and newline); the record
SHALL then be gone from the lists.

#### Scenario: Dropping an override

- **WHEN** with modern-city active, the overriding `jab` is deleted
- **THEN** modern-city's `jab` entry is removed, and base's `jab` shows again, marked "from base"

#### Scenario: Hiding a base creature

- **WHEN** with modern-city active, the inherited creature `siege_mech` is deleted and the question confirmed
- **THEN** modern-city's `setting.json` has `"creatures/siege_mech"` in `hide`, and base's creatures file is unchanged
