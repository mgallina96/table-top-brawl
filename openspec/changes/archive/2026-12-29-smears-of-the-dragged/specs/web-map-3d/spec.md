## MODIFIED Requirements

### Requirement: One pool of blood

The 3D view's floor SHALL draw the `ground`'s marks on square pixels, 16 a cell, with hard edges, and not in the flat
map's characters. All the blood, the marks', what the bodies that lost parts bled (dismemberment) and what the dragged
bodies smeared (map-3d-smears), SHALL be one stain: each pixel in one of a few flat tones of the blood's own ink, by how much blood lies round it: a thin film
the floor shows through at the edge, a darker rim where it dried, the blood, then the deep of it, darker and denser, with
a few glints. Blood that overlaps SHALL be no more opaque for it. The ink SHALL be the mark's, as it dries and ages by
the rounds; where two inks meet they blend. A lump's flesh SHALL keep its own paler colours, and SHALL NOT tint the
blood round it. What is no liquid (soot, etches, debris, bone, ash) SHALL keep its shape and colours on the same
pixels, the newest over the older. No mark and no body's pool SHALL be drawn on a raised cell, and nothing on water or lava, whose treatments, and
a puddle's film with the marks under it, stay as on the flat map. A fresh mark SHALL land, spread and dry as there. The
flat map, the overview and the tactical view SHALL draw exactly as they do without it, but for what the dragged bodies laid and wiped (map-3d-smears).

#### Scenario: Thin at the edge

- **WHEN** a settled `pool` lies alone on a floor
- **THEN** its middle is denser than its rim, and it has at most six opacities

#### Scenario: Square pixels

- **WHEN** the floor's canvas has 64 pixels a cell
- **THEN** each block of 4 by 4 is one colour

#### Scenario: New blood joins the old

- **WHEN** two pools lie on cells side by side and overlap
- **THEN** no edge shows between them, and nowhere are they more opaque than the deep tone

#### Scenario: A torn body's blood

- **WHEN** a body that lost a part bled beside a pool, and then the body is gone
- **THEN** its blood is drawn in the pool's tones, and then not at all

#### Scenario: Under a wall

- **WHEN** a pool and a body's blood reach a raised cell
- **THEN** nothing is drawn on that cell

#### Scenario: Another blood

- **WHEN** pools of green blood, of blue oil and of bone lie on the floor
- **THEN** the first is green, the second blue, the third pale chips

#### Scenario: Pieces of flesh

- **WHEN** a kill's `lumps` lie on its `pool`
- **THEN** they are paler than any of its blood

#### Scenario: A smear out of a pool

- **WHEN** a body's smear leads out of a settled `pool` of the same blood and round
- **THEN** no edge shows between them, and nowhere are they more opaque than the deep tone

### Requirement: Stains on the covers' tops in 3D

With the gore flag on, the 3D view SHALL draw a partial cover's `stain` marks on the cover's top as the flat map
stains its glyph (gore-effects, "Stained covers in the browser"): the same coat, at the same level and age. No other
mark SHALL be drawn on a top; what a dragged body leaves there (map-3d-smears) SHALL be drawn over it. With the flag off, no
top SHALL be stained.

#### Scenario: Bloody sandbags

- **WHEN** a sandbag cell at 5,3 (cover 2) holds two `stain` marks of plain blood, the gore flag on
- **THEN** the 3D floor's drawing of 5,3, the sandbags' top, carries the stain the flat map's glyph carries there

#### Scenario: Off

- **WHEN** the same node is drawn with the gore flag off
- **THEN** the sandbags' top is drawn without a stain

#### Scenario: Smeared sandbags

- **WHEN** the sandbags of "Bloody sandbags" are smeared by a dragged body
- **THEN** their top carries the `stain` marks' coat and the smear over it
