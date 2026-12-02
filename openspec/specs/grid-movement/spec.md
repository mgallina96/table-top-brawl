# grid-movement Specification

## Purpose

Where fighters stand and how they move (`resolve.py`): maps, positions on cells, the distance derived from them, speed,
the free move before an action, zone of control, and the movement actions (dash, disengage, push, closing in, slipping
away). Distance words (`apart`, `striking`, `clinch`) used by every other spec come from here.
## Requirements
### Requirement: Maps

A fight SHALL take place on a map: rows of equal length whose glyphs are all named in a legend, each legend entry
giving a `name`, its `tags`, whether it `blocks` movement, and optionally its `cost` to enter (an integer of 1 or more,
default 1), whether it is `opaque` (default: whether it blocks) and its `effects`. `.` SHALL be floor when the legend
doesn't define it. Cell `(0, 0)` SHALL be the top-left one, x growing to the right and y downward. When no map is
given the default arena (`data/maps/arena.json`, 10×10, walls around, one door) SHALL be used.

#### Scenario: Unknown glyph

- **WHEN** a map row contains `T` and the legend has no `T`
- **THEN** loading fails with "rows: unknown glyph 'T'"

#### Scenario: No map

- **WHEN** a fight or CLI scene is started without a map
- **THEN** it is played on the default arena

#### Scenario: Plain legends are unchanged

- **WHEN** the arena (no cost, opaque or effects anywhere) is loaded
- **THEN** every walkable cell costs 1, every wall is opaque and no cell has an effect

### Requirement: Positions

Each fighter in a scene SHALL have `current_status.position` `[x, y]`, the top-left cell of its footprint
(fighter-size, Size and footprint), every cell of which is on the map and doesn't block. Two living fighters' footprints
SHALL never share a cell. Dead and fled fighters SHALL have no position and occupy no cell. A fighter who dies while
on a cell SHALL keep that cell as `current_status.died_at` `[x, y]`, recorded once when they are buried and never
read by the rules: it blocks nobody, isn't occupied, and counts for no distance, zone of control, flanking or AI
choice. Fled fighters SHALL record no `died_at`. Resetting a sheet SHALL clear its position and its `died_at`.

#### Scenario: Occupied

- **WHEN** a fighter is placed on the cell another living fighter stands on
- **THEN** it is refused ("cell 3,4 is taken by Dario")

#### Scenario: Where they fell

- **WHEN** B, standing at 4,4, falls below −(max HP / 2) and `cleanup()` runs
- **THEN** B has no `position` and `died_at` is `[4, 4]`

#### Scenario: Buried twice

- **WHEN** `cleanup()` runs again on the same scene
- **THEN** B's `died_at` is still `[4, 4]`

#### Scenario: A body is no obstacle

- **WHEN** B died at 4,4 and A, at 3,4, moves to 4,4
- **THEN** the move is legal and A stands on 4,4

#### Scenario: Fled leave no mark

- **WHEN** a fighter flees
- **THEN** they have no `position` and no `died_at`

#### Scenario: Under the cyclops

- **WHEN** a large cyclops stands at 5,5 and a fighter is placed on 6,6
- **THEN** it is refused ("cell 6,6 is taken by Cyclops")

#### Scenario: No room for the cyclops

- **WHEN** a large cyclops is placed at 5,5 and 6,5 is a wall
- **THEN** it is refused ("cell 6,5 blocks (the wall)")

### Requirement: Distance is derived from positions

The distance between two placed fighters SHALL be the Chebyshev distance between the nearest cells of their
footprints (the two ends of a stair are 1 apart). They SHALL be `striking` at distance 1 and `apart` at 2 or more,
unless a clinch relation joins them, which requires distance 1: then they are `clinch`. A fighter who is unplaced,
dead or fled SHALL be `apart` from everyone. The range band SHALL be computed from the fight state each time it is
asked for and SHALL NOT be stored anywhere; every fight SHALL measure it on a map (the fight's own, else the default
arena).

#### Scenario: Diagonal is adjacent

- **WHEN** A stands at 2,2 and B at 3,3
- **THEN** their distance is striking

#### Scenario: Three fighters stay consistent

- **WHEN** A and B are clinched at 2,2 and 3,2 and C stands at 5,2
- **THEN** C is apart from both A and B

#### Scenario: Not placed yet

- **WHEN** A stands at 3,4 and B, who just joined, has no cell
- **THEN** A and B are apart, and no grapple can join them

#### Scenario: Nothing to keep in step

- **WHEN** A at 3,4 and B at 4,4 are striking and B is pushed to 6,4
- **THEN** they are apart, and neither status has a `range` key before or after

#### Scenario: Surrounding the cyclops

- **WHEN** a large cyclops stands at 5,5 and fighters stand at 4,4, 7,5, 5,7 and 7,7
- **THEN** each of them is striking with the cyclops, and a fighter at 8,5 is apart from it

### Requirement: Speed

