# world-roads Specification

## Purpose
TBD - created by archiving change sibling-exits-and-zone-painting. Update Purpose after archive.
## Requirements
### Requirement: Roads in a world file

A world SHALL accept an optional `roads` list. A road SHALL have an `id` (snake_case, unique among the world's maps,
entries, places and roads), a `name`, `ends` (exactly two, each `{map, zone, arrive}`: a map id, a zone
`[x1, y1, x2, y2]` on that map, a cell on that map), and optionally `turn` (half-days the crossing takes, a whole number
from 0, default 0), `risk` (a digit `0` to `9`, default `0`) and `encounters` (an encounter table as a map's). Roads
SHALL NOT count as entries: the maps stay a tree, and `leave` from a map reached by a road SHALL go to its tree parent.

#### Scenario: Two cities on the coast

- **WHEN** a world has the maps `harbor` and `cove` under `county`, and a road `coast_road` with ends
  `{map: harbor, zone: [19, 4, 19, 6], arrive: [18, 5]}` and `{map: cove, zone: [0, 2, 0, 4], arrive: [1, 3]}`
- **THEN** it loads, and `cove` is still reached by exactly one entry of `county`

#### Scenario: Leaving the cove

- **WHEN** the party came into `cove` by `coast_road` and leaves by an exit cell of `cove`
- **THEN** it is on `county`, at the zone of the entry that leads to `cove`

### Requirement: Taking a road

`road {id}` SHALL be legal when no place is in progress, the chronicle isn't over, and the party stands in the zone of
one of the road's ends on that end's map; it SHALL put the party on the other end's map at its `arrive` cell, mark the
cells within that map's `sight` seen, and log the end it left by. Otherwise it SHALL be refused with "not at <name>:
stand at one of its ends". The world screen's `e` SHALL take the road whose end the party stands in when it stands in
no entry's zone. A road end SHALL be shown in the player view once a cell of its zone is seen, and in the DM view always,
labelled with the road's id and the other end's map id.

#### Scenario: Along the coast

- **WHEN** the party stands at 19,5 on `harbor` and takes `coast_road` (turn 0) with the clock at 3
- **THEN** the party is at `cove` 1,3, the clock is 3, and 2,3 on `cove` is seen

#### Scenario: And back

- **WHEN** the party stands at 0,3 on `cove` and takes `coast_road`
- **THEN** the party is at `harbor` 18,5

#### Scenario: Not at the road

- **WHEN** the party stands at 10,5 on `harbor` and asks to take `coast_road`
- **THEN** it is refused with "not at Coast road: stand at one of its ends"

#### Scenario: The DM sees the road

- **WHEN** the DM view is on over `harbor`
- **THEN** the cells 19,4 to 19,6 are labelled "coast_road → cove"

### Requirement: A long crossing

A road whose `turn` is 0 or 1 SHALL advance the clock by its `turn` and roll nothing. A road whose `turn` is above 1
SHALL play as a long-turn move: advance the clock by its `turn`, roll `encounter` against the road's `risk` (ten times
the digit, in percent), pick the entry from the road's `encounters`, else the destination map's default table, and,
unless an encounter was lost, apply a full sleep's effects to the living party and make the short rest ready. The party
SHALL be at the far end's `arrive` whatever the encounter's result.

#### Scenario: A week by the cliffs

- **WHEN** a road with `turn` 14 and `risk` `2` is taken at clock 4 and `encounter` rolls 50
- **THEN** there is no encounter, the clock is 18, the party is at the far end, and the party slept

#### Scenario: Ambushed on the way

- **WHEN** the same road is taken and `encounter` rolls 15, and the encounter's fight is lost by flight
- **THEN** the party is at the far end's `arrive`, nobody healed, and the short rest is as it was

#### Scenario: A seam rolls nothing

- **WHEN** a road with `turn` 1 is taken
- **THEN** the clock moves by one and no `encounter` roll is made

### Requirement: Road checks

The world lint SHALL refuse a road with: an end whose map isn't one of the world's maps; two ends on the same map; an
end's zone outside its map or with no standable cell; an end's `arrive` that isn't a standable cell of its map; an end's
zone that overlaps an entry's zone or another road end's zone on the same map; a `turn` above 1 with a `risk` above `0`
and no table on the road or the destination maps of both ends; not exactly two ends.

#### Scenario: A road to nowhere

- **WHEN** a road's second end names the map `bay` and the world has no map `bay`
- **THEN** the lint has the error "roads: coast_road: end 2 is on unknown map 'bay'"

#### Scenario: A road over a door

- **WHEN** a road end's zone on `harbor` overlaps the zone of the entry `bar_door`
- **THEN** the lint has the error "roads: coast_road: end 1 overlaps entry bar_door on harbor"

#### Scenario: Arriving in the sea

- **WHEN** a road end's `arrive` is a water cell that can't be stood on
- **THEN** the lint has the error "roads: coast_road: end 2 arrives at 1,3 on cove, not a cell to stand on"

