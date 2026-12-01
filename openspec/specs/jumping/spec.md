# jumping Specification

## Purpose
TBD - created by archiving change obstacle-courses. Update Purpose after archive.
## Requirements
### Requirement: The jump action

The system SHALL provide a `jump` effect step and a common action `jump` in base's common actions (`target` `self`,
category `movement`, a `jump` step in `before`), available to every fighter in every fight. An action with a `jump`
step SHALL be aimed: `why_not()` and `resolve()` SHALL take its landing cell as `aim` (the CLI's `--aim X,Y`), refuse
it without one, and accept a move before it (`to`) and a move after it (`then`). A fighter larger than medium SHALL be
refused with "too big to jump"; one who can't move themselves (prone, clinched, pinned, down, rooted, fixed) SHALL be
refused with `move_block()`'s reason.

#### Scenario: Jumping to a cell

- **WHEN** A (AGI 6, speed 4) on 2,2 of open floor uses jump aimed at 4,2 and both checks are met
- **THEN** A ends on 4,2, and the outcome has a jump event from 2,2 to 4,2 with length 2

#### Scenario: No aim

- **WHEN** A uses jump with no `aim`
- **THEN** it is refused and nothing changes

#### Scenario: Prone can't jump

- **WHEN** A is prone and uses jump aimed at 4,2
- **THEN** it is refused with "can't move: prone"

#### Scenario: In the common pool

- **WHEN** any sheet's action pool is listed
- **THEN** it includes `jump`

### Requirement: A jump spends movement

A jump's length SHALL be the Chebyshev distance from the take-off cell (where the move before left the actor, else
their cell) to the aim. The move before, the jump's length and the move after SHALL together stay within the actor's
speed: the jump SHALL be refused with "can't jump to X,Y: too far" when its length is more than the speed left after
the move before, and the move after SHALL get only what the jump left. Zone of control SHALL apply as to a move:
a fighter starting their turn next to an able enemy SHALL move one cell in the whole turn (a jump of length 1 and no
other move), and a landing next to an able enemy SHALL leave no move after it except one that stays in that enemy's
reach.

#### Scenario: A run-up

- **WHEN** A (speed 4) on 1,2 moves to 2,2 and jumps aimed at 5,2
- **THEN** the turn is legal and A ends on 5,2

#### Scenario: Out of legs

- **WHEN** A (speed 4) on 1,2 moves to 3,2 and jumps aimed at 6,2
- **THEN** it is refused with "can't jump to 6,2: too far"

#### Scenario: What's left after the jump

- **WHEN** A (speed 4) on 2,2 jumps aimed at 4,2 with `then` 6,2
- **THEN** A ends on 6,2; with `then` 7,2 instead, it is refused as too far

#### Scenario: Caught next to an enemy

- **WHEN** A starts next to an able enemy B and jumps aimed at a cell 2 away
- **THEN** it is refused ("next to B, one step only")

### Requirement: Jumping reach comes from agility

A cell SHALL be in a fighter's jumping reach only when the distance check could still succeed: the jump's distance
DC (4 × length + 1) SHALL be at most 10 + the actor's AGI with the same modifiers a terrain check gets. A jump beyond it
SHALL be refused with "can't jump to X,Y: too far to jump". The fight's jumping reach SHALL be the smaller of this and
the speed left.

#### Scenario: Agility six

- **WHEN** A has AGI 6 and speed 5 (from the sheet)
- **THEN** a jump of length 3 is legal and one of length 4 is refused with "too far to jump"

#### Scenario: Agility two

- **WHEN** A has AGI 2 and speed 4 (from the sheet)
- **THEN** a jump of length 2 is legal and one of length 3 is refused with "too far to jump"

### Requirement: What a jump may cross

