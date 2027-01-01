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
alone, unless they fell between levels. While they lie, all but the side SHALL be dropped only when they are on another cell: a blow leaves it, but that one who lay awake and is `down` or
`unconscious` after a later turn gets that turn's `share`. Killed on that
cell, their death's `fell` SHALL also have `after`: the side, the force, the push, the room and the share of the fall that downed them.
One who lies after a turn in which they fell through open air (map-levels, "Falls") and is on the cell that fall landed them on SHALL
get all of these, dead or alive, whoever's turn it was and whether or not they lay before it, and `drop`: `[columns, rows, levels]`, how far
the open-air cell they went over is from the landing cell, as if on one level, and the levels fallen. Their side and their push SHALL then be
worked out from that open-air cell, rows counted within a level, and their room from the landing cell. `after` SHALL carry the first
fall's `stood` and `drop` too, and its own `after` if it has one. One who goes over the edge while they still lie as they were thrown SHALL have that
fall in `after` too, with its `at`. One who keeps their feet SHALL get no `fell`.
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

- **WHEN** a fighter who was knocked down is moved to another cell and still lies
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

#### Scenario: Shoved over the edge

- **WHEN** A at (4, 2) on level 1 shoves B from (5, 2) onto the open air at (6, 2), and B lands prone on the ground cell under it
- **THEN** B's `fell` has the side 1, `stood` true, the push `[1, 0]`, `drop` `[0, 0, 1]`, and `at` and `room` of the ground cell

#### Scenario: Landed beside

- **WHEN** B falls two levels over the open air at (6, 2), lands on the cell of column 7 and row 2 as the one below is taken, and dies of it
- **THEN** B's `fell` has the `drop` `[-1, 0, 2]`, and their `died_at` is the landing cell

#### Scenario: On their feet

- **WHEN** B is shoved over the edge, passes the AGI check and still stands after the turn
- **THEN** B's status has no `fell`

#### Scenario: A jump down that ends prone

- **WHEN** a fighter drops into open air on their own turn and misses the AGI check
- **THEN** their `fell` has the push `[0, 0]`, `stood` true and the `drop`

#### Scenario: Pushed over while lying

- **WHEN** B, who lies prone by the edge, is pushed over it and lies on the landing cell after the turn
- **THEN** B's `fell` is a new one, with `stood` false and the `drop`

#### Scenario: Pushed over while limp

- **WHEN** B, knocked down by the edge on the turn before, is pushed over it and lies on the landing cell after the turn
- **THEN** B's `fell` has the `drop`, and its `after` is the knockdown with its `at`; the entry in `falls` has the knockdown's own entry seventh, as it was sent before the push

#### Scenario: Killed where the drop left them

- **WHEN** B, prone where a fall of one level left them, is killed there on a later turn
- **THEN** their `fell` has no `drop` of its own, and its `after` has the first fall's `stood` and `drop`

### Requirement: Falls sent with the map

The map node of a `layers` session SHALL carry `falls`: `[side, force, seed, push, stood, room]` by fighter id, and
seventh the entry of the fall in `after`, if there is one, with the same seed (that of its `at`, if it has one) and its own `stood` (true in a save without it), for each fighter in
`lying` whose `fell` has a `force`, dead or alive on the cell of its `at`, and whose portrait has parts; `push`, `stood` and `room` are as recorded, `room` being `[3, 3, 3, 3]` for a save without it; an entry whose fall has a `drop` SHALL carry it eighth, the seventh being null with no `after`; `seed` is a
whole number made from the fighter's id and the cell they died, or were downed, on. It SHALL be held back while a motion plays, as
`lying` is.

#### Scenario: Who is in it

- **WHEN** the map shows four bodies: one with parts killed standing, one with parts killed lying, one whose portrait
  has no parts and one from a save with no `fell`, and three fighters with parts who lie alive: one whose `fell` is the
  side alone, one downed on their cell and one moved since
- **THEN** `falls` has only the first two and the one downed on their cell, each with its push and room, the first alone as `stood`, and it is the same after the fight is opened
  again

#### Scenario: After the blow

