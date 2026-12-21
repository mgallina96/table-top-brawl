## ADDED Requirements

### Requirement: Soiled cards in 3D

With the map node's `gore` true, the 3D view SHALL draw each card's picture with the fighter's soil as the flat map
soils their label or figure (fighter-soil, gore-effects): one coat for each look in their `living` entry's soil (a
body's: their `lying` entry's, the soil they died with), `blood` in the look of their material and colour, `burnt`,
`acid` and `poison`, each at the flat map's level (none below 0.05 of the max HP, full at 0.5), its blotches seeded by
the fighter's key, painted over the picture's ink only (the chest label's included) and nowhere outside it. The soil
SHALL be part of the picture: lit, shaded, fogged and laid down with the card. The acting fighter's card (their cell
flagged ACTOR) SHALL be drawn without soil while they act. With `gore` false no card SHALL carry soil.

#### Scenario: A bloodied card

- **WHEN** the gore flag is on and a fighter of plain blood with soil `{"blood": 0.5}` stands in 3D, not acting
- **THEN** their card's picture holds the blood's reds (#800c14 and #54080c) over its ink, its corners outside the ink
  stay empty, and the canvas's `soil` hook names their key

#### Scenario: Oil, not blood

- **WHEN** the gore flag is on and a fighter whose material is `oil:#1a4fd0` has soil `{"blood": 0.3}`
- **THEN** their card's blotches are in #1a4fd0 and its darker shade, with no red

#### Scenario: Char

- **WHEN** the gore flag is on and a fighter has soil `{"burnt": 0.5}`
- **THEN** their card's picture holds the char's #1e1712 over its ink

#### Scenario: Gore off

- **WHEN** the gore flag is off and the bloodied fighter of "A bloodied card" stands in 3D
- **THEN** their card's picture is the clean card's, and the `soil` hook is empty

#### Scenario: A body keeps its soil

- **WHEN** a fighter dies with soil `{"blood": 0.25}`, the gore flag on
- **THEN** their body's card, lying flat, carries the blood coat of level 4 (of 8)

#### Scenario: Clean while acting

- **WHEN** the bloodied fighter of "A bloodied card" is the acting fighter
- **THEN** their card is drawn without the stain, and with it again once the next fighter acts

#### Scenario: The same blotches

- **WHEN** a soiled fighter's card is built twice from the same node
- **THEN** the two pictures are the same, pixel for pixel

### Requirement: The chest label

The 3D view SHALL print each card's label on its chest, as part of the card's picture: the label's text (the `living`
entry's label; a body's, its cell's glyphs; none, nothing printed), bold in the screen's font, 0.22 of a cell tall, in
the card's colour, on a dark plate (#16181a) 0.5 of a cell wide and 0.28 tall, centred across the picture's ink and
0.4 of the way down its ink's box, both drawn over the picture's ink only. The chest label SHALL take the soil, the
light, the shade and the fog as the rest of the card does, and SHALL turn and lie with the card.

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

### Requirement: The actor's marker in 3D

The 3D view SHALL mark the acting fighter (the card whose fighter's cell in the node's `cells`, their label's or any
of their figure's footprint, is flagged ACTOR) with a ring on the floor around their feet, from 1.04 to 1.14 of the
side ring's outer radius (0.46 of their footprint), #ffffff at 0.85 opacity, unlit, drawn after the fog, the flames
and the effects so that none of them covers it (a standing cell or a card in front still does). The marker SHALL move
with the card, SHALL stay while the fighter lies, and SHALL show with the side overlay on or off. No other card and no
body SHALL have it.

#### Scenario: Marked

- **WHEN** a fight of two fighters in 3D is at A's turn
- **THEN** the canvas's `actor` hook is A's key, and B's card has no marker

#### Scenario: In the dark under fog

- **WHEN** the acting fighter stands in shade under fog of density 0.45
- **THEN** the pixels at the marker's place in front of their feet are white, unshaded and unfogged

#### Scenario: The next turn

- **WHEN** A acts and B's turn begins
- **THEN** the marker is under B's card, and A's card has none

## MODIFIED Requirements

### Requirement: Fighters as standing cards

The 3D view SHALL draw every living fighter as a card standing at their footprint's centre, facing the camera and
leaning back 20 degrees: the icon's mosaic for a fighter with an icon, the footprint's size; the client's person shape,
1.45 cells tall, for one without. The card SHALL be in the side's colour, with a dark shadow at its feet and its label
printed on its chest (The chest label). The ring of the side's colour at its feet and the name tag with the fighter's
label above it SHALL show only while the side overlay shows (The side overlay in 3D), the tag drawn over everything.
A lying fighter and a body SHALL lie flat on their cell, turned to the side they fell to; a lying fighter SHALL keep
their name tag, over the lying card, while the side overlay shows; a body SHALL have no name tag and no ring.

#### Scenario: Two fighters and a dragon

- **WHEN** two fighters with no icon and a dragon of footprint 3 stand on a map in 3D, the side overlay off
- **THEN** the scene has three cards, the dragon's 3 cells wide, the others 1.45 cells tall, each with its label on its
  chest, and no name tag and no side ring shows

#### Scenario: A body

- **WHEN** a fighter lies dead on the map and the side overlay is on
- **THEN** their card lies flat on their cell and has no name tag and no ring

### Requirement: The side overlay in 3D

The 3D view SHALL draw every card unlit in its side's colour while the map's `side_overlay` is on (the `S` key, or by
itself while the player picks a target on their own turn), with a ring of that colour at its feet (outer radius 0.46
of its footprint, 0.2 of that radius thick) and over it the name tag with the fighter's label, the page's text in the
side's colour, 1.5 times the size of the callouts' text. A lying fighter's tag SHALL be over the lying card. With
`side_overlay` off no card SHALL have a ring or a name tag.

#### Scenario: Sides shown

- **WHEN** the player presses `S` in the 3D view
- **THEN** every card is drawn flat in its side's colour with its ring and its name tag, and pressing `S` again lights
  them as before and takes the rings and the tags away

#### Scenario: While picking a target

- **WHEN** the player's fighter highlights acid splash (an aimed cone) in 3D, the overlay off by the key
- **THEN** every standing fighter's ring and name tag show; and when they highlight a self action instead, none does

#### Scenario: A fighter down in the overlay

- **WHEN** a fighter lies knocked down and the side overlay is on
- **THEN** their name tag shows over their lying card

### Requirement: The 3D view is sharp

The 3D view's drawing buffer SHALL be its canvas's box in device pixels (at most 2 a CSS pixel), the canvas shown at
exactly that size, so the page never resamples the picture. Its textures SHALL be read 0.75 of a mip level sharper
than the GPU's choice. Its text (the fighters' name tags, the callouts) SHALL be the page's own text, in the screen's
font, laid over the canvas at its anchors' places on whole pixels, never a picture of text in the scene; only the
chest labels, part of the cards' pictures (The chest label), and the floor's own glyphs are drawn in the scene.

#### Scenario: Sharp

- **WHEN** two fighters stand on a map in 3D and the side overlay is on
- **THEN** the canvas's buffer is its box times the device-pixel ratio, and the two name tags are elements of the page
  with the fighters' labels, on whole pixels from the canvas's corner

### Requirement: Falls and strikes in 3D

A fighter who enters `lying` at a motion's end SHALL tip over in 3D on the lying clock the flat map's labels use, the
card turning down onto the floor about its foot toward the side they fall to; one who gets up SHALL turn back up. A
frame of phase ACT whose `flash` holds a cell another fighter stands on SHALL carry `strike` (`[actor id, x, y]`, the
first such cell), and in 3D the actor's card SHALL move a quarter of a cell toward that cell and back over the frame.
A card standing on a flashed cell SHALL be drawn in the flash's colour for that frame.

#### Scenario: A knockdown

- **WHEN** a jab knocks a fighter down, falling to the right, with the side overlay on
- **THEN** after the motion's last frame their card turns down onto the floor to the right, and lies flat once the
  lying clock's turn is done, their name tag still shown

#### Scenario: A jab lands

- **WHEN** A, at (4, 4), jabs B at (5, 4) and the hit's frame flashes (5, 4)
- **THEN** that frame carries `strike` `[A's id, 5, 4]`, A's card moves toward (5, 4) and back during it, and B's card
  is drawn in the flash's colour
