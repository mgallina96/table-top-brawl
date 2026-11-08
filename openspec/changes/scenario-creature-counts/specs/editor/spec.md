## MODIFIED Requirements

### Requirement: Placing a scenario's entries on its map

The scenario form SHALL draw the scenario's map with the editor's tileset:
- presets as fighter labels, slots as `S1`, `S2`…, and objects by the tileset's object rules;
- slot zones and presets' zones shaded;
- the selected wave's fighters, and the zone of the selected objective or trigger.

It SHALL draw the whole map whenever its 2 x width by height cells fit the placer, and the overview only when they
don't.

On the placer:
- `f`, `s` and `o` SHALL add a preset (to the selected wave when one is selected), a slot or an object on the cursor
  cell, and `w` SHALL add a wave;
- Enter or a click SHALL move the selected entry there, except a preset with a `count` above 1, which SHALL be refused
  with a notice to mark a zone;
- `z` SHALL mark the zone of the selected slot (for every slot of its side), objective, trigger, wave fighter or preset
  (which loses its `at`);
- `c` SHALL clear a slot's cell and zone;
- Delete SHALL remove the selected entry.

A blocking or taken cell SHALL be refused. Each edit SHALL be one undo step.

#### Scenario: Adding a guard dog

- **WHEN** the cursor is on 22,4 of the alley and `f` picks the creature `guard_dog`
- **THEN** the scenario gains `{"creature": "guard_dog", "at": [22, 4]}` and the placer draws it there

#### Scenario: A zone for the players

- **WHEN** slot S1 (side `players`) is selected and `z` marks 1,3 and 4,6
- **THEN** S1 and every other `players` slot get `"zone": [1, 3, 4, 6]` and no `at`

#### Scenario: A wall cell

- **WHEN** Enter is pressed with a preset selected and the cursor on the alley's wall at 0,0
- **THEN** nothing moves and the reason is shown

#### Scenario: Undo

- **WHEN** an object is added and ctrl+z is pressed
- **THEN** the scenario is as it was and the file isn't dirty

#### Scenario: Night Alley whole at 200x50

- **WHEN** Dogs in the Alley is opened in an editor sized 200x50
- **THEN** the placer draws all 32x12 cells of Night Alley, none cut off

#### Scenario: A zone for a preset

- **WHEN** a guard dog preset at 22,4 is selected and `z` marks 20,3 and 23,5
- **THEN** the preset has `"zone": [20, 3, 23, 5]` and no `at`, and the placer shades that zone

#### Scenario: Moving a counted preset

- **WHEN** a preset with `"count": 6` in a zone is selected and Enter is pressed on a free cell
- **THEN** the preset keeps its zone and a notice says to mark a zone

## ADDED Requirements

### Requirement: A count in the scenario form

The scenario form SHALL show a `count` field for a preset or a wave fighter that is a creature, and not for a sheet, a
slot or an object. A whole number above 1 SHALL be written as the entry's `count`, empty or 1 SHALL remove the key, each
change SHALL be one undo step, and a value the schema refuses SHALL show as a problem. The entry list SHALL show a
counted entry as its creature's name with "×" and the count, and later entries' labels SHALL be numbered as the fight
will number them.

#### Scenario: Six guard dogs

- **WHEN** a guard dog preset in a zone is selected and 6 is typed in its `count` field
- **THEN** the entry has `"count": 6` and the entry list shows "Guard dog ×6" with its zone

#### Scenario: Back to one

- **WHEN** the `count` field of that entry is emptied
- **THEN** the entry has no `count` key

#### Scenario: Not for a sheet

- **WHEN** a preset with a `sheet` is selected
- **THEN** the `count` field is hidden

#### Scenario: The next label

- **WHEN** a guard dog preset has `"count": 3` and another guard dog preset follows it
- **THEN** the second entry's label is "Guard dog 4"

#### Scenario: A count needs a zone

- **WHEN** a preset at 22,4 is given a count of 2
- **THEN** the form shows the schema's problem for that entry, and it clears when `z` marks a zone
