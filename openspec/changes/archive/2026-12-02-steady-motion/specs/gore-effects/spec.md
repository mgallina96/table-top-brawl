## MODIFIED Requirements

### Requirement: Gore bursts play with the motion

`marks.bursts(before, outcome)` SHALL return the turn's bursts, each `(kind, cell, dir, phase)`:

- **`crack`:** for a `SubmissionProgress` or `HoldSqueezed`, at the held fighter's cell, phase `act`;
- **`dust` at a knockdown:** for a `Knockdown`, at the fighter's cell, phase `act`;
- **`dust` at a fall:** for a `Fell` or a `Landed`, at its `to`, phase `end`;
- **`dust` at a wall:** for a `Pushed` with `blocked` over 0, and for a `Slid` whose next cell blocks. It goes on the
  end cell, with `dir` toward what stopped them, phase `end`.

With the flag on, the fight presenter and the replay viewer SHALL send them with the motion, as they send its fiery
areas. With the flag off they SHALL send none. An `act` burst SHALL ride the frame that shows the blow land on its
cell, and never a frame before it:

- an action of several hits or an area: the flash (or flames) frame of the hit that flashed its cell, after its
  flight;
- an action of one hit: its flash on the target (the first frame after the flight, and after a fire hold);
- with no flash (a miss, a knockdown without a hit): the first frame of phase `act` after the flight and the fire hold,
  or the motion's last frame when there is none.

An `end` burst SHALL ride the motion's last frame. The client SHALL start each burst with the frame that carries it
and SHALL drop them when a key cuts the motion short.

- **The crack:** jagged white lines over a dark red edge on the cell, gone in 0.4 s. Nothing else on the map moves.
- **The dust:** grey mosaic specks spreading from the cell (toward `-dir` from a wall, with a few stone chips),
  gone within 1.2 s.

#### Scenario: A squeeze

- **WHEN** A's hold on B, on 3,2, makes a `HoldSqueezed`
- **THEN** `bursts()` returns `("crack", (3, 2), None, "act")`

#### Scenario: Shoved into the wall

- **WHEN** A pushes B from 3,2 toward a wall at 7,2, and B stops on 6,2 with `blocked` 1
- **THEN** `bursts()` returns `("dust", (6, 2), (1, 0), "end")`

#### Scenario: Not sent when off

- **WHEN** the flag is off and a turn knocks B down
- **THEN** the motion the client receives carries no bursts

#### Scenario: A shot's knockdown lands with the shot

- **WHEN** A shoots B four cells away and the hit knocks B down (a `Knockdown`), with web-shot-lines' `fly` on
- **THEN** the knockdown's dust rides the hit's flash frame, the one after the shot's flight frame, and its `at` in
  the `play` equals the shot effect's `at` plus its `ms`

#### Scenario: A thrown object's knockdown, cell by cell

- **WHEN** A throws a bottle at B three cells away (no `fly`: one frame of `FLY_STEP` per cell) and the hit knocks B
  down
- **THEN** the knockdown's dust rides the hit's flash frame, after the three flight frames
