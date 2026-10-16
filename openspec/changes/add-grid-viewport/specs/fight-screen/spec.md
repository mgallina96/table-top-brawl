## ADDED Requirements

### Requirement: The map is a window

The fight screen SHALL show the part of the map that fits the map pane (a window of whole cells) and draw only that
part, with the legend wrapped to the window's width. A map that fits the pane SHALL be shown whole, drawn as it was
before windows existed. The window SHALL be recomputed when the pane's size changes.

#### Scenario: A big map

- **WHEN** a 50×50 map is shown in a pane that holds 48×19 cells
- **THEN** only those 48×19 cells are drawn, and the legend is no wider than the pane

#### Scenario: A small map is unchanged

- **WHEN** the 10×10 arena is shown
- **THEN** the pane's text is exactly what it was before windows (every cell, the legend under it)

### Requirement: Moving around the map

The window SHALL scroll with the cursor so that it stays at least 2 cells from every edge while the map allows. With the
map focused, `H J K L` and shift+arrows SHALL pan the window by 4 cells, `PgUp` and `PgDn` by a window, the mouse wheel
by 3 rows (shift: columns), `c` SHALL recentre it on the actor and `[` and `]` SHALL centre the previous and the next
fighter in initiative order. The window SHALL stay inside the map. A click or Enter SHALL act on the cell under the
pointer or the cursor, offset by the window.

#### Scenario: The cursor scrolls the window

- **WHEN** the cursor moves to a cell 1 cell from the window's right edge and more map lies beyond
- **THEN** the window scrolls right so the cursor is 2 cells from the edge

#### Scenario: Click with an offset

- **WHEN** the window starts at 20,10 and the user clicks the third character column and fifth row of the content
- **THEN** the cell 21,15 is the one picked (if it is reachable)

#### Scenario: Panning stops at the map's edge

- **WHEN** the window is at the right edge of the map and the user pans right
- **THEN** it does not move

### Requirement: Following the action

The window SHALL centre on the fighter whose turn it is at the start of every turn played by the user. For a turn
played by the AI it SHALL do so only while following is on. Panning, jumping to a fighter or scrolling the overview SHALL
turn following off, `c` SHALL turn it on again and recentre, and while the actor is outside the window the pane's
subtitle SHALL say so.

#### Scenario: A user turn recentres

- **WHEN** the window was panned away and it becomes the user's fighter's turn
- **THEN** the window is centred on that fighter

#### Scenario: Looking elsewhere during AI turns

- **WHEN** following is off and an AI fighter outside the window takes its turn
- **THEN** the window stays where it is and the subtitle names the actor as off screen

#### Scenario: Following during AI turns

- **WHEN** following is on and an AI fighter takes its turn
- **THEN** the window is centred on it

### Requirement: The expanded map

`M` SHALL hide the panes, the controls and the log so the map fills the screen, with the window recomputed for the
larger pane, and the map focused. Enter on a reachable cell SHALL set the destination and return to the normal layout,
Esc SHALL reset the destination and return, `M` SHALL return without changing anything, and a click on a reachable cell
SHALL set the destination and return.

#### Scenario: Pick a destination from the expanded map

- **WHEN** the user presses `M`, moves the cursor to a reachable cell and presses Enter
- **THEN** the panes are back, the destination is that cell and the action list is judged from it

#### Scenario: Esc resets and returns

- **WHEN** the expanded map is shown and Esc is pressed
- **THEN** the destination is the actor's cell and the normal layout is back

### Requirement: The overview

`z` on the focused map SHALL swap the pane to an overview of the whole map: one character per cell horizontally and two
cells per text row (half blocks), one character standing for a block of cells (the actor first, then a fighter, then a
feature, then floor) when even that doesn't fit the pane, fighters coloured by side, the window's rectangle outlined.
In the overview the arrows SHALL move the window by a character, Enter or a click SHALL centre the detail view on that
cell and return to it, and `z` or Esc SHALL return without moving. A destination SHALL be picked in the detail view
only.

#### Scenario: The whole map in a small space

- **WHEN** the overview is shown for a 50×50 map
- **THEN** it takes 50 columns and 25 rows, one cell per column

#### Scenario: Jump from the overview

- **WHEN** the user moves the overview's cursor to a cell and presses Enter
- **THEN** the detail view is back, centred on that cell, with following off

### Requirement: Fighters off screen

The fight screen SHALL show under the map, for the fighters outside the window, how many stand in each of the 8
directions, by side colour, and SHALL show nothing when everyone is inside it.

#### Scenario: Two enemies to the west

- **WHEN** two living fighters of side red stand left of the window, at its rows
- **THEN** the line under the map shows "←" with 2 and the red square

### Requirement: The status table with many fighters

With more than 12 fighters the status table SHALL list the actor first, then the others in the order chosen with `v`
(by distance to the actor, nearest first; by initiative; by side and then distance), the dead and the fled last and
dimmed, SHALL name the order in its title, and SHALL grow to at most a third of the screen's height (18 rows). With 12
or fewer it SHALL stay in initiative order at 10 rows.

#### Scenario: Nearest first

