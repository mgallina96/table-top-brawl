# grid-movement Specification

## Purpose

Where fighters stand and how they move (`resolve.py`): maps, positions on cells, the distance derived from them, speed,
the free move before an action, zone of control, and the movement actions (dash, disengage, push, closing in, slipping
away). Distance words (`apart`, `striking`, `clinch`) used by every other spec come from here.

## Requirements

### Requirement: Maps

A fight SHALL take place on a map: rows of equal length whose glyphs are all named in a legend, each legend entry
giving a `name`, its `tags` and whether it `blocks` movement. `.` SHALL be floor when the legend doesn't define it.
Cell `(0, 0)` SHALL be the top-left one, x growing to the right and y downward. When no map is given the default
arena (`maps/arena.json`, 10×10, walls around, one door) SHALL be used.

#### Scenario: Unknown glyph

- **WHEN** a map row contains `T` and the legend has no `T`
- **THEN** loading fails with "rows: unknown glyph 'T'"

#### Scenario: No map

- **WHEN** a fight or CLI scene is started without a map
- **THEN** it is played on the default arena

### Requirement: Positions

Each fighter in a scene SHALL have `current_status.position` `[x, y]`, a cell that doesn't block. Two living fighters
SHALL never share a cell. Dead and fled fighters SHALL have no position and occupy no cell. Resetting a sheet SHALL
clear its position.

#### Scenario: Occupied

- **WHEN** a fighter is placed on the cell another living fighter stands on
- **THEN** it is refused ("cell 3,4 is taken by Dario")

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
dice. The destination SHALL be reachable: within speed steps (8 directions, no corner cutting between two blocking
cells), through cells that don't block and aren't held by a standing enemy (allies, the down, the unconscious and the
dead can be passed), ending on a free cell. The action SHALL be checked and resolved from the destination.

#### Scenario: Move and jab

- **WHEN** A with speed 3 stands 3 cells from B, moves to the cell next to B and uses jab
- **THEN** the jab is resolved at striking distance

#### Scenario: Too far

- **WHEN** A with speed 3 asks for a cell 5 steps away
- **THEN** the action is refused ("can't reach 7,2: too far") and nothing changes

#### Scenario: No dice for movement

- **WHEN** a turn moves and then jabs with a scripted RNG
- **THEN** the dice are drawn in the same order as a jab without the move

### Requirement: Zone of control

A fighter starting their turn adjacent to an enemy who can act SHALL be able to move only 1 cell. A move entering a
cell adjacent to an enemy who can act SHALL end there. Fighters who are clinched, pinned, prone or down SHALL not
move. Enemies SHALL be fighters not on the same side, sides coming from the fight's overrides, else the sheet's
`side`, else `pack:<creature id>`, else none (everyone's enemy).

#### Scenario: Caught

- **WHEN** A starts next to an enemy B who can act and asks for a cell 2 steps away
- **THEN** it is refused ("can't reach 4,2: next to Dario, one step only")

#### Scenario: Stopped on arrival

- **WHEN** A's path to a cell passes a cell adjacent to enemy B
- **THEN** cells beyond that one are not reachable through it

#### Scenario: Packmates don't hold each other

- **WHEN** two wolves of the same pack stand side by side
- **THEN** each can move its full speed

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

