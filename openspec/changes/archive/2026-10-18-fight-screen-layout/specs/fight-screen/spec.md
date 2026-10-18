## ADDED Requirements

### Requirement: Map-first layout

The fight screen SHALL lay out, between the header and the footer: the roster on the left (32% of the width, at least 36
and at most 56 columns, the full height above the log); on the right the map pane and, under it, the work row with the
turn panel (half the right column's width, 36 to 60 columns) and the details side by side (the work row 42% of the height
above the log, at least 12 rows; a map shorter than its pane gives the pane only the rows it needs and the work row the
rest); and the log across the full width at the bottom (20% of the height between header and footer, 6 to 14 rows).
Shares SHALL be rounded to the nearest row or column, and no panel's size SHALL depend on how much it holds.

#### Scenario: The warehouse at 160×45

- **WHEN** the fight screen is shown at 160×45 on the warehouse
- **THEN** the roster is 51 columns wide, the map pane 109×20, the turn panel 55×14 beside the details 54×14, and
  the log 160×9

#### Scenario: The arena at 200×55

- **WHEN** the 10×10 arena is shown at 200×55
- **THEN** the map pane is 13 rows high (the arena, its border and the off-screen line) and the work row under it 29

### Requirement: The map pane fills its panel

The map pane's window SHALL be as many cells as its content region holds (half its width, its height less the
off-screen line, less the rulers when shown), refitted when the pane's size changes; a map smaller than the window
SHALL be drawn whole and centred; a click or Enter SHALL act on the cell drawn under the pointer or the cursor.

#### Scenario: The warehouse at 200×55

- **WHEN** the warehouse is shown at 200×55
- **THEN** the window is 50×21 cells: all 50 columns, centred in a 70-cell frame, and 21 of its rows

#### Scenario: The warehouse at 120×35

- **WHEN** the warehouse is shown at 120×35
- **THEN** the window is 39×11 cells and pans like any window

### Requirement: Narrow and short terminals

Under 100 columns or under 30 rows the map SHALL start hidden; `m` SHALL show it anyway, at a window of at least 8×6
cells. When the right column is too narrow for the details beside the turn panel (less than 34 columns left), the
details SHALL go under the turn panel instead (40% of the work row). The expanded map (`M`) SHALL hide the roster, the
work row and the log.

#### Scenario: 90×30

- **WHEN** the fight screen is shown at 90×30
- **THEN** there is no map pane, the roster is 36 columns wide, and the turn panel (54×14) has the details (54×8)
  under it

#### Scenario: The map on a short terminal

- **WHEN** the user presses `m` at 120×25 on the warehouse
- **THEN** the map pane shows with a 39×6 window

### Requirement: The roster

