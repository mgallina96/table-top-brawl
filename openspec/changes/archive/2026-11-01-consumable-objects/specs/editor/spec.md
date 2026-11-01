## MODIFIED Requirements

### Requirement: Objects in the editor

The editor SHALL list every object of the common objects folder under an "Objects" group after Fighters, one node per
object (with its file when the folder has more than one). Highlighting one SHALL show an object form with help on every
field:
- name;
- tags, comma separated;
- `requires` (a minimum per stat, empty = removed);
- `damage` (dice);
- `damage_stat`;
- `bleeds` (default false);
- `inflicts` (condition rows with `min_margin` and `turns`, empty = removed);
- `range_mod` (rows of distance and to-hit modifier, empty = removed);
- `uses` (an integer, empty = removed);
- `use`, as five rows: `heal` (dice), `stamina` (an integer, negative takes), `remove` (conditions), `gives` (condition
  rows with `turns` and an optional check: a stat and a dc) and `hurt` (HP, with an optional check), each empty one
  left out of `use` and `use` removed when all are empty.

Every `schema.GameObject` field but `at` SHALL have a row, and only touched fields SHALL be written. New SHALL ask for a
name and a file, and refuse a name another object has, in any case.

The right panel SHALL show `balance.lint_object()`; ctrl+s SHALL refuse while a changed object has errors. Saving an
objects file SHALL write it in its own format, mirror it into the skill's `references/common_objects/` (unless
mirroring is off) and make the engine reread the common objects.

The scenario lint SHALL use the editor's in-memory objects, so a renamed or deleted object shows the scenarios'
"objects: unknown object" errors before saving.

#### Scenario: A torch

- **WHEN** the user creates "lantern" with tags `light, swingable`, damage `1d4` and the `inflicts` row burning with
  min_margin 2, and saves
- **THEN** the file's object has `"inflicts": [{"cond": "burning", "min_margin": 2}]`

#### Scenario: A new throwable

- **WHEN** the user creates "glass ashtray" with tags `light, throwable, breakable` and damage `1d4`, and saves
- **THEN** `data/common/objects/objects.json` and the mirror's copy both hold it, and `R.common_objects()` lists it

#### Scenario: Round trip

- **WHEN** every object is opened in turn without edits and ctrl+s is pressed
- **THEN** no file is marked unsaved and the objects file is byte for byte what it was

#### Scenario: Renaming an object a scenario uses

- **WHEN** the iron pipe is renamed "lead pipe"
- **THEN** "Dogs in the Alley"'s lint shows "objects: unknown object 'iron pipe'"

#### Scenario: A first-aid kit

- **WHEN** the user creates "first-aid kit" with tags `consumable`, uses `3`, use heal `1d6` and use remove `bleeding`,
  and saves
- **THEN** the file's object has `"uses": 3, "use": {"heal": "1d6", "remove": ["bleeding"]}`

#### Scenario: A downside with a check

- **WHEN** the user creates "moonshine" with tags `consumable`, use stamina `6` and a `gives` row poisoned with check
  stat END and dc 9, and saves
- **THEN** the file's object has `"use": {"stamina": 6, "gives": [{"cond": "poisoned", "check": {"stat": "END", "dc":
  9}}]}`

#### Scenario: A use without the tag

- **WHEN** the user gives an object with tags `light` a use stamina of `2`
- **THEN** the lint shows the error that a `use` needs the tag `consumable`, and ctrl+s refuses