- **WHEN** a killing blow's motion plays
- **THEN** the client gets `falls` with `lying`, in the patch at the motion's end

#### Scenario: With a drop

- **WHEN** one body with parts fell one level straight down, and another was knocked down on its own level
- **THEN** the first's entry has eight items, the seventh null and the last `[0, 0, 1]`, and the second's has six

## ADDED Requirements

### Requirement: A fall between levels

In the 3D view, a fighter with parts whose entry in `falls` has a `drop`, and whom the client had drawn alive just before, SHALL go limp at the edge and
fall with their body loose to the cell they landed on, as one fall over however many levels, with no stop at those between.
- **Start:** the fall SHALL start when the motion has them leave the open-air cell, in the pose they were drawn in, standing or lying. The
  stiff card SHALL NOT be seen to drop, nor to wait at the edge.
- **In the air:** the height SHALL go down ever faster, `AIR_S` (0.4 s) for one level and that times the square root of the levels for more. The body
  SHALL hang by no floor: its limbs trail and it turns toward its side. The card of one from lying tips up on the way and is flat again as it lands. It goes straight down the open-air cell, and across to a landing cell beside it only during the last level.
- **Landing:** on the floor of the landing cell it SHALL go on as a fall from standing or from lying does (The fall), harder for the speed it comes with, at rest at most 2.2 s after it lands.
  What a kill took off SHALL fall with it, and no blood SHALL be on the floor before it lands.
- **The flash:** the landing cell SHALL flash as they land, not before, and no longer than its frame, however long the body still moves.
- **Several at once:** fighters who fall in the same turn SHALL all go over the edge at the same moment.
- **The same again:** the pose at any time SHALL come from the entry alone. A body not seen alive just before SHALL be drawn at rest at once, in the same pose and place.

Nothing else SHALL take a body from one level to another: one thrown or jolted near open air stays on its level by its `room`, and the grab mode
stops it at the edge (map-3d-drag). One with no parts SHALL fall as a card and tip over where it lands.

#### Scenario: Off the mezzanine

- **WHEN** in 3D a fighter with parts is shoved off a mezzanine and ends prone
- **THEN** from the edge on, their picture changes from frame to frame while their height only goes down, by 1.6 cells in all, and they come to rest on their landing cell's level

#### Scenario: Two levels

- **WHEN** a fighter with parts falls two levels and dies
- **THEN** they are in the air 0.57 s, never slower on the way than a moment before, and lie on the lower level

#### Scenario: The actor walks on

- **WHEN** the one who shoved them has a move after the action
- **THEN** the body falls while the actor walks, and isn't held at the edge until the walk ends

#### Scenario: On their feet

- **WHEN** a fighter with parts is shoved off and keeps their feet
- **THEN** their card slides down as before and stands on the landing cell, never going limp

#### Scenario: Held together in a drop

- **WHEN** falls with a drop of one, two and four levels, from standing and from lying, to both sides, face up and face down, with twenty seeds each, are followed to their end
- **THEN** every bone keeps its length within 5%, no point is under the landing's floor nor past a solid cell by more than a twentieth of a cell, and all are at rest by 2.2 s after they land

#### Scenario: The same in any steps

- **WHEN** a fall with a drop is worked out in steps of 16 ms and again in one of 4 s
- **THEN** both end in exactly the same pose, and the same fall with no drop ends in another

#### Scenario: Two fall in one turn

- **WHEN** one action sends two fighters over an edge
- **THEN** the motion has one frame in which both leave their open-air cells, and one in which both landing cells flash

#### Scenario: Opened again after a drop

- **WHEN** the page is loaded again after that fall
- **THEN** the body lies at once where and as it came to rest, and nothing falls

#### Scenario: Killed by a blow near the edge

- **WHEN** a heavy blow with the push `[1, 0]` kills a fighter on a mezzanine, the open air one cell to the east
- **THEN** their body comes to rest on the mezzanine, no part past the edge by more than a twentieth of a cell

#### Scenario: The turn waits for the drop

- **WHEN** a fighter with parts is shoved off in 3D while auto-play runs
- **THEN** the next turn begins only once the body lies still on the lower level
