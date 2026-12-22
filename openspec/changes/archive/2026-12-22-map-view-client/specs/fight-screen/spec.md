## MODIFIED Requirements

### Requirement: The map is a window

The fight screen SHALL show the part of the map that fits the map pane's window, the browser holding the whole level and
drawing only that part. A map that
fits the window SHALL be shown whole, centred in the window's frame. The window SHALL be recomputed when the pane's size
changes.

#### Scenario: A big map

- **WHEN** the 50×50 warehouse is shown at 120×35
- **THEN** only 39×18 cells are drawn

#### Scenario: A small map is shown whole

- **WHEN** the 10×10 arena is shown
- **THEN** every cell is drawn, centred in the window's frame

### Requirement: Moving around the map

The window SHALL scroll with the cursor so that it stays at least 2 cells from every edge while the map allows. All of it SHALL happen in the browser, on the next display frame. With the
map focused, `H J K L` and shift+arrows SHALL pan the window by 4 cells, `PgUp` and `PgDn` by a window, `c` SHALL recentre it on the actor and `[` and `]` SHALL centre the previous and the next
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

### Requirement: Fighters off screen

The browser SHALL show under the fight's map, on a line of its own, for the fighters outside the window, how many stand
in each of the 8 directions, by side colour, cut with `…` to the window's width, and SHALL leave that line blank when
everyone is inside it. The line SHALL follow a pan and a zoom at once, and SHALL count the fighters on other levels the
map node names ("2 above", "1 below").

#### Scenario: Two enemies to the west

- **WHEN** two living fighters of side red stand left of the window, at its rows
- **THEN** the line under the map shows "←" with 2 and the red square

#### Scenario: Panned onto them

- **WHEN** the user pans until both are in the window
- **THEN** the line is blank on the same display frame, with no message sent

### Requirement: Motion never gets in the way

Any key or click during an animation SHALL finish it at once (the real state drawn) and SHALL then do what it does
normally, but for those that only move the view (a pan, a page, a zoom, a fit, a recentre, the previous or next fighter, a middle-button
drag), which SHALL leave it playing; a new turn SHALL finish any running animation first; the auto-play delay SHALL start only once the turn's
animation has finished.

#### Scenario: Skipping

- **WHEN** the user presses `x` while the previous turn's animation is playing
- **THEN** the map shows the real state and the action is acted

#### Scenario: Looking around

- **WHEN** the user presses `shift+right` while an AI turn's animation is playing
- **THEN** the window pans and the animation plays to its end

#### Scenario: The AI waits for the motion

- **WHEN** an AI turn's animation takes 0.4 s and the delay is 0.8 s
- **THEN** the next AI turn is played no earlier than 1.2 s after the first was resolved

### Requirement: Callouts on the map

The fight screen SHALL, with callouts on (`--callouts on`, the default for `fight.py`; off for `FightApp` built without
it), show for each resolved turn a short label next to the actor naming the action (cut to 12 characters; none for a
pure move or a wait) and a label over the target with the first that applies of "dead", "down!", "out cold", the one
condition the turn gave them, "crit!", "hit", "miss", plus "trap!" on each cell whose trap sprang; labels SHALL never
cover the actor's or the target's own cell, SHALL show while the turn animates and `CALLOUT_HOLD` after (or until the
next turn or a key), and SHALL carry no numbers. They SHALL be kept inside
the map's view, wherever it is panned. While the turn animates, the actor's label SHALL show from the action
(not while they walk into position) and the target's from the hit (a miss or a condition from the action's moment,
once a thrown object has landed); both SHALL follow the fighters where each frame draws them. The labels are the
action's own animation: with a move after the action, the action's moment SHALL hold `CALLOUT_HOLD` with both labels
shown and the fighter in place, and the move after it SHALL show none (a trap's label at its end aside), nor SHALL
they be held after it. Dry runs SHALL show none.

#### Scenario: A jab that lands

- **WHEN** Aida lands a jab on Dario
- **THEN** "jab" appears next to Aida and "hit" over Dario, then both go after the hold

#### Scenario: At the view's edge

- **WHEN** "heavy hook" is called out about a fighter on the last column of the flat map's window
- **THEN** the whole label shows inside the window

#### Scenario: The labels follow the fighters

- **WHEN** Aida steps three cells and then jabs
- **THEN** no label shows while she steps into position, then "jab" and "hit" from the hit, not at the cell she ends
  on from the start

#### Scenario: Act, then move

- **WHEN** Aida jabs (a hit or a miss) and then steps away
- **THEN** the hit's flash and fade (or the miss) and both labels show with her in place, held `CALLOUT_HOLD`, then
  both labels go and she steps with none, and none is held after her step

#### Scenario: A miss

- **WHEN** the jab misses
- **THEN** "miss" appears over Dario

#### Scenario: The plate stays hidden

- **WHEN** a turn ends next to an unrevealed pressure plate that didn't trigger
- **THEN** no callout is drawn on the plate's cell
