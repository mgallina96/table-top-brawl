## MODIFIED Requirements

### Requirement: Marks on the ground are kept in the fight state

The system SHALL keep a fight's ground marks in `FightState.marks`.

- **What a mark is:** a tuple of records `{"at": [x, y], "kind": k, "seed": n, "round": r}`, in the order they were
  made (the newest last), plus:
  - `"dir": [dx, dy]` for a `drip`, `spray`, `lumps`, `smear`, `track`, `splash` or `smudge`;
  - `"origin": [x, y]` for an area's `scorch`;
  - the gore fields of the "Gore marks" requirement.

  The kinds are `drip`, `blood`, `spray`, `pool`, `scorch` and `singe`, and the gore kinds `lumps`, `smear`, `track`,
  `splash`, `splat`, `debris`, `charred` and `smudge`.
- **Who writes them:** the session, after every `act` and `upkeep`, through `marks.stain()`. The rules SHALL never
  read them, and the AI's views and playouts SHALL carry none.
- **Where they can't go:** a mark SHALL NOT be made on a blocking cell or off the map.
- **They stack:** a new mark SHALL be appended to the list, whatever the cell already holds. No mark SHALL replace
  another, and the list SHALL have no cap.
- **Never fading:** marks SHALL never fade or be removed by time.
- **The seed:** `seed` SHALL be `zlib.crc32` of `"{no}:{x}:{y}:{kind}"`, where `no` is the state's `turns.no`, or 0
  without turns. The k-th further mark of the same kind on the same cell in one `stain()` call (k ≥ 1) SHALL hash
  `"{no}:{x}:{y}:{kind}:{k}"` instead.
- **The round:** `round` SHALL be the state's round, `scenario["round"]` of the state after the change when it is an
  int ≥ 1, else 0. A recorded mark without `round` SHALL read as round 0.

#### Scenario: A bleeding walk

- **WHEN** A, bleeding, moves from 2,2 to 5,2 in one act
- **THEN** the state's marks end with three `drip` records at 3,2, 4,2 and 5,2, each with `"dir": [1, 0]`

#### Scenario: Standing and bleeding

- **WHEN** A, bleeding on 4,4, takes bleeding damage in two upkeeps in a row
- **THEN** the marks hold two `blood` records at 4,4, with different seeds, the second one last

#### Scenario: Not on the bar

- **WHEN** a fighter bleeding next to a blocking counter at 6,3 is hit by a crit from the far side, so the spray
  would land on 6,3
- **THEN** the `spray` record is on the fighter's own cell, and no mark is on 6,3

#### Scenario: No cap

- **WHEN** a state holding 400 marks gets one more
- **THEN** it holds 401, the first record is still first and the new one is last

#### Scenario: Smudges stack

- **WHEN** a cell holding three `smudge` records gets a fourth
- **THEN** the cell holds four, the new one last

#### Scenario: Two of a kind in one turn

- **WHEN** one `stain()` call adds two `spray` records on 4,5 in turn 7
- **THEN** the first one's seed is the crc32 of `"7:4:5:spray"` and the second one's of `"7:4:5:spray:1"`

#### Scenario: Stamped with the round

- **WHEN** a fight whose state's scenario progress holds `"round": 3` plays a turn that makes a `pool`
- **THEN** the pool carries `"round": 3`, and it still does after `fight.state` is written and read back

#### Scenario: No rounds

- **WHEN** a state with no scenario progress gets a mark
- **THEN** the mark carries `"round": 0`

#### Scenario: An older fight

- **WHEN** a `fight.state` whose marks carry no `round` is read
- **THEN** each mark reads as round 0
