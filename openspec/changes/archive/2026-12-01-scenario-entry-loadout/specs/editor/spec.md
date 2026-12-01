## ADDED Requirements

### Requirement: A loadout in the scenario form

The scenario form SHALL show `holding`, `pack` and `worn` fields for a preset or a wave fighter, and not for a slot or an
object. `holding` SHALL be a choice of the common objects with a blank that means the sheet's or creature's own; `pack`
and `worn` SHALL take common objects by name, comma separated, and empty SHALL mean the sheet's or creature's own. A
field's value SHALL be written as the entry's key as the object records, blank or empty SHALL remove the key, each change
SHALL be one undo step, a name that isn't an object SHALL write nothing, and a personal object already in the file SHALL
be kept by its name.

#### Scenario: Arming a wave

- **WHEN** a wave fighter is selected and "kitchen knife" is chosen in its `holding` field
- **THEN** the entry's `holding` is the common kitchen knife's record

#### Scenario: A pack by names

- **WHEN** a preset is selected and "bandage, painkillers" is typed in its `pack` field
- **THEN** the entry's `pack` is those two common objects' records

#### Scenario: Back to their own

- **WHEN** the `pack` field of that entry is emptied
- **THEN** the entry has no `pack` key

#### Scenario: Not an object yet

- **WHEN** "bandag" is typed in an entry's `worn` field
- **THEN** the entry's `worn` doesn't change

#### Scenario: One undo

- **WHEN** a `holding` is chosen and undo is pressed
- **THEN** the entry has no `holding` key

#### Scenario: A personal object kept

- **WHEN** a preset whose file gives it a `holding` that isn't a common object is opened, and saved with no change
- **THEN** the file's `holding` is unchanged, and the field shows the object's name

#### Scenario: Not for a slot

- **WHEN** a slot is selected
- **THEN** the `holding`, `pack` and `worn` fields are hidden
