## ADDED Requirements

### Requirement: Moves after the action

The AI's moves (`moves()`) SHALL include, for opponent actions and pick-ups that split, moves with a second
destination (`Move.then`): its candidate cells SHALL be those the actor could move to after the action if the action
changed nothing (`R.then_cells()` with the actor on the action cell, everyone else where they stand, the speed left
after the first move, one cell for a fighter caught at the start), each scored by the exposure of the final cell
against that of the action cell, less the final cell's terrain hazard; only cells that gain SHALL count, and at most
2 (`THEN_PER_ACTION`) such moves SHALL be kept per (action, target, object, named character), the best by that gain,
added to the moves without a second destination. Such a move's `LATER` exposure part SHALL be the final cell's, its
`terrain` part the action cell's `enter` hazard plus the final cell's. The action SHALL still be judged from its own
cell. `choose()`, `play_turn()`, `lookahead()` and `suggest()` SHALL carry and play `then`; `describe()` SHALL add
", then moves to X,Y" (just "then moves to X,Y" for a move with no `to`).

#### Scenario: Throw, then get out of reach

- **WHEN** on the arena Aida Grassi on 2,4 holds a beer bottle and Zoie Ross (speed 4) stands on 7,4
- **THEN** the moves include throw_object on Zoie Ross with a `then` cell in column 1 (six cells from Zoie Ross, out
  of her next move's reach), and that move's `LATER` exposure part is the one of its `then` cell

#### Scenario: Two at most

- **WHEN** many cells after a throw lower the exposure
- **THEN** at most 2 throw_object moves on that target carry a `then`

#### Scenario: Caught, no second move after moving

- **WHEN** the actor starts next to an enemy who can act
- **THEN** no move has both a `to` other than their cell and a `then`

#### Scenario: Every suggestion is legal, the second move included

- **WHEN** suggestions are listed for any scene
- **THEN** the engine's legality check accepts each one as given, `to` and `then` included

#### Scenario: Played out with the second move

- **WHEN** `play_turn()` or a lookahead run plays a move with a `then`
- **THEN** it is resolved with `then=`, and the actor ends on that cell when the action left it legal

#### Scenario: Said in the explanation

- **WHEN** the top suggestion is a throw from 2,4 with `then` 1,4
- **THEN** its explanation names the move after it: "then moves to 1,4"

## MODIFIED Requirements

### Requirement: Terrain in the AI's judgement

The AI SHALL take terrain into account through the engine (movement costs and crossable cells in the cells it can
reach and in path distances, line of sight in legality); its exposure of a cell SHALL count an enemy's ranged threat
only when that enemy can see the cell; and the expected cost of a destination's `enter` and `stay` effects (each
condition's harm and the mean damage, times the chance of failing the check) SHALL lower that destination's score.
Since a fall on the way ends the turn before the action, a move with a destination (`to`, an action other than a
movement action) SHALL also lose the chance that the way stops it times what the action is worth: the stop chance
is 1 − the product, over the known `enter` effects on the engine's path to the destination (`R.move_path()`, the
destination included) whose conditions incapacitate (prone, pinned, unconscious), of (1 − the chance of failing their
check), and the part, labelled "terrain: may not get there", is −(stop chance × the action's own worth from that cell,
when positive). It SHALL not be marked `LATER` (the playouts see the fall). The way after the action is left to the
playouts.

#### Scenario: Behind the crowd

- **WHEN** an enemy with a ranged object stands across a crowd that blocks sight from cell X and not from cell Y, both
  otherwise equal
- **THEN** X's exposure is lower than Y's

#### Scenario: Not through the glass

- **WHEN** two destinations next to the target are equal except that one is broken glass
- **THEN** the AI prefers the other

#### Scenario: Round the wall

- **WHEN** the AI's best target can only be shot through a wall
- **THEN** no shoot move is offered from the current cell, and a move to a cell that sees the target is among the
  suggestions

#### Scenario: A chair may cost the jab

- **WHEN** on the bar map Pete Rammer (AGI 3) on 4,8 can jab Zoie Ross on 6,8 from 5,9 (a chair: AGI vs 6 or prone) or
  from 5,7 (floor)
- **THEN** the jab from 5,9 has a "terrain: may not get there" part of −0.2 × the jab's worth (fail chance
  (6 − 3 − 1) / 10) and the jab from 5,7 scores higher

#### Scenario: Plain floor costs nothing

- **WHEN** a move's way and destination have no effects
- **THEN** its score has no "may not get there" part
