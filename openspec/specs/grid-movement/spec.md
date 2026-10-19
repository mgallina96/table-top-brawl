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

Each fighter in a scene SHALL have `current_status.position` `[x, y]`, a cell that doesn't block. Two living fighters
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

### Requirement: Distance is derived from positions

The distance between two placed fighters SHALL be the Chebyshev distance of their cells. They SHALL be `striking`
at distance 1 and `apart` at 2 or more, unless they are clinched, which requires distance 1. The stored
`current_status.range` SHALL always equal this derived value, and anything that moves a fighter SHALL update it for
everyone in the scene.

#### Scenario: Diagonal is adjacent

- **WHEN** A stands at 2,2 and B at 3,3
- **THEN** their distance is striking

#### Scenario: Three fighters stay consistent

- **WHEN** A and B are clinched at 2,2 and 3,2 and C stands at 5,2
- **THEN** C is apart from both A and B

### Requirement: Speed

A fighter's speed SHALL be their sheet's `speed` when present, else 2 + AGI // 3.

#### Scenario: Default speed

- **WHEN** a fighter with AGI 6 and no `speed` moves
- **THEN** they can cover up to 4 cells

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

A fighter starting their turn adjacent to an enemy who can act SHALL be able to move only one cell, whatever its cost
within their speed. A move entering a cell adjacent to an enemy who can act SHALL end there. Fighters who are
clinched, pinned, prone or down SHALL not move. Enemies SHALL be fighters not on the same side, sides coming from the
fight's overrides, else the sheet's `side`, else `pack:<creature id>`, else none (everyone's enemy).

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

### Requirement: Movement actions

An action with `move: "dash"` SHALL be the turn's whole movement, up to twice the actor's speed, zone of control
applying. An action with `move: "disengage"` SHALL, on a hit, move the actor up to their speed to the chosen cell,
ignoring zone of control from enemies adjacent to the starting cell; on a miss the actor SHALL stay. An action with
`push: N` SHALL, on a hit, move the defender up to N cells straight away from the actor (snapped to the nearest of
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

An action whose `range` lists `apart` and whose `set_range` is striking or clinch SHALL be usable from distance 2:
the actor SHALL first step into a free cell adjacent to the defender, the one on the line between them when free,
else the first free one clockwise from north, and SHALL stay there on a miss; with no free cell it SHALL be refused
("no room to close in"). An action with `set_range: apart` used from striking or clinch, without `move` or `push`,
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

An action with `drag: N` SHALL need the actor clinched with the defender and, on a hit, SHALL move the actor up to N
cells to the chosen free cell, ignoring zone of control, with the defender ending on the last cell the actor left, the
two still clinched and any pin or hold kept. On a miss nobody SHALL move. The common `drag` (clinch, STR vs STR|AGI,
cost 2, `drag: 2`) SHALL be open to humanoids and beasts.

#### Scenario: Dragged to the wall

- **WHEN** A, clinched with B, lands drag toward a cell 2 steps away next to a wall
- **THEN** A is on that cell, B is adjacent to A on A's previous path, and they are still clinched

### Requirement: Charging

An action with `charge: true` SHALL get +1 attack and +1 damage when this turn's move covered 2 or more cells in one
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
crossable, the goal never a blocking cell), computed once per map and goal and reused for the rest of the fight;
fighters SHALL NOT block it (they move), and a cell with no path SHALL have no distance. A dash's and a disengage's
default destination SHALL use it (the reachable cell with the lowest distance to the target for a dash, the highest
for a disengage), breaking ties towards the straight line to the target and then by cost, and an action that gains
nothing SHALL still be refused.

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
at distance 2 or more, other than a movement action (`move`) or a closing action, SHALL be refused with "can't see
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

The system SHALL apply the `effects` a legend entry lists, each with `when` (`enter`: a cell the actor moved into on their own turn; `stay`:
the cell a fighter ends their own turn on, skipped turns included; `shoved`: a cell a fighter was pushed, dragged or
thrown onto), an optional `check` `{stat, dc}` (d10 + stat meeting dc avoids it), and `conditions` (entries as in
`on_hit`) and/or `damage` (dice), at the end of `resolve()`, after the action and before
`end_turn()`: the actor's `enter` effects, then each shoved fighter's `shoved` effects in scene order, then the actor's
`stay` effects; `upkeep()` SHALL apply `stay` effects only. Each effect SHALL apply at most once per fighter per turn
and never to the dead. Each effect SHALL draw its check d10, then its damage dice. Movement itself SHALL still draw no
dice, and an action's legality SHALL never depend on an effect.

#### Scenario: Tripping over a chair

- **WHEN** A moves through a chair cell (enter: AGI vs 6 or prone), jabs B, and the check die is 1 with AGI 4
- **THEN** the jab is resolved as usual, then A becomes prone, and the outcome's `terrain` records the failed check

#### Scenario: Once per turn

- **WHEN** A walks over three broken-glass cells (enter: bleeding)
- **THEN** A gains one bleeding instance

#### Scenario: Shoved into the fire

- **WHEN** A shoves B onto the cell next to the fireplace and B is pushed against it (shoved: 1d6)
- **THEN** after the shove, B takes the fireplace's damage

#### Scenario: The dice order

- **WHEN** a turn with a scripted RNG moves through chairs and jabs
- **THEN** the jab's dice are drawn first and the chair's check d10 after them

#### Scenario: Legality ignores effects

- **WHEN** `why_not(..., to=)` judges a jab after a move through chairs
- **THEN** A is judged standing at the destination, not prone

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

