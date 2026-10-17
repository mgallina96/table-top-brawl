## ADDED Requirements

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
counting as crossing; it SHALL be symmetric and SHALL ignore fighters and objects. A cell SHALL be opaque when its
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

#### Scenario: Symmetric

- **WHEN** `sees(a, b)` is asked for any two cells of the bar map
- **THEN** it equals `sees(b, a)`

#### Scenario: Running round the wall

- **WHEN** A uses close_in toward B behind a wall
- **THEN** sight is not checked and the dash is judged as before

### Requirement: Cell effects

A legend entry MAY list `effects`, each with `when` (`enter`: a cell the actor moved into on their own turn; `stay`:
the cell a fighter ends their own turn on, skipped turns included; `shoved`: a cell a fighter was pushed, dragged or
thrown onto), an optional `check` `{stat, dc}` (d10 + stat meeting dc avoids it), and `conditions` (entries as in
`on_hit`) and/or `damage` (dice). The system SHALL apply them at the end of `resolve()`, after the action and before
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

## MODIFIED Requirements

### Requirement: Maps

A fight SHALL take place on a map: rows of equal length whose glyphs are all named in a legend, each legend entry
giving a `name`, its `tags`, whether it `blocks` movement, and optionally its `cost` to enter (an integer of 1 or more,
default 1), whether it is `opaque` (default: whether it blocks) and its `effects`. `.` SHALL be floor when the legend
doesn't define it. Cell `(0, 0)` SHALL be the top-left one, x growing to the right and y downward. When no map is
given the default arena (`maps/arena.json`, 10×10, walls around, one door) SHALL be used.

#### Scenario: Unknown glyph

- **WHEN** a map row contains `T` and the legend has no `T`
- **THEN** loading fails with "rows: unknown glyph 'T'"

#### Scenario: No map

- **WHEN** a fight or CLI scene is started without a map
- **THEN** it is played on the default arena

#### Scenario: Plain legends are unchanged

- **WHEN** the arena (no cost, opaque or effects anywhere) is loaded
- **THEN** every walkable cell costs 1, every wall is opaque and no cell has an effect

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
