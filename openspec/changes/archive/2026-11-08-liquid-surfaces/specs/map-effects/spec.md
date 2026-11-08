## MODIFIED Requirements

### Requirement: Marks drawn on the map

`map_text()` SHALL draw the marks it is given as a layer of each cell.

- **Which mark:** a cell SHALL show its newest mark only.
- **Not on liquids:** a cell whose tile (as the tileset picks it) has a `liquid` SHALL show no mark, neither its
  colour nor its glyph.
- **Its colour:** the mark's colour SHALL be mixed into the cell's background after the light and the unlit
  dimming and before the overlay. The share is the kind's share (blood, drip and spray 0.55, pool 0.75, scorch
  0.9, singe 0.7) times the tileset's `marks.opacity` (default 0.65).
- **Its glyph:** on a floor cell with no other content (no fighter, body, object, path mark or marker), the mark's
  glyph SHALL be drawn, picked by its seed. A body, an object, a path mark, the selection, the cursor and a fighter's
  condition marker SHALL be drawn over a mark.
- **Where it is drawn:** the fight's map pane, the expanded map and the placement screen SHALL draw the fight's
  marks. The editor's painter SHALL draw none.

#### Scenario: Blood on the floor

- **WHEN** a floor cell with background `#2a2a2a` holds a `blood` mark, drawn with the default tileset opacity
- **THEN** its background is `#2a2a2a` mixed toward `#6a0d0d` by 0.55 × 0.65, and its glyph is a blood glyph

#### Scenario: The newest on top

- **WHEN** a cell holds a `scorch` and then a `drip`
- **THEN** the cell is drawn with the drip's colour and glyph

#### Scenario: A fighter on a stain

- **WHEN** a fighter who isn't bleeding stands on a cell holding a `pool`
- **THEN** the fighter's label is drawn on the pool's tinted background

#### Scenario: A bleeding fighter keeps their marker

- **WHEN** a bleeding fighter stands on a cell holding a `blood` mark
- **THEN** the cell's background is `BLEED_BG`

#### Scenario: Opacity off

- **WHEN** the tileset sets `"marks": {"opacity": 0}`
- **THEN** a cell holding a mark is drawn exactly as without it

#### Scenario: Blood in the pond

- **WHEN** a water cell of a tileset whose `water` tile has `"liquid": "water"` holds a `pool`
- **THEN** the cell is drawn exactly as without the pool

#### Scenario: Water that isn't liquid

- **WHEN** the tileset's `water` tile has no `liquid` and the cell holds a `pool`
- **THEN** the cell's background is tinted by the pool as on any floor
