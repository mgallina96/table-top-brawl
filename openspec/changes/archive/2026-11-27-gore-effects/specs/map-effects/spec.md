## MODIFIED Requirements

### Requirement: Marks on the ground are kept in the fight state

The system SHALL keep a fight's ground marks in `FightState.marks`.

- **What a mark is:** a tuple of records `{"at": [x, y], "kind": k, "seed": n}`, in the order they were made (the
  newest last), plus:
  - `"dir": [dx, dy]` for a `drip`, `spray`, `lumps`, `smear`, `track`, `splash` or `smudge`;
  - `"origin": [x, y]` for an area's `scorch`;
  - the gore fields of the "Gore marks" requirement.

  The kinds are `drip`, `blood`, `spray`, `pool`, `scorch` and `singe`, and the gore kinds `lumps`, `smear`, `track`,
  `splash`, `splat`, `debris`, `charred` and `smudge`.
- **Who writes them:** the session, after every `act` and `upkeep`, through `marks.stain()`. The rules SHALL never
  read them, and the AI's views and playouts SHALL carry none.
- **Where they can't go:** a mark SHALL NOT be made on a blocking cell or off the map.
- **Same kind on a cell:** a new mark on a cell that holds one of the same kind SHALL replace it and become the
  newest. The exception is `smudge`: a cell SHALL keep its newest `SMUDGES_MAX` (3) smudges, the oldest dropped.
- **The cap:** past `MARKS_MAX` (400) records, the oldest SHALL be dropped.
- **Never fading:** marks SHALL never fade or be removed by time.
- **The seed:** `seed` SHALL be `zlib.crc32` of `"{no}:{x}:{y}:{kind}"`, where `no` is the state's `turns.no`, or 0
  without turns.

#### Scenario: A bleeding walk

- **WHEN** A, bleeding, moves from 2,2 to 5,2 in one act
- **THEN** the state's marks end with three `drip` records at 3,2, 4,2 and 5,2, each with `"dir": [1, 0]`

#### Scenario: Standing and bleeding

- **WHEN** A, bleeding on 4,4, takes bleeding damage in two upkeeps in a row
- **THEN** the marks hold one `blood` record at 4,4, the one from the second upkeep

#### Scenario: Not on the bar

- **WHEN** a fighter bleeding next to a blocking counter at 6,3 is hit by a crit from the far side, so the spray
  would land on 6,3
- **THEN** the `spray` record is on the fighter's own cell, and no mark is on 6,3

#### Scenario: The cap

- **WHEN** a state holding 400 marks gets one more
- **THEN** it holds 400, the first record is gone and the new one is last

#### Scenario: Smudges stack

- **WHEN** a cell holding three `smudge` records gets a fourth
- **THEN** the cell holds three: the first is gone and the new one is last

## ADDED Requirements

### Requirement: Gore marks

`marks.stain(before, after, outcome, command)` SHALL also add these marks, in the order of the outcome's events,
with the gore flag on or off:

- **`lumps`:** for a `Died` whose killing `Damaged` (cause `hit`) went at least `LUMP_SHARE` (0.25) of `max_hp` and
  at least `LUMP_MIN` (2) HP past zero.
  - **Where:** on the `died_at` cell, with `dir` away from the attacker, as the spray's.
  - **`over`:** (amount − HP before) ÷ max_hp, rounded to 2 decimals.
- **`smear`:** on the `to` of a `Dragged`, with `dir` from the dragged fighter's cell in `before`; and on each cell
  of a `Moved.path` walked by someone `prone` in `before`, with `dir` the step.
- **`track`:** on the cells of a `Moved.path` that follow a cell holding a `pool` in `before`, at most
  `TRACK_CELLS` (4), with `dir` the step and `left` 4, 3, 2, 1 in order.
- **`splash`:** on a cell of a `Moved.path` that holds a `pool` in `before`, with `dir` the step into it.
- **`splat`:** on the `to` of a `Fell` whose `damage` is over 0.
- **`debris`:** for an `ObjectBroke`.
  - **Where:** on the aimed cell when the object was thrown in an area, on the target's cell when it was thrown at
    or hit someone, else on the actor's cell.
  - **`tone`:** the object's `debris` colour, when the object sets one.
- **`charred`:** on the `died_at` cell for a `Died` of someone `burning` in `before`, after the `pool`, which is
  still made.