The roster SHALL draw, per fighter: the actor's `▶` or the target's `◎`, the map label in the side's colour, the name
(cut with "…"; "AI" after it for an AI-played fighter), HP and stamina as bars with "value/max" written over them, and
the distance to the actor in path steps ("—" for the actor, "off" without a cell); then, wrapped to the roster's width
on further lines, the creature type (not humanoid), the side, "fixed", and every condition in full (timers,
bleeding's instances, wounds, a submission hold, a compulsion), and what they hold. Every other fighter SHALL be on a
stripe, the actor's lines on their own background and the target's on another. When the roster is too narrow for the
name, the bars SHALL go on a line of their own under it. A click on an opponent's lines SHALL make them the target.

#### Scenario: A hurt target

- **WHEN** Aria Calder, the target, has 9 of 28 HP and is prone for 1 turn and bleeding twice
- **THEN** her bar reads "9/28", a line under her name says "prone (1) · bleeding ×2 (2, 3)", and her lines are on the
  target's background

#### Scenario: A click on the roster

- **WHEN** the user clicks B's lines in the roster
- **THEN** B is the target

### Requirement: One-line choices in the turn panel

The turn panel SHALL show the target as one line ("Target ◂ C · 2 ▸  1/3 (t)"): the opponents nearest first (path
steps), those without a cell and the dead after them, then "self / no target". `t` SHALL step to the next, ← and → step
when the line is focused, a click on its left or right half steps back or forward, `T` SHALL open a list filtered by
what is typed (Enter picks, Esc cancels), and a click on an opponent on the map SHALL make them the target. The object
to pick up and the compel target SHALL be one-line choices of the same kind, shown under the actions only while the
highlighted action needs them, stepped with `o` and `c`. A new turn SHALL start on the remembered target, else the
nearest standing opponent (a compulsion's forced target first).

#### Scenario: Nearest first

- **WHEN** A's opponents are C, 2 steps away, and B, 5 steps away
- **THEN** the target line shows C first and `t` goes to B, then "self / no target", then C again

#### Scenario: A list for a big fight

- **WHEN** the user presses `T`, types "b" and Enter
- **THEN** B is the target

### Requirement: Blocked actions folded

The fight screen run from the command line SHALL list the usable actions and, in place of the blocked ones, one line
"+ N blocked (h)" (the selected action stays listed even when blocked); `h` SHALL show the blocked actions, marked and
grouped as before, and hide them again. The choice SHALL not be saved; `FightApp` used as a library lists every
action unless built with `fold_blocked=True`.

#### Scenario: Ten blocked

- **WHEN** the actor has 10 usable and 10 blocked actions
- **THEN** the list shows the 10 usable ones and "+ 10 blocked (h)", and after `h` all 20 with the blocked marked ✗

### Requirement: Scene tags in a dialog

The fight screen SHALL NOT show a scene tags box; `e` SHALL open a dialog with the fight's tags and the map's own
(Enter applies, logs "Scene tags: …" and saves them in `fight.settings`, Esc cancels).

#### Scenario: Editing the tags

- **WHEN** the user presses `e`, types "blinding" and Enter
- **THEN** the log says "Scene tags: blinding", `fight.settings` saves it and actions that need `blinding` become
  usable

### Requirement: What a cell is, on hover

The map pane SHALL draw no legend: hovering a cell SHALL show a tooltip with the feature as the fight sees it (its cost,
"blocks", what it does), who stands there, a body, and the objects on it, and the focused map's cursor SHALL name its
cell's feature in the pane's bottom border. An unrevealed hidden trap SHALL read as floor. The expanded map (`M`)
SHALL keep the full legend.

#### Scenario: The fireplace

- **WHEN** the pointer rests on the bar's fireplace
- **THEN** the tooltip says "the fireplace (blocks) — shoved: 1d6 damage"

#### Scenario: The plate

- **WHEN** the pointer rests on the bar's unrevealed pressure plate
- **THEN** the tooltip says "the floor"

### Requirement: Thin scrollbars

Every vertical scrollbar of the fight screen SHALL be 1 column wide.

#### Scenario: The roster scrolls

- **WHEN** forty fighters are in the fight
- **THEN** the roster scrolls with a 1-column scrollbar

## MODIFIED Requirements

### Requirement: The status table with many fighters

The roster SHALL scroll when its fighters don't fit. With more than 12 fighters it SHALL list the actor first, then the
others in the order chosen with `v` (by distance to the actor, nearest first; by initiative; by side and then
distance), the dead and the fled last and dimmed, and SHALL name the order in its title. With 12 or fewer it SHALL stay
in initiative order.

#### Scenario: Nearest first

- **WHEN** 40 fighters are in the fight and it is Marco's turn
- **THEN** Marco is the first in the roster and the nearest living fighter the second

#### Scenario: Small fights are unchanged

- **WHEN** 6 fighters are in the fight
- **THEN** the roster is in initiative order with the actor marked, as before

### Requirement: The map pane

The fight screen SHALL show the map with 2 characters per cell: features with their glyph or tile, fighters as
2-letter labels colored by side, the actor highlighted, down and unconscious fighters dimmed, the dead on the cell
where they fell (see "The dead on the map"), as a window on the map, in the map pane at the top of the right column.
Under 100 columns or 30 rows the pane SHALL start hidden; `m` SHALL show and focus it, and hide it again when it has
the focus. Under the window the pane SHALL keep exactly one line for the fighters off screen (blank when nobody is off
screen).

#### Scenario: Fighters on the map

- **WHEN** Marco (side bar) stands at 2,3 and Dario (side street) at 5,3
- **THEN** the pane shows "Ma" and "Da" at those cells in two different colors

#### Scenario: A fighter outside the window

- **WHEN** a fighter stands outside the window
- **THEN** their label is not drawn and they are counted under the map

#### Scenario: Nobody off screen

- **WHEN** every fighter stands inside the window
- **THEN** the line under the map is blank

### Requirement: The map is a window

The fight screen SHALL show the part of the map that fits the map pane's window and draw only that part. A map that
fits the window SHALL be shown whole, centred in the window's frame. The window SHALL be recomputed when the pane's size
changes.

#### Scenario: A big map

- **WHEN** the 50×50 warehouse is shown at 120×35
- **THEN** only 39×11 cells are drawn

#### Scenario: A small map is shown whole

- **WHEN** the 10×10 arena is shown
- **THEN** every cell is drawn, centred in the window's frame

### Requirement: Fighters off screen

The fight screen SHALL show under the map, on a line of its own, for the fighters outside the window, how many stand
in each of the 8 directions, by side colour, cut with `…` to the window's width, and SHALL leave that line blank when
everyone is inside it.

#### Scenario: Two enemies to the west

- **WHEN** two living fighters of side red stand left of the window, at its rows
- **THEN** the line under the map shows "←" with 2 and the red square

### Requirement: Terrain on the map pane

What a cell is SHALL be said with its cost: a slow feature "a crowd (slow 2)", a crossable one "the bar (climb 3)" (in
the hover tooltip, the cursor's line and the expanded map's legend). When a destination is set, the details SHALL say,
after "Moves to X,Y", the features with effects the move enters or ends on and what they may do ("through the chairs:
AGI 6 or prone"; "on broken glass: bleeding"). Shading SHALL show only the cells within the actor's budget with costs
counted.

#### Scenario: The costs

- **WHEN** the fight is on `maps/bar.json` and the pointer rests on a table
- **THEN** the tooltip says "a table (climb 2)"

#### Scenario: A risky path

- **WHEN** the user picks a destination past the chairs
- **THEN** the details say "through the chairs: AGI 6 or prone"

## REMOVED Requirements

### Requirement: Two columns

**Reason**: Replaced by the map-first layout (the roster, the map with the turn panel and details under it, the log
across the bottom).
**Migration**: See "Map-first layout".

### Requirement: The map pane has a fixed size

**Reason**: The map pane now fills its panel; the fixed 24×16 / 16×12 windows are gone.
**Migration**: See "The map pane fills its panel".

### Requirement: The details fold into the panes

**Reason**: There is no panes row; the details sit beside the turn panel, or under it on a narrow terminal.
**Migration**: See "Narrow and short terminals".
