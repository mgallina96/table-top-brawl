# worlds Specification

## Purpose
TBD - created by archiving change world-and-chronicle. Update Purpose after archive.
## Requirements
### Requirement: World files

The system SHALL read worlds from the active setting's `worlds/` folder (`--worlds DIR`; `_`-prefixed keys are
notes): a `name`, an optional `briefing`, a `party` (as a campaign's: `size` 1 to 6, an optional `roster` of `sheet`
or `creature` entries), a `start` (`map`: a map id, `at`: a cell), `maps` and `places`. A map SHALL have an `id`
(snake_case), a `map` (resolved like `--map`), a `turn` (the half-days one move turn takes, a whole number from 1),
an optional `sight` (cells seen around the party, default 2) and `entries`. An entry SHALL have an `id`, a `name`, a
`zone` (`[x1, y1, x2, y2]`), a `to` (`{"map": id}` or `{"place": id}`) and, for a map, an optional `arrive` cell on
that map. A place SHALL have an `id`, a `name`, a `scenario` (resolved like `--scenario`), an optional `side`
(default the side of the scenario's first slot), `briefing`, `win_text`, `lose_text`, `once` (default true) and
`done_text`. Map, entry and place ids SHALL be unique together. A world SHALL be found by its file, its file name or
its name.

#### Scenario: A region and a town

- **WHEN** a world has a map `region` (turn 14) with an entry `to_town` to the map `town` (turn 1), and `town` has an
  entry `bar_door` to the place `anchor` whose scenario is Bar Brawl
- **THEN** it loads with two maps and one place, and `region` is its start map

#### Scenario: A link to nowhere

- **WHEN** an entry says `"to": {"place": "cellar"}` and the world has no place `cellar`
- **THEN** loading it fails with "maps: town: entry bar_door goes to unknown place 'cellar'"

### Requirement: The maps are a tree

Every map other than the start map SHALL be the `to` of exactly one entry, and no entry SHALL lead to the start map
or to a map above it. The parent of a map SHALL be the map holding the entry that leads to it. Each place SHALL be the
`to` of exactly one entry.

#### Scenario: Two ways into the town

- **WHEN** two entries of `region` both go to the map `town`
- **THEN** the lint has the error "maps: town: reached by two entries (to_town, east_road)"

#### Scenario: A loop back up

- **WHEN** an entry of `town` goes to the map `region`
- **THEN** the lint has the error "maps: town: entry back_out leads to region, which is above it"

### Requirement: World checks

`balance.world_errors()` SHALL report, and the loader and the editor SHALL refuse a world with: a map file that
doesn't resolve or has lint errors; an overworld map with `levels`; a `turn` below 1; an entry zone outside its map
or with no standable cell; an `arrive` or a `start.at` that isn't a standable cell of its map; a place whose scenario
doesn't resolve, has lint errors, has no slot on the party's side or has a slot on another side; a roster smaller
than `party.size`, or an entry of it that doesn't resolve. It SHALL warn for a map other than the start map with no
exit-tagged cell (the party can't leave it) and for an entry zone that overlaps another entry's.

#### Scenario: No way out

- **WHEN** the map `town` has no exit-tagged cell
- **THEN** the lint warns "maps: town: no exit cell, the party can't leave it"

#### Scenario: A blocked start

- **WHEN** `start.at` is a wall cell of the start map
- **THEN** the lint has the error "start: 4,6 on region is not a cell to stand on"

### Requirement: Overworld map rules

On an overworld map, a cell's `blocks` and `cost` SHALL apply to the party's moves; cell effects, objects, traps and
cover SHALL NOT. A cell SHALL count as an exit when its legend entry is tagged `exit`.

#### Scenario: A river is slow

- **WHEN** a region cell's legend entry has `cost: 3` and the party's pace is 4
- **THEN** a move whose cheapest path crosses that cell and one more floor cell costs 4 and is legal, and one more
  cell beyond it is not

### Requirement: Peaceful places

A place SHALL accept `peace` (default false): the place opens in peace (`peace-mode`). The world lint SHALL refuse a
peaceful place whose scenario's map has no exit cell ("<place>: a peaceful place needs an exit to leave by"), and warn
about `once` or `done_text` on a peaceful place, which is never done.

#### Scenario: No way out

- **WHEN** a peaceful place's scenario is on a map with no exit cell
- **THEN** the world lint has the error "tavern: a peaceful place needs an exit to leave by"

#### Scenario: Once means nothing here

- **WHEN** a peaceful place has `"once": true`
- **THEN** the world lint warns that a peaceful place is never done

### Requirement: Roaming groups in a world file

A world's map SHALL accept `groups`: each with an `id` (snake_case, unique among the world's map, entry, place and
group ids), a `name`, a `scenario` (resolved like an encounter entry's), a `home` zone `[x1, y1, x2, y2]`, and optional
`at` (a cell), `count` (default 1), `pace` (default 2), `sight` (default the map's), `chase` (default true), `when`
(`day` or `night`) and `respawn` (whole days). A world without `groups` SHALL load and play as before.

#### Scenario: Wolves on the county

- **WHEN** the `county` map has `"groups": [{"id": "wolves", "name": "the wolves", "scenario": "Wolves in the Park",
  "home": [10, 2, 14, 5], "count": 2, "when": "night", "respawn": 7}]`
- **THEN** the world loads with one group of two tokens on `county`

### Requirement: Group checks

The world lint SHALL refuse a group whose scenario doesn't resolve, has lint errors, has no slot or no `party_zone`, or
whose `party_zone` has fewer than six free standable cells; a `home` outside its map or with no standable cell; an `at`
outside the home or not standable; a `count`, `pace`, `sight` or `respawn` below 1; a `when` other than `day` or
`night`; more tokens than free standable home cells. It SHALL warn about a home that overlaps an entry's zone.

#### Scenario: A home in the river

- **WHEN** a group's `home` covers only blocking cells
- **THEN** the lint has the error "maps: county: group wolves: home has no cell to stand on"

#### Scenario: Wolves at the door

- **WHEN** a group's home overlaps the zone of the entry `to_town`
- **THEN** the lint warns "maps: county: group wolves: home overlaps entry to_town"

### Requirement: NPC checks

The world lint SHALL refuse: an NPC whose `sheet` or `creature` doesn't resolve; a `home` naming a place the world
doesn't have, a preset its scenario doesn't have, or two NPCs on the same preset; an `at` cell that isn't standable
on the place's map; a dialogue whose `start` or a `go` names no node, with a duplicate node id, or with an effect of
an unknown kind or with an argument that doesn't resolve (an object, a place); a shop as the shop requirements say.
It SHALL warn about a flag tested but never set and a flag set but never tested.

#### Scenario: A home that isn't there

- **WHEN** an NPC's home is `{"place": "cellar", "preset": "barman"}` and the world has no place `cellar`
- **THEN** the lint fails with "npcs: vince: home: unknown place 'cellar'"

#### Scenario: A flag nobody sets

- **WHEN** a choice needs the flag `knows_the_password` and no effect sets it
- **THEN** the lint warns "flag 'knows_the_password' is tested but never set"

### Requirement: Night sight on a map

An overworld map entry of a world SHALL accept `night_sight`, a whole number from 1 to the map's `sight`. The world lint
SHALL refuse a `night_sight` below 1 or above `sight`, and SHALL warn about a `night_sight` on a long-turn map ("maps:
county: night_sight is unused on a long-turn map").

#### Scenario: Brighter than day

- **WHEN** a map has `sight` 2 and `night_sight` 3
- **THEN** the world lint fails with "maps: city: night_sight 3 is above sight 2"

#### Scenario: Unused on the region

- **WHEN** a map whose turn is fourteen has `night_sight` 1
- **THEN** the world lint warns "maps: county: night_sight is unused on a long-turn map"

### Requirement: A group's time on a long-turn map

The world lint SHALL warn about a roaming group's `when` on a long-turn map ("maps: county: group wolves: when on a
long-turn map: the half of the day never changes while the party is there").

#### Scenario: Night wolves on the region

- **WHEN** a map whose turn is fourteen has a group `wolves` with `"when": "night"`
- **THEN** the world lint warns "maps: county: group wolves: when on a long-turn map: the half of the day never
  changes while the party is there"

