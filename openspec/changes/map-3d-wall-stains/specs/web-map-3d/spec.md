## ADDED Requirements

### Requirement: Stained sides in 3D

The 3D view SHALL draw stains on the sides of the standing cells, made from the map node's `ground`, `spills` and
`raised` fields as the requirements "Blood on the walls in 3D" and "Char, etch and scuffs on the walls in 3D" say, and
only there: the flat map, the overview and the Textual map SHALL draw exactly as they do without them. A side is a
standing cell's face toward one of its four neighbours as the scene builds it; a stain meant for a side the scene
doesn't build (between two joined cells of the same height, on a cell flat in 3D, or off the scene's level) SHALL be
dropped. The stains SHALL be made from the node's fields alone, each placed from its mark's seed, so a fight shows the
same stains on every load, after an undo and in a replay of it. Several stains on one side SHALL be drawn in the order
of their marks in `ground`, the newest over the older. A stain SHALL be laid on the side's colour before the light,
so the side's shade, the darkening toward its foot and the light read in front of it fall on the stain as on the face;
a side cut low SHALL show the part of its stains under its drawn height. The stains SHALL add no draw call to the
scene, and SHALL be sent to the GPU again only when a side's stains change: a new mark, a round that ages them, a
spill that changes, a fresh stain still running.

#### Scenario: The same on every load

- **WHEN** the 3D view places the stains of a node, gore on, whose `ground` holds a `spray` at 4,3 with dir 1,0 and
  whose `raised` holds 5,3, a wall 1.15 tall, twice
- **THEN** both placements are equal: the same sides, the same stains, at the same places and sizes

#### Scenario: A side that isn't built

- **WHEN** the same spray's drops stop at the edge of 5,3, and 5,3 blocks but its tile has `"height": 0` (flat in
  3D)
- **THEN** no side holds a stain

#### Scenario: The flat map stays as it was

- **WHEN** the flat map draws a node whose `ground` holds a `spray` at 4,3 with dir 1,0 against a wall at 5,3, a
  `scorch` at 4,4 and a `scuff` at 4,2 with dir 1,0, gore on
- **THEN** its ground images are the same as the ones it drew before this change for the spray and the scorch, and
  nothing is drawn for the scuff

#### Scenario: A quiet map uploads nothing

- **WHEN** the 3D view has shown a map with stained sides for a second, gore on, with nothing changing and nothing
  fresh
- **THEN** the stain texture has not been sent again, and the scene has as many draw calls as with no stain

#### Scenario: Blood on the wall in the browser

- **WHEN** a fight in the 3D view, gore on, plays a crit whose spray points at a wall 1.15 tall next to its target
- **THEN** after the motion the wall's side facing the target holds blood stains, and the scene's pixels on that side
  at a stain are redder than the same pixels before the turn

### Requirement: Blood on the walls in 3D

With the gore flag on, the 3D view SHALL put blood on the sides:

