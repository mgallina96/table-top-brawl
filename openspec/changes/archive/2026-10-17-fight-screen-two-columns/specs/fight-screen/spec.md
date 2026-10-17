## ADDED Requirements

### Requirement: Two columns

The fight screen SHALL be laid out in two columns between the header and the footer. The left column (the remaining
width) SHALL hold, top to bottom, the status table, the panes row (targets, actions, and the pool and compel panes when
shown), the controls (scene tags, Act, Dry run) and the log. The right column SHALL have the map pane's fixed width and
hold the map pane on top and the details pane under it, taking the rest of the height and scrolling. When the details
are in the right column, the panes row SHALL NOT have a details pane. The log SHALL keep 16 rows while that leaves the
panes row at least 10 rows, and shrink otherwise, never below 6 rows.

#### Scenario: A wide terminal

- **WHEN** the fight screen is shown at 200×55 on the arena with two fighters
- **THEN** the right column is 52 columns wide with the map pane (21 rows) on top and the details pane under it, 32
  rows high, and the left column is 148 columns wide with the status table, targets, actions, controls and log

#### Scenario: The details beside the map at 140×45

- **WHEN** the fight screen is shown at 140×45
- **THEN** the map pane is 52×21 and the details pane under it is 22 rows high

#### Scenario: Long details scroll

- **WHEN** the highlighted action's details are longer than the details pane
- **THEN** the details pane scrolls and the map pane keeps its size

#### Scenario: The log gives way to the panes

- **WHEN** the fight screen is shown at 120×35 with 6 fighters
- **THEN** the status table is 7 rows, the panes row is 10 rows and the log 13

### Requirement: The map pane has a fixed size

The map pane SHALL have a size that depends only on the terminal's size, never on the map: a window of 24×16 cells
(the pane 52 columns × 21 rows: 2 characters per cell, padding, border, 2 legend lines and 1 off-screen line) when the
terminal is at least 140 columns wide and 40 rows high, and of 16×12 cells (the pane 36×17) otherwise. A map smaller
than the window SHALL be drawn whole, centred in the window's frame, and a click or Enter SHALL still act on the cell
drawn under the pointer or the cursor. The window SHALL be refitted when the terminal crosses a threshold.

#### Scenario: Same pane for the arena and the warehouse

- **WHEN** the fight screen is shown at 200×55 once on the 10×10 arena and once on the 50×50 warehouse
- **THEN** the map pane is 52×21 both times and the warehouse's window is 24×16 cells

#### Scenario: The arena centred

- **WHEN** the 10×10 arena is shown in the 24×16 window
- **THEN** every cell is drawn, starting 14 characters from the content's left edge and 3 lines from its top

#### Scenario: A click on the centred arena

- **WHEN** the arena is shown in the 24×16 window and the user clicks the content's character column 16, row 4
- **THEN** the cell 1,1 is the one picked (if it is reachable)

#### Scenario: A smaller window at 120×35

- **WHEN** the fight screen is shown at 120×35 on the warehouse
- **THEN** the map pane is 36×17, its window 16×12 cells, and the details pane under it is 16 rows high

### Requirement: The details fold into the panes

The details pane SHALL be in the panes row, as the last pane, when the terminal is under 100 columns (`NARROW`) or under
30 rows, or when the map is hidden with `m`; the left column SHALL then take the whole width unless the map is shown,
in which case the right column SHALL hold the map pane alone, at the 16×12 size. Showing the map again with `m` on a
terminal of at least 100×30 SHALL put the details back under it. There SHALL be a single details pane, moved on a
fold and showing the same content wherever it is; its scroll position MAY reset on a fold.

#### Scenario: A narrow terminal

- **WHEN** the fight screen is shown at 90×30
- **THEN** the map is hidden, there is no right column and the details pane is in the panes row after actions

#### Scenario: The map shown on a narrow terminal

- **WHEN** the fight screen is shown at 90×30 and the user presses `m`
- **THEN** the right column holds the 36×17 map pane alone, focused, and the details stay in the panes row

#### Scenario: Hiding the map on a wide terminal

- **WHEN** the fight screen is shown at 200×55 and the user hides the map with `m`
- **THEN** the right column is gone, the details pane is in the panes row and the left column is 200 columns wide

#### Scenario: Showing it again

- **WHEN** the map was hidden at 200×55 and the user presses `m`
- **THEN** the map pane is back at 52×21, focused, with the details under it

#### Scenario: A short terminal

- **WHEN** the fight screen is shown at 120×25
- **THEN** the map pane is 36×17 in the right column and the details pane is in the panes row

## MODIFIED Requirements

### Requirement: The map pane

The fight screen SHALL show the map with 2 characters per cell: features with their legend glyph, fighters as
2-letter labels colored by side, the actor highlighted, down and unconscious fighters dimmed, the dead on the cell
where they fell (see "The dead on the map"), and a legend naming the features and the sides' colors, as a window on
the map, in the map pane at the top of the right column. Under 100
columns the pane SHALL start hidden; `m` SHALL show and focus it, and hide it again when it has the focus. In the pane
the legend SHALL take exactly 2 lines, cut with `…` at the end of the second when it holds more (entries keep their
order: features, objects, sides, then the grey item for the dead), and the off-screen line exactly 1 (blank when
nobody is off screen), so the pane's height doesn't change with the map or the fight.

