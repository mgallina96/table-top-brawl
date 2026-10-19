## ADDED Requirements

### Requirement: Move after the action

A turn SHALL be able to end with a second free move after the action, to a cell `then` (`resolve(..., then=)`,
`why_not(..., then=)`), free of stamina and drawing no dice. The two moves together SHALL stay within the actor's
speed: the second SHALL cost at most the speed minus the cost of the first (path costs as for the move before the
action; the whole speed when there was no first move). The second move SHALL be made from the scene the action left
(the actor's cell after the action, everyone where the action left them) with the move rules of the first (reachable
cells, crossable cells, cells held by standing enemies, a free end cell) and zone of control after the action, along
the path of a move (`move_path()`). It SHALL come after the action and before the turn's `shoved` and
`stay` effects and `end_turn()`; its `enter` effects apply as it goes. A `then` equal to the actor's cell after the move before the action SHALL mean no second move.

#### Scenario: Throw, then walk on

- **WHEN** on the arena Aida Grassi (speed 3) on 2,4, holding a beer bottle, uses throw_object on Zoie Ross on 6,4
  with `then` 2,7 and nobody else is near
- **THEN** the throw is resolved from 2,4 and Aida Grassi ends on 2,7

#### Scenario: Pick up, then move

- **WHEN** on the arena a beer bottle lies on 2,2, Aida Grassi on 2,3 uses pick_up on it with `then` 4,3, and Zoie
  Ross stands on 7,7
- **THEN** Aida Grassi holds the beer bottle and stands on 4,3

#### Scenario: The two moves share the speed

- **WHEN** Aida Grassi (speed 3) on 2,4 asks for `to` 3,4 and `then` 3,7 on the open arena
- **THEN** it is refused with "can't reach 3,7 after the action: too far" and nothing changes

#### Scenario: No dice and no stamina for the second move

- **WHEN** a turn jabs and then moves, with a scripted RNG, the actor having 5 of 10 stamina
- **THEN** the dice are drawn in the same order as the jab alone and the actor ends with 5 stamina (5 + 1 − 1)

#### Scenario: Shove, then follow

- **WHEN** Aida Grassi on 3,4 shoves Zoie Ross on 4,4 with `then` 4,4, and the shove hits, driving Zoie Ross to 5,4
- **THEN** Aida Grassi ends on 4,4, next to Zoie Ross

### Requirement: Actions that carry their own movement don't split

