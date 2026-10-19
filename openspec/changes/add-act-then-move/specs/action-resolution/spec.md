## MODIFIED Requirements

### Requirement: One action is one turn

The system SHALL treat resolving one action, with the move before it and the move after it, as the actor's whole
turn. At the start it SHALL clear the actor's `guarding` and `bracing` and give +1 stamina (capped at the maximum,
and not while `winded`). It SHALL then move the actor to the requested cell, if any (an action with `move` carries the
movement itself), subtract the action's `cost` once the actor stands where the action is made from (after the move
and a closing action's step-in), and resolve the action from there. After the action it SHALL move the actor to the
requested second cell (`then`), if any and still legal, and only then apply the turn's `shoved` and `stay` cell
effects, bleeding and the actor's condition timers. A cell effect that incapacitates the actor on the move before the
action SHALL end the turn there: the action is not taken and its cost not paid (see grid-movement, "A fall on the way
ends the turn"); the end of the turn runs as usual.

#### Scenario: Stamina at the start of a turn

- **WHEN** an actor with 5 of 10 stamina, not winded, uses an action costing 2
- **THEN** they end with 4 stamina (5 + 1 − 2)

#### Scenario: Winded actors don't recover

- **WHEN** a winded actor with 5 stamina uses an action costing 2
- **THEN** they end with 3 stamina

#### Scenario: Moving is free

- **WHEN** an actor with 5 of 10 stamina moves 3 cells and uses an action costing 2
- **THEN** they end with 4 stamina

#### Scenario: Moving after is free too

- **WHEN** an actor with 5 of 10 stamina and speed 3 moves 1 cell, uses an action costing 2 and then moves 2 cells
- **THEN** they end with 4 stamina

#### Scenario: Bleeding after the second move

- **WHEN** a bleeding actor jabs and then moves
- **THEN** the bleeding loss is applied once the actor stands on the second cell, and the outcome's flags list it
  after the jab's

#### Scenario: No cost for an action never taken

- **WHEN** an actor with 5 of 10 stamina trips on the move before a jab costing 1 and falls prone
- **THEN** they end with 6 stamina (5 + 1) and the jab is not rolled
