## Context

`drag.ts` has no idea of a back: `turn()` pushes the trunk's front toward the camera (up, once it lies), and `limits()` holds it within 78 degrees of it (35 lying). `seen()` turns each part's picture toward the
camera, and `looks` remembers where each one looked. `dragpicture.ts` paints the pieces in one fixed order, with no depth.

The prototype is the real `drag.ts` with the changes below. `rag.ts.txt` is that solver, `pic.ts.txt` the drawing, `sim.tpl.txt` and `hold.tpl.txt` the checks, `layers.py.txt` and `spec.py.txt` the import. The page also has the tears and the shoes of
`torn-clothes`; ignore them here.

Its first version simply let a body turn freely. The user rejected it: edge on it looked awkward, it seemed to flip direction as it turned, and it spun in a still hand. Measured on 40 holds with the cursor still:

| | free turning | as specified here |
|---|---|---|
| changes of side | 19 | 0 |
| longest time nearly edge on, of 3.3 s | 3.3 s | 0 s |
| most a body turned by itself | 382 degrees | 34 degrees |

The numbers, approved by the user by eye (don't tune them without looking):

| what | value |
|---|---|
| a side is held within | 32 degrees of square to the camera (lying: of up or down) |
| the trunk's length, off the floor | within 57 degrees of square to the camera |
| a turn's speed | 7 radians a second at its ends, 22 edge on: about 0.25 s |
| a turn held back by something | goes on for up to 0.35 s more |
| the picture's own turn | at most 21.6 degrees off square (cosine 0.93), but for the turn itself |
| damping of the spin in the hand | 7 a second (2.5 with no back) |
| a drag along the floor rolls it | the hand at 1.5 cells a second or more, 30 degrees off its side for 0.2 s; not again for 1.2 s |

## Goals / Non-Goals

**Goals:** a body that is rolled over and shows its back; no side view held; the drag as it is for every portrait without a back.

**Non-Goals:** a modelled body with thickness; faces turned to the side; a fall that ends face down; the back on the living's cards, on the tactical view or on the flat map.

## Decisions

- **The back is in the front's coordinates.** The picture from behind is mirrored, then each piece is moved the few pixels that fit it best to its front (up to 7 of the parts' pixels). One set of joints, one set of garment nets, one place for a stain on both sides. *Instead of*
  a second set of parts with joints of its own: the two would have to agree at every joint.
- **The body has one side, a state.** `side` is 1 or -1 for the whole body; the solver holds the trunk to it with the push and the limit that held the front. *Instead of* showing whichever side faces the camera: that is the version with
  19 changes of side.
- **Turning over is one movement, and the only way to the other side.** The body is moved, not pushed: each step turns every point, its speed and the garments' points about the line it hangs along (or its own length, lying) by a set angle. No limb flies out, and
  it takes the same time whatever the hand does. *Instead of* a torque: it depends on the pose, overshoots, and stops edge on against a wall.
