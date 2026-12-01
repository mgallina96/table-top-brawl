## MODIFIED Requirements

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

## ADDED Requirements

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
