## MODIFIED Requirements

### Requirement: Marks drawn as shapes in the browser

The client SHALL draw a `ground` list as seeded shapes between each cell's background and its glyph, with FLOOR glyphs
under the shapes and every other glyph over them, each shape drawn as a mosaic of characters, 8 across a cell and 4
lines down it, as a figure is: the shapes laid out at 8 x 16 samples a character, then each character, from its four
quadrants' mean coverage, a full or shade block (`█ ▓ ▒ ░`, alpha 1, 0.75, 0.5, 0.25 by the mean) where every
quadrant is over half covered, a quadrant block on a clean edge (each quadrant over 0.62 or under 0.07), braille dots
(2 x 4, a dot where its box is over 0.2 covered) anywhere else, and nothing where no quadrant reaches 0.07; each
character in the mean colour of the shapes under it. The glow, the sparks and the sheen over the marks SHALL be a
mosaic the same way, added over the map. The mosaic SHALL be the same characters at every zoom, scaled. A canvas not sized yet SHALL draw no marks (and not fail), and a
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
- **Opacity:** each layer's braille dots SHALL be drawn at `mark_style.opacity` times their shade, its blocks at their
  shade; blood's coverage is taken at × 0.92.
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

#### Scenario: A pool in characters

- **WHEN** a `pool` is drawn at column 3, row 3
- **THEN** within every character box of 3,3 (an eighth of the cell across, a quarter down), each quadrant's pixels
  are one colour, or the character is braille dots, and at least one character is a full block

#### Scenario: A faint edge in braille

- **WHEN** the `scorch` marks of a Dragon's cone aimed east are drawn
- **THEN** the characters along the stain's feathered edge are braille dots and the ones near the origin are blocks

#### Scenario: The same characters at every zoom

- **WHEN** the same `ground` is drawn at zoom 1 and at zoom 2
- **THEN** the same characters are on, at the same places in their cells

### Requirement: Fiery areas burn across the map in the browser

The server SHALL send a fire effect with a turn's motion for each fiery area in it, to a session whose client draws
ground layers: for each `AreaStruck` whose action is fiery (as `marks` decides it), the `play` holds
`{at, kind: "fire", origin, cells, aim}`:

- `origin` and `cells` SHALL be in the map node's cell grid;
- `aim` SHALL be null for a burst;
- `at` SHALL be the time in the motion when the action happens, after the actor's move before it.

The motion SHALL hold for `FIRE_MS` (900 ms) after that point, so the motion's end, and the scorch marks it brings,
come after the flames.

The client SHALL draw the flames on a canvas over the map that takes no mouse events, as a mosaic of characters as
the ground marks are, every display frame while they burn, over a faint soft glow (the flames at 35% alpha, blurred
by 0.15 of a cell), both added to the map:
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

#### Scenario: Flames in characters

- **WHEN** the client plays a `fire` effect and a cell next to the origin is burning
- **THEN** that cell's flame pixels over the soft glow lie in character boxes (blocks or braille dots), and the
  glow is no brighter than 35% of the flames' brightest