#### Scenario: Fighters on the map

- **WHEN** Marco (side bar) stands at 2,3 and Dario (side street) at 5,3
- **THEN** the pane shows "Ma" and "Da" at those cells in two different colors

#### Scenario: A fighter outside the window

- **WHEN** a fighter stands outside the window
- **THEN** their label is not drawn and they are counted under the map

#### Scenario: A long legend is cut

- **WHEN** the warehouse is shown with 4 sides in the 24×16 window and the legend needs 3 lines of 48 characters
- **THEN** the pane shows 2 legend lines, the second ending with "…", and the expanded map shows all 3

#### Scenario: Nobody off screen

- **WHEN** every fighter stands inside the window
- **THEN** the line under the legend is blank and the pane is still 21 rows high

### Requirement: The map is a window

The fight screen SHALL show the part of the map that fits the map pane's window (24×16 or 16×12 cells, see the fixed
size) and draw only that part, with the legend cut to 2 lines of the window's width. A map that fits the window SHALL
be shown whole, centred in the window's frame. The window SHALL be recomputed when the terminal's size changes.

#### Scenario: A big map

- **WHEN** a 50×50 map is shown at 200×55
- **THEN** only 24×16 cells are drawn, and the legend is 2 lines no wider than 48 characters

#### Scenario: A small map is shown whole

- **WHEN** the 10×10 arena is shown
- **THEN** every cell is drawn, centred in the window's frame, with the legend under the frame

### Requirement: The expanded map

`M` SHALL hide the left column and the details so the map fills the screen, with the window recomputed for the
larger pane, the legend shown in full, and the map focused. Enter on a reachable cell SHALL set the destination and
return to the normal layout, Esc SHALL reset the destination and return, `M` SHALL return without changing anything,
and a click on a reachable cell SHALL set the destination and return. Returning SHALL give the map pane back its fixed
size.

#### Scenario: Pick a destination from the expanded map

- **WHEN** the user presses `M`, moves the cursor to a reachable cell and presses Enter
- **THEN** the panes are back, the destination is that cell and the action list is judged from it

#### Scenario: Esc resets and returns

- **WHEN** the expanded map is shown and Esc is pressed
- **THEN** the destination is the actor's cell and the normal layout is back

#### Scenario: Back to the fixed size

- **WHEN** the user presses `M` at 200×55 on the warehouse and then `M` again
- **THEN** the map pane is 52×21 with a 24×16 window and the details pane is under it

### Requirement: The overview

`z` on the focused map SHALL swap the pane to an overview of the whole map: one character per cell horizontally and two
cells per text row (half blocks), one character standing for a block of cells (the actor first, then a fighter, then a
feature, then floor) when even that doesn't fit the window's frame (in the map pane, 2 characters × the window's columns
by the window's rows; in the expanded map, the screen), fighters coloured by side, the window's rectangle outlined.
In the map pane the hint SHALL take the off-screen line, so the pane keeps its size.
In the overview the arrows SHALL move the window by a character, Enter or a click SHALL centre the detail view on that
cell and return to it, and `z` or Esc SHALL return without moving. A destination SHALL be picked in the detail view
only.

#### Scenario: The whole map in the pane

- **WHEN** the overview is shown for a 50×50 map in the 24×16 map pane
- **THEN** one character stands for 2×4 cells, it takes 25 columns and 13 rows, and the pane is still 52×21

#### Scenario: The whole map in the expanded map

- **WHEN** the overview is shown for a 50×50 map in the expanded map at 200×55
- **THEN** it takes 50 columns and 25 rows, one cell per column

#### Scenario: Jump from the overview

- **WHEN** the user moves the overview's cursor to a cell and presses Enter
- **THEN** the detail view is back, centred on that cell, with following off

### Requirement: Fighters off screen

The fight screen SHALL show under the map's legend, on a line of its own, for the fighters outside the window, how
many stand in each of the 8 directions, by side colour, cut with `…` to the window's width, and SHALL leave that line
blank when everyone is inside it.

#### Scenario: Two enemies to the west

- **WHEN** two living fighters of side red stand left of the window, at its rows
- **THEN** the line under the legend shows "←" with 2 and the red square

### Requirement: The status table with many fighters

The status table SHALL be as tall as its rows, at most a third of the screen's height, and scroll beyond that. With
more than 12 fighters it SHALL list the actor first, then the others in the order chosen with `v` (by distance to the
actor, nearest first; by initiative; by side and then distance), the dead and the fled last and dimmed, and SHALL name
the order in its title. With 12 or fewer it SHALL stay in initiative order.

#### Scenario: Nearest first

- **WHEN** 40 fighters are in the fight and it is Marco's turn
- **THEN** Marco is the first row and the nearest living fighter the second

#### Scenario: Small fights are unchanged

- **WHEN** 6 fighters are in the fight
- **THEN** the table is in initiative order with the actor marked, as before

#### Scenario: A capped table

- **WHEN** 40 fighters are in the fight at 200×55
- **THEN** the table is 18 rows high and scrolls
