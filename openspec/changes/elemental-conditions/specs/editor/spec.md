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
- `range_mod` (rows of distance and to-hit modifier, empty = removed).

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
