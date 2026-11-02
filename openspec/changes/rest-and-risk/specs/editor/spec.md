## ADDED Requirements

### Requirement: Risk and area layers in the map form

For an overworld map, the map form SHALL offer three layers to paint: the cells (as today), `risk` and `areas`. On the
risk layer, the digits `0` to `9` SHALL paint that risk on the cell (and the rectangle and line strokes SHALL paint the
digit last pressed), the painter SHALL draw the risk as a heat overlay over the cells, and the cursor's cell SHALL show
its chance. On the area layer, the palette SHALL list the area legend (each glyph with its name) to paint with, and the
legend panel SHALL edit an area's name and encounter table (entries' scenario, weight and when). The map's default
table SHALL be edited in the map form. Undo and redo SHALL cover both layers. A layer never painted SHALL not be
written to the file.

#### Scenario: Painting risk

- **WHEN** the risk layer is on and `4` is pressed on cell 3,2 of a city map with no `risk`, and the map is saved
- **THEN** the file has a `risk` whose row 2 has `4` at x 3 and `.` elsewhere

#### Scenario: An area table

- **WHEN** an area `d` named "the docks" is added with the entry Dock Gang, weight 2, and painted on 5,5
- **THEN** the saved map's `areas.legend.d` is `{"name": "the docks", "encounters": [{"scenario": "<Dock Gang's
  file>", "weight": 2}]}` and `areas.rows` row 5 has `d` at x 5

### Requirement: The party zone in the scenario form

The scenario form SHALL show the `party_zone` and set it in the scenario placer like a slot's zone (anchor, then the
opposite corner); clearing it SHALL remove the key.

#### Scenario: Marking the camp

- **WHEN** the party zone is set from 2,2 to 4,3 in the placer and the scenario saved
- **THEN** the file has `"party_zone": [2, 2, 4, 3]`