The system SHALL refuse a `then` for an action that carries the movement itself: one with `move` (close_in,
back_off), `drag` or `flee`, a closing action (tackle and the other actions used from 2 cells that step in) and a
slipping-away action (`set_range: apart` without `move` or `push`, like Hatsumi Masane's dance_floor_spin), with
"<id> carries the whole move: no move after it". Every other action, self actions included (pick_up, get_up,
catch_breath, wait), SHALL accept one.

#### Scenario: A dash has no second move

- **WHEN** Aida Grassi uses close_in toward Zoie Ross with `then` 3,5
- **THEN** it is refused with "close_in carries the whole move: no move after it"

#### Scenario: A tackle has no second move

- **WHEN** Aida Grassi, 2 cells from Zoie Ross, uses tackle with a `then`
- **THEN** it is refused with "tackle carries the whole move: no move after it"

#### Scenario: Get up, then step

- **WHEN** Aida Grassi is prone on 3,4 with nobody next to her, and uses get_up with `then` 3,5
- **THEN** she stands up and ends on 3,5

### Requirement: The second move is checked twice

`why_not()` SHALL refuse a `then` only for what the action can't change: an action that doesn't split, an actor not
placed or fixed ("can't move: fixed"), a cell off the map or one a move can't end on ("can't reach X,Y after the
action: blocked"), a cell the speed left can't reach over the map's terrain with no fighter on it ("can't reach X,Y
after the action: too far"), and the one cell of a fighter caught at the start (see Zone of control). After the
action, `resolve()` SHALL check the second move again from the post-action scene; when it is not legal there (the
actor is clinched, pinned, prone, down or off the map; the cell is taken; an enemy's reach holds them) the actor SHALL
stay where the action left them and the outcome SHALL report `then_blocked` with the reason, in `reach_problem()`'s
words with "after the action" ("can't reach 4,4 after the action: taken by Zoie Ross", "can't move: clinched with
Zoie Ross"). Nothing else of the turn SHALL change.

#### Scenario: A missed shove leaves the cell taken

- **WHEN** Aida Grassi on 3,4 shoves Zoie Ross on 4,4 with `then` 4,4 and the shove misses
- **THEN** Aida Grassi stays on 3,4 and the outcome has `then_blocked` "can't reach 4,4 after the action: taken by Zoie
  Ross"

#### Scenario: A grab clinches

- **WHEN** Aida Grassi on 3,4 lands grab on Zoie Ross on 4,4 with `then` 3,5
- **THEN** they are clinched, Aida Grassi stays on 3,4 and `then_blocked` is "can't move: clinched with Zoie Ross"

#### Scenario: Accepted before the roll

- **WHEN** `why_not()` judges a shove from 3,4 on Zoie Ross on 4,4 with `then` 4,4
- **THEN** it is legal (whether 4,4 is free is known only after the shove)

### Requirement: A fall on the way ends the turn

The system SHALL apply a cell's `enter` effects when the actor enters the cell, during the move, on every move the
actor makes on their own turn: the move before the action, a dash, a closing action's step-in, a disengage's walk, a
slip-away, the actor's cells of a drag, and the move after the action. When an effect leaves the actor incapacitated
(`move_block()` refuses them: prone, pinned, down; or `can_act()` is false: unconscious, at 0 HP or below, dead), the
move SHALL stop on that cell and the actor SHALL make no further move or action that turn:
- on the move before the action or a closing action's step-in, the action SHALL NOT be taken: no roll, no effect, its
  stamina cost not paid, the move after the action not played; the outcome's `result` SHALL be "interrupted";
- on a dash, a disengage's walk, a slip-away or a drag, the rest of the movement SHALL be lost (a dragged defender
  ends on the last cell the actor left, still clinched); the action counts as taken;
- on the move after the action, the rest of that move SHALL be lost.
The outcome SHALL report `interrupted` `{at, feature, text, during}` (`during`: "move", "action" or "then"). The
turn's end SHALL run as usual: `shoved` effects, the `stay` effects of the cell the actor ended on, bleeding, holds,
timers. An effect that doesn't incapacitate (damage that leaves HP above 0, bleeding, any other condition) SHALL
apply on entry and the move SHALL go on. Movement SHALL still draw no dice of its own; an effect draws its check d10,
then its damage dice (and the nerve d10 damage may call for) at the moment the cell is entered.

#### Scenario: Tripping on the way in cancels the jab

- **WHEN** on the bar map Pete Rammer (AGI 3, speed 3) on 4,8 moves to 5,9 (a chair: enter, AGI vs 6 or prone) to
  jab Zoie Ross on 6,8, with 6 of 10 stamina, and the check die is 1
- **THEN** Pete Rammer is prone on 5,9, no attack is rolled, Zoie Ross is unhurt, `result` is "interrupted",
  `interrupted` is {at [5, 9], feature "the chairs", text "trips over a chair", during "move"} and Pete Rammer has 7
  stamina (6 + 1, the jab's cost not paid)

#### Scenario: Tripping on the second move stops there

- **WHEN** on the bar map Pete Rammer on 20,2 picks up a beer bottle there with `then` 20,0 (the back door), the way
  crossing the hidden pressure plate on 20,1 (enter: AGI vs 7 or 1d6 and prone), and the check die is 1
- **THEN** Pete Rammer lies prone on 20,1, hurt by the plate, the bottle dropped in the fall (a fighter going prone
  drops what they hold), `interrupted.during` is "then" and he never reaches the back door

#### Scenario: Glass on the way, bleeding but walks on

- **WHEN** A's move to a floor cell passes over a broken-glass cell (enter: bleeding, no check) and A then jabs B
- **THEN** A is bleeding from the glass cell on, ends on the destination, the jab is resolved and the outcome has no
  `interrupted`

#### Scenario: A check passed walks on

- **WHEN** A's move passes over a chair cell and the check is met
- **THEN** A goes on to the destination and acts as asked

#### Scenario: A dash cut short

- **WHEN** A dashes (close_in) through a chair cell toward a cell beyond it and fails the check
- **THEN** A is prone on the chair cell, the dash ends there and `interrupted.during` is "action"

## MODIFIED Requirements

### Requirement: Zone of control

A fighter starting their turn adjacent to an enemy who can act SHALL be able to move only one cell in the whole turn,
whatever its cost within their speed: before the action or after it, not both. A move entering a cell adjacent to an
enemy who can act SHALL end there, before the action or after it. After the action, a fighter adjacent to one or more
enemies who can act (judged on the scene the action left: a target knocked down or out no longer holds them, a prone
one does) SHALL move only to a cell adjacent to every one of them, so one step that stays in their reach, whether the
action hit or missed; leaving an able enemy's reach takes a disengage. Fighters who are clinched, pinned, prone or
down SHALL not move. Enemies SHALL be fighters not on the same side, sides coming from the fight's overrides, else the
sheet's `side`, else `pack:<creature id>`, else none (everyone's enemy).

#### Scenario: Caught

- **WHEN** A starts next to an enemy B who can act and asks for a cell 2 steps away
- **THEN** it is refused ("can't reach 4,2: next to Dario, one step only")

#### Scenario: Stopped on arrival

- **WHEN** A's path to a cell passes a cell adjacent to enemy B
- **THEN** cells beyond that one are not reachable through it

#### Scenario: Packmates don't hold each other

- **WHEN** two wolves of the same pack stand side by side
- **THEN** each can move its full speed

#### Scenario: One slow cell

- **WHEN** A starts next to enemy B and the only free neighbour is a chair cell (cost 2), A's speed being 4
- **THEN** A can move onto the chair cell

#### Scenario: Circling after a jab

- **WHEN** on the arena Aida Grassi on 3,2 jabs Zoie Ross on 4,2 with `then` 4,1 and Zoie Ross can still act
- **THEN** Aida Grassi ends on 4,1, still next to Zoie Ross

#### Scenario: No stepping out of reach after a jab

- **WHEN** Aida Grassi on 3,4 jabs Zoie Ross on 4,4 with `then` 2,4, hit or miss, and Zoie Ross can still act
- **THEN** Aida Grassi stays on 3,4 and `then_blocked` is "can't reach 2,4 after the action: next to Zoie Ross, stay in
  reach"

#### Scenario: Knocked down, free to go

- **WHEN** Zoie Ross on 4,4 has 1 HP, Aida Grassi on 3,4 jabs her down with `then` 2,4
- **THEN** Aida Grassi ends on 2,4

#### Scenario: One cell in the whole turn

- **WHEN** Aida Grassi starts on 3,4 next to Zoie Ross on 4,4, asks for `to` 3,3 and `then` 3,2 with jab
- **THEN** it is refused with "can't move after the action: next to Zoie Ross, one step only"

#### Scenario: Caught, acting first

- **WHEN** Aida Grassi starts on 3,4 next to Zoie Ross on 4,4 and jabs with `then` 3,6
- **THEN** it is refused with "can't reach 3,6 after the action: next to Zoie Ross, one step only"

#### Scenario: A new enemy's reach ends the second move

- **WHEN** on the arena Aida Grassi on 1,3 throws a beer bottle at Zoie Ross on 7,3 with `then` 1,6, and Pete Rammer,
  an enemy who can act, stands on 2,5
- **THEN** Aida Grassi stays on 1,3 and `then_blocked` is "can't reach 1,6 after the action: an enemy's reach is in the
  way"

### Requirement: Cell effects

The system SHALL apply the `effects` a legend entry lists, each with `when` (`enter`: a cell the actor moved into on
their own turn, applied on entry (see "A fall on the way ends the turn"); `stay`: the cell a fighter ends their own
turn on, after the move after the action, skipped turns included; `shoved`: a cell a fighter was pushed, dragged or
thrown onto), an optional `check` `{stat, dc}` (d10 + stat meeting dc avoids it), and `conditions` (entries as in
`on_hit`) and/or `damage` (dice). The `shoved` and `stay` effects SHALL apply at the end of `resolve()`, after the
action and the move after it and before `end_turn()`: each shoved fighter's `shoved` effects in scene order, then the
actor's `stay` effects; `upkeep()` SHALL apply `stay` effects only. Each effect SHALL apply at most once per fighter
per turn, across both moves, and never to the dead. Each effect SHALL draw its check d10, then its damage dice.
Movement itself SHALL still draw no dice, and an action's legality SHALL never depend on an effect. The outcome's
`terrain` SHALL list the records in the order they happened.

#### Scenario: Tripping over a chair

- **WHEN** A moves through a chair cell (enter: AGI vs 6 or prone) to jab B, and the check die is 1 with AGI 4
- **THEN** A becomes prone on the chair cell, the jab is not taken, and the outcome's `terrain` records the failed
  check

#### Scenario: Once per turn

- **WHEN** A walks over three broken-glass cells (enter: bleeding)
- **THEN** A gains one bleeding instance

#### Scenario: Shoved into the fire

- **WHEN** A shoves B onto the cell next to the fireplace and B is pushed against it (shoved: 1d6)
- **THEN** after the shove, B takes the fireplace's damage

#### Scenario: The dice order

- **WHEN** a turn with a scripted RNG moves through chairs and jabs, and the chair's check is met
- **THEN** the chair's check d10 is drawn first and the jab's dice after it

#### Scenario: Legality ignores effects

- **WHEN** `why_not(..., to=)` judges a jab after a move through chairs
- **THEN** A is judged standing at the destination, not prone

#### Scenario: Glass on the second move counts this turn

- **WHEN** on the bar map Aida Grassi on 2,6 picks up a beer bottle there with `then` 3,5 (broken glass) and nobody is
  near
- **THEN** the outcome's `terrain` records the broken glass and the flags include "Aida Grassi loses 1 HP to bleeding"

#### Scenario: A chair after the jab

- **WHEN** on the bar map Aida Grassi (AGI 5) on 5,8 jabs Zoie Ross on 6,8 with `then` 5,9 (a chair), with a scripted
  RNG
- **THEN** the jab's dice are drawn first, then the chair's check d10 as she steps on it (met, AGI 5 against 6), and
  Aida Grassi ends on 5,9

#### Scenario: Once across both moves

- **WHEN** A crosses broken glass before the action and again after it
- **THEN** A gains one bleeding instance
