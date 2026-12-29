# map-3d-smears Specification

## Purpose
TBD - created by archiving change smears-of-the-dragged. Update Purpose after archive.
## Requirements
### Requirement: The blood a dragged body carries

With `gore` on, each part of a body or piece taken in the grab mode (map-3d-drag) SHALL carry a load of blood from 0 to 1, with its ink:
- **Its own:** when first taken, a part with a stain of blood on it starts at the level of the body's `blood` soil (full at 0.5 of the max HP), in its material's ink.
  It is given once, however often the body is taken again.
- **A stump's:** a part that ends in a raw end is filled up again as it empties, by three loads in all.
- **Picked up:** a part moving over a blood mark of the ground or over what a torn body bled SHALL take blood off it ("Wiped pools"), taking on its ink; 0.05 of a cell of full pool SHALL fill
  it. What dragged bodies laid SHALL load nothing.

Bone and ash SHALL neither be carried nor picked up. With `gore` off no part SHALL carry anything.

#### Scenario: Out of its own pool

- **WHEN** a body with no soil lying in its `pool` is dragged three cells out of it
- **THEN** a trail leads out of the pool, and the pool has less blood where the body passed

#### Scenario: A clean body on a clean floor

- **WHEN** a body with no soil and nothing cut off is dragged six cells over a floor with no blood
- **THEN** nothing is laid

#### Scenario: Through another's blood

- **WHEN** a clean body is dragged through a pool of green blood and on
- **THEN** its trail past the pool is green

#### Scenario: To and fro

- **WHEN** a body with full loads is dragged twenty times back and forth over the same two clean cells
- **THEN** it has nothing left after the first few passes, and what is laid no longer changes

#### Scenario: Taken twice

- **WHEN** a bloody body is dragged until it leaves nothing, let go, and taken again
- **THEN** it still leaves nothing

#### Scenario: Bones

- **WHEN** a body of `"gore": "bone"` is dragged through its own heap of chips
- **THEN** nothing is laid

### Requirement: Wiped pools

A part passing once over the blood of a mark or of a torn body's pool SHALL wipe 0.3 of it off, down to a thin stain that stays. The part SHALL keep what it has room for; the rest SHALL be pushed ahead of
it over the floor, as pool still. No blood SHALL be made or lost by it. The fight's marks SHALL NOT change: what was wiped is the page's, as the smears are, and a mark
made after it SHALL show whole.

#### Scenario: Used up

- **WHEN** a clean body is dragged ten times through the same pool
- **THEN** each pass that touches it leaves less in it, the last passes lay next to nothing, and a thin stain is left

#### Scenario: Nothing from nowhere

- **WHEN** a clean body is dragged through a pool
- **THEN** what the pool lost is what the body took and what it pushed ahead

#### Scenario: Already soaked

- **WHEN** a body whose parts have full loads is dragged through a pool
- **THEN** the pool's blood is pushed along the way it went

#### Scenario: Blood shed later

- **WHEN** a pool was wiped and a turn then leaves a new `pool` on the same cell
- **THEN** the new one shows whole

### Requirement: The same blood in every view

The flat map, the overview and the tactical view SHALL show the smears, the prints, the drops' spots and the wiped pools of the level they show, at the places and in the inks the 3D view has them, in their own
characters; those on a low top SHALL be over its cell's drawing. A switch of view SHALL neither move, add nor take away any. The stains on standing cells' sides SHALL be the 3D view's alone.

#### Scenario: No jump

- **WHEN** a body was dragged out of its pool in 3D and the player switches to the tactical view and back
- **THEN** the tactical view shows the trail and the wiped pool on the same cells, and the 3D view is as it was

#### Scenario: On a counter

- **WHEN** a counter's top is smeared in 3D and the tactical view shows
- **THEN** that cell carries the smear over its glyph

### Requirement: Smears on the floor

A part that carries blood and slides on the floor SHALL lay a smear along the whole way it went, as wide as what touches, with no gap however fast it goes. A full load SHALL last 4
cells: the smear thins as the load goes, breaks from half of it into streaks that run along the way, and ends when it is spent. Where smears cross the thicker SHALL stay, never the sum of the two.
Nothing SHALL be laid on water, on lava or on a puddle's film.