A fighter's speed SHALL be their sheet's `speed` when present, else 2 + AGI // 3, multiplied by the product of the
speed factors of the conditions they have (a condition without a factor counts as 1), and rounded half up. While every
factor is above 0, the result SHALL be at least 1. Every rule that uses a fighter's speed (the free move, dash and
disengage distances, reach, the AI's threat cells and marches, and the fight screen's reachable cells) SHALL use this
effective speed.

#### Scenario: Default speed

- **WHEN** a fighter with AGI 6 and no `speed` moves
- **THEN** they can cover up to 4 cells

#### Scenario: Slowed

- **WHEN** a fighter with speed 5 is slowed (×0.5)
- **THEN** they can cover up to 3 cells

#### Scenario: Hastened

- **WHEN** a fighter with speed 3 is hastened (×1.5)
- **THEN** they can cover up to 5 cells

#### Scenario: Both

- **WHEN** a fighter with speed 4 is slowed and hastened
- **THEN** they can cover up to 3 cells (4 × 0.75)

#### Scenario: Never below one

- **WHEN** a fighter with speed 1 is slowed
- **THEN** they can still cover 1 cell

### Requirement: Move, then act

A turn SHALL be able to start with a move to a destination cell before the action, free of stamina and drawing no
dice. The destination SHALL be reachable: within speed, the cost of a path being the sum of the costs of the cells it
enters (8 directions, no corner cutting between two blocking cells), through cells that don't block or are crossable
and aren't held by a standing enemy (allies, the down, the unconscious and the dead can be passed), ending on a free
cell that doesn't block. The action SHALL be checked and resolved from the destination.

#### Scenario: Move and jab

- **WHEN** A with speed 3 stands 3 cells from B, moves to the cell next to B and uses jab
- **THEN** the jab is resolved at striking distance

#### Scenario: Too far

- **WHEN** A with speed 3 asks for a cell 5 steps away
- **THEN** the action is refused ("can't reach 7,2: too far") and nothing changes

#### Scenario: No dice for movement

- **WHEN** a turn moves and then jabs with a scripted RNG
- **THEN** the dice are drawn in the same order as a jab without the move

#### Scenario: Through the crowd

- **WHEN** A with speed 3 crosses two crowd cells (cost 2 each) toward a cell beyond them
- **THEN** the cell beyond is out of reach ("too far") while the first crowd cell and the floor before it are
  reachable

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

### Requirement: Movement actions

An action with a `dash` step (in `before`) SHALL be the turn's whole movement, up to twice the actor's speed, zone of control
applying. An action with a `disengage` step SHALL, on a hit, move the actor up to their speed to the chosen cell,
ignoring zone of control from enemies adjacent to the starting cell; on a miss the actor SHALL stay. An action with
a `push` step of `cells` N SHALL, on a hit, move the defender up to N cells straight away from the actor (snapped to the nearest of
the 8 directions), stopping before a blocking cell or another fighter, and report the cells not covered as
`push_blocked`.

#### Scenario: Dash across the room

- **WHEN** A with speed 3 uses close_in toward a cell 6 steps away
- **THEN** A ends on that cell and makes no attack

#### Scenario: Disengage fails

- **WHEN** A next to B misses back_off
- **THEN** A stays on their cell

#### Scenario: Shove into the wall

- **WHEN** A shoves B, who has a wall cell right behind them
- **THEN** B stays put and the outcome reports push_blocked 1

### Requirement: Closing and slipping away

An action whose `range` lists `apart` and that has a `close_in` step (in `before`) SHALL be usable from distance 2:
the actor SHALL first step into a free cell adjacent to the defender, the one on the line between them when free,
else the first free one clockwise from north, and SHALL stay there on a miss; with no free cell it SHALL be refused
("no room to close in"). An action with a `slip_away` step used from striking or clinch
SHALL on a hit step the actor to a free cell at distance 2 from the defender, the chosen one when valid, else the one
farthest from every enemy; with none, the actor SHALL stay and the flag `<name> has nowhere to go` SHALL be raised.

#### Scenario: Tackle from two cells

- **WHEN** A stands 2 cells east of B and lands tackle
- **THEN** A is on the cell between them and clinched with B

#### Scenario: Back to the wall

- **WHEN** A in a corner, clinched with B, lands dance_floor_spin and no free cell is 2 from B
- **THEN** A stays and the flags include "Aida has nowhere to go"

### Requirement: Flanking

An opposed attack on an opponent SHALL get +1 when an ally of the attacker who can act stands on the cell opposite
the attacker around the defender, or on one of its two neighbours on the defender's ring. The bonus SHALL not stack
and SHALL be reported as `flanked_by` with the ally's name.

#### Scenario: Pincer

- **WHEN** A at 2,3 jabs D at 3,3 and A's ally F stands at 4,3
- **THEN** the attack gets +1 and the outcome reports flanked_by F

#### Scenario: Side by side doesn't flank

