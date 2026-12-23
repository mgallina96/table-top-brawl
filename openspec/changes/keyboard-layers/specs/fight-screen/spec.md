## MODIFIED Requirements

### Requirement: The map pane

The fight screen SHALL show the map with 2 characters per cell: features with their glyph or tile, fighters as
2-letter labels colored by side, the actor highlighted, down and unconscious fighters dimmed, the dead on the cell
where they fell (see "The dead on the map"), as a window on the map, in the map pane on the right.
Under 100 columns or 30 rows the pane SHALL start hidden. Its keys are `keyboard`'s: `m` SHALL show and focus it, `z` maximise it ("The expanded map") and `q` hide it. Under the window the pane SHALL keep exactly one line for the fighters off screen (blank when nobody is off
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

### Requirement: Moving around the map

The window SHALL scroll with the cursor so that it stays at least 2 cells from every edge while the map allows. All of it SHALL happen in the browser, on the next display frame. From any
panel, ctrl+arrows SHALL pan the window by 4 cells and ctrl+home recentre it on the actor. With the map focused, `PgUp` and
`PgDn` SHALL pan it by a window, and `[` and `]` SHALL centre the previous and the next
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
played by the AI it SHALL do so only while following is on. The fight SHALL ask for both (the map node's `look`), and
the browser, which alone knows whether the map follows, SHALL apply them. Panning, or jumping to a fighter SHALL
turn following off, ctrl+home SHALL turn it on again and recentre, and while the actor is outside the window the pane's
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

`z` on the focused map SHALL hide every other pane but the log strip so the map fills the screen, with the window recomputed
for the larger pane. Enter on a reachable cell SHALL set the destination and
return to the normal layout, Esc SHALL reset the destination and return, `z` SHALL return without changing anything,
and a click on a reachable cell SHALL set the destination and return. Returning SHALL give the map pane back its fixed
size.

#### Scenario: Pick a destination from the expanded map

- **WHEN** the user presses `m`, `z`, moves the cursor to a reachable cell and presses Enter
- **THEN** the panes are back, the destination is that cell and the action list is judged from it

#### Scenario: Esc resets and returns

- **WHEN** the expanded map is shown and Esc is pressed
- **THEN** the destination is the actor's cell and the normal layout is back

#### Scenario: Back to the fixed size

- **WHEN** the user presses `m` and `z` at 200×55 on the warehouse and then `z` again
- **THEN** the map pane is 144×37 with a 50×34 window, the turn panel and the details beside it

### Requirement: The footer shows the keys of every turn

The fight screen's footer SHALL show only `x` Act, `X` Dry run, `i` AI suggest, `m` Map, `ctrl+k` More, `?` Keys and
`ctrl+q` Quit from the fight screen's own bindings, and no command palette entry. Every other binding SHALL
stay bound and do what it did before, without a footer entry. While the map is focused the footer SHALL also show
the map's Enter and Esc. Modal screens (placement, roster, sides, add object) SHALL keep their hint line and
SHALL NOT get a footer of their own.

#### Scenario: A short footer

- **WHEN** the fight screen is shown on a 120-column terminal with the actions list focused
- **THEN** the footer shows exactly x, X, i, m, ^k, ? and ^q, and no ^p palette entry

#### Scenario: Hidden keys still work

- **WHEN** the summary has a line and the user presses `Y`, which is not in the footer
- **THEN** the summary is copied

#### Scenario: Map keys while the map is focused

- **WHEN** the user presses `m` and the map gets the focus
- **THEN** the footer also shows Enter "Go there" and Esc "Stay"

### Requirement: A log strip under the expanded map

The expanded map SHALL show a strip of the latest log lines across its bottom, the narrator's lines by default and the
full log after `l` in the ctrl+k list, whose `s` SHALL cycle its height through 4 lines, 8 lines and hidden; it SHALL follow the newest line
until scrolled up, then hold its place and show "↓ N new" until scrolled back to the bottom. It SHALL not be shown
outside the expanded map. It SHALL be boxed as the log pane is (a round border, its title "Log" on top) and SHALL never have the focus: the mouse scrolls it, and `l` goes to the log itself, the map back in its pane.

#### Scenario: Following

- **WHEN** the map is expanded and three AI turns are played
- **THEN** the strip's last three lines are those turns' narrator lines

#### Scenario: Holding

- **WHEN** the user scrolls the strip up and two more turns are played
- **THEN** the strip keeps its place and shows "↓ 2 new"

### Requirement: Narrow and short terminals

Under 100 columns or under 30 rows the map SHALL start hidden; `m` SHALL show it anyway, at a window of at least 8×6
cells. While the map is hidden the turn panel and the details SHALL share the whole width, side by side. With the details hidden the turn panel SHALL have their
room, and with the fighters or the log hidden their rows SHALL go to the panes between.

#### Scenario: 90×30

- **WHEN** the fight screen is shown at 90×30
- **THEN** there is no map pane and the turn panel has the details beside it; after `m` the map pane is 54×17 beside the
  two, 36 columns wide

#### Scenario: The map on a short terminal

- **WHEN** the user presses `m` at 120×25 on the warehouse
- **THEN** the map pane shows with a 39×9 window

### Requirement: One level on the map at a time

On a map with levels, the fight screen's map SHALL draw one level at a time: while it follows the turn, the level of
the fighter whose turn it is; the browser holds which one shows; ctrl+`,` SHALL show the previous level and ctrl+`.` the next one, in the order the levels are laid
out from left to right (the ground level first, as the editor's level bar draws them), so ctrl+`,` goes to the level on the left and
ctrl+`.` to the one on the right (on a map without levels they SHALL do nothing and say so), and
`[` / `]` (previous / next fighter) SHALL switch to that fighter's level. At the first or the last level the key SHALL
say which way has no level ("No level below the bar floor", "No level above the mezzanine"). The map's title SHALL name
the level shown; the ruler SHALL count rows within the level; the window, the cursor, the keyboard and mouse SHALL only
reach cells of the level shown.

#### Scenario: Following the turn

- **WHEN** a fighter on the mezzanine starts their turn
- **THEN** the map shows the mezzanine and its title names it

#### Scenario: Looking left

- **WHEN** the mezzanine (the right-hand level) is shown and the player presses ctrl+`,`
- **THEN** the map shows the ground level, and clicking a cell picks that ground-level cell

#### Scenario: Looking right

- **WHEN** the ground level is shown and the player presses ctrl+`.`
- **THEN** the map shows the mezzanine

#### Scenario: The end of the levels

- **WHEN** the mezzanine, the last level, is shown and the player presses ctrl+`.`
- **THEN** the map doesn't change and the screen says "No level above the mezzanine"

#### Scenario: A single-level map

- **WHEN** the player presses ctrl+`,` on a map without levels
- **THEN** the map doesn't change and the screen says the map has one level

### Requirement: Switching what is shown never waits

The panels' keys, `z`, `q`, the map's `v`, the ctrl keys of the map, `[`, `]` and Esc back to the actions SHALL show their effect on the
next display frame, whatever the server is doing, the AI thinking included, and SHALL leave a running animation playing.

#### Scenario: While the AI thinks

- **WHEN** an AI turn is being worked out and the map has the focus and the user presses `z`, ctrl+`.` and `v`
- **THEN** the map is big, shows the next level and changes view, each at once

#### Scenario: During a turn

- **WHEN** a turn's animation plays and the user presses `l` and `q`
- **THEN** the map takes its rows and the animation goes on

### Requirement: Esc returns to the action list

The fight screen SHALL return the focus to the action list on Esc while the fighters, the details, the log, the story or a
one-line choice (target, object, compel target) has the focus. Esc SHALL keep its own meaning on the map ("Stay") and
in the dialogs, and SHALL do nothing else on the action list.

#### Scenario: Back from the details

- **WHEN** the details have the focus (`D`) and the user presses Esc
- **THEN** the action list has the focus

#### Scenario: The map keeps Esc

- **WHEN** the map has the focus with a destination picked and the user presses Esc
- **THEN** the destination is dropped and the map keeps the focus

## REMOVED Requirements

### Requirement: Every panel of the fight screen has a focus key

**Reason**: The panels' keys no longer cycle, and their letters changed.

**Migration**: `keyboard`, "A panel's key goes to the panel", "Maximise" and "Hide a panel".

### Requirement: The log can be hidden

**Reason**: `N` no longer goes round the log's states.

**Migration**: `keyboard`, "Hide a panel": `l` then `q`; `hide_log` is kept as before.

### Requirement: The keys screen

**Reason**: It lists the new groups, filters and runs a command.

**Migration**: `keyboard`, "The keys screen finds and runs".
