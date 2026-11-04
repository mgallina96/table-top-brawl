## MODIFIED Requirements

### Requirement: The editor runs on presenters, as before

The Textual editor SHALL run the editor presenter of `fights.present.editor` through the Textual adapter, every form
drawn from the presenter's view: its shell and its record half (the tree and its buttons, the action, sheet, creature
and object forms with their step lists, the JSON tab, the help line, the checks, the figures and the strength, the
dialogs, saving and quitting), the map form (the painter, the palette, the legend panel, the layer and level bars,
the legend dialog and the New map dialog), the tileset form, the scenario form with the placer and the difficulty,
the tournament, campaign and world forms with the world placer, the groups, the people and the stories, the New
scenario dialog, the pickers and the map picker, with every key, message, field, dialog and file of this capability's
requirements unchanged and `EditorApp`'s constructor, command line and `app.ready` as before. No form SHALL be a
native widget outside the presenter's view, and the app SHALL have no hooks through which a form reaches the shared
state. The manual's editor screenshots, shot again, SHALL be the same as before the change (their generated ids
aside).

#### Scenario: The same pictures

- **WHEN** `docs/manual/screenshots.py --only editor-action editor-strength editor-object editor-folders map-painter
  map-levels scenario-placer legend-effects scenario-objectives scenario-difficulty tileset-editor editor-tournament
  editor-campaign editor-world` runs after the change
- **THEN** every SVG equals the committed one once its generated ids are normalised

#### Scenario: A map's form in the shell

- **WHEN** the Textual editor opens Night Alley from the tree
- **THEN** the Form tab shows the map form with its painter drawn from the presenter's view, the right column shows
  the map's checks and summary, and the tree's cursor is on Night Alley

#### Scenario: A map edit marks the tree

- **WHEN** a cell of Night Alley is painted in the Textual editor
- **THEN** Night Alley's node shows `*` and the title counts one unsaved file

#### Scenario: The highlight follows the presenter

- **WHEN** the Textual editor starts and `down` is pressed in the tree
- **THEN** the Textual tree's cursor is on the presenter's cursor node and the form shows that node's action

#### Scenario: A tileset from the presenter

- **WHEN** the Textual editor opens the tileset `dark` and selects `wood_table` in its tile list
- **THEN** every widget of the tileset form was mounted by the adapter from the presenter's view, and the scenario
  form, opened next on Dogs in the Alley, is drawn from the presenter's view too

#### Scenario: A drag on the placer in Textual

- **WHEN** the Textual editor has Dogs in the Alley open with "First in" selected, `z` is pressed, and the mouse goes
  down on the placer's cell (4, 1) and up on (6, 3)
- **THEN** both slots of side `players` have the zone `[4, 1, 6, 3]`, as before the change

#### Scenario: No native form left

- **WHEN** the Textual editor is running with Ashford's world form open
- **THEN** every widget under `#forms` was mounted by the adapter from the presenter's view, and `EditorApp` has no
  `show_problems`, `show_side`, `show_help`, `set_subtitle`, `tree_added`, `tree_removed`, `tree_cursor`, `opened` or
  `cleared` attribute
