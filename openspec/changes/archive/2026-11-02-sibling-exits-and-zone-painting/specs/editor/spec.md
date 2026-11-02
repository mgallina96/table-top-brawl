## ADDED Requirements

### Requirement: Roads in the world form

The world form SHALL edit the world's roads as a list (added, removed): each with its id, name, `turn`, `risk` and
both ends (a map chosen among the world's maps, a zone typed `x1,y1,x2,y2`, an `arrive` typed `x,y`); its encounter
table SHALL be edited like an area's. Saving SHALL run the world lint, whose road errors block the save.

#### Scenario: A road along the coast

- **WHEN** the author adds a road `coast_road` with ends `harbor` 19,4,19,6 arriving 18,5 and `cove` 0,2,0,4 arriving
  1,3, and saves
- **THEN** the file's `roads` is `[{"id": "coast_road", "name": ..., "ends": [{"map": "harbor", "zone": [19, 4, 19, 6],
  "arrive": [18, 5]}, {"map": "cove", "zone": [0, 2, 0, 4], "arrive": [1, 3]}]}]`

#### Scenario: A road over a door refused

- **WHEN** a road end's zone overlaps an entry's zone on the same map and the author saves
- **THEN** the save is refused with the lint's error

### Requirement: Picking cells and zones on the world's maps

The world form SHALL have a pick button beside every cell and zone input (the start cell, an entry's zone and
`arrive`, a road end's zone and `arrive`) that opens the map in a picker: the start map for the start cell, the entry's own map for
its zone and its target map for its `arrive`, the end's map for a road end. The picker SHALL shade and label the
world's entries and road ends on that map. For a cell, Enter or a click SHALL pick the cursor's cell; for a zone, Enter
on two opposite corners SHALL pick it (corners sorted); Esc SHALL cancel and leave the input as it was. The picked
value SHALL be written into the input, which stays editable.

#### Scenario: The door picked on the map

- **WHEN** the author opens the picker for the entry `bar_door`'s zone, presses Enter at 3,2 and at 4,3
- **THEN** the zone input reads `3,2,4,3`, and the saved entry has `"zone": [3, 2, 4, 3]`

#### Scenario: Arriving where the cursor is

- **WHEN** the author opens the picker for `to_town`'s `arrive` and presses Enter at 1,8
- **THEN** the picker showed the map `town`, and the input reads `1,8`

#### Scenario: Changed their mind

- **WHEN** the author opens a picker, presses Enter on one corner and then Esc
- **THEN** the input is unchanged

### Requirement: Dragging a zone with the mouse

A mouse drag SHALL pick a zone wherever a zone is picked by two corners (the world form's picker, the scenario
placer's `z`, `y` and `x`): pressing the mouse on one cell and releasing it on another picks the zone between them,
exactly as Enter on the two corners does; releasing it on the same cell is a click. In the picker's zone mode a drag SHALL work at once; in the
placer, while a zone is being marked.

#### Scenario: Dragging the party zone

- **WHEN** the author presses `y` in the scenario placer, presses the mouse at 2,2 and releases it at 4,3, and saves
- **THEN** the file has `"party_zone": [2, 2, 4, 3]`

#### Scenario: Dragging a door

- **WHEN** the author drags from 4,3 to 3,2 in the picker for an entry's zone
- **THEN** the zone input reads `3,2,4,3`
