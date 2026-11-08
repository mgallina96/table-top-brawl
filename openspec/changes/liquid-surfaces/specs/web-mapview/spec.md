## MODIFIED Requirements

### Requirement: The client draws ground layers

The client SHALL send `layers: 1` in its `hello`, and the server SHALL keep it on the session. For such a session:

- **The node's fields:** a detail-view `Map` node SHALL carry, in its own cell grid (the window's first cell at 0,0,
  the offset aside):
  - `ground`: the marks in the window and one cell round it, each `[col, row, kind, seed, dx, dy, ocol, orow,
    fresh, blood]`, newest last. `fresh` SHALL be 1 for a mark the state change shown made (the fight's last change,
    its `say` and `turn` entries aside; the replay viewer's last step) and 0 for every other; `blood` SHALL be the
    mark's own colour (`map-effects`: the bleeder's sheet's) or "" for none, and the client SHALL draw a mark that
    has one with it in the place of `mark_style.blood`;
  - `raised`: the window's blocking cells;
  - `living`: the cells of the living fighters on the shown level;
  - `fog`: `{density, color}` or null;
  - `liquid`: `{"water": [[col, row], …], "lava": […]}`, the cells in the window and one cell round it whose tile
    (as the tileset picks it) has a `liquid`, whatever is on them;
  - `mark_style`: `{opacity, blood, scorch}`.
- **The floor flag:** each cell whose text is its tile's own glyph on a floor cell with no content SHALL carry flag
  16 (FLOOR).
- **The liquid flags:** each cell whose text is its tile's own glyph, whose tile has `liquid`, and which has no
  content (no fighter, body, object, path mark or marker), no stair and isn't seen from a level above SHALL carry
  flag 512 (WATER) for `"liquid": "water"` or 1024 (LAVA) for `"liquid": "lava"`.
- **No fog clock:** the map's fog clock SHALL NOT run.
- **Held back during a motion:** a change of `ground` while a motion plays SHALL be held back and sent in the patch
  the motion's end brings.

A session without `layers` SHALL get none of these fields and no liquid flag, and its cells SHALL hold the marks and
the fog as `map-effects` draws them.

#### Scenario: The fields

- **WHEN** a session with `layers: 1` shows a fight whose state has a `drip` at 4,3 with `dir` [1, 0], and the window
  starts at map cell 2,1
- **THEN** the map node's `ground` holds `[2, 2, "drip", seed, 1, 0, -1, -1, 0, ""]`, and its cells at column 2,
  row 2 hold no mark's tint

#### Scenario: Their own colour on the wire

- **WHEN** that drip carries `"blood": "#0d5a0d"`
- **THEN** the map node's `ground` holds `[2, 2, "drip", seed, 1, 0, -1, -1, 0, "#0d5a0d"]`, and the client draws a
  pool with it greener than red where one without is redder than green

#### Scenario: Fresh marks

- **WHEN** a fight with a `pool` on the ground plays a turn whose blow makes new marks
- **THEN** the map node's `ground` holds the new marks with `fresh` 1 and the pool with `fresh` 0

#### Scenario: A pan is no change

- **WHEN** the window of a fight whose state has marks pans with no turn played
- **THEN** every mark of the map node's `ground` has `fresh` 0

#### Scenario: An old client

- **WHEN** a session whose hello has no `layers` shows the same fight
- **THEN** the map node has no `ground` field and its cells hold the drip's tint

#### Scenario: The walk plays first

- **WHEN** a bleeding fighter's move is played in a `layers` session
- **THEN** the patch with the `play` holds no `ground` change, and the patch the motion's end brings holds the new
  drips

#### Scenario: Water on the wire

- **WHEN** a session with `layers: 1` shows a map in the dark tileset whose cells 3,2 and 4,2 are a pond (`"tile":
  "water"`), a chair stands on 4,2, and the window starts at map cell 0,0
- **THEN** the cell at column 3, row 2 carries flag 512 and the one at column 4, row 2 doesn't, and the map node's
  `liquid` is `{"water": [[3, 2], [4, 2]], "lava": []}`

#### Scenario: Lava on the wire

- **WHEN** that session shows a map whose cell 6,5 is a lava fissure (`"tile": "lava"`)
- **THEN** the cell at column 6, row 5 carries flag 1024 and the node's `liquid.lava` holds `[6, 5]`

#### Scenario: Burning oil isn't liquid

- **WHEN** a cell's tile is `fire`
- **THEN** it carries neither flag and isn't in `liquid`

#### Scenario: No liquids for an old client

- **WHEN** a session whose hello has no `layers` shows the pond
- **THEN** the map node has no `liquid` field and no cell carries flag 512 or 1024

### Requirement: Marks drawn as shapes in the browser

The client SHALL draw a `ground` list as seeded shapes between each cell's background and its glyph, with FLOOR glyphs
and a liquid cell's loop under the shapes and every other glyph over them, each shape drawn as a mosaic of characters, 8 across a cell and 4
lines down it, as a figure is: the shapes laid out at 8 x 16 samples a character, then each character, from its four
quadrants' mean coverage, a full or shade block (`█ ▓ ▒ ░`, alpha 1, 0.75, 0.5, 0.25 by the mean) where every
quadrant is over half covered, a quadrant block on a clean edge (each quadrant over 0.62 or under 0.07), braille dots
(2 x 4, a dot where its box is over 0.2 covered) anywhere else, and nothing where no quadrant reaches 0.07; each
character in the mean colour of the shapes under it. The glow, the sparks and the sheen over the marks SHALL be a
mosaic the same way, added over the map. The mosaic SHALL be the same characters at every zoom, scaled. A cell a
living fighter stands on (their label's, every cell of their footprint) SHALL carry the SOLID flag (128), and the
client SHALL paint its background again after the marks and before the fighter, opaque, with none of the marks'
light: the layers are the floor, its marks, the fighter's background, the fighter, then the flames and the fog. A
body's cell has no SOLID flag. A callout's cells SHALL carry the TOP flag (256) and none of the figure's flags, and
the client SHALL paint their background and glyph last, over the marks, the figures, the light and the paths. A canvas not sized yet SHALL draw no marks (and not fail), and a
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
- **Raised and liquid cells:** each layer SHALL be cut away on the `raised` cells and on the node's `liquid` cells,
  and the glow, the sparks and the sheen over the marks SHALL be cut away on the `liquid` cells, so no mark settles on
  water or lava.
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

#### Scenario: A fighter over the floor's marks

- **WHEN** a cell with flags LABEL and SOLID holds a `blood` mark and the marks' light covers it
- **THEN** the cell's background is painted, then the marks' slice, then the background again, then the label, and
  the light isn't painted on it; a body's cell there gets the marks, its glyph, then the light, as before

#### Scenario: A callout over a figure

- **WHEN** a "hit" callout covers two cells of a living dragon's footprint
- **THEN** those cells carry TOP and no FIGURE or SOLID, and the client paints their background and the callout's
  text after the figure, the light and the paths; the footprint's other cells stay the figure's

#### Scenario: Living fighters' cells are solid

- **WHEN** a `layers` session shows a fight
- **THEN** the map cells carrying SOLID are exactly the living fighters' cells in the window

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

#### Scenario: Not on the river

- **WHEN** a `pool` at column 5, row 3 spills over column 6, row 3, which is in the node's `liquid.water`
- **THEN** once the pool has arrived the composed under-image is clear on column 6, row 3 and not on column 5, row 3

#### Scenario: No sparks on the lava

- **WHEN** a `scorch` with an origin lands at column 4, row 7, next to a `liquid.lava` cell at column 5, row 7
- **THEN** while it glows the composed over-image is clear on column 5, row 7

#### Scenario: Shown later, still clean

- **WHEN** a tab is reloaded on a fight whose state has a `pool` on a water cell
- **THEN** the pool's cell is drawn with no mark and no treatment

## ADDED Requirements

### Requirement: Liquids drawn as a looping mosaic in the browser

The client SHALL draw a cell with flag WATER or LAVA as a looping mosaic of characters in the place of its glyph,
over the cell's own background (its light, fog, selection and overlay kept), as the ground marks are drawn: 8
characters across a cell and 4 lines down it, rastered at 4 x 8 samples a character.

- **The loop:** each liquid SHALL be a loop of 24 frames over 3 seconds, the same at every zoom, that repeats over
  the map in squares of 8 x 8 cells with no seam between them, and whose last frame leads into its first with no jump.
- **Water:** braille ripple lines drifting over the water, inked as the cell's background mixed 0.2 of the way toward
  its foreground and brighter on the crests; on each side or corner of a WATER cell that borders no water, faint
  foam dots in the foreground mixed toward white by 0.8.
- **Lava:** a crust in the cell's foreground, split by cracks through which its background shows, drifting slowly;
  some cells (one possible bubble a cell, at a chance of 0.35) have a bubble that swells and pops once a loop.
- **Only the liquid:** no character of the loop SHALL be drawn on a cell without the flag.
- **The clock:** the map SHALL step the loop on its own clock while it has a flagged cell, repainting only the
  flagged cells, with no message to or from the server; it SHALL pause while the tab is hidden, and SHALL run
  whatever `prefers-reduced-motion` says.
- **Made once:** each liquid's loop SHALL be made once for the tab, off the main thread where a Worker exists; until
  it has arrived the cell SHALL show its glyph, as without the flag.

#### Scenario: It ripples

- **WHEN** a map with WATER cells has shown for a second
- **THEN** the cells' characters differ from their first frame, and no message went to or from the server for it

#### Scenario: A seamless loop

- **WHEN** the water loop's 24th frame and its first are compared with its 1st and 2nd
- **THEN** the share of characters that change between the 24th and the 1st is no more than twice the largest share
  between two consecutive frames

#### Scenario: Tiles without a seam

- **WHEN** a lake's cells 7,3 and 8,3 (the edge between two squares of the loop) are drawn
- **THEN** the characters along that edge continue the ripples as they do between 6,3 and 7,3: the alpha across it
  differs no more than across an edge inside the square

#### Scenario: Its own colours

- **WHEN** a WATER cell's background is `#10263a` and its foreground `#5ab0e0`
- **THEN** every ripple character's ink lies between `#10263a` mixed 0.2 toward `#5ab0e0` and white, and no foam is
  drawn on a side that borders water

#### Scenario: A lit pond

- **WHEN** a light makes one WATER cell's background lighter than its neighbour's
- **THEN** the lit cell's ripples are inked from its own lighter background

#### Scenario: Foam on the bank

- **WHEN** a WATER cell has floor to its north and water on its other sides
- **THEN** foam characters are drawn along its north edge only

#### Scenario: A body in the water

- **WHEN** a body lies on a water cell
- **THEN** that cell carries no WATER flag and shows the body as today

#### Scenario: Paused while hidden

- **WHEN** the tab is hidden for two seconds
- **THEN** the loop draws no step in that time

#### Scenario: Before the loop arrives

- **WHEN** a map with WATER cells is first painted, before the water loop is made
- **THEN** each WATER cell shows its `≈≈` glyph, and its characters replace it once the loop arrives

### Requirement: Fresh marks dissolve on liquids in the browser

A mark that arrives (`New marks arrive animated`) and whose shape falls on a cell of the node's `liquid` SHALL get a
liquid treatment for each liquid kind it touches, made from the part of its shape that lies on that kind's cells,
drawn as the marks are (a mosaic in the marks' slice, at half the samples, a step every 80 ms):

| Layer | On water | On lava |
|---|---|---|
| blood (`drip`, `spray`, `blood`, `pool`) | a cloud: it grows to 1.9 times its size, drifts with the water at 0.1 cell a second, turns to braille and toward `#8a2a30`, and fades out in 7 seconds | a sizzle: white-hot `#ffd27a` turning to a dark crust `#1a0a05` as it shrinks, gone in 1.6 seconds, with steam |
| soot (`scorch`, `singe`) | steam: `#dfe9f2`, rising 0.7 of a cell, blurred and thinning, gone in 2 seconds | nothing |

Steam over lava SHALL be `#d8d0c8` and last 1.2 seconds. A cloud and a sizzle SHALL be drawn only on that liquid's
cells; steam MAY rise over the bank. A mark that is not fresh, or that the node has drawn before, SHALL get none. The
part of a mark on dry cells SHALL be drawn as any mark. The treatments SHALL run whatever `prefers-reduced-motion`
says.

#### Scenario: Blood in the river

- **WHEN** a fresh `pool` arrives on a water cell
- **THEN** half a second later the cell holds red characters, two and a half seconds later braille dots covering
  more of the water than the pool did, and seven seconds later nothing

#### Scenario: A spray from the bank

- **WHEN** a fresh `spray` on a floor cell points east into a water cell
- **THEN** its drops on the floor cell stay as a mark, and its drops on the water cell become a cloud that never
  leaves the water

#### Scenario: Fire over the water

- **WHEN** an area's fresh `scorch` marks cover floor and water cells
- **THEN** the floor cells keep the scorch, the water cells get steam above them that is gone two seconds later, and
  no soot is drawn on the water

#### Scenario: Blood on the lava

- **WHEN** a fresh `drip` arrives on a lava cell
- **THEN** its characters are near `#ffd27a` at first and dark by a second, gone after 1.6 seconds, and steam rises
  from it

#### Scenario: A bottle on the lava

- **WHEN** a fresh `scorch` without an origin lands on a lava cell
- **THEN** no treatment is drawn and no soot shows on the lava

#### Scenario: Not fresh, not dissolved

- **WHEN** a `ground` adds a `pool` on a water cell with `fresh` 0
- **THEN** no treatment is drawn
