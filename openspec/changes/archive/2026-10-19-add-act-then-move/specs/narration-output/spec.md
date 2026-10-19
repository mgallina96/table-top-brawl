## ADDED Requirements

### Requirement: The move after the action is told

When a turn moved the actor after the action, the outcome SHALL report it as `moved_after` (`from`, `to`, `how`,
`place`, the row's `feature` / `ally` / `object`, `toward` / `away`, `path`), worked out like `moved` from the cell the
actor stood on when the action ended, the target's cell after the action and the ground after the action (no `charge`
and no `drag` row), and `moved` SHALL then cover only the move before the action (no `moved` when there was none).
The summary SHALL tell it in one sentence, "Then " followed by the move's row sentence ("Then Aida Grassi makes for
the door."), right after the action's own sentences and before the terrain sentences, with the same feature naming
("a pillar", then "the pillar") as the rest of the summary; it SHALL contain no coordinates, no digits and no "turn".
A second move dropped after the roll SHALL leave no `moved_after` and no sentence; the outcome SHALL report
`then_blocked` and the beat SHALL end with "(no move after: <reason>)". The beat SHALL say a played second move as
"then <actor> moves X,Y -> X,Y".

#### Scenario: Making for the door after a pick-up

- **WHEN** on the arena Aida Grassi on 4,6 picks up a beer bottle there with `then` 4,8, Zoie Ross on 8,1
- **THEN** the summary has "Then Aida Grassi makes for the door." after the pick-up's sentence, `moved_after.how` is
  "exit", `moved_after.path` is [[4, 7], [4, 8]] and the outcome has no `moved`

#### Scenario: Circling after a jab

- **WHEN** on the arena Aida Grassi on 3,2 jabs Zoie Ross on 4,2 with `then` 4,1 and Zoie Ross can still act
- **THEN** the summary has "Then Aida Grassi circles around Zoie Ross." after the jab's sentence and the beat has
  "then Aida Grassi moves 3,2 -> 4,1"

#### Scenario: Both moves

- **WHEN** a turn moves before the action and after it
- **THEN** the summary starts with the first move's sentence, then the action's, then the "Then ..." sentence, and
  the outcome has both `moved` and `moved_after`

#### Scenario: Dropped

- **WHEN** Aida Grassi on 3,4 shoves Zoie Ross on 4,4 with `then` 4,4 and misses
- **THEN** the summary has no "Then" sentence and the beat ends with "(no move after: can't reach 4,4 after the action:
  taken by Zoie Ross)"

#### Scenario: Still no digits

- **WHEN** the simulation plays fights whose moves have a `then`
- **THEN** no summary contains a digit or the word "turn"

### Requirement: An action cut short by the terrain is told

When a cell effect stopped the actor on the move before the action (`result` "interrupted"), the outcome SHALL keep
the action's fields (`action`, `action_name`, `category`, `target`, `description`, `narration`), with
`attack_roll`, `defense_roll` and `margin` null, `damage` 0, no `target_conditions`, the actor's and target's states,
`interrupted` `{at, feature, text, during: "move"}` and `moved` up to the cell they stopped on. The summary SHALL be
the move's sentence, then the effect's sentences (as in "Terrain effects in words"), then "The <action name> never
comes." (no head sentence for the action, no digits, no "turn"), then the usual closing sentences (flags, states).
The beat SHALL say "<actor> stopped on X,Y by <feature>; <action name> not taken". A stop on a dash, a disengage, a
slip-away or a drag (`during` "action") or on the move after the action (`during` "then") SHALL leave the action's
own sentences as they are, the beat adding "stopped on X,Y by <feature>".

#### Scenario: Pete never gets the jab off

- **WHEN** on the bar map Pete Rammer on 4,8 moves to 5,9 to jab Zoie Ross on 6,8 and trips over the chair
- **THEN** the summary starts "Pete Rammer closes in on Zoie Ross. Pete Rammer trips over a chair. The jab never
  comes." and has no "Pete Rammer: jab" sentence, and the beat has "Pete Rammer stopped on 5,9 by the chairs; jab not
  taken"

#### Scenario: Stopped after the action

- **WHEN** on the bar map Pete Rammer picks up a beer bottle on 20,2 and, going for the back door, trips the pressure
  plate on 20,1
- **THEN** the summary has the pick-up's sentence, then the "Then ..." sentence of the move up to 20,1, then the
  plate's sentences, and no digits

## MODIFIED Requirements

### Requirement: Paths and lines in the outcome

The outcome record SHALL include, when the turn has them, the cells a mover walked (`moved.path` before the action
and `moved_after.path` after it, start excluded), a pushed defender's `pushed_from` / `pushed_to`, a thrown
defender's `landed_from`, and the cells of a throw's or ranged action's line (`line`); the narrator's summary SHALL
NOT read them and SHALL be unchanged by them.

#### Scenario: The summary doesn't change

- **WHEN** a turn's outcome with and without those keys is summarised
- **THEN** both summaries are identical

#### Scenario: Two paths

- **WHEN** on the arena Aida Grassi moves from 2,4 to 3,4, jabs Zoie Ross on 4,4 and then moves to 3,5
- **THEN** `moved.path` is [[3, 4]] and `moved_after.path` is [[3, 5]]

### Requirement: Outcome record of an action

The system SHALL return, for every resolved action, a record with at least: `actor`, `action` (id),
`action_name`, `description`, `narration`, `source`, `category`, `target` (name or null), `object` (for
improvised actions), `result` (`hit`, `crit`, `miss`, `auto` or `interrupted`, the last when a cell effect stopped
the actor before the action), `attack_roll`, `defense_roll`, `margin`, `damage`, `target_conditions`,
`actor_conditions`, `flags`, `actor_state`, `target_state` (when there is a target), `beat` and `summary`, plus
`interrupted` when a cell effect stopped a move of the actor's.

#### Scenario: A landed jab

- **WHEN** A jabs B and hits
- **THEN** the record has `result` "hit", the damage dealt, `target` "B", and both states

#### Scenario: A jab that never came

- **WHEN** A trips over a chair on the move before a jab on B
- **THEN** the record has `result` "interrupted", `attack_roll` null, `damage` 0, `target` "B" and `interrupted` with
  the chair's cell

### Requirement: Terrain effects in words

The system SHALL say each terrain effect that applied in a turn where it happened: an `enter` effect of the move
before the action (or of a dash or a closing action's step-in) right after the move's sentence, one of a slip-away, a
disengage or a drag after the action's sentences, one of the move after the action right after the "Then ..."
sentence, and the `shoved` and `stay` effects after all of those. Each SHALL read "<name> <text>." when the effect has
a `text`, else the conditions' sentences as for a hit and, for damage, "<name> is hurt by <feature>" with the severity
word used for any damage. A move that crossed a crossable cell SHALL be told as "climbs over <feature>" when no earlier
row of the movement table applies. Avoided effects (a check met) SHALL say nothing.

#### Scenario: A trip

- **WHEN** A moved through the chairs to jab B and failed the chair's check (text "trips over a chair")
- **THEN** the summary has "Aida trips over a chair." followed by "The jab never comes." and no jab sentence

#### Scenario: Over the bar

- **WHEN** A's free move crossed the bar to reach the far side, with nobody to close in on
- **THEN** the summary opens with "Aida climbs over the bar."

#### Scenario: Glass on the way in

- **WHEN** A moved over broken glass to a floor cell and jabbed B
- **THEN** the bleeding from the glass is told after the move's sentence and before the jab's
