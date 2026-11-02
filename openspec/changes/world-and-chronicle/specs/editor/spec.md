## ADDED Requirements

### Requirement: Worlds in the editor

The editor SHALL list the worlds of `--worlds DIR` (default the setting's `worlds/`) in a Worlds section and SHALL edit
one in a form: its name, briefing, party size and roster (as a campaign's), its start (a map chosen among its maps and
a cell typed `x,y`), its maps as an ordered list (each with its id, a map file picked from the maps folder, `turn`,
`sight` and its entries: id, name, zone typed `x1,y1,x2,y2`, a `to` chosen among the maps and places, `arrive` typed
`x,y`) and its places (id, name, a scenario picked from the scenarios folder, side, briefing, win, lose and done texts,
`once`). Saving SHALL run the world lint, whose errors block the save, and show its warnings. New, Copy and Delete
SHALL work on worlds as on the other records.

#### Scenario: A new place in the town

- **WHEN** the author adds a place `cellar` with the scenario Cellar Rats and, on the map `town`, an entry `cellar_door`
  with zone `3,3,3,3` going to `cellar`, and saves
- **THEN** the file's `places` ends with the `cellar` place and the `town` map's `entries` end with
  `{"id": "cellar_door", "name": ..., "zone": [3, 3, 3, 3], "to": {"place": "cellar"}}`

#### Scenario: A second way into the town refused

- **WHEN** the author adds an entry `east_road` on `region` going to the map `town`, beside `to_town`, and saves
- **THEN** the save is refused with "maps: town: reached by two entries (to_town, east_road)"
