## ADDED Requirements

### Requirement: Choosing where to move after the action

Each turn SHALL start with no second destination. `W` (Turn group, not in the footer) with an action that splits
highlighted SHALL focus the map with the cells the engine accepts as that action's second destination shaded
(`R.then_reach()`: within the speed left over the terrain, one cell for a fighter caught at the start) and the cursor
on the cell the action is made from; Enter or a click on a shaded cell SHALL set the second destination, Esc SHALL
clear it. `W` with an action that carries its own movement SHALL only warn ("W: close_in carries the whole move").
The details SHALL say "Then moves to X,Y", the terrain risks of the way there, and, when the move would not be open
if the action changed nothing, a yellow "only if the action clears the way (now: <reason>)". The map SHALL mark the
second way with `∙` from the action cell. A new destination or another action SHALL drop a second destination the
engine no longer accepts. Act and Dry run SHALL pass it (`then=`); the log SHALL add "   <actor> then moves X,Y ->
X,Y", or "   no move after: <reason>" when the engine dropped it. The AI's pick (`i`, auto turns) SHALL set the
second destination along with the first. The turn's animation SHALL walk the second way after the action's flash and
any push or landing, before the terrain flashes. A terrain risk line (for either move) whose failure would stop the
fighter SHALL end with ", ending the turn there" for the move before the action and ", ending the move there" for the
one after; a turn cut short SHALL be logged by its beat and animated up to the cell the fighter stopped on.

#### Scenario: Jab, then circle

- **WHEN** Aida Grassi on 3,2 highlights jab on Zoie Ross on 4,2, presses `W`, puts the cursor on 4,1, presses Enter
  and then Act, and Zoie Ross can still act
- **THEN** the details said "Then moves to 4,1", Aida Grassi's status is saved on 4,1 and the log has "   Aida Grassi
  then moves 3,2 -> 4,1"

#### Scenario: Not for a dash

- **WHEN** close_in is highlighted and `W` is pressed
- **THEN** a warning says "W: close_in carries the whole move" and no second destination is set

#### Scenario: Warned before the roll

- **WHEN** Aida Grassi on 3,4 next to Zoie Ross on 4,4 highlights shove and sets the second destination on 4,4
- **THEN** the details show "Then moves to 4,4" and "only if the action clears the way (now: can't reach 4,4 after
  the action: taken by Zoie Ross)" in yellow

#### Scenario: A new destination drops it

- **WHEN** a second destination is set and a destination is then picked from which it is more than the speed left
  away
- **THEN** the second destination is cleared

#### Scenario: The AI's pick

- **WHEN** `i` selects a pick with a `then`
- **THEN** the second destination is set to it and the details say "Then moves to" that cell

#### Scenario: Every turn starts fresh

- **WHEN** a turn is played with a second destination and the next fighter's turn begins
- **THEN** that fighter has no second destination

#### Scenario: Animated after the blow

- **WHEN** a turn with a jab that hits and a second move is animated
- **THEN** the frames show the hit's flash before the actor steps along `moved_after.path`

#### Scenario: Warned of the trip

- **WHEN** Pete Rammer on the bar map picks 5,9 (a chair) as his destination
- **THEN** the details say "on the chairs: AGI 6 or prone, ending the turn there"