- **WHEN** A at 2,3 jabs D at 3,3 and A's ally F stands at 2,4
- **THEN** there is no flanking bonus

### Requirement: Dragging

An action with a `drag` step of `cells` N SHALL need the actor clinched with the defender and, on a hit, SHALL move the actor up to N
cells to the chosen free cell, ignoring zone of control, with the defender ending on the last cell the actor left, the
two still clinched and any pin or hold kept. On a miss nobody SHALL move. The common `drag` (clinch, STR vs STR|AGI,
cost 2, a `drag` step of 2 cells) SHALL be open to humanoids and beasts.

#### Scenario: Dragged to the wall

- **WHEN** A, clinched with B, lands drag toward a cell 2 steps away next to a wall
- **THEN** A is on that cell, B is adjacent to A on A's previous path, and they are still clinched

### Requirement: Charging

An action whose `roll` has `charge: true` SHALL get +1 attack, and its `damage` step +1 damage, when this turn's move covered 2 or more cells in one
straight direction and ended next to the defender, reported as `charged`.

#### Scenario: Running tackle

- **WHEN** A moves 3 cells straight east to the cell next to B and tackles
- **THEN** the attack and the damage are 1 higher and the outcome reports charged

#### Scenario: No run-up

- **WHEN** A starts next to B and tackles
- **THEN** there is no charge bonus

### Requirement: Driven against a wall

A push stopped by a blocking cell tagged `wall` SHALL leave the defender `cornered` and raise `<name>:driven_back`,
reporting the feature's name as `against`.

#### Scenario: Shoved into the bar

- **WHEN** A shoves B whose cell behind is "the bar" (tags wall, bar)
- **THEN** B is cornered and the outcome reports against "the bar"

### Requirement: Throw landing

When `throw` hits, the defender SHALL land on a free cell next to the thrower: the chosen one when valid, else the
first free one clockwise starting from the cell behind the thrower; with none free they SHALL stay where they were.

#### Scenario: Thrown over the hip

- **WHEN** A at 3,3, clinched with B at 4,3, lands throw with no landing given
- **THEN** B ends prone at 2,3 when it is free

### Requirement: Path distance

The system SHALL provide the distance from any cell to a goal cell as the cheapest sum of entry costs over the cells a
fighter may walk or cross (8 directions, no corner cut between two blocking cells, blocking cells excluded unless
crossable, the goal never a blocking cell); fighters SHALL NOT block it (they move), and a cell with no path SHALL have
no distance. The search for a goal SHALL go only as far as the cells asked about need (a cell's distance is given once
it is final, and a later question resumes the search where it stopped), and the distances SHALL be the same as those
of a search of the whole map. The searches SHALL be kept for reuse in a cache bounded by the total number of cells
they hold, the least recently used dropped first (never the one being read); a dropped search SHALL be started again
when asked, with the same result. A dash's and a disengage's default destination SHALL use it (the reachable cell
with the lowest distance to the target for a dash, the highest for a disengage), breaking ties towards the straight
line to the target and then by cost, and an action that gains nothing SHALL still be refused.

#### Scenario: Around a wall

- **WHEN** a wall crosses the map except for a gap, A stands on one side and B right behind the wall on the other
- **THEN** B's path distance from A is the way through the gap, while their straight-line distance is 2

#### Scenario: Unreachable goal

- **WHEN** the goal is walled in
- **THEN** no cell has a path distance to it and a dash towards it is refused with "nowhere to go closer to <name>"

#### Scenario: The default dash runs along the line

- **WHEN** A at 2,25 uses close_in on B at 47,25 on an open map with no cell given
- **THEN** A ends on a cell of row 25

#### Scenario: One computation per goal

- **WHEN** the distance to the same goal cell is asked twice in a fight
- **THEN** the map is searched once

#### Scenario: Round the crowd

- **WHEN** a band of crowd cells (cost 2) lies between A and B with a floor gap one cell longer around it
- **THEN** the path distance goes round through the gap

#### Scenario: Only as far as asked

- **WHEN** on an open 200×200 map the distance from a cell 3 steps away from the goal is asked
- **THEN** it is 3, and the search has reached only cells within a few steps of the goal, not the whole map

#### Scenario: Resumed lookups match the whole search

- **WHEN** on a map with walls, crossable cells and costs, distances to one goal are asked cell by cell in a random
  order
- **THEN** each equals that cell's distance in the finished search, and cells with no path have none

#### Scenario: The cache is bounded by cells

- **WHEN** more fields are asked for than the cells budget holds
- **THEN** the cells held by all fields together stay within the budget, and asking again for a dropped field gives
  the same distances

### Requirement: The dead are never placed

The system SHALL treat a dead fighter (HP below minus half their max) as having no cell to be given: `needs_cell(c)`
SHALL be true only for a fighter with no position who is not dead, `place()` SHALL refuse a dead fighter with
"<name> is dead" before any cell check, and `set_range()` SHALL raise the same reason, moving nobody, when either
fighter is dead. A dead fighter's `died_at` SHALL stay as it is.

