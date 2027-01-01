## MODIFIED Requirements

### Requirement: A fall is recorded

The session SHALL keep, in the status of a fighter who lies after a turn (prone, down, unconscious, asleep or dead), `fell`. Its
`side` is written when they start lying and kept while they lie: 1 to the right, -1 to the left, away from the turn's actor by
column; 1 when they share the column, are the actor themselves or there is none. On their death it SHALL also get
`force` (by the share of their max HP that turn took: under 0.15 `light`, from 0.4 `heavy`, else `normal`), `stood`
(they were not lying before the turn), `room` (the cells free to the west, the north, the east and the south of the
one they died on, before the first that is solid, open air or off the map, on their level: 0 to 3 each) and `push`, the way from the actor to them as the signs of the columns' and the
rows' difference (`[0, 0]` with no other actor), and `share`, the share of their max HP that turn took (0 when it took none). A living fighter who stood SHALL get the same keys, and `at`, their cell, when another's turn lays
them down or they fall down, unconscious or asleep on their own; one who only goes prone on their own turn gets the side
alone. While they lie, all but the side SHALL be dropped only when they are on another cell, and then the `share` too SHALL stay for one who is `down` or `unconscious` (who goes so on a cell that isn't their fall's SHALL get the side and that turn's `share`): a blow leaves it, but that one who lay awake and is `down` or
`unconscious` after a later turn gets that turn's `share`. Killed on that
cell, their death's `fell` SHALL also have `after`: the side, the force, the push, the room and the share of the fall that downed them.
It is for the picture alone: their cell never changes. No rule and no AI decision SHALL read it. It SHALL be saved with the
fight, go with an undo, be dropped when the fighter gets up or lives again standing, and be the same when the fight's
commands are replayed. A lying fighter SHALL lie to this side on every screen that turns one.

#### Scenario: Killed standing by a heavy blow

- **WHEN** A at (4, 4) kills B, standing at (5, 4), with a blow that takes half of B's max HP
- **THEN** B's status has `fell` `{"side": 1, "force": "heavy", "stood": true, "push": [1, 0], "share": 0.5}` and its `room`

#### Scenario: Knocked down, then killed

- **WHEN** A, west of B, knocks B down, then C, south-east of B, kills them with a blow of a tenth of their max HP
- **THEN** after the first turn B's `fell` has the side 1, `stood` true, the push `[1, 0]` and `at` B's cell, and after the second it has `after`, the first fall, and the same side, `light`, `stood`
  false and the push `[-1, -1]`

#### Scenario: The room beside a wall

- **WHEN** B dies with a wall right to the east, another two cells to the north, open air three cells to the west and
  nothing within three cells to the south
- **THEN** B's `fell` has the `room` `[2, 1, 0, 3]`, also after the wall to the east is destroyed

#### Scenario: Bleeding to death on the ground

- **WHEN** a fighter lying down dies at the end of their own turn
- **THEN** their `fell` keeps its side and has the push `[0, 0]`

#### Scenario: Hit while down

- **WHEN** a fighter who was knocked down is missed by a blow, and then hurt by another that leaves them alive
- **THEN** their `fell` is unchanged after both

#### Scenario: Passing out on the ground

- **WHEN** a fighter knocked down by a blow of a tenth of their max HP is beaten unconscious there by one of half of it
- **THEN** their `fell` has the `share` 0.5, and all else in it is what the first blow left

#### Scenario: Asleep with no damage

- **WHEN** a standing fighter is put to sleep by another's action that does no damage
- **THEN** their `fell` has the `share` 0

#### Scenario: Moved while down

- **WHEN** a fighter who was knocked down, awake, is moved to another cell and still lies
- **THEN** their `fell` is the side alone, and in 3D they lie whole on their new cell

#### Scenario: Lying down with care

- **WHEN** a fighter goes prone on their own turn
- **THEN** their `fell` is the side alone, and in 3D their card tips over whole on their cell

#### Scenario: Up again

- **WHEN** a fighter who was knocked down stands up
- **THEN** their status has no `fell`

#### Scenario: Saved, undone and replayed

- **WHEN** a fight with a knockdown to the left and a death is saved and opened again, or its commands are replayed
- **THEN** both `fell` are the same and both still lie to the same sides; after an undo of the death's turn that
  fighter's `fell` is what it was before it

#### Scenario: Moved while down for good

- **WHEN** a fighter beaten unconscious by a blow of half their max HP is dragged to another cell
- **THEN** their `fell` is the side and the `share` 0.5, and in 3D they lie whole on their new cell
