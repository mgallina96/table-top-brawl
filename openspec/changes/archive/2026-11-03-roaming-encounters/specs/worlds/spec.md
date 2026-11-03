## ADDED Requirements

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
