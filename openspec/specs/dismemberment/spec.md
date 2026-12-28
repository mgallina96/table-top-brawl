# dismemberment Specification

## Purpose
What a kill far past death takes off a body in the 3D view: how it is chosen, recorded and sent, how the parts fly, and
how they look and bleed.
## Requirements
### Requirement: What a kill takes off

The session SHALL keep in the `fell` of a fighter killed by a hit with an overkill (`marks.overkills()`) of 1.0 or more, by
slashing or blunt harm, `lost`: `harm`, `over` (the overkill) and `parts`, the parts that came off, chosen by the fall's
seed alone. Under 1.0, by any other harm or with no overkill there SHALL be no `lost`.
- **How many:** one under 2.5; from 2.5, two or three by slashing, three or four by blunt harm.
- **Slashing:** a head, an arm or a leg whole, a forearm, a lower leg, or `half`, the body cut in two at the waist; never two
  parts of the same limb. From 2.5 it SHALL be `half`, with at most one part more, in 45% of the seeds, and otherwise no `half`.
- **Blunt:** the same limbs, never the head nor `half`; a limb may come off in two pieces.

No rule and no AI decision SHALL read it. It SHALL not depend on the gore flags, SHALL be saved, undone and replayed with the
rest of `fell`, and later blows on the body in other turns SHALL not change it.

#### Scenario: Under the line

- **WHEN** kills by slashing have an overkill of 0.99 and of 1.0
- **THEN** the first's `fell` has no `lost`, and the second's has one with one part

#### Scenario: By harm

- **WHEN** kills with an overkill of 3 by blunt, piercing and fire harm are recorded with a hundred seeds each
- **THEN** every blunt one has three or four parts, never the head or `half`, and the others have no `lost`

#### Scenario: Cut in half

- **WHEN** a thousand seeds are asked for a slashing kill of 1.0, and a thousand for one of 2.5
- **THEN** 5% to 15% of the first are `half` alone, and 40% to 50% of the second have `half`, with at most one part more

#### Scenario: A limb once

- **WHEN** a thousand seeds are asked for a slashing kill of 2.5
- **THEN** none has a forearm and the whole arm of its side, nor a lower leg and the whole leg of its side

#### Scenario: Bled out

- **WHEN** a fighter dies of bleeding
- **THEN** their `fell` has no `lost`

#### Scenario: Replayed

- **WHEN** a fight with such a death is replayed from its commands, or saved and opened again
- **THEN** its `lost` is the same

### Requirement: What came off is sent

The map node SHALL carry `lost`: `[harm, over, parts]` by fighter id, for each body in `falls` whose `fell` has one, only
while `gore` and `gore_overkill` are both true; it SHALL be held back while a motion plays, as `falls` is.

#### Scenario: The flags

- **WHEN** a map with such a body is sent with both flags on, with `gore` alone and with `gore_overkill` alone
- **THEN** only the first has it in `lost`

#### Scenario: Flags off

- **WHEN** the 3D view draws that body with either flag off
- **THEN** it is the whole body, in the pose it has without `lost`

### Requirement: The parts fly

A part in `lost` SHALL come off at its joint when the fall starts, with all that hangs from it, and SHALL be thrown along
the blow as one piece, its speed in proportion to the throw: the overkill held between 1.0 and 2.0. The body's own fall SHALL not depend on
the throw. Both SHALL be worked out by the client from the fall's inputs and `lost` alone, the same whatever the frames drawn, and SHALL be at
rest by 2.2 s, held together and stopped by the room as the body is.
- **`half`:** the body is cut at the waist into two halves; the lower stays the body, and the upper, its head and arms still
  moving, is the piece.
- **Garments:** for a portrait with garments a whole leg SHALL come off as the lower leg of its side.

#### Scenario: Thrown by the overkill

- **WHEN** the same kill throws an arm with an overkill of 1.0, 1.5, 2.0 and 4.0, with a hundred seeds each
- **THEN** the median distance from the stump at rest grows from the first to the third, and the fourth's pieces end exactly
  where the third's do

#### Scenario: Held together

- **WHEN** falls from standing and from lying along each of the eight ways, with each part and with `half`, with twenty
  seeds and throws of 1 and 2, with all the room and with none ahead, are followed to their end
- **THEN** every bone keeps its length within 5%, no piece ends past a solid cell's side by more than a twentieth of a cell, and all
  are at rest by 2.2 s

#### Scenario: The same twice

- **WHEN** one of them is worked out in steps of 16 ms and again in one of 3 s
- **THEN** the body and every piece end in exactly the same place

#### Scenario: In a skirt

- **WHEN** a fighter in a closed garment loses the left whole leg
- **THEN** the left lower leg comes off, both thighs stay, the garment hangs on them whole, and it falls the same whatever the throw

### Requirement: The raw ends

Each side of a cut SHALL show its flesh, and for blood its bone: a clean, slightly slanted edge by slashing, a ragged one with the
bone sticking out by blunt harm. They SHALL stay on their place of the part through the fall, over the card's own gore, in the
fighter's material and colour. A piece SHALL lie as a card of its own, with the body's light, shade, fog, levels and border, and a click on it SHALL be a click on the body's cell.

#### Scenario: Both sides

- **WHEN** a forearm is cut off by slashing
- **THEN** the arm's end and the forearm's both have flesh and bone, the forearm is drawn on its piece and not on the body

#### Scenario: Another material

- **WHEN** the one killed bleeds oil of the colour #1a4fd0
- **THEN** the raw ends and the pools have the oil's colour, with no blood's reds and no bone

#### Scenario: A click on a piece

- **WHEN** the mouse clicks a leg that lies two cells from the body
- **THEN** the cell sent is the body's

### Requirement: The parts bleed

While a part flies its stump SHALL spurt, less with each beat, and the piece SHALL trail drops; then a pool SHALL spread under the
stump and under the piece, bigger for a half, until 3 s after the blow. The pools and drops SHALL stay on the floor with the body, under the
bodies, and SHALL be the same for a body the client draws at rest at once. They SHALL add no ground mark to the fight.

#### Scenario: Opened again

- **WHEN** the page is loaded again after a death with a part lost
- **THEN** the body, the piece and the pools are drawn at once where they were, with no fall and no spurt

#### Scenario: No mark

- **WHEN** such a kill is played with the flags on and off
- **THEN** the fight's marks are the same

