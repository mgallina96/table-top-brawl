## MODIFIED Requirements

### Requirement: Fighters as standing cards

The 3D view SHALL draw every living fighter as a card standing at their footprint's centre, facing the camera and
leaning back 20 degrees: their portrait for a fighter with one (`portrait_of`), in its own colours, two picture pixels
to each of its pixels, unsmoothed, centred with its last row at the card's feet, over a black rim; else the icon's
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
