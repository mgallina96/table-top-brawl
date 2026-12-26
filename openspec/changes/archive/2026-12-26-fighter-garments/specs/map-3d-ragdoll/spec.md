## MODIFIED Requirements

### Requirement: The fall

A fall SHALL be worked out by the client from the parts, the side, the force, the seed and the push alone, in fixed steps: the
same inputs give the same pose at the same time, whatever the frames drawn. The parts SHALL stay joined at their joints,
and turn only within each joint's limits, a limit the starting pose is past being widened to hold it; the body SHALL be at rest at most 2.2 s after it starts.
- **From standing** (no push): the figure starts in the portrait's pose, its knees give way, and it is thrown to its
  side, harder with more force, staying above the floor's line.
- **From lying** (a push): the figure starts as the tipped card shows it, turned a quarter to its side, already flat, with no
  weight in its plane. The body is jolted along the push, harder with more force, bends round it and goes limp, each
  arm and leg sliding to a place of its own; with a push of `[0, 0]` it only goes limp.

#### Scenario: The same twice

- **WHEN** a fall is worked out in steps of 16 ms and again in one of 3 s
- **THEN** both end in exactly the same pose, and another seed ends in another

#### Scenario: Held together

- **WHEN** falls from standing and from lying, to both sides, of each force, with twenty seeds each, are followed to their end
- **THEN** every bone keeps its length within 5%, no joint is more than 10 degrees past its limit at rest, no point of
  one from standing is under the floor's line, and all are at rest by 2.2 s

#### Scenario: Away from the blow

- **WHEN** those falls end
- **THEN** in every one from standing the head has moved to the fall's side of where it stood, and in every one from
  lying with a push the body's middle has moved along the push, at most half a cell

#### Scenario: Limp with no blow

- **WHEN** a fall from lying has the push `[0, 0]`
- **THEN** its end pose is not the one it starts in, and its middle is within a tenth of a cell of where it was

#### Scenario: A pose past a limit

- **WHEN** a portrait's `stand` bends an elbow 150 degrees, its limit being 130, and the fall's first 50 ms are worked out
- **THEN** the elbow is within 20 degrees of where it started, and that bend is within its limit

#### Scenario: Unchanged without garments

- **WHEN** a portrait of 96 rows whose parts have no garments falls with a given side, force, seed and push
- **THEN** its end pose is the one it had before garments existed

### Requirement: The ragdoll keeps the card's gore

A ragdoll SHALL keep every stain the standing card had, with the gore flag on (Soiled cards in 3D): blood or the fighter's
own material in its colour, char, acid and poison, in the same amounts, seeded by the same fighter. A stain SHALL start where it was on the
standing or lying figure and stay on that place of its part or garment while the body falls and at rest, never sliding over it, and only
over the body's ink. A body whose soil changes SHALL be drawn again with it in the pose it lies in. With the flag off
there SHALL be none.

#### Scenario: Stains through a fall

- **WHEN** a fighter with soil `{"blood": 0.5, "burnt": 0.3}` and parts is killed standing, and another while lying, the gore flag on
- **THEN** the first pose, the ones on the way and the one at rest all hold the blood's reds and the char's colour, each
  stained place of a part being the same in all of them

#### Scenario: No jump at the start

- **WHEN** the figure's starting pose is stained
- **THEN** its stained pixels are those the card's own painter stains on that same picture

#### Scenario: Another material

- **WHEN** the one killed bleeds oil of the colour #1a4fd0
- **THEN** the body at rest has oil's stains, and no blood's reds

#### Scenario: Soiled after death

- **WHEN** the soil of a body at rest grows
- **THEN** its picture has more stained pixels, and its pose is the same

#### Scenario: The gore flag off

- **WHEN** the same fighter falls with the gore flag off
- **THEN** no pixel is a stain's

#### Scenario: Blood on a skirt

- **WHEN** a fighter in a closed garment with soil `{"blood": 0.5}` is killed standing, the gore flag on
- **THEN** the garment has blood's reds in the first pose and at rest, on the same places of it, and the legs it hid at the
  start have none there

## ADDED Requirements

### Requirement: Garments in a fall

A body whose parts have garments SHALL wear them through the fall: each garment's top moves with the torso, its lower part with
the thighs it follows, lagging behind them, swinging and settling a little askew, by the fall's seed alone. The same inputs SHALL give the same garments at the
same time, whatever the frames drawn, and the body with its garments SHALL be at rest at most 2.2 s after the start. A
`closed` garment SHALL keep the knees no further apart than its hem's width, keep its width when the legs cross and lie over both thighs.

#### Scenario: The same twice

- **WHEN** a fall in a skirt is worked out in steps of 16 ms and again in one of 3 s
- **THEN** the body and every point of the skirt end in the same place, and another seed ends in another

#### Scenario: It lags

- **WHEN** a fighter in a skirt is thrown to the right
- **THEN** during the fall the hem's middle trails where the thighs would carry it, and at rest it is within 10 units (a
  96th of the figure's height each) of there

#### Scenario: The knees in a skirt

- **WHEN** falls from standing and from lying in a closed garment, with twenty seeds each, are followed to their end
- **THEN** at rest the knees are never further apart than the hem's width by more than 5%, and all are at rest by 2.2 s

#### Scenario: An open coat

- **WHEN** a body with a left and a right panel falls and its legs part
- **THEN** each panel goes with its own leg, and the knees are limited by the joints alone

### Requirement: Garments drawn

The mosaic SHALL draw the garments `behind` before the legs, and the others over the legs and the torso, under the arms and the head, in the palette's colours, bent, with no gap inside
them. What a `closed` garment covers of the upper legs SHALL not be drawn, so that no bare thigh shows beside it. A leg's pixels beside a garment's edge SHALL be darkened, as the body's beside an arm; a colour's
darker one SHALL keep its tint: a white's is a grey. The border, the rim, the middle and the click of a fallen body SHALL count its garments.

#### Scenario: No bare thigh

- **WHEN** the falls of the closed garment are drawn every 0.1 s
- **THEN** no pixel is of the covered part of an upper leg, and the body is one connected shape, but for bits of two pixels at most

#### Scenario: The lining behind the legs

- **WHEN** a body with a garment `behind` and two panels lies with its legs apart
- **THEN** the lining's colour shows between the legs, and never over a leg

#### Scenario: A grey shadow

- **WHEN** the palette has a white, a grey and a light brown, the brown nearer in light to a shaded white than the grey is
- **THEN** the white's darker colour is the grey

#### Scenario: A finer portrait

- **WHEN** the same figure falls from a portrait of 96 rows and from one of 128
- **THEN** both end in the same pose, the second drawn on a grid a third finer, and neither reaches the canvas's edge
