## MODIFIED Requirements

### Requirement: The editor runs on presenters, as before

The Textual editor SHALL run the editor presenter of `fights.present.editor` through the Textual adapter, drawn from
the presenter's view: its shell and its record half (the tree and its buttons, the action, sheet, creature and object
forms with their step lists, the JSON tab, the help line, the checks, the figures and the strength, the dialogs,
saving and quitting), the map form (the painter, the palette, the legend panel, the layer and level bars, the legend
dialog and the New map dialog) and the tileset form, with every key, message, field, dialog and file of this
capability's requirements unchanged and `EditorApp`'s constructor, command line and `app.ready` as before. The
scenario, tournament, campaign and world forms and the map picker SHALL stay native widgets mounted in the
presenter's place for them, reaching the checks, the right column, the help line, the sub-title, the unsaved marks
and the tree through the app's hooks; the map and tileset forms SHALL use no hook. The manual's editor screenshots,
shot again, SHALL be the same as before the change (their generated ids aside).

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
  form, opened next on Dogs in the Alley, is still the native one in its `Native` slot
