## ADDED Requirements

### Requirement: The fight screen keys fighters by id

The fight screen SHALL keep every per-fighter structure by fighter id (fight-state, Fighter ids): the turn order, the
initiative keys, the last action and target per fighter, the selected target and compel target, the sides, lethality
and auto sets, the placement screen's undo steps and the animation frames; and SHALL save `sides`, `lethal` and
`auto` in `fight.settings` by id with `"version": 2`. A `fight.settings` without `version` SHALL have those keys
translated from names to ids on load (fight-state, Name-keyed states migrate on read). Everything it shows (the log,
the roster, the map labels, the narration) SHALL still say names. On resume, a state entry whose id matches no sheet
SHALL be reported as "no sheet for <id> (deleted?)".

#### Scenario: A renamed sheet resumes

- **WHEN** a fight is quit, a fighter's sheet is renamed from "Luz" to "Luz Avalos" in the editor, and the fight is
  resumed
- **THEN** Luz Avalos keeps her HP, cell and side, and no warning is shown

#### Scenario: An old settings file

- **WHEN** a fight folder's `fight.settings` has no `version` and `"sides": {"Luz Avalos": "cops"}`, and it is resumed
- **THEN** Luz is on side cops, and the next save writes `sides` under her sheet's id

## MODIFIED Requirements

### Requirement: AI-played fighters

The fight screen SHALL keep a per-fight set of AI-played (auto) fighters, by fighter id. The user SHALL be able to
toggle the fighter whose turn it is with a key, set any fighter in the sides screen, and name fighters with `--auto
NAME` (repeatable; a name or an id) on the command line; an argument that matches no fighter in the fight SHALL be
rejected on the command line.

#### Scenario: Marked on the command line

- **WHEN** the fight starts with `--auto "Wolf 1"`
- **THEN** Wolf 1 is an auto fighter and the others are played by the user

#### Scenario: Unknown name refused

- **WHEN** `--auto Nobody` names no fighter in the fight
- **THEN** the program exits with an error naming the argument

#### Scenario: Toggled during the fight

- **WHEN** it is Luz's turn and the user presses the auto toggle key
- **THEN** Luz becomes an auto fighter, and pressing it again on a later turn of hers gives her back to the user