#### Scenario: It fades and stops

- **WHEN** a body with full loads and no stump is dragged ten cells in a line over a clean floor
- **THEN** the first cell of its trail has more blood than the third, its thin end has clean lines along the way, and the last three cells have none

#### Scenario: Fast

- **WHEN** a bloody body is dragged three cells at 10 cells a second
- **THEN** its trail has no gap across its whole width

#### Scenario: A stump goes on

- **WHEN** the same body, once whole and once with a leg cut off, is dragged ten cells by a hand
- **THEN** the second's trail is longer

#### Scenario: Past a puddle

- **WHEN** a bloody body is dragged across a cell of water
- **THEN** nothing is laid on that cell

### Requirement: Drips from a lifted body

A body held or flying off the ground that carries blood SHALL drip from its lowest bloody parts: a drop every 0.25 s at a full load, slower as it runs out, each spending a twelfth of a
load, none once it is spent. A drop SHALL fall in the scene and SHALL leave its spot on what is under it, the floor or a low top.

#### Scenario: Held still

- **WHEN** a body with one bloody part at a full load is held in the air for 20 s
- **THEN** about twelve drops fall, the last ones further apart than the first, and then none

#### Scenario: Over a table

- **WHEN** a bloody body is held over a table 0.5 tall
- **THEN** its drops leave their spots on the table's top, none on the floor under it

### Requirement: Prints where a body lands

A bloody part that meets the floor or a top at 2 cells a second or more SHALL leave a print there for a fifth of a load, bigger the faster it came, up to 0.6 of a cell across; from 5 cells
a second with drops thrown round it. Resting and settling SHALL leave no further print.

#### Scenario: Harder, bigger

- **WHEN** the same bloody body is let go from 0.5 of a cell and from 2 cells up
- **THEN** the second leaves more blood where it lands, with drops round it

#### Scenario: At rest

- **WHEN** a bloody body has come to rest
- **THEN** nothing more is laid

### Requirement: Blood on what a body hits

- **Tops:** on a standing cell under 0.8 tall a body SHALL leave its smears, prints and drips on the top, inside the top's own edges and over its drawing.
- **Sides:** a bloody part that meets a standing cell's side at 2 cells a second or more SHALL leave a print on that side, at the place and the height it hit; one that slides along or
  down the side SHALL leave a streak the way it went. On a side at least 0.8 tall a print SHALL run down as a splash of the same material does (web-map-3d, "Blood on the walls in 3D"). A stain meant
  for a side the scene doesn't build SHALL be dropped, and one over a cut wall's drawn height is not seen.

When a standing cell goes or changes its shape, the blood on its top and sides SHALL go with it.

#### Scenario: Over a counter

- **WHEN** a bloody body is dragged over a counter 0.62 tall and down on the other side
- **THEN** the counter's top carries a smear, and none of it is outside the top

#### Scenario: Thrown at a wall

- **WHEN** a lifted bloody body is thrown at a wall 1.15 tall and drops to its foot
- **THEN** the side it hit carries a print within 0.1 of a cell of the height it hit, with runs down from it, and no other side of that wall does

#### Scenario: The table is broken

- **WHEN** a smeared table is destroyed by a turn
- **THEN** its smears are gone, and none shows on the floor where it stood

### Requirement: How long the smears stay

What a dragged body laid SHALL be drawn as blood of the round it was laid in, ageing by the rounds as the ground's marks do (mark-ageing). It SHALL last through turns, through the
grab mode turned off, through a change of level and through the tactical view and back. All that a body laid SHALL go when its entry in `falls` goes or changes, and what it wiped SHALL be back; everything SHALL be as the fight has it, in every view, when the page is loaded
again. The host SHALL be told nothing of it.

#### Scenario: Undone

- **WHEN** two bodies have each left a trail and the death of one is undone
- **THEN** its trail is gone, the pools it wiped have that blood again, and the other's trail is as it was

#### Scenario: Old smears

- **WHEN** a trail was laid in round 3 and the node's round is 9
- **THEN** it is in the ink of a `pool` of round 3 of the same blood

#### Scenario: Gore off

- **WHEN** the gore flag is off and a body is dragged out of its pool, dropped and thrown at a wall
- **THEN** nothing is laid anywhere

