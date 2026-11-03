# world-placer Specification

## Purpose
The world form's map placer: the map shown drawn with its entries, road ends, group homes and start; places, maps
below, roads and groups made on it; selecting a thing and editing it in the details; the unplaced places and maps.
## Requirements
### Requirement: The world placer draws the map shown

The world form SHALL draw the map shown (the editor's record of its map file, unsaved edits included) in a placer
under the map's fields, with every entry's zone, every road end's zone on that map and every group's home shaded, each
numbered on its first cell, and the start cell drawn as `@@` when the map is the start map. Beside the placer (above it
when the map is too wide for both, as the scenario placer does) a list SHALL name each numbered thing with the same
number, by what it is: an entry by its name and where it leads (`The Anchor → place anchor`, `To town → map town`), a
road end by the road's id and the other end's map (`coast_road → cove`), a group by its name (`group the wolves`).
A map with no map file SHALL show "Pick the map's file first" in place of the placer.

#### Scenario: The town on the placer

- **WHEN** the author opens the fixture world Ashford and shows the map `town`
- **THEN** the placer draws Ashford Town with the cell 3,2 shaded and numbered 1, and the list reads
  `1 The Anchor → place anchor`

#### Scenario: The start on the region

- **WHEN** the author shows the map `region`
- **THEN** the placer draws `@@` on 4,6 and numbers the zone 10,3-12,5 as `1 To town → map town`

#### Scenario: A map with no file yet

- **WHEN** the author presses `+ map`
- **THEN** the new map's placer reads "Pick the map's file first"

### Requirement: Marking a zone on the placer

Every placer key that makes or moves a zone (`p`, `m`, `r`, `g`, `z`) SHALL start marking: Enter on one corner and
Enter on the opposite corner give the zone (corners sorted; Enter twice on one cell gives a one-cell zone), and so does
a mouse drag from one corner to the other; Esc while marking SHALL cancel and change nothing. The hint line above the
placer SHALL say what is being marked and what Enter does next.

#### Scenario: Changed their mind

- **WHEN** the author presses `p` on the town, Enter at 6,6, then Esc
- **THEN** the world is unchanged and nothing is being marked

### Requirement: A place made on the map

`p` on the placer SHALL mark a zone, then open the scenario picker (the editor's scenarios, one with errors dimmed);
picking one SHALL add, in one edit, a place (`id` the scenario name's snake_case made free among the world's ids,
`name` the scenario's name, `scenario` its file stem) and an entry on the map shown (`id` the place id plus `_door`,
made free, `name` the place's name, `zone` the zone marked, `to` that place), and select the entry. Esc in the
scenario picker SHALL add nothing.

#### Scenario: Dogs in the back street

- **WHEN** the author shows `town`, presses `p`, Enter at 6,6 twice, picks Dogs in the Alley and saves
- **THEN** the file's `places` ends with `{"id": "dogs_in_the_alley", "name": "Dogs in the Alley", "scenario":
  "dogs_in_the_alley"}`, the `town` map's `entries` end with `{"id": "dogs_in_the_alley_door", "name": "Dogs in the
  Alley", "zone": [6, 6, 6, 6], "to": {"place": "dogs_in_the_alley"}}`, and that entry is selected

#### Scenario: The same scenario twice

- **WHEN** the author makes a second place from Dogs in the Alley on `town`
- **THEN** its ids are `dogs_in_the_alley_2` and `dogs_in_the_alley_2_door`

#### Scenario: No scenario picked

- **WHEN** the author marks a zone with `p` and presses Esc in the scenario picker
- **THEN** the world is unchanged

### Requirement: A map made below on the map

`m` on the placer SHALL mark a zone, then open the map-file picker (the editor's maps, one with errors or levels
dimmed); picking one SHALL add, in one edit, a world map (`id` the map's name in snake_case made free, `map` its file
name, `turn` 1, no entries) and an entry on the map shown (`id` `to_` plus the map id, made free, `name` the map's
name, `zone` the zone marked, `to` that map, no `arrive`), and select the entry. Esc in the picker SHALL add nothing.

#### Scenario: An alley off the region

- **WHEN** the author shows `region`, presses `m`, drags from 2,2 to 3,3, picks Night Alley and saves
- **THEN** the file's `maps` ends with `{"id": "night_alley", "map": "alley.json", "turn": 1, "entries": []}` and the
  `region` map's `entries` end with `{"id": "to_night_alley", "name": "Night Alley", "zone": [2, 2, 3, 3], "to":
  {"map": "night_alley"}}`

### Requirement: A road made on the map

`r` on the placer SHALL mark a zone (the near end), then ask for the far end's map among the world's other maps
(those with a map file), then open the map picker on that map for the far end's zone and then for its arrival cell;
the last pick SHALL add a road (`id` `road` made free, `name` "<near map's name> to <far map's name>", its ends the
near end on the map shown, `arrive` the near zone's first cell to stand on, and the far end as picked) and select its
near end. Esc at any of those steps SHALL add nothing.

#### Scenario: Out of town by the west gate

- **WHEN** the author shows `town`, presses `r`, Enter at 0,8 twice, chooses `region`, picks the zone 14,1-14,2 and
  the arrival 13,1 on Ashford Region, and saves
- **THEN** the file's `roads` is `[{"id": "road", "name": "Ashford Town to Ashford Region", "ends": [{"map": "town",
  "zone": [0, 8, 0, 8], "arrive": [0, 8]}, {"map": "region", "zone": [14, 1, 14, 2], "arrive": [13, 1]}]}]`

#### Scenario: No far map

- **WHEN** the world has one map and the author presses `r`
- **THEN** nothing is marked and the editor says "A road needs another map with a file"

### Requirement: A group made on the map

`g` on the placer SHALL mark a zone (the home), then open the scenario picker; picking one SHALL add a group to the
map shown (`id` the scenario name's snake_case made free, `name` the scenario's name, `scenario` its file stem, `home`
the zone marked) and select it. Esc in the picker SHALL add nothing.

#### Scenario: Wolves in the hills

- **WHEN** the author shows `region`, presses `g`, drags from 5,2 to 8,4, picks Wolves in the Park and saves
- **THEN** the `region` map's `groups` end with `{"id": "wolves_in_the_park", "name": "Wolves in the Park",
  "scenario": "wolves_in_the_park", "home": [5, 2, 8, 4]}`

### Requirement: The start put on the map

`s` on the placer SHALL set the world's `start` to the map shown and the cursor's cell.

#### Scenario: Starting further west

- **WHEN** the author shows `region`, moves the cursor to 2,7 and presses `s`
- **THEN** the world's `start` is `{"map": "region", "at": [2, 7]}` and the placer draws `@@` there

### Requirement: Selecting on the placer and its details

Enter or a click on a cell SHALL select what lies on it (an entry or a road end before a group's home; pressed again on
the same cell, the next one holding it; nothing there: no selection), and so SHALL highlighting a row of the list. The
selected thing's zone SHALL be drawn highlighted, and its fields SHALL show under the list:

- an entry into a place: the entry's `id`, `name` and `zone` (with a pick button), then the place's `id`, `name`,
  `scenario` (picked), `side`, `briefing`, win, lose and done texts, `once` and `peace`, and a `remove place` button;
- an entry into a map: the entry's `id`, `name`, `zone` and `arrive` (each with a pick button, the arrival on the map
  it leads to), and the map it leads to by name;
- a road end: the road's `id`, `name`, `turn`, `risk` and encounter table, and a row per end (map, zone, arrival, each
  with a pick button);
- a group: its fields as the group form has them.

With nothing selected the details SHALL list the placer's keys. Every field edits the world at once, with the lint
live. Renaming a place's `id` there SHALL rename it in its entry's `to`, the NPCs' homes and the arcs' `places` and
`start`; renaming a map's `id` in the Maps fields SHALL rename it in the entries' `to`, the `start` and the road ends.

#### Scenario: Renaming the town

- **WHEN** the author shows `town` and types `ashford` as the map's id, and saves
- **THEN** `to_town` goes to `{"map": "ashford"}`

#### Scenario: The Anchor selected

- **WHEN** the author shows `town` and presses Enter at 3,2
- **THEN** the details show the entry `bar_door` with zone `3,2,3,2` and the place `anchor` with the scenario Bar
  Brawl and the win text "The rat is gone and the landlord pours a round."

#### Scenario: Renaming the bar

- **WHEN** with `bar_door` selected the author types `rusty_anchor` as the place's id and saves
- **THEN** the file's place is `rusty_anchor` and `bar_door` goes to `{"place": "rusty_anchor"}`

#### Scenario: A door and a pack on one cell

- **WHEN** a group's home on `town` covers 3,2 and the author presses Enter at 3,2 twice
- **THEN** the first Enter selects `bar_door` and the second the group

### Requirement: Re-marking and removing on the placer

`z` SHALL mark a new zone for the selected thing (an entry's zone, a road end's zone, a group's home). Delete SHALL
remove the selected thing from the map: an entry (its place or map stays in the world, now unplaced), a road (both
ends), a group. `remove place` in an entry's details SHALL remove the entry and its place.

#### Scenario: The door moved

- **WHEN** with `bar_door` selected the author presses `z` and drags from 3,1 to 4,1
- **THEN** `bar_door`'s zone is `[3, 1, 4, 1]`

#### Scenario: The door taken off the map

- **WHEN** with `bar_door` selected the author presses Delete
- **THEN** `town` has no entries, the world still has the place `anchor`, and the unplaced list names it

### Requirement: Unplaced places and maps

Under the list the placer SHALL list as **unplaced** every place no entry leads to and every world map (but the start
map) no entry leads to. Selecting one there and pressing `z` SHALL mark a zone on the map shown and add an entry to it
there (for a place: `id` the place id plus `_door`, `name` the place's name; for a map: `id` `to_` plus the map id,
`name` the map file's name; each made free), which is then selected. An unplaced place's details SHALL be the place's
fields with `remove place`.

#### Scenario: The Anchor placed again

- **WHEN** after taking `bar_door` off, the author selects `anchor` among the unplaced, presses `z` and Enter at 6,6
  twice
- **THEN** `town`'s entries are `[{"id": "anchor_door", "name": "The Anchor", "zone": [6, 6, 6, 6], "to": {"place":
  "anchor"}}]` and the unplaced list is empty

#### Scenario: Gone for good

- **WHEN** the author selects the unplaced `anchor` and presses `remove place`
- **THEN** the world has no places

### Requirement: Going down and up the tree on the placer

`>` with an entry into a map selected SHALL show the map it leads to; `<` SHALL show the map shown's parent (the map
whose entry leads to it) with that entry selected. `>` on anything else and `<` on a map no entry leads to SHALL
change nothing and say why ("a place has no map below", "no map above region").

#### Scenario: Into town and back

- **WHEN** the author shows `region`, selects `to_town`, presses `>` and then `<`
- **THEN** after `>` the map shown is `town`; after `<` it is `region` with `to_town` selected

