## ADDED Requirements

### Requirement: Every focusable panel has a key and a label

The suite SHALL fail when a screen of the fight program or the editor has a focusable widget that is more than one
control (a list, a scroll area, a map, a text area, a record form) without a row in the screen's `PANELS` table, without
a key bound to focus it, or without that key at the end of its border title (for the editor's form and JSON areas, of
its tab's label). It SHALL fail when two panels shown together share a key, when a panel key is also bound by the app,
the screen or a widget on it, when a panel key is bound with a modifier (panel keys are plain letters), and when Esc in a text field of a screen with panel keys does not move
the focus to a panel (the tests press Esc and then the key from a focused field). Screens with a single panel SHALL be exempt. It SHALL also fail when a `Screen`, `ModalScreen` or `App` class of
the program is neither given a `PANELS` table nor listed, with its reason, as having at most one panel, so a new screen
can't be added unchecked. The tests that start the apps SHALL carry `tui_fight` or `tui_editor`; the table and class
checks SHALL run in the core tier.

#### Scenario: A new pane without a key

- **WHEN** a focusable `VerticalScroll` is added to the fight screen with no `PANELS` row
- **THEN** the fight panel-key test fails naming `VerticalScroll` and its id

#### Scenario: A key that is already taken

- **WHEN** a panel is given the key `h`, which the focused map binds
- **THEN** the core test fails naming `h` and `MapView`

#### Scenario: A new screen

- **WHEN** a `Screen` subclass is added that is in neither list
- **THEN** the core test fails naming the class

### Requirement: Quit is ctrl+q everywhere

The suite SHALL fail when a screen or app of the program binds a plain `q` to a quit action, or when a top-level app
(`FightApp`, the tournament match, `StartApp`, `ScenarioApp`, `TournamentApp`, `EditorApp`) lacks a `ctrl+q` binding that
quits, and SHALL check that each shows `^q` in its footer (the editor's quit still asks first when changes are unsaved).

#### Scenario: A plain q quits

- **WHEN** a screen binds `q` to `quit`
- **THEN** the core test fails naming the class

#### Scenario: A new app

- **WHEN** a top-level `App` is added without `ctrl+q`
- **THEN** the core test fails naming it