#### Scenario: Placing a corpse

- **WHEN** `place(dario, (3, 4), chars)` is called and Dario is dead with `died_at` [5, 5]
- **THEN** it raises "Dario is dead", Dario still has no position and `died_at` is still [5, 5]

#### Scenario: Who needs a cell

- **WHEN** Marco is placed, Lucia has no position and is down, and Dario has no position and is dead
- **THEN** `needs_cell()` is false for Marco, true for Lucia and false for Dario

### Requirement: Crossable cells

A blocking cell whose legend entry has a `cost` SHALL be crossable: a move MAY pass through it, paying its cost, but
SHALL NOT end on it. For the corner rule it SHALL count as blocking. Pushes, drags and throw landings SHALL stop before
it as before any blocking cell.

#### Scenario: Over the table

- **WHEN** A with speed 4 stands west of a table cell (`blocks`, `cost` 2) and asks for the cell east of it
- **THEN** the move is legal and costs 3 (the table 2, the cell beyond 1)

#### Scenario: Not on the table

- **WHEN** A asks to end a move on the table cell
- **THEN** it is refused ("can't reach 5,4: blocked")

### Requirement: Line of sight

The system SHALL decide line of sight between two cells (`sees(a, b, grid)`) as clear when the Bresenham line from a
to b, or the one from b to a, crosses no opaque cell strictly between them, a diagonal step between two opaque cells
counting as crossing; two cells at distance 1 SHALL always see each other; it SHALL be symmetric and SHALL ignore
fighters and objects. A cell SHALL be opaque when its
legend entry says `opaque: true`, or when it blocks and its entry doesn't say `opaque: false`. An opponent action used
at distance 2 or more, other than a movement action (one with a `dash` or `disengage` step) or a closing action (one with a `close_in` step), SHALL be refused with "can't see
<name>" when the actor's cell (after the turn's move) can't see the target's.

#### Scenario: A bottle through the wall

- **WHEN** A and B stand 4 cells apart with a wall between them and A tries throw_object at B
- **THEN** it is refused with "can't see Dario"

#### Scenario: Through the window

- **WHEN** a window cell (`blocks`, `opaque: false`) is between them instead
- **THEN** the throw is legal

#### Scenario: The crowd hides

- **WHEN** a crowd cell (`opaque: true`, not blocking) is between them
- **THEN** shoot is refused, and A can still walk through the crowd

#### Scenario: Neighbours see each other

- **WHEN** A at 3,3 and B at 4,4 are diagonal neighbours with opaque cells on 4,3 and 3,4
- **THEN** `sees((3, 3), (4, 4), grid)` is true

#### Scenario: Symmetric

- **WHEN** `sees(a, b)` is asked for any two cells of the bar map
- **THEN** it equals `sees(b, a)`

#### Scenario: Running round the wall

- **WHEN** A uses close_in toward B behind a wall
- **THEN** sight is not checked and the dash is judged as before

### Requirement: Cell effects

The system SHALL apply the `effects` a legend entry lists, each with `when` (`enter`: a cell the actor moved into on
their own turn, applied on entry (see "A fall on the way ends the turn"); `stay`: the cell a fighter ends their own
turn on, after the move after the action, skipped turns included; `shoved`: a cell a fighter was pushed, dragged or
thrown onto), an optional `check` `{stat, dc}` (d10 + stat meeting dc avoids it), and `conditions` (entries as in
a `condition` step) and/or `damage` (dice). The `shoved` and `stay` effects SHALL apply at the end of `resolve()`, after the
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

### Requirement: Traps that spring once

The system SHALL treat a cell effect with `once: true` as spent on a cell the first time it triggers there, whether
its check was met or not, and SHALL never trigger it again on that cell for the rest of the fight; other cells of the
same glyph SHALL keep their own. Spent effects SHALL be kept in the open fight's state (`fight.state`, `terrain.spent`),
restored on resume, restored after a dry run or an AI playout, and cleared by a reset or a change of map.

#### Scenario: One plate, one shot

- **WHEN** A walks onto a pressure plate (once) and B walks onto the same cell a turn later
- **THEN** A's turn applies the effect and B's applies nothing

#### Scenario: Another plate

- **WHEN** the map has two pressure plate cells and A triggered one
- **THEN** the other still triggers for B

#### Scenario: Resumed

- **WHEN** a fight with a spent plate is resumed
- **THEN** the plate is still spent

### Requirement: Hidden cells

