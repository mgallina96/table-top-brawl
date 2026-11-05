## ADDED Requirements

### Requirement: Fiery areas burn across the map in the browser

The server SHALL send a fire effect with a turn's motion for each fiery area in it, to a session whose client draws
ground layers: for each `AreaStruck` whose action is fiery (as `marks` decides it), the `play` holds
`{at, kind: "fire", origin, cells, aim}`:

- `origin` and `cells` SHALL be in the map node's cell grid;
- `aim` SHALL be null for a burst;
- `at` SHALL be the time in the motion when the action happens, after the actor's move before it.

The motion SHALL hold for `FIRE_MS` (900 ms) after that point, so the motion's end, and the scorch marks it brings,
come after the flames.

The client SHALL draw the flames on a canvas over the map that takes no mouse events:
- **Spreading:** each of the effect's cells SHALL start burning after a delay proportional to its distance from the
  origin, so the fire spreads out from the origin;
- **Direction:** tongues SHALL point along the direction from the origin to `aim` for a cone or a line, and outward
  from the origin for a burst;
- **Only the area:** no flame SHALL be drawn on a cell outside the effect's cells;
- **Clearing:** the canvas SHALL be clear once the effect has died down.

A session without ground layers SHALL get no `effects`.

#### Scenario: The dragon breathes

- **WHEN** a Dragon on the map breathes `dragonfire` east in a layers session
- **THEN** the turn's `play` holds one `fire` effect whose cells are the cone's cells, whose origin is the Dragon's
  cell nearest the aim and whose aim is the aimed cell, and the motion lasts at least 900 ms after its `at`

#### Scenario: The fire spreads from the mouth

- **WHEN** the client plays a `fire` effect of a cone of size 5
- **THEN** a cell next to the origin is burning before a cell five cells away is

#### Scenario: Not behind the wall

- **WHEN** a cone's cells stop at a wall (the cells behind it are not in the effect)
- **THEN** no flame pixel is drawn on the cells behind the wall or on the cells behind the Dragon

#### Scenario: A firebomb's burst

- **WHEN** A lobs a firebomb that bursts at 10,5 in a layers session
- **THEN** the `play` holds a `fire` effect with origin 10,5, the burst's cells and a null aim

#### Scenario: Not fiery, no flames

- **WHEN** a sweep (an area that sets nothing burning) is played in a layers session
- **THEN** its `play` holds no effect

#### Scenario: An old client

- **WHEN** the Dragon breathes in a session whose hello has no `layers`
- **THEN** the `play` has no `effects`

## MODIFIED Requirements

### Requirement: Marks drawn as shapes in the browser

The client SHALL draw a `ground` list as seeded shapes between each cell's background and its glyph, with FLOOR glyphs
under the shapes and every other glyph over them. A canvas not sized yet SHALL draw no marks (and not fail), and a
map drawn again from its node's cells SHALL show what its motion's frames left.

- **The shapes:**

  | Kind | Shape |
  |---|---|
  | `drip` | an ellipse along `dir` |
  | `spray` | a fan of droplets round `dir` |
  | `blood` | lobes |
  | `pool` | lobes, borderless like every blood shape |
  | `scorch` | a soft charred stain with streaks, flecks and ash. The `scorch` marks of one area (the same origin) are drawn as one stain over that area's own cells: darker toward the origin, its streaks pointing away from it, feathered at most a quarter of a cell past them. A `scorch` without an origin is a small burst |
  | `singe` | a small soft stain |

- **Deterministic:** the same mark SHALL be drawn the same way on every draw, reload and viewer.
- **Stacking:** marks SHALL stack in list order, newest on top, and a run of marks of one kind SHALL be drawn as one
  layer, so overlapping shapes of that run merge.
- **Opacity:** each layer SHALL be drawn at `mark_style.opacity` (blood × 0.92).
- **Raised cells:** each layer SHALL be cut away on the `raised` cells.
- **Zoom:** the shapes SHALL scale with the map's zoom.

#### Scenario: The same shapes twice

- **WHEN** the same `ground` is drawn twice at the same cell size
- **THEN** the two composed images are identical

#### Scenario: Hidden under the bar

- **WHEN** a `pool` at column 10, row 11 spills toward a raised cell at column 10, row 10
- **THEN** the composed image is clear on column 10, row 10

#### Scenario: Newest on top

- **WHEN** a `scorch` is drawn after a `pool` on the same cell
- **THEN** the cell's centre pixel is darker than with the pool alone

#### Scenario: Floor dots under, labels over

- **WHEN** a cell with flag FLOOR and a cell holding a fighter's label each hold a `blood` mark
- **THEN** the floor glyph is painted before the shape and the label after it

#### Scenario: Marks at the first draw

- **WHEN** a map whose node has `ground` is first drawn, before its box is measured
- **THEN** no error is raised and the map is drawn once its box has a size

#### Scenario: Drawn again after a motion

- **WHEN** a map that played a walk is drawn again from its node's cells (its box resized)
- **THEN** it shows what the walk's last frame and the patches after it left, not the cells from before the walk

#### Scenario: A cone's scorch is a wedge

- **WHEN** the `scorch` marks of a Dragon's cone aimed east (origin at the Dragon) are drawn
- **THEN** the cells west of the origin and outside the cone have no soot, and a cone cell next to the origin is
  darker than one at the cone's far end
