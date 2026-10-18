## ADDED Requirements

### Requirement: Map-first layout

The fight screen SHALL lay out, between the header and the footer, a sidebar on the left (32% of the width, at least 36
and at most 56 columns) holding the roster on top and the turn panel (targets, actions, the pool and compel lists when
the highlighted action needs them, and a one-row Act / Dry run control) under it; the map pane on the right taking the
rest of the width and the height above the details pane (30% of that column's height, at least 6 rows); and the log
across the full width at the bottom (25% of the height, at least 6 and at most 16 rows). Shares SHALL be of the space
between header and footer, rounded to the nearest row or column, and a panel's size SHALL NOT depend on how many rows
its content has, except the roster and the targets, which shrink to their rows.

#### Scenario: 160×45 on the bar

- **WHEN** the fight screen is shown at 160×45 on the bar with three fighters
- **THEN** the sidebar is 51 columns wide, the log 11 rows high across the full width, the map pane 109 columns by 22
  rows and the details pane under it 10 rows

#### Scenario: 200×55

- **WHEN** the fight screen is shown at 200×55
- **THEN** the sidebar is 56 columns (its cap), the log 13 rows, the map pane 144 columns by 28 rows and the details 12

### Requirement: The map pane fills its panel

The map pane's window SHALL be as many cells as its content region holds (half its width in cells, its height less the
two legend lines and the off-screen line, less the rulers when shown), refitted when the pane's size changes; a map
smaller than the window SHALL be drawn whole and centred, and a click or Enter SHALL act on the cell drawn under the
pointer or cursor.

#### Scenario: The warehouse at 200×55

- **WHEN** the warehouse is shown at 200×55
- **THEN** the window is 70×23 cells, so all 50 columns of the warehouse show, centred, and 23 of its rows

#### Scenario: The arena whole

- **WHEN** the 10×10 arena is shown at 160×45
- **THEN** every cell is drawn, centred, and a click on a drawn cell picks that cell

### Requirement: Narrow and short terminals

Under 100 columns or under 30 rows the map SHALL start hidden, the sidebar SHALL take the whole width and the details
pane SHALL be in the sidebar under the turn panel; `m` SHALL show the map pane on the right with the sidebar back to its
share and the details staying in the sidebar. The expanded map (`M`) SHALL hide the sidebar, the details and the log.

#### Scenario: 90×30

- **WHEN** the fight screen is shown at 90×30
- **THEN** there is no map pane, the sidebar is 90 columns wide and the details are under the turn panel

#### Scenario: The map on a narrow terminal

- **WHEN** the user presses `m` at 90×30
- **THEN** the map pane shows on the right, focused, and the details stay in the sidebar

### Requirement: The roster

The roster SHALL show, per fighter, the actor marker, the map label in the side's colour, the name, HP and stamina as
numbers with a bar, conditions in short words, and the distance to the actor in path steps ("—" for the actor, "off" for
someone without a cell), plus `[AI]` and "fixed" as today; what fighters hold and their cells SHALL be shown in the
details for the actor and the target instead.

#### Scenario: Three fighters

- **WHEN** it is Britney Rogers's turn and Aida Grassi is 2 steps away
- **THEN** Aida's row shows "Ai", her HP and stamina with bars, and "2" in the distance column, and the details show
  what Britney and the target hold

### Requirement: Targets sized to their rows

The targets list SHALL be as tall as its rows, at most 6, and scroll beyond that, so the action list takes the rest of
the turn panel.

#### Scenario: Two opponents

- **WHEN** the actor has two opponents
- **THEN** the targets list is 3 rows (the two and "self / no target") and the action list fills the rest

### Requirement: Blocked actions folded

The action list SHALL show the usable actions and, in place of the blocked ones, one line "+ N blocked (h)"; `h` SHALL
show the blocked actions, marked and grouped as before, and hide them again. The choice SHALL not be saved.

#### Scenario: Ten blocked

- **WHEN** Britney Rogers has 10 usable and 10 blocked actions
- **THEN** the list shows the 10 usable ones and "+ 10 blocked (h)", and after `h` all 20 with the blocked marked ✗

### Requirement: Scene tags in a dialog

The fight screen SHALL NOT show a scene tags box; `e` SHALL open a dialog to edit the fight's scene tags (Enter applies,
logs and saves them as before, Esc cancels), and the details SHALL show the scene's tags (the map's and the fight's)
when there are any.

#### Scenario: Editing the tags

- **WHEN** the user presses `e`, types "blinding" and Enter
- **THEN** the log says "Scene tags: blinding", `fight.settings` saves it and actions that need `blinding` become
  usable

## MODIFIED Requirements

### Requirement: The status table with many fighters

The roster SHALL be as tall as its rows, at most 40% of the sidebar's height, and scroll beyond that. With more than 12
fighters it SHALL list the actor first, then the others in the order chosen with `v` (by distance to the actor,
nearest first; by initiative; by side and then distance), the dead and the fled last and dimmed, and SHALL name the
order in its title. With 12 or fewer it SHALL stay in initiative order.

#### Scenario: Nearest first

- **WHEN** 40 fighters are in the fight and it is Marco's turn
- **THEN** Marco is the first row and the nearest living fighter the second

#### Scenario: Small fights are unchanged

- **WHEN** 6 fighters are in the fight
- **THEN** the roster is in initiative order with the actor marked, as before

#### Scenario: A capped roster

- **WHEN** 40 fighters are in the fight at 200×55
- **THEN** the roster is capped at 40% of the sidebar's height and scrolls

## REMOVED Requirements

### Requirement: Two columns

**Reason**: Replaced by the map-first layout (sidebar, map, details under the map, full-width log).
**Migration**: See "Map-first layout".

### Requirement: The map pane has a fixed size

**Reason**: The map pane now fills its panel; the fixed 24×16 / 16×12 windows are gone.
**Migration**: See "The map pane fills its panel".

### Requirement: The details fold into the panes

**Reason**: There is no panes row; the details fold into the sidebar on narrow or short terminals.
**Migration**: See "Narrow and short terminals".
