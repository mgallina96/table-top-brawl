## ADDED Requirements

### Requirement: Guides over a map
A `kit.Map` with `guides` true SHALL be drawn by the client with a one-device-pixel line on every cell edge and, for
each figure, a line at its bottom row's baseline (where the icon's `data-baseline` lands), over the cells and the
figures; with `guides` false (the default, not sent) the map SHALL draw as before.

#### Scenario: The grid and a baseline
- **WHEN** a map with a size-2 figure is drawn with `guides` true
- **THEN** the canvas has the grid lines on the cell edges and one baseline line across the figure's footprint at the
  bottom row's baseline (client test)

#### Scenario: Not sent when off
- **WHEN** a map's `guides` is false
- **THEN** the serialized node has no `guides` field

### Requirement: A fixed zoom
A `kit.Map` with `fixed_zoom` true SHALL keep its presenter's `zoom`: the client SHALL ignore the wheel's zoom on it.

#### Scenario: The wheel on a fixed map
- **WHEN** the wheel with the zoom modifier turns over a map with `fixed_zoom` true
- **THEN** its zoom is unchanged and no zoom message is sent (client test)
