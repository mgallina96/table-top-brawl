## ADDED Requirements

### Requirement: A kill that sets off a death action is priced

The AI SHALL add to a move's worth, for each fighter with a death action that the move's expected outcome brings below
the death line (`R.dead()`: HP below minus half the max HP), a part labelled for the blast ("sets off <action name>"):
the sum, over every fighter the death action would catch if fired from the dying fighter's cells at the end of the
move (the actor at the cell the move leaves them on), of that fighter's expected harm from it (its attack against
their defense, its steps' expected facts, its `always` steps such as a `spill` on their cells), signed by side as any
harm in a move's worth (a foe's harm a gain, the actor's and an ally's a cost), times the move's chance to kill.
Which fighters are caught SHALL be decided by the same area rules the death action fires with. A scene with no
fighter bearing a death action SHALL score every move as before.

#### Scenario: Out of the blast

- **WHEN** a fighter with a melee strike and a thrown weapon faces a foe `siege_mech` fixture 1 HP above the death
  line, the strike from next to it and the throw from 3 cells away (outside its `around` 2) each sure to kill
- **THEN** the AI picks the throw from outside the blast

#### Scenario: A small burst doesn't scare

- **WHEN** a fighter with only a melee strike stands next to a foe blobling fixture (`around` 1, 1d3 acid) 1 HP above
  the death line
- **THEN** the AI strikes it

#### Scenario: Into the crowd

- **WHEN** a fighter can kill a foe mech fixture with a ranged shot from outside its blast and two of the fighter's
  foes stand next to the mech
- **THEN** the move's `explain()` has a "sets off" part with a positive amount, and the move is worth more than the
  same shot on a mech fixture without a death action

#### Scenario: An ally in the blast

- **WHEN** the same shot would kill the mech with one of the fighter's allies next to it and nobody else caught
- **THEN** the "sets off" part has a negative amount

#### Scenario: No kill, no blast

- **WHEN** a fighter's blow on a full-HP mech fixture can't bring it below the death line
- **THEN** the move has no "sets off" part

### Requirement: Standing in a blast is exposure

A cell's cost in a move's place score SHALL include, for each other fighter with a death action whose area (fired
from their cells) would catch a fighter standing on the cell, the expected harm of that death action to the fighter
times that bearer's ripeness: the chance the bearer dies before the fighter's next turn, 0 for one whose HP is further
above the death line than the harm their foes can do in a round (by `threat()`), rising to 1 for one already below 0
HP and losing HP each round (bleeding). The bearer's side SHALL NOT matter: an ally's blast hurts as much. A move that
kills the bearer SHALL NOT also pay this for that bearer (the kill's own part prices it).

#### Scenario: Away from the bleeding mech

- **WHEN** a fighter with a ranged attack stands next to a foe mech fixture that is down and bleeding, 1 HP above the
  death line, and another foe stands in its range outside the blast
- **THEN** the AI's move ends on a cell outside the mech's blast

#### Scenario: A healthy mech is just a foe

- **WHEN** a mech fixture at full HP stands next to a cell
- **THEN** that cell's place score has no blast cost

#### Scenario: Nothing changes without death actions

- **WHEN** the frozen AI snapshots (whose fixtures have no death action) are checked
- **THEN** they match without a refreeze