- **`smudge`:** on the held fighter's cell for a `SubmissionProgress` or `HoldSqueezed` whose held fighter is
  bleeding in `before`, with `dir` one of the eight steps, picked by the seed.

The gore fields of the existing kinds SHALL be:

- **`cut` on a `spray`:** `"slash"` when the hit's largest physical part (`Damaged.parts`) is `slashing`;
  `"stab"` when it is `piercing` and the hit is a crit's; else none.
- **`over` on a `spray`:** made by a killing hit, the overkill share as for `lumps`.
- **`gore` on a blood mark:** a `drip`, `blood`, `spray`, `pool`, `lumps`, `smear`, `track`, `splash`, `splat` or
  `smudge` of a fighter whose material isn't `blood` SHALL carry `"gore": material`.

#### Scenario: Crushed

- **WHEN** A on 3,5 hits B (max HP 20, 3 HP left) on 4,5 for 9, and B dies
- **THEN** the marks gain a `spray` with `"over": 0.3` and a `lumps` at 4,5 with `"dir": [1, 0]` and `"over": 0.3`

#### Scenario: Only just dead

- **WHEN** A hits B (max HP 20, 3 HP left) for 5, and B dies
- **THEN** the marks gain a `pool` and no `lumps`

#### Scenario: A knockout

- **WHEN** A's hit leaves B unconscious and alive
- **THEN** the marks gain no `lumps`

#### Scenario: A slash

- **WHEN** A hits B with an untyped kitchen knife, a crit, so the spray is made
- **THEN** the spray carries `"cut": "slash"`

#### Scenario: A stab that isn't a crit

- **WHEN** an untyped pistol hits B for a quarter of B's max HP, not a crit
- **THEN** the spray carries no `cut`

#### Scenario: A stab that is a crit

- **WHEN** an untyped pistol crits B
- **THEN** the spray carries `"cut": "stab"`

#### Scenario: Dragged away

- **WHEN** A drags B from 6,2 to 5,2
- **THEN** the marks gain a `smear` at 5,2 with `"dir": [-1, 0]`

#### Scenario: Crawling

- **WHEN** A, prone, moves from 6,2 to 4,2
- **THEN** the marks gain a `smear` at 5,2 and at 4,2, each with `"dir": [-1, 0]`

#### Scenario: Through the pool

- **WHEN** a `pool` lies at 3,2 and A walks from 1,2 to 9,2
- **THEN** the marks gain a `splash` at 3,2, and `track` records at 4,2, 5,2, 6,2 and 7,2 with `left` 4, 3, 2
  and 1, and nothing at 8,2 or 9,2

#### Scenario: A hard fall

- **WHEN** A falls a level and lands on 3,2 taking 6 damage
- **THEN** the marks gain a `splat` at 3,2

#### Scenario: A bottle on the head

- **WHEN** A smashes a breakable bottle on B, who stands on 2,2
- **THEN** the marks gain a `debris` at 2,2

#### Scenario: Burnt to death

- **WHEN** B, burning, dies on 3,2
- **THEN** the marks gain a `pool` and then a `charred` at 3,2

#### Scenario: A struggle

- **WHEN** A, holding B, who is bleeding on 3,2, makes a `SubmissionProgress`
- **THEN** the marks gain a `smudge` at 3,2 whose `dir` is one of the eight steps

#### Scenario: A held fighter who isn't bleeding

- **WHEN** A squeezes B, who isn't bleeding
- **THEN** the marks gain no `smudge`

### Requirement: A fighter's gore material

A fighter sheet and a creature template SHALL be able to set `gore`, the stuff they are made of: one of `blood`
(the default), `ichor`, `oil`, `bone` and `ash` (`vocab.GORE_MATERIALS`). A creature's SHALL go onto every sheet
spawned from it. The schema SHALL refuse any other value. It is only drawn: no rule reads it. The shipped machines
SHALL be `oil`, and every other shipped creature whose kind fits SHALL set its material (a skeleton `bone`, a shade
`ash`, a giant insect `ichor`).

#### Scenario: A robot's marks

- **WHEN** a creature template sets `"gore": "oil"` and a fighter spawned from it takes a crit
- **THEN** the spray carries `"gore": "oil"`

#### Scenario: Plain blood

- **WHEN** a sheet sets no `gore` and takes a crit
- **THEN** the spray carries no `gore`

#### Scenario: A bad material

- **WHEN** a sheet sets `"gore": "slime"`
- **THEN** the schema refuses it, naming `gore` and the accepted materials
