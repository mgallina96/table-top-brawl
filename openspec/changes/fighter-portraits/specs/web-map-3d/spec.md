## MODIFIED Requirements

### Requirement: Fighters as standing cards

The 3D view SHALL draw every living fighter as a card standing at their footprint's centre, facing the camera and
leaning back 20 degrees: their portrait for a fighter with one (`portrait_of`), in its own colours, two picture pixels
to each of its pixels, unsmoothed, centred with its last row at the card's feet, over a black rim of two of its pixels
(the picture is that much wider and taller on every side); else the icon's
mosaic for a fighter with an icon; else the client's person shape; these two in the side's colour. An icon's card SHALL
be the footprint's size (1.45 cells tall for a humanoid on one cell), with a portrait too, and any other card 1.45
cells tall. The card SHALL have a dark shadow at its feet and its label printed on its chest (The chest label), in the
side's colour. The ring of the side's colour at its feet and the name tag with the fighter's
label above it SHALL show only while the side overlay shows (The side overlay in 3D), the tag drawn over everything.
A lying fighter and a body SHALL lie flat on their cell, turned to the side they fell to; a lying fighter SHALL keep
their name tag, over the lying card, while the side overlay shows; a body SHALL have no name tag and no ring.

#### Scenario: Two fighters and a dragon

- **WHEN** two fighters with no icon and a dragon of footprint 3 stand on a map in 3D, the side overlay off
- **THEN** the scene has three cards, the dragon's 3 cells wide, the others 1.45 cells tall, each with its label on its
  chest, and no name tag and no side ring shows

#### Scenario: A ghoul

- **WHEN** a ghoul (a humanoid of one cell with an icon) stands on a map in 3D
- **THEN** its card is its icon, 1.45 cells tall

#### Scenario: A body

- **WHEN** a fighter lies dead on the map and the side overlay is on
- **THEN** their card lies flat on their cell and has no name tag and no ring

#### Scenario: A fighter with a portrait

- **WHEN** a fighter whose portrait has a red and a white half stands on a map in 3D, on the blue side
- **THEN** their card is 1.45 cells tall and its picture holds that red and that white, unblended, a black rim around
  them, and the side's blue only in the chest label

#### Scenario: A portrait and an icon

- **WHEN** a one-cell humanoid has both an icon and a portrait
- **THEN** their card is the portrait, and the flat map draws the icon

#### Scenario: A body with a portrait

- **WHEN** a fighter with a portrait dies
- **THEN** the card that lies on their cell is still their portrait

### Requirement: The chest label

The 3D view SHALL print each card's label on its chest, as part of the card's picture: the label's text (the `living`
entry's label; a body's, its cell's glyphs; none, nothing printed), bold in the screen's font, 0.22 of a cell tall, in
the card's colour, on a dark plate (#16181a) 0.5 of a cell wide and 0.28 tall, centred across the picture's ink and
0.4 of the way down its ink's box, both drawn over the picture's ink only. On a portrait both SHALL be centred across
the body at that height (the widest unbroken ink there) instead, the text narrowed to fit it. The chest label SHALL
take the soil, the light, the shade and the fog as the rest of the card does, and SHALL turn and lie with the card.

#### Scenario: Printed

- **WHEN** a fighter labelled "Ai" of the side colour #5ab0e0 stands in 3D, the side overlay off
- **THEN** their card's picture holds #5ab0e0 pixels and the plate's #16181a on its chest, the canvas's `chest` hook
  names "Ai" for them, and no name tag is an element of the page

#### Scenario: A dragon's label

- **WHEN** a dragon of footprint 3 labelled "Dr" stands in 3D
- **THEN** the plate on its card is 0.5 of a cell wide, as a person's is

#### Scenario: Soiled over the label

- **WHEN** the gore flag is on and a fighter with soil `{"blood": 0.5}` stands in 3D
- **THEN** some of the plate's and the label's pixels on their card are the blood's reds

#### Scenario: Down with the card

- **WHEN** a fighter is knocked down in 3D, the side overlay off
- **THEN** their card lies flat with its picture unchanged, the chest label on it, and no name tag shows

#### Scenario: A slim portrait's label

- **WHEN** a fighter's portrait at the label's height is an arm, a gap and a body narrower than the plate
- **THEN** the label's letters are all on the body
