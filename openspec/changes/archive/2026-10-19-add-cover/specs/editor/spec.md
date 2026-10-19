## ADDED Requirements

### Requirement: Cover in the map editor

The editor's legend form SHALL offer `cover` (none, 1 low, 2 high) with a help text, save it in the map file's own
layout, and show "low cover" or "high cover" in the map pane's description of a cell with cover. The map lint SHALL warn
"cover on an opaque cell never applies" for an entry that is opaque (`opaque: true`, or blocking without
`opaque: false`) and has cover.

#### Scenario: Giving a bench cover

- **WHEN** the user sets cover 1 on the park's bench entry and saves
- **THEN** `data/maps/park.json`'s `n` entry has `"cover": 1`, and the rest of the file is unchanged

#### Scenario: Cover that can't apply

- **WHEN** a pillar entry (`blocks`, no `opaque`) is given cover 2
- **THEN** the lint shows the warning "cover on an opaque cell never applies"