- **Fastest where it is edge on.** The picture follows the true turn all the way, so it narrows and widens in one direction. *Instead of* stopping it at 53 degrees and swapping it for its mirror image: that is what looked like a change of direction.
- **Limbs show the trunk's side.** A forearm that showed its back on a body lying face up read as a mistake.
- **Never end on.** Held by the middle, a trunk swung until it pointed at the camera, and past that point its front is its back with nothing having turned. It is kept off that line instead.
- **Off the floor only the key turns it** (the user's call). On the floor a pull across the body rolls it, as it would.
- **`f` only while a body is held.** `f` opens the Fighters panel, and still does in the grab mode with an empty hand. *Instead of* another letter: the user tried and kept `f`, and it is one key for a hand that is busy with the mouse.
- **From behind, the order is turned round where it matters.** The arms go behind the trunk unless they are clearly nearer (with some slack, so they don't flicker), the head comes after the trunk, then the hair. A coat's lining, `behind` the legs from the front, is its outside from the back, and goes over them.
- **The hair is a piece of its own.** It hangs from the head onto the back and bends between them, like the torso at the waist. Cut into the torso it broke at the neck. A head that came off takes it along.
- **No change of a colour's count.** The back uses the portrait's 32 colours, chosen from both pictures when both are given.
- **The back's stains are painted as the front's are,** by the card's painter on the figure standing with its back to you, with the same amounts and a seed of its own.
- **`backed` off is today's code.** The prototype gives the same places to the last bit with it off; the pinned tests of `drag*.test.ts` keep asking for it.

## What changed in practice

- **The side only changes in a turn.** The prototype also switched it when the trunk had swung past end on by itself. That was a second way to the other side, which the spec rules out: it is gone, and no hold, swing or drag needed it.
- **A turn isn't over until its picture has passed edge on.** The picture is a little behind the body, and some turns on the floor ended before it had: the body was over and still showed the side it came from.
- **The hand is raised with a body that turns on the floor.** Left low it pressed the trunk down, and about 34 turns of 120 did nothing. Now none of 360 fails.
- **Only a hand that is down on the floor rolls a body.** Lowered with the mouse still, the hand goes north or south as it sinks, because the mouse's point on a lower plane is elsewhere; that counted as a hard pull, and in the browser a body turned over in the air came down on its other side half of the times. Now the body must lie and the hand be at the floor (or what it is over): 0 of 160.
- **The back is a `Cut` of its own** (`Cut.back`), with its own pieces, order and stains, not a second ink in each piece: everything that draws, soils and cuts works on it unchanged. Its stains are seeded by the fighter's id and "behind"; its cuts are the front's (`Slash`), so a stump keeps its shape when it is turned over.
- **From behind a garment that hangs before the legs is over them too**, not only one `behind` them: what the picture shows inside a coat's front panel is the coat's back.
- **The hair is told from the shirt by its colours**: a colour inside the outline is hair when it is nearer to one of the head's than to one of the torso's beside the outline. The prototype took what was dark, which finds nothing of a blonde's.
- **A collar on the back's `head` piece goes to the torso**, as on the front.
- **The palette is chosen from all three pictures** (the portrait's and both T-poses') when there is a back, else from the first alone, as before: a portrait with no back comes out byte for byte the same.
- **`f` held down turns a body once**: the keyboard's repeats of it are swallowed.
- **A trunk held at its very balance point, or at its waist, isn't still at once.** The body lies across the hand and swings slowly round like a needle, its side always the same and its picture never narrow: up to 130 degrees over the 3 s after the settling, or some 20 a second at the waist. Held anywhere else it is under 45 (25 and 34 on the two fighters, in the room of the table). A body with no back does it less, up to 76 degrees. The prototype does it too, and the numbers are the approved ones, so it was left as it is, for the user to look at: the test of "A still hand" takes the trunk by the chest.

Looked at in Chromium, with both fighters' portraits imported at 32 colours: held up and still, turned over in the air, lowered face down, soaked in blood, without a head, without a leg, and a fighter with no back. Beside walls and on tables turns were measured on the solver alone (240 turns, none missed, no point left inside anything at rest). A display frame of a held body costs 1.8 to 2.3 ms (eight steps of the solver 0.6 to 0.7, the picture 1.3 to 1.6), 0.1 to 0.2 more than with no back.

## Risks / Trade-offs

- [A turn goes on through an arm that lies under the body] → the body is raised as it rolls, and what it meets eases it out as `sunk()` does for a body that starts inside something.
- [Pictures from behind that don't match the front] → the importer measures how well each piece covers its front and refuses one under half. Daisy's and Marie-Claire's cover 0.86 to 0.99.
- [32 colours for two pictures] → the prototype used 72, for all the clothes at once. Look at both fighters at 32 before anything else; the back mostly repeats the front's colours.
- [New pictures replace approved portraits] → the new renders differ a little from the ones used so far, Daisy's most. The user sees a preview of each before it is written.
- [Bigger portraits on the wire] → the parts are most of a file and a back doubles them: up to three quarters more for that portrait; sent once, as today.
- [The smears read the solver's points] → they need no change, but look at a trail while a bloody body rolls over.
