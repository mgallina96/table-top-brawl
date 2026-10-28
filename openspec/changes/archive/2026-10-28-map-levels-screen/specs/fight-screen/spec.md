## ADDED Requirements

### Requirement: One level on the map at a time

On a map with levels, the fight screen's map SHALL draw one level at a time: while it follows the turn, the level of
the fighter whose turn it is; `>` SHALL show the level below and `<` the level above (on a map without levels they
SHALL do nothing and say so), and `[` / `]` (previous / next fighter) SHALL switch to that fighter's level. The map's
title SHALL name the level shown; the ruler SHALL count rows within the level; the window, the cursor, the keyboard
and mouse SHALL only reach cells of the level shown; the legend SHALL list the features of that level only.

#### Scenario: Following the turn

- **WHEN** a fighter on the mezzanine starts their turn
- **THEN** the map shows the mezzanine and its title names it

#### Scenario: Looking down

- **WHEN** the mezzanine is shown and the player presses `>`
- **THEN** the map shows the ground level, and clicking a cell picks that ground-level cell

#### Scenario: A single-level map

- **WHEN** the player presses `<` on a map without levels
- **THEN** the map doesn't change and the screen says the map has one level

### Requirement: The levels around the one shown

Open-air cells of the level shown SHALL show, dimmed, the level below as seen through them (its tiles, fighters,
objects and known traps). Cells of the level shown with solid floor above them SHALL have a faint ceiling shade.
A fighter on the level above SHALL be marked (↑) over the cell they stand above when that cell is on screen; the
count of fighters on other levels SHALL be shown with the off-screen count ("2 above", "1 below").

#### Scenario: Seen through the gap

- **WHEN** the mezzanine is shown and B stands on the ground under its open air
- **THEN** B is drawn dimmed in that open-air cell

#### Scenario: Someone overhead

- **WHEN** the ground level is shown and A stands on the mezzanine above a ground cell on screen
- **THEN** that cell carries the ↑ mark, and the off-screen line counts 1 above

### Requirement: Levels in the roster and the turn panel

On a map with levels, each roster row SHALL name the fighter's level, and the turn panel SHALL name a target's level
when it differs from the actor's.

#### Scenario: The roster

- **WHEN** A is on the mezzanine and B on the ground floor
- **THEN** A's roster row says "mezzanine" and B's "ground floor"

### Requirement: A fall on screen

A fall SHALL be shown: on the level the faller left, they move onto the open-air cell and a "falls" callout marks it;
on the level they landed on, the landing cell flashes. The map SHALL then follow the turn as usual.

#### Scenario: Shoved off

- **WHEN** B is shoved off the mezzanine while the mezzanine is shown
- **THEN** B moves onto the open air, a "falls" callout shows there, and B is no longer drawn on the mezzanine

### Requirement: Placement on levels

The placement screen SHALL show one level at a time with `<` / `>` to change it; a zone's two corners SHALL be on the
same level (a corner on another level SHALL be refused, saying why). Auto-placement SHALL put a fighter in their slot's
or zone's level, and on the ground level when neither says. The overview SHALL show the levels side by side, each
named, and picking a cell there SHALL show its level.

#### Scenario: A zone across levels

- **WHEN** the player marks a zone corner on the ground level and the other on the mezzanine
- **THEN** the second corner is refused with "a zone stays on one level"

#### Scenario: A slot upstairs

- **WHEN** a scenario's slot zone is on the mezzanine and the fighter is auto-placed
- **THEN** they stand on the mezzanine
