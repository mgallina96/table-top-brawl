## ADDED Requirements

### Requirement: The map pane

The fight screen SHALL show the map with 2 characters per cell: features with their legend glyph, fighters as
2-letter labels colored by side, the actor highlighted, down and unconscious fighters dimmed, and a legend naming the
features and the sides' colors. Under 100 columns the pane SHALL start hidden; `m` SHALL show and focus it, and hide it again when it
has the focus.

#### Scenario: Fighters on the map

- **WHEN** Marco (side bar) stands at 2,3 and Dario (side street) at 5,3
- **THEN** the pane shows "Ma" and "Da" at those cells in two different colors

### Requirement: Choosing where to move

On each turn the destination SHALL start at the actor's cell. With the map focused, arrow keys and hjkl SHALL move a
cursor among the reachable cells (shaded), Enter SHALL set the destination and Esc reset it to the actor's cell; a
click on a reachable cell SHALL set it too. The action list SHALL be rebuilt for the destination, every action
judged as if the actor stood there. A dash or disengage action SHALL shade its own reach. Act and Dry run SHALL pass
the destination, and the away cell picked with `w` for a slipping-away action.

#### Scenario: Move then jab

- **WHEN** the user sets the destination next to the target, selects jab and presses Act
- **THEN** the actor's sheet is saved at the destination and the jab is logged

#### Scenario: Unreachable cell

- **WHEN** the cursor is moved toward a cell outside the reachable area
- **THEN** it stays on the last reachable cell

#### Scenario: Actions follow the destination

- **WHEN** the destination is 3 cells from every opponent
- **THEN** jab is listed as blocked with "wrong range"

### Requirement: Placing fighters

When a fighter isn't placed at the start, the screen SHALL open a placement screen where each unplaced fighter is put
on a free cell by cursor, `a` auto-places the rest (sides on opposite halves) and `u` undoes the last one.
`--place NAME=X,Y` SHALL place before it; anyone still unplaced after it SHALL be auto-placed.
`--auto-place` SHALL skip the screen and auto-place everyone unplaced, joiners included.
The placement screen SHALL be drawn as soon as it opens, and the status table and map behind it SHALL show every
fighter (nobody's turn yet before the first one) and follow each placement and undo.

#### Scenario: Drawn before any key

- **WHEN** the placement screen opens at the start
- **THEN** its map and cursor are drawn, and the status table lists every fighter with no actor marked

#### Scenario: Auto-placement

- **WHEN** two fighters on different sides are unplaced and `a` is pressed
- **THEN** they stand on opposite halves of the map, on free cells

## MODIFIED Requirements

### Requirement: Joining and spawning

The system SHALL offer as join candidates the sheets in every folder a fighter of this fight came from and in the
fight's folder, plus a typed path, optionally reset to their starting status, and a spawn row per common creature.
A joiner SHALL be standing and not already in the fight, roll initiative, be inserted into the order without
changing whose turn it is, and be placed on a free cell through the placement screen (the cursor starting by an
exit), arriving apart from everyone who isn't adjacent. Joining a finished fight SHALL restart it with the fighter
after the last actor.

#### Scenario: Spawning two wolves

- **WHEN** a wolf is spawned twice from the roster
- **THEN** "Wolf" and "Wolf 2" join, both in the wolf pack, with their sheets in the fight's folder, each on its own
  cell

#### Scenario: Rejoin after the end

- **WHEN** the fight is over and a sheet joins
- **THEN** the fight resumes and the buttons are enabled again

### Requirement: Saved settings and resuming

The system SHALL keep `fight.settings` in the fight's folder (sheets in the fight as absolute paths, sides,
lethality, scene tags, the map as an absolute path), written atomically and only when something changed: at every
turn start, at the end, after the sides screen and when the scene tags change. `--resume DIR` SHALL bring back the
listed sheets (one moved is looked for next to the settings, one gone is skipped with a message), the settings, the
map (a missing map file falls back to the default arena with a message) and the same log file, with `--side`,
`--lethality`, `--env` and `--map` given too winning and extra sheet files joining; initiative is rolled again.
Positions SHALL come from the sheets.

#### Scenario: Resume a fight

- **WHEN** `--resume` points at a fight folder with two sheets, a wolf, sides, scene tags and a map saved
- **THEN** the app starts with those three fighters, sides, lethality, scene tags and map, everyone where they stood,
  logging to the same file

#### Scenario: Not rewritten without a change

- **WHEN** a turn changes none of the settings
- **THEN** `fight.settings` is not rewritten