- **WHEN** 40 fighters are in the fight and it is Marco's turn
- **THEN** Marco is the first row and the nearest living fighter the second

#### Scenario: Small fights are unchanged

- **WHEN** 6 fighters are in the fight
- **THEN** the table is in initiative order with the actor marked, as before

## MODIFIED Requirements

### Requirement: The map pane

The fight screen SHALL show the map with 2 characters per cell: features with their legend glyph, fighters as
2-letter labels colored by side, the actor highlighted, down and unconscious fighters dimmed, and a legend naming the
features and the sides' colors, as a window on the map. Under 100 columns the pane SHALL start hidden; `m` SHALL show
and focus it, and hide it again when it has the focus.

#### Scenario: Fighters on the map

- **WHEN** Marco (side bar) stands at 2,3 and Dario (side street) at 5,3
- **THEN** the pane shows "Ma" and "Da" at those cells in two different colors

#### Scenario: A fighter outside the window

- **WHEN** a fighter stands outside the window
- **THEN** their label is not drawn and they are counted under the map

### Requirement: Choosing where to move

On each turn the destination SHALL start at the actor's cell. With the map focused, arrow keys and hjkl SHALL move a
cursor among the reachable cells (shaded), Enter SHALL set the destination and Esc reset it to the actor's cell; a
click on a reachable cell SHALL set it too, the click's cell being found through the window's offset. The action list
SHALL be rebuilt for the destination, every action judged as if the actor stood there. A dash or disengage action
SHALL shade its own reach. Act and Dry run SHALL pass the destination, and the away cell picked with `w` for a
slipping-away action.

#### Scenario: Move then jab

- **WHEN** the user sets the destination next to the target, selects jab and presses Act
- **THEN** the actor's sheet is saved at the destination and the jab is logged

#### Scenario: Unreachable cell

- **WHEN** the cursor is moved toward a cell outside the reachable area
- **THEN** it stays on the last reachable cell

#### Scenario: Actions follow the destination

- **WHEN** the destination is 3 cells from every opponent
- **THEN** jab is listed as blocked with "wrong range"

#### Scenario: A destination outside the window

- **WHEN** the destination is set from the expanded map to a cell the normal pane's window doesn't show
- **THEN** the window scrolls to show it

### Requirement: Placing fighters

When a fighter isn't placed at the start, the screen SHALL open a placement screen, with the same window as the map
pane, where each unplaced fighter is put on a free cell by cursor, `a` auto-places the rest (sides on opposite halves)
and `u` undoes the last one. `z` SHALL start a zone: Enter on one corner and Enter on the opposite one place every
unplaced fighter of the current fighter's side inside that rectangle, nearest its centre first, `u` undoing the whole
group and Esc cancelling the zone. `--zone SIDE=X1,Y1,X2,Y2` (repeatable) SHALL give a side a zone before the screen
opens and SHALL be refused when it lies outside the map or holds fewer free cells than the side has fighters.
Auto-placement SHALL put a side's fighters inside its zone while it has free cells, and otherwise as before.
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

#### Scenario: A side in a zone

- **WHEN** 20 fighters of side red are unplaced and `--zone red=2,20,11,29` is given
- **THEN** all 20 stand on free cells of that rectangle, filled outward from its centre

#### Scenario: A zone from the placement screen

- **WHEN** the user presses `z`, marks two corners and 12 fighters of the current side are unplaced
- **THEN** all 12 are placed inside the rectangle and the next unplaced fighter is up

#### Scenario: A zone that doesn't fit

- **WHEN** `--zone red=2,2,3,3` is given with 6 red fighters
- **THEN** the program exits with an error saying the zone holds 4 cells for 6 fighters

### Requirement: Saved settings and resuming

The system SHALL keep `fight.settings` in the fight's folder (sheets in the fight as absolute paths, sides,
lethality, scene tags, the map as an absolute path, the deploy zones by side), written atomically and only when
something changed: at every turn start, at the end, after the sides screen and when the scene tags change. `--resume
DIR` SHALL bring back the listed sheets (one moved is looked for next to the settings, one gone is skipped with a
message), the settings, the map (a missing map file falls back to the default arena with a message), the zones and
the same log file, with `--side`, `--lethality`, `--env`, `--map` and `--zone` given too winning and extra sheet files
joining; initiative is rolled again. A settings file without zones SHALL load with none. Positions SHALL come from the
sheets.

#### Scenario: Resume a fight

- **WHEN** `--resume` points at a fight folder with two sheets, a wolf, sides, scene tags and a map saved
- **THEN** the app starts with those three fighters, sides, lethality, scene tags and map, everyone where they stood,
  logging to the same file

#### Scenario: Not rewritten without a change

- **WHEN** a turn changes none of the settings
- **THEN** `fight.settings` is not rewritten

#### Scenario: Zones come back

- **WHEN** a fight started with `--zone red=2,20,11,29` is resumed
- **THEN** a red joiner is placed inside that rectangle

#### Scenario: Older settings

- **WHEN** a `fight.settings` without zones is resumed
- **THEN** the fight starts with no zones