- **A spray's drops:** each drop of a `spray`'s cone that the floor stops at a raised cell's edge (gore-effects, "At a
  wall") SHALL also be drawn on that cell's side facing the drop, at the same place along the edge, as a splash: an
  oval about as wide as the floor's drop and 1.3 times taller, with two or three specks round it. Its centre SHALL be
  at the height 0.75 − 0.35 × d over the floor, d being the drop's flight in cells from the spray's origin to the
  edge, moved up or down by at most 0.08 from the mark's seed, and never under 0.08 or over the side's height less
  0.05 (a low block's side takes the drops that would fly over it).
- **Lumps:** each lump of a `lumps` mark whose landing lies inside a raised cell SHALL splat on that cell's side its
  throw crosses, at a height of 0.3 to 0.7 from its seed, drawn as the lump's look (a clot or a splat).
- **Running down:** on a side whose shape is at least 0.8 tall, a splash of a drop of radius 0.08 cell or more SHALL
  run down as a drip ending in a bead 0.15 to 0.5 cell below it (from its seed), never under 0.02 over the foot;
  ichor's drips SHALL be half as long, oil's 1.5 times as long, and bone and ash SHALL make no drip.
- **Their look:** the stains SHALL be inked as the floor inks the mark: the fighter's own blood colour, their gore
  material (bone as pale chips, ash as grey specks at 0.55), and blood aged by its round as on the floor.
- **Fresh:** a splash of a fresh mark SHALL show when its drop lands on the floor (0.25 s), and its drip SHALL run
  down over 1.5 s; a mark that isn't fresh SHALL be drawn settled.

With the flag off, no blood or lumps SHALL be drawn on a side.

#### Scenario: Blood against the wall

- **WHEN** the gore flag is on, a `spray` lies at 4,3 with dir 1,0, and 5,3 is raised and stands 1.15 tall
- **THEN** 5,3's west side holds one splash for each drop of the spray the floor stops at x = 5, each at that drop's
  place along the edge, each centred between 0.08 and 1.1 over the floor

#### Scenario: Higher close up

- **WHEN** a splash's drop stopped 0.5 cell from the spray's origin
- **THEN** its centre is between 0.495 and 0.655 over the floor

#### Scenario: Gore off

- **WHEN** the same node is drawn with the gore flag off
- **THEN** no side holds a stain

#### Scenario: Running down a wall

- **WHEN** a splash of a drop of radius 0.1 of plain blood is drawn on a side 1.15 tall, and another on a counter's
  side 0.45 tall
- **THEN** the first has a drip ending 0.15 to 0.5 cell below it and at least 0.02 over the foot, and the second has
  none

#### Scenario: Green blood

- **WHEN** the spray carries `"blood": "#0d5a0d"`
- **THEN** its splashes on the wall are drawn in the ink the floor draws its drops in at the same age

#### Scenario: A skeleton's spray

- **WHEN** the spray carries `"gore": "bone"`
- **THEN** its stains on the wall are pale chips, with no drip

#### Scenario: Old blood

- **WHEN** a splash's spray was made in round 1 and the node's round is 6
- **THEN** it is drawn in the floor's ink of that spray aged as the floor ages it at round 6

#### Scenario: Lumps against the wall

- **WHEN** the gore flag is on, a `lumps` mark lies at 4,3 with dir 1,0 and `over` 1.2, and 5,3 is a wall 1.15 tall
- **THEN** each lump whose landing lies inside 5,3 is a splat on 5,3's west side between 0.3 and 0.7 over the floor,
  and no other lump is on a side

### Requirement: Char, etch and scuffs on the walls in 3D

Whatever the gore flag, the 3D view SHALL put these on the sides:

- **Char:** a side whose cell in front holds a `scorch` SHALL be sooted from its foot up to 0.3 + 0.4 × k over the
  floor, k being the floor's darkness of that scorch cell (an area's: 1 − its distance from the origin ÷ (the area's
  extent + 1), in cells as the floor counts them; a lone scorch's 0.5), its top edge ragged by up to 0.08 from the
  seed, in the tileset's scorch colour, darkest at the foot.
- **Etch:** a side whose cell in front holds an `etch` SHALL be pitted up to 0.25 over the floor with pale pocks and
  dark rims in the etch's inks.
- **Acid:** a side whose cell in front is in the node's `spills.acid` SHALL show a film of the acid ink up to 0.12
  over the floor, at 0.45 × (0.5 + 0.5 × left ÷ turns), gone with the spill.
- **Scuff:** a `scuff` mark SHALL draw a pale grey-brown scrape, 0.35 to 0.55 cell wide with two to four short
  cracks, its centre 0.35 to 0.75 over the floor (from its seed), on the side facing back along its `dir` of the
  raised cell at its cell plus `dir`; for a diagonal `dir`, of the cell one step along x if it is raised, else the
  cell one step along y, else nowhere.

None of these SHALL age.

#### Scenario: A firebomb by the wall

- **WHEN** an area's `scorch` covers 3,2 to 5,4 with its origin at 4,3, and 3,1, 4,1 and 5,1 are walls 1.15 tall
- **THEN** the south sides of the three walls are sooted, each up to 0.3 + 0.4 × 0.5 = 0.5 give or take 0.08 (each
  cell in front of them is one step from the origin, in an area of extent 1)

#### Scenario: Gore off still chars

- **WHEN** the same node is drawn with the gore flag off
- **THEN** the three sides are sooted as with it on

#### Scenario: Etched

- **WHEN** an `etch` lies at 6,5 and 7,5 is a wall
- **THEN** 7,5's west side is pitted up to 0.25 over the floor

#### Scenario: A live puddle

- **WHEN** `spills.acid` holds 6,5 with left 1 of 3 turns, and 7,5 is a wall
- **THEN** 7,5's west side has the acid film at 0.45 × (0.5 + 0.5 ÷ 3) = 0.3, and once 6,5 leaves `spills`, none

#### Scenario: Shoved into the wall

- **WHEN** `ground` holds a `scuff` at 6,2 with dir 1,0, and 7,2 is a wall, with the gore flag on or off
- **THEN** 7,2's west side holds a scrape centred between 0.35 and 0.75 over the floor

#### Scenario: Shoved into a corner

- **WHEN** a `scuff` at 6,2 has dir 1,1, 7,2 is floor and 6,3 is a wall
- **THEN** 6,3's north side holds the scrape

### Requirement: Stains on the covers' tops in 3D

With the gore flag on, the 3D view SHALL draw a partial cover's `stain` marks on the cover's top as the flat map
stains its glyph (gore-effects, "Stained covers in the browser"): the same coat, at the same level and age. No other
mark SHALL be drawn on a top. With the flag off, no top SHALL be stained.

#### Scenario: Bloody sandbags

- **WHEN** a sandbag cell at 5,3 (cover 2) holds two `stain` marks of plain blood, the gore flag on
- **THEN** the 3D floor's drawing of 5,3, the sandbags' top, carries the stain the flat map's glyph carries there

#### Scenario: Off

- **WHEN** the same node is drawn with the gore flag off
- **THEN** the sandbags' top is drawn without a stain
