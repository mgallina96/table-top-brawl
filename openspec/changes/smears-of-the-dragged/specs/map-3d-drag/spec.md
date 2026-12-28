## MODIFIED Requirements

### Requirement: A dragged body is drawn

A taken body SHALL be drawn as the camera sees it, on the portrait's own pixel size, in the palette's colours alone, over the black rim, with its garments,
its soil and its raw ends each on their place, and lying over what holds it up. Its first picture SHALL be in the pose the body showed when taken. Nothing drawn
SHALL turn over between two pictures: the way each part looks SHALL turn at a limited pace, and a garment's two sides SHALL never change places. Off the floor it SHALL cast a round shadow
on what is under it. It SHALL take the light, the shade and the fog of where it lies, and the side overlay's border SHALL follow it. The blood it shed SHALL stay where it was, but for what dragged bodies wipe up (map-3d-smears).

#### Scenario: Only the palette

- **WHEN** a clean body is drawn lifted, swinging and at rest over a counter
- **THEN** every pixel is a palette colour, the rim's black or nothing

#### Scenario: A coat with crossing legs

- **WHEN** a body in a closed garment is swung by a thigh so that its legs cross and part again
- **THEN** the hem's left end is never right of its right end across the hips

#### Scenario: Stained

- **WHEN** a body with soil `{"blood": 0.5}` is lifted and dropped
- **THEN** each stained place of a part is the same before, during and after

#### Scenario: The pool stays

- **WHEN** a body that lost a leg is lifted off its pool and carried five cells away
- **THEN** the pool is where it was
