## MODIFIED Requirements

### Requirement: Worlds in the editor

The editor SHALL list the worlds of `--worlds DIR` (default the setting's `worlds/`) in a Worlds section and SHALL edit
one in a form: its name, briefing, party size and roster (as a campaign's), its start (a map chosen among its maps and
a cell typed `x,y`, or put on the placer with `s`), its maps as an ordered list (each with its id, a map file picked
from the maps folder, `turn`, `sight` and night sight) with the world placer of the map shown, on which its entries,
places, roads and groups are made, selected and edited (see the `world-placer` capability), then its people and its
stories. The form SHALL have no separate places section, roads section or entry rows. Saving SHALL run the world lint,
whose errors block the save, and show its warnings. New, Copy and Delete SHALL work on worlds as on the other records.

#### Scenario: A new place in the town

- **WHEN** the author makes a place on `town` with `p` at 3,3 from Dogs in the Alley, types `cellar` as the place's
  id and `cellar_door` as the entry's, and saves
- **THEN** the file's `places` ends with the `cellar` place and the `town` map's `entries` end with
  `{"id": "cellar_door", "name": ..., "zone": [3, 3, 3, 3], "to": {"place": "cellar"}}`

#### Scenario: A second way into the town refused

- **WHEN** the author gives `region` a second entry `east_road` going to the map `town` in the JSON tab, applies it,
  and saves
- **THEN** the save is refused with "maps: town: reached by two entries (to_town, east_road)"

### Requirement: Roads in the world form

The world form SHALL edit a road from either of its ends on the placer: made with `r`, selected by its end's zone, its
details holding its id, name, `turn`, `risk`, its encounter table (edited like an area's) and both ends (a map chosen
among the world's maps, a zone typed `x1,y1,x2,y2`, an `arrive` typed `x,y`); Delete removes it. Saving SHALL run the
world lint, whose road errors block the save.

#### Scenario: A road along the coast

- **WHEN** the author makes a road `coast_road` with ends `harbor` 19,4,19,6 arriving 18,5 and `cove` 0,2,0,4 arriving
  1,3, and saves
- **THEN** the file's `roads` is `[{"id": "coast_road", "name": ..., "ends": [{"map": "harbor", "zone": [19, 4, 19, 6],
  "arrive": [18, 5]}, {"map": "cove", "zone": [0, 2, 0, 4], "arrive": [1, 3]}]}]`

#### Scenario: A road over a door refused

- **WHEN** a road end's zone overlaps an entry's zone on the same map and the author saves
- **THEN** the save is refused with the lint's error

### Requirement: Picking cells and zones on the world's maps

The world form SHALL have a pick button beside every cell and zone input (the start cell; in the placer's details an
entry's zone and `arrive`, a road end's zone and `arrive`, a group's home and `at`) that opens the map in a picker: the
start map for the start cell, the entry's own map for its zone and its target map for its `arrive`, the end's map for
a road end, the group's map for its home and `at`. The picker SHALL shade and label the world's entries, road ends
and group homes on that map. For a cell, Enter or a click SHALL pick the cursor's cell; for a zone, Enter on two
opposite corners SHALL pick it (corners sorted); Esc SHALL cancel and leave the input as it was. The picked value
SHALL be written into the input, which stays editable.

#### Scenario: The door picked on the map

- **WHEN** with `bar_door` selected the author opens the picker for its zone, presses Enter at 3,2 and at 4,3
- **THEN** the zone input reads `3,2,4,3`, and the saved entry has `"zone": [3, 2, 4, 3]`

#### Scenario: Arriving where the cursor is

- **WHEN** with `to_town` selected the author opens the picker for its `arrive` and presses Enter at 1,8
- **THEN** the picker showed the map `town`, and the input reads `1,8`

#### Scenario: Changed their mind

- **WHEN** the author opens a picker, presses Enter on one corner and then Esc
- **THEN** the input is unchanged

### Requirement: Groups in the world form

The editor's world form SHALL show each map's groups on its placer and edit a selected group's `id`, `name`,
`scenario` (chosen among the setting's scenarios), `home` (typed `x1,y1,x2,y2`, picked, or re-marked with `z`), `at`
(typed `x,y`, empty removes it), `count`, `pace`, `sight`, `chase`, `when` and `respawn` in the placer's details, with
the world lint live; `g` on the placer adds a group to the map shown, Delete removes the selected one.

#### Scenario: A pack for the woods

- **WHEN** the user makes a group on `county` with `g` over `10,2,14,5` from Wolves in the Park, names it "the wolves",
  and saves
- **THEN** the world file's `county` map has that group, and the world lint has no error about it

### Requirement: Opening the editor on a world record

`uv run editor --open world:<world>[/<id>]` SHALL open the editor on that world's form; with a place or an entry id
it SHALL show the map holding that entry's zone (for a place, the entry leading to it) with the entry selected on the
placer and the details scrolled to and highlighted, an unplaced place selected among the unplaced; with an NPC id the
NPC shown. An unknown world or id SHALL open the editor as usual with a warning naming it.

#### Scenario: Straight to the bar

- **WHEN** the editor is started with `--open world:Ashford/anchor`
- **THEN** the world form of Ashford shows the map `town` with `bar_door` selected and the place `anchor` in the
  details, highlighted

#### Scenario: Nothing by that name

- **WHEN** the editor is started with `--open world:Ashford/nowhere`
- **THEN** the editor opens as usual and warns "Ashford has no place, entry or NPC 'nowhere'"
