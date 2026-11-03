## ADDED Requirements

### Requirement: Saves from the start menu

On the start menu's Resume list, `l` on a chronicle's row SHALL open that chronicle's Load screen; loading a save
there SHALL open the chronicle at the save. Enter on the row SHALL resume the chronicle where it is, as before. On any
other kind of row `l` SHALL do nothing.

#### Scenario: From the start menu

- **WHEN** the player highlights a chronicle in Resume, presses `l`, picks the day-3 autosave and confirms
- **THEN** the chronicle opens at day 3, with its backup holding where it was

#### Scenario: A campaign row

- **WHEN** the highlighted row in Resume is a campaign and the player presses `l`
- **THEN** nothing happens