The system SHALL treat the cells of a legend entry with `hidden: true` as unrevealed until one of its effects triggers
on that cell (check met or not), which SHALL reveal that cell; revealed cells SHALL be kept in the open fight's state
(`terrain.revealed`) like spent effects. A hidden entry SHALL look like floor to movement (no `blocks`, `cost` 1, not
`opaque`). Everything that shows or names the map to the fight (the map pane, the overview, the placement screen, the
legend, the details, places in words, the positions line, the CLI's `options` and `status --prose`) SHALL show an
unrevealed cell as floor.

#### Scenario: Invisible until stepped on

- **WHEN** the bar map is drawn with its pressure plate unrevealed
- **THEN** the plate's cell is drawn as floor, the legend has no plate, and no place is named after it

#### Scenario: Revealed

- **WHEN** A steps on the plate and meets its check
- **THEN** the cell is revealed: drawn with its glyph and named "a pressure plate" (or its spent name once spent)

### Requirement: The path of a move

The system SHALL move a fighter to a destination along a path that is, among the ways of least cost, the one entering
the fewest cells with known `enter` effects, and among those the one deviating least from the straight line between
start and destination (the sum, over the cells entered, of the squared cross product of the destination's and the
cell's offsets from the start), remaining ties broken by the search's fixed direction order. Which cells are reachable
and at what cost SHALL NOT change. Free moves, dashes, disengages, flee walks and drags SHALL use it, and the outcome's
recorded path SHALL be that path.

#### Scenario: Along the row

- **WHEN** A on the bar map dashes from 4,8 to 10,8 with nothing in the way
- **THEN** the path is 5,8, 6,8, 7,8, 8,8, 9,8, 10,8

#### Scenario: A diagonal

- **WHEN** A moves from 2,2 to 5,5 on open floor
- **THEN** the path is 3,3, 4,4, 5,5

#### Scenario: Hazards still come first

- **WHEN** the straight way crosses broken glass and an equally cheap way doesn't
- **THEN** the path avoids the glass

#### Scenario: Nothing else changes

- **WHEN** the frozen AI cases and the roster rating are run
- **THEN** their results are identical to before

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

The system SHALL refuse a `then` for an action that carries the movement itself: one with a `dash` or `disengage` step (close_in,
back_off), a `drag` or a `flee` step, a closing action (a `close_in` step: tackle and the other actions used from 2 cells
that step in) and a slipping-away action (a `slip_away` step, like Hatsumi Masane's dance_floor_spin), with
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

### Requirement: Cover

A map legend entry SHALL accept an optional `cover`, 1 (low) or 2 (high), and the system SHALL add a defender's cover to their defense roll
against an opponent action used from 2 or more cells away that is neither a movement action nor a closing one (the
actions line of sight applies to), when the action's flight line (`flight_line()`, the cells strictly between the two)
crosses a cell with cover that is next to the defender and not next to the attacker; with several such cells the
highest value SHALL count, without adding up. The cover SHALL appear in the defense roll's parts as
`["behind <the cell's name>", N]` and in the record as `cover` (`cell`, `name`, `value`). Cover SHALL never block line
of sight, and SHALL not apply between neighbours.

The shipped maps SHALL give cover to: the bar's tables (1) and the bar counter (2), both no longer opaque; the park's
benches, fountain and railings (1); the alley's dumpsters (2), no longer opaque.

#### Scenario: A bottle across a table

- **WHEN** on `data/maps/bar.json` A throws a bottle at B from 3 cells away, and the line passes a table cell next to B
- **THEN** the throw is legal, and B's `defense_parts` include `["behind a table", 1]`

#### Scenario: Behind the bar

- **WHEN** B stands next to the bar counter and is shot across it from 4 cells away
- **THEN** B's defense gets `["behind the bar", 2]`

#### Scenario: Cover next to the shooter

- **WHEN** the only cover cell on the line is next to the attacker, not the defender
- **THEN** no cover applies

#### Scenario: Not in melee

- **WHEN** A jabs B, who stands next to a bench
- **THEN** no cover applies

#### Scenario: Open ground

- **WHEN** the line crosses no cover cell next to the defender
- **THEN** the defense roll has no cover part and the record has no `cover`

### Requirement: Rooted fighters don't move themselves

A fighter with a condition whose speed factor is 0 (`rooted`) SHALL make no movement of their own:
- no free move, dash or disengage;
- no closing in from 2 cells (`tackle`, a charge, any action that steps in);
- no slipping away after a hit;
- no move after the action;
- no fleeing to an exit.

Such an action or move SHALL be refused with the reason "rooted". Movement forced on them SHALL still happen: being
shoved, dragged, thrown or knocked back. A rooted fighter SHALL still act from where they stand.

#### Scenario: A rooted fighter tries to walk

- **WHEN** a rooted fighter asks to move one cell with `--to`
- **THEN** it is refused ("can't move: rooted")

#### Scenario: No tackle from two cells

- **WHEN** a rooted fighter tries `tackle` on someone 2 cells away
- **THEN** it is refused ("rooted")

#### Scenario: Shoved anyway

- **WHEN** a rooted fighter is hit by `shove`
- **THEN** they are pushed one cell, as usual

#### Scenario: Still swinging

- **WHEN** a rooted fighter is at striking distance and uses `jab`
- **THEN** it resolves as usual

### Requirement: Sliding ground

A map legend entry SHALL accept an optional `slide` (default false). When a push moves a fighter and they end a step on
a sliding cell, the system SHALL move them one more cell in the same direction, again while each cell they reach is
sliding, at most 3 cells beyond the push's own distance; the slide SHALL stop at a cell that isn't sliding (they stop
on it), before a blocking cell (they are slammed into it, as a push ends against a blocking cell today) or before a
fighter. Every cell the slide passes or stops on SHALL run its `shoved` effects as a push's cells do. A move, a drag
and a throw's landing SHALL not slide. The narration SHALL say the fighter skids across the cell's name, with no
number.

#### Scenario: Across the court

- **WHEN** a shove pushes a fighter one cell onto a polished floor (`slide: true`) with two more polished cells and then
  a plain cell behind
- **THEN** they end on the plain cell, three cells further than without the slide

#### Scenario: Into the ropes

- **WHEN** the slide reaches a cell next to the ring ropes (blocking, with a `shoved` effect)
- **THEN** they stop next to the ropes and the ropes' `shoved` effect applies to them

#### Scenario: The cap

- **WHEN** a push starts a slide over six sliding cells in a row
- **THEN** they move at most 3 cells beyond the push

#### Scenario: Walking is unchanged

- **WHEN** a fighter walks across sliding cells
- **THEN** they move as on plain floor

### Requirement: Darkness

A map SHALL accept an optional `dark` (default false). The system SHALL compute each cell's light level from the
map's legend lights, and on a dark map a cell SHALL be lit when its level is at least 0.1 (`LIT_LEVEL`).

- **A light's falloff:** a legend entry's `light: N` is a light at its cell's centre. At a distance `d` (Euclidean,
  between cell centres, in cells) it gives `(1 − (d/R)²)² / (1 + (d/c)²)`, where `R = 3.5 × N` (`LIGHT_REACH`) and
  `c = max(0.6 × N, 0.5)` (`LIGHT_CORE`), and nothing at `d ≥ R`.
- **What blocks it:** each light's share is multiplied by its visibility, traced cell by cell from the cell's centre to
  the light's centre (the two end cells aside):
  - an opaque cell, or a cell off the map, stops it;
  - where the trace passes exactly through a corner, the clearer of the corner's two cells counts (two walls meeting
    at the corner stop it);
  - a cell with `cover: 1` lets 0.65 of it through, and one with `cover: 2` lets 0.3 through (`COVER_PASS`);
  - fighters and objects never block it.
- **Its level:** a cell's level is the sum of the shares of the lights on its own level. A share whose falloff
  alone is under `LIT_LEVEL / 50` (0.002, `FALLOFF_FLOOR`) SHALL be left out, untraced: it bounds a big light's
  cost (a `light: 20` reaches 70 cells).
- **Tilesets:** tilesets' lights SHALL never count.
- **The darkness defense:** on a dark map, an opponent action used from 2 or more cells away that is neither a
  movement action nor a closing one (the actions cover applies to) against a defender on an unlit cell SHALL add 2 to
  the defense roll, as `["in the dark", 2]` in its parts and `dark: true` in the record, next to any cover. Melee and
  neighbours SHALL be unaffected.
- **A map that isn't dark:** its lights SHALL change nothing but the drawing.

The model's numbers (`LIGHT_REACH`, `LIGHT_CORE`, `COVER_PASS`, `LIT_LEVEL`) SHALL be defined once in the engine;
the web client's drawing takes them from the server.

#### Scenario: A bottle into the dark

- **WHEN** on a dark map A throws a bottle from 4 cells away at B, who stands on a cell no light reaches
- **THEN** B's defense parts include `["in the dark", 2]`

#### Scenario: Under the bulb

- **WHEN** B stands within the bulb's radius and in its sight
- **THEN** no darkness part applies

#### Scenario: Behind the chimney

- **WHEN** B is within the bulb's radius but the chimney (an opaque cell) lies between the bulb and B's cell
- **THEN** B's cell is unlit and the darkness part applies

#### Scenario: Past the old square

- **WHEN** a dark map has one light with `light: 3` at (5, 5) and nothing between it and the cells to its right
- **THEN** (9, 5) is lit (level about 0.123) and (10, 5) is unlit (level about 0.069)

#### Scenario: The square's corner

- **WHEN** a dark map has one light with `light: 3` at (5, 5) and nothing round it
- **THEN** (8, 8) is lit (level about 0.107)

#### Scenario: Two lights add up

- **WHEN** a dark map has two lights with `light: 3` at (5, 5) and (15, 5), and nothing between them
- **THEN** (10, 5) is lit (about 0.137), though either light alone would leave it unlit

#### Scenario: Low cover lets light through

- **WHEN** a dark map has one light with `light: 3` at (5, 5), and (6, 5) has `cover: 1`
- **THEN** (8, 5) is lit (about 0.223 × 0.65 = 0.145)

#### Scenario: High cover keeps it out

- **WHEN** a dark map has one light with `light: 3` at (5, 5), and (6, 5) has `cover: 2`
- **THEN** (8, 5) is unlit (about 0.223 × 0.3 = 0.067)

#### Scenario: An object doesn't shade itself

- **WHEN** a dark map has a row of shelves (`cover: 2`, one entry) from (4, 4) to (11, 4), a crate (`cover: 1`) on
  (3, 4) and a light on (12, 5)
- **THEN** the shelves are one object (edge-joined cover cells of one name and cover) and the crate another; the
  light reaches (4, 4) whole (the shelves it passes are its own), (8, 3) behind three shelves at 0.3³ of it, and the
  crate less than 0.3 of it

#### Scenario: Through a corner

- **WHEN** a light is on 5,5, 6,5 is opaque and 5,6 isn't
- **THEN** all of the light reaches 6,6; with 5,6 opaque too, none of it does, and none reaches 7,7

#### Scenario: Fighters cast no shadow for the rules

- **WHEN** a fighter stands on (6, 5) between a light with `light: 3` at (5, 5) and B on (8, 5)
- **THEN** B's cell is lit

#### Scenario: Another level

- **WHEN** a dark map with levels has a light on level 0 and B stands on level 1 at the same x and y
- **THEN** B's cell gets nothing from that light

#### Scenario: Close in the dark

- **WHEN** A jabs B on an unlit cell of a dark map
- **THEN** no darkness part applies

#### Scenario: A lit map

- **WHEN** a map without `dark` has lights and B stands far from them
- **THEN** no darkness part applies

#### Scenario: A faint share left out

- **WHEN** a dark map has a `light: 20` and a cell within its reach where its falloff alone is under 0.002
- **THEN** that cell gets no share of it, and a nearer cell gets its full falloff

### Requirement: Soft ground

A map legend entry SHALL accept an optional `soft`, 1 or 2. When a hit throws, drags or pushes its target and the
target ends the action on a soft cell, or the hit leaves the target prone on a soft cell, the system SHALL lower the
hit's damage by the cell's `soft` (never below 0), and record it as `cushioned` (the cell's name). A soft cell's own
`shoved` effects SHALL deal their damage lowered by its `soft` the same way. The narration SHALL say the cell takes
the sting out, with no number.

#### Scenario: Thrown onto the mat

- **WHEN** a throw that would deal 5 damage lands its target on a mat with `soft: 2`
- **THEN** the target takes 3, and the record has `cushioned` naming the mat

#### Scenario: Padded ropes

- **WHEN** a fighter is shoved into ring ropes with `soft: 1` whose `shoved` effect deals 1d4
- **THEN** the effect's damage is the roll less 1, never below 0

#### Scenario: Struck while standing on it

- **WHEN** a jab hits a fighter standing on the mat and doesn't knock them down
- **THEN** the damage is not lowered

### Requirement: Fire and water cells

The shipped maps SHALL use cell effects for fire and water. The Warehouse legend SHALL have `O` ("burning oil", tile
`fire`, light 3) with an `enter` and a `stay` effect that each give `burning` for 3 turns, with no check, on the cells
(32,31) (33,31) (32,32) (33,32) (19,18) (20,18) (19,19). The Pit's brazier and the Bar's fireplace SHALL keep their
`shoved` damage (1d6) and also give `burning` for 3 turns. The puddles of Night Alley, Alley Court and The Spike Bridge,
Rec Center Court's wet patch, the ponds of Park Square and City Park and the stream of The Spike Bridge SHALL give `wet`
for 3 turns on `enter` (the ponds also on `shoved`), after any slip. A tile `fire` SHALL exist in the dark and light
tilesets with a glyph of two single-width characters.

#### Scenario: Walking into the oil

- **WHEN** A walks onto a burning-oil cell of the Warehouse
- **THEN** A has one burning instance of 3 turns, and ending the turn there adds a second

#### Scenario: Shoved into the fireplace

- **WHEN** B is shoved against the Bar's fireplace and the damage die is 4
- **THEN** B loses 4 HP and has one burning instance

#### Scenario: Through the puddle

- **WHEN** A, with AGI 5, walks onto a puddle of Night Alley (slip check AGI against 5)
- **THEN** the slip check is met and A is wet for 3 turns

#### Scenario: Every tile is drawn

- **WHEN** the shipped maps are linted against the dark and light tilesets
- **THEN** every tile name they use exists in both

### Requirement: Room to move for a big fighter

A move of a fighter SHALL be a path of top-left cells whose whole footprint is on the map, walkable and free of other
fighters at every step; a step SHALL cost the highest `cost` among the cells it newly covers. A footprint that would
cross a blocking cell, a cell off the map or another fighter SHALL stop the path there, so a 2×2 fighter can't pass a
gap 1 cell wide. A push or a drag SHALL move the whole footprint and stop at the first step where any of its cells
would block. Zone of control and flanking SHALL count the cells next to any cell of the footprint.

#### Scenario: Too big for the door

- **WHEN** a large cyclops at 2,2 must reach 10,2 and the only way is a 1-cell gap in a wall at 6,3
- **THEN** 10,2 is not reachable for the cyclops, and a medium fighter at 2,2 reaches it through the gap

#### Scenario: Pushing someone big

- **WHEN** a huge fighter shoves a large one 1 cell east and the cell east of its top-right cell is a wall
- **THEN** the large fighter is slammed against the wall and stays where it was

#### Scenario: A small fighter is not slowed by a big one's room

- **WHEN** a medium fighter walks past a large cyclops, keeping 1 cell away from its footprint
- **THEN** the cells it crosses are those of a medium fighter's move, and the cyclops's zone of control applies to them

### Requirement: Terrain under a big fighter

An `enter` effect SHALL apply when any cell of a fighter's footprint newly covers its cell during a move or a forced
move, once per fighter and effect. A `stay` or `shoved` effect and soft ground SHALL apply when any cell of the
footprint is on such a cell, once per fighter. A large or huge fighter SHALL never take a stair link and SHALL never be
placed or moved so that its footprint crosses the edge of a level.

#### Scenario: One foot on the trap

- **WHEN** a large cyclops moves 1 cell east so that its top-right cell enters a spike trap
- **THEN** the trap's effect applies to the cyclops once

#### Scenario: Soft under one corner

- **WHEN** a large cyclops is thrown down and one of its cells is on a mattress (`soft` 2)
- **THEN** the damage is lowered by 2, once

#### Scenario: No stairs for the cyclops

- **WHEN** a large cyclops stands at the foot of a stair
- **THEN** the cell at the stair's other end is not reachable for it

### Requirement: Sight and shots to a big fighter

Line of sight and shot distance between fighters SHALL be measured between their nearest cells that see each other: a
fighter SHALL see a big fighter when any of its cells is in sight, and cover, darkness and high ground SHALL be judged
on that pair.

#### Scenario: Peeking over the crate

- **WHEN** a crate hides the top-left cell of a large cyclops from a shooter but not its top-right cell
- **THEN** the shooter sees the cyclops and the shot distance is measured to the top-right cell

### Requirement: Traps that push

A cell effect SHALL accept `push`: `{"cells": N, "dir": D}`, with N at least 1 and D one of `n`, `ne`, `e`, `se`,
`s`, `sw`, `w`, `nw` (north is up the map, y decreasing). An effect SHALL be valid with `push` alone, and `push` SHALL
be refused on a `shoved` effect. When an effect with `push` applies (no check, or its check failed), its conditions
and damage SHALL apply first. Then the fighter SHALL be pushed up to N cells in direction D, as a shove pushes:
stopping before a blocking cell, another fighter or a diagonal corner, and ending on the first open-air cell, where
they fall. The cells pushed onto SHALL apply their `shoved` effects at the end of the turn. The outcome's `terrain`
record SHALL carry the push (cells covered and cells not covered).

A push from an `enter` effect SHALL end the fighter's movement as an incapacitating effect does ("A fall on the way
ends the turn"): the rest of that move is lost; on the move before the action, or a closing action's step-in, the
action is not taken (`result` "interrupted"); on a dash, a disengage, a slip-away or a drag the rest of the movement
is lost; on the move after the action, the rest of that move is lost. Either way, `interrupted` records the trap. A
push from a `stay` effect SHALL apply at the end of the turn, and in `upkeep()`.

#### Scenario: The spring plate

- **WHEN** A walks from 3,4 over 4,4 (a plate: enter, AGI against 7, push 2 south) towards 6,4, and the check die
  leaves A under 7
- **THEN** A ends on 4,6, does not reach 6,4, and `interrupted.during` is "move"

#### Scenario: Off the walkway

- **WHEN** on level 1, A fails a plate's check (push 2 south) on 10,5, and 10,6 is open air
- **THEN** A is pushed onto 10,6 and falls to level 0 below it, taking the fall's 1d6 and its prone check

#### Scenario: Against the wall

- **WHEN** a plate pushes A 2 east and 5,4, the cell east of the plate, is a wall
- **THEN** A stays on the plate, and the record says 2 cells were not covered

#### Scenario: Kept their feet

- **WHEN** A's check on the plate is met
- **THEN** A is not pushed, walks on, and the action is taken

#### Scenario: Push only

- **WHEN** a legend entry's effect is `{"when": "enter", "push": {"cells": 1, "dir": "w"}}`
- **THEN** the map loads

#### Scenario: No chained pushes

- **WHEN** an effect is `{"when": "shoved", "push": {"cells": 1, "dir": "w"}}`
- **THEN** the map is refused with the schema's message

#### Scenario: Spikes below

- **WHEN** a plate pushes A into open air above a ground cell with a `shoved` effect of 1d6 piercing
- **THEN** A falls onto that cell and takes the fall's damage and the spikes' 1d6