The cells flown over SHALL be the straight walk from take-off to the aim, both ends excluded, on the actor's level.
A jump SHALL be refused with "can't jump to X,Y: a wall in the way" when one of them is a blocking cell without a
`cost` or the line squeezes diagonally between two blocking cells, and "… <name> in the way" when one is held by a
standing enemy. Open air, crossable obstacles, cells with effects, allies, the down and the dead SHALL not stop it.
The aim SHALL be either a cell a move can end on (on the map, on the actor's level, not blocking, free) or open air on
the actor's level (a drop, see "Jumping down"); anything else is refused ("can't jump to X,Y: blocked", "… taken by
<name>"). Cells flown over SHALL apply no effect and never trigger, spend or reveal a trap.

#### Scenario: Over the table

- **WHEN** A on 2,4 jumps aimed at 4,4 with a table (`blocks`, `cost` 2) on 3,4
- **THEN** the jump is legal

#### Scenario: Not through a wall

- **WHEN** A on 2,4 jumps aimed at 4,4 with a wall on 3,4
- **THEN** it is refused with "can't jump to 4,4: a wall in the way"

#### Scenario: Over the plate

- **WHEN** A jumps from 19,1 over the hidden pressure plate on 20,1 to 21,1 and both checks are met
- **THEN** the plate neither triggers nor is revealed, and A takes no harm

#### Scenario: Across the gap

- **WHEN** A on level 1 at 4,3 jumps aimed at 7,3 across open air on 5,3 and 6,3, and both checks are met
- **THEN** A ends on 7,3 on level 1 and nothing falls

#### Scenario: Aimed at the air

- **WHEN** A on level 1 at 4,3 jumps aimed at 5,3, open air
- **THEN** the jump is legal

### Requirement: The distance check

A jump SHALL draw `jump_distance`, a d10 added to AGI (with a terrain check's modifiers), against 4 × length + 1. When it
falls short of the DC by `miss` points, the actor SHALL come down `ceil(miss / 2)` cells short along the line, never
less than one cell from take-off. When that cell is taken or a crossable obstacle, they SHALL come down on the cell
before it on the line (a crossable obstacle's `shoved` effects applying to them), or stay on take-off when that is the
cell before.

#### Scenario: A little short

- **WHEN** A (AGI 6) on 2,2 jumps aimed at 5,2 (DC 13) and `jump_distance` rolls 5 (11, two points under: one cell short)
- **THEN** A comes down on 4,2

#### Scenario: Far short

- **WHEN** A (AGI 6) on 2,2 jumps aimed at 5,2 and `jump_distance` rolls 1 (7, six points under: three cells short, held to one out)
- **THEN** A comes down on 3,2, one cell out

#### Scenario: Short into the gap

- **WHEN** A (AGI 6) on level 1 at 4,3 jumps aimed at 7,3 over open air on 5,3 and 6,3, and `jump_distance` rolls 4
  (10, three points under: two cells short)
- **THEN** A comes down in the open air on 5,3 and falls to the ground level, taking the fall's 1d6 and its prone
  check

### Requirement: The precision check

After the distance check, a jump SHALL draw `jump_precision`, a d10 added to AGI (with a terrain check's modifiers),
against 2 + 2 × length (the aimed length). On a fail the actor SHALL land on one of the eight neighbours of the cell
the distance check reached, on its level, that is not a wall, not a crossable obstacle, not taken and not the
take-off cell (open air and effect cells count), picked uniformly by `jump_scatter`, drawn only when there are two
or more; with none, the reached cell SHALL stand.

#### Scenario: Off target

- **WHEN** A (AGI 3) on 2,2 of open floor jumps aimed at 5,2, `jump_distance` meets 13 and `jump_precision` rolls 4
  (7 against 8)
- **THEN** `jump_scatter` picks among the free neighbours of 5,2 and A lands on the cell it picks

#### Scenario: Onto the glass

- **WHEN** A's precision fails and `jump_scatter` picks a broken-glass cell (enter: bleeding)
- **THEN** A lands on it and starts bleeding

#### Scenario: The dice order

- **WHEN** a jump with a scripted RNG fails its precision check and lands on a chair (enter: AGI vs 6 or prone)
- **THEN** the dice are drawn as `jump_distance`, `jump_precision`, `jump_scatter`, then the chair's check

### Requirement: The landing

The landing cell SHALL be entered like the last cell of a move: its `enter` effects apply (once per fighter per turn,
as on any move), an incapacitating one ending the turn ("A fall on the way ends the turn", `during` "action": the move
after the jump is lost). A landing in open air SHALL fall as forced movement does (map-levels "Falls"), the fall's
dice drawn after the jump's. The `stay` effects of the cell the turn ends on SHALL apply as usual.

#### Scenario: Tripped on landing

- **WHEN** A lands on a chair cell (enter: AGI vs 6 or prone), fails its check, and asked for a `then`
- **THEN** A is prone on the chair, `interrupted.during` is "action" and the move after is not made

#### Scenario: Short off the roof ends the run

- **WHEN** A's jump comes down in open air with a `then` asked
- **THEN** A falls to the level below and makes no move after it

### Requirement: A jump in the record

The outcome SHALL carry a `jump` event with the actor, the take-off cell, the aim, the landing cell, the length,
how many cells short (0 when met), whether it scattered, and whether it fell, plus the two rolls with their parts.
The narration SHALL tell a clean leap, a short one, an off-target one and the fall, with no digits and no "turn".

#### Scenario: Told

- **WHEN** A's jump across a gap comes up short and A falls
- **THEN** the summary says A leapt for the far side, came up short and fell, with no digits

#### Scenario: Round-trip

- **WHEN** an outcome with a jump event is written to JSON and read back
- **THEN** the event is equal to the original

### Requirement: Jumping down

A jump aimed at open air SHALL be a drop. It is legal under the same length, speed, reach and line rules as any jump,
draws no `jump_distance` and no `jump_precision`, and puts the actor on the aimed cell to fall from it (map-levels
"Falls": damage per level, the prone check, the landing cell's `shoved` effects). A drop SHALL leave no move after it.
The jump event SHALL say it was a drop (`drop` true, `fell` true), and the narration SHALL tell that the actor jumped
down, with no digits.

#### Scenario: Skipping the section

- **WHEN** A (AGI 2) on level 1 at 12,5, next to open air on 13,5 over a level-0 floor cell, jumps aimed at 13,5
- **THEN** the dice drawn are the fall's only (its damage die and its prone check), and A ends on 13,5 of level 0

#### Scenario: Onto the spikes

- **WHEN** A drops into open air above a ground cell with a `shoved` effect of 1d6 piercing
- **THEN** A takes the fall's 1d6 and the spikes' 1d6

#### Scenario: No move after a drop

- **WHEN** A drops with a `then` asked
- **THEN** A makes no move after it

#### Scenario: Told

- **WHEN** A drops off the roof and lands prone
- **THEN** the summary says A jumped down and landed hard, with no digits

