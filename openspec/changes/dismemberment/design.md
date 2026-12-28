## Context

`marks.overkills()` gives each kill's overkill (HP past the death line over max HP) and its harm; `falls.py` records how the dead fell;
the client's solver works the fall out. The prototype has all of the client's side: `patch.py.txt` (the solver's changes),
`wound.ts.txt` (what comes off, the raw ends), `main.ts.txt` (the blood), `check.ts.txt` (its check).

## Decisions

- **The engine chooses, once, at the death.** `lost` goes in `fell`, seeded by the fall's own seed, so a reload, an undo
  and a replay give the same body. It is recorded whatever the flags, which only hold it back from the client: turning them on later
  shows it. No rule and no AI decision reads it.
- **The chances** are the prototype's. One part from 1.0; from 2.5, 2 or 3 by a blade, 3 or 4 by a blunt blow. For one part by a
  blade the weights are: cut in half 1.5, head 2, each whole arm 1.5, each forearm 2, each whole leg 1, each lower leg 1.5
  (so half and head are about 1 in 10 and 1 in 8). Blunt has the limbs alone. From 2.5 a blade cuts in half 45% of the time, with at most one part more.
- **A clean cut goes through a limb once** (never a forearm and the same whole arm); a blunt blow may take one apart.
- **The throw is `min(2, max(1, over))`**, the user's rule. It scales the speed, not how high a piece hops. A standing body's limb
  ends at the median about 0.4 cells from its stump at 1.0, 0.9 at 1.5 and 1.8 at 2.0 and over (95%: 2.8). The body's own fall doesn't take it.
- **Pieces stop at `free-falls`' room**, which is why that one looks 3 cells far.
- **The half:** the trunk becomes two rigid halves at 0.3 of the way from the pelvis to the neck, above the top of every garment the
  roster has, so no garment is cut. The torso stays with the legs, which is the body; the upper half is the piece.
- **A garment hides a whole leg:** the skirt's net follows the thighs, so for a portrait with garments a whole leg becomes the lower
  leg of that side. Done in the client, the one that knows the portrait. *Instead of* cutting the net. Not tried in the prototype, which only has Hatsumi.
- **The raw ends** are painted as stains over the parts' own pictures, so they hold through the fall like the card's gore. Flesh, spurts and pools take the
  fighter's material and colour as the rest of the gore does; the bone stays the bone's colour, and only blood shows one.
- **The pools at rest are worked out, not remembered:** from the seed and the end pose, so a body opened again has the same ones.

## Risks / Trade-offs

- [How often real kills reach 1.0 isn't measured] → a task measures it over simulated fights before the thresholds are final.
- [Each piece is a picture redrawn while it falls] → the drawing stops at rest, as the body's does; a task looks at several at once.

## What changed in practice

- **How often it happens** (task 1.2; shipped sheets in one-on-one fights played by the AI, on the open arena, no weapons lying about;
  overkills of 1.0 / 2.5 and more among the kills by a hit). Fighter against fighter: 1 of 11 kills / none when the AI stops at an enemy who is
  down, its default; 0.3% / none of 389 when it fights on to the death. Fighter against creature: 51% / 27% of 91 kills, and 16% / 6% of 442 to
  the death. So it is the monsters' (and a few superhumans') doing; between people it is rare. No threshold was changed.
- **In a skirt:** the scenario said the garment falls "as it would without it" (the loss). It can't to the letter: a thigh with no lower leg
  under it swings otherwise, and the skirt with it. The scenario now says what holds: both thighs stay, the garment hangs whole, and the throw doesn't touch it.
  Any garment counts, an open coat too.
- **The body rests before its pieces.** They can land after it, so the body is held where it came to rest while they go on; otherwise a
  farther throw would have given it more time to settle, and moved it.
- **The distances** at rest from the stump (a whole arm off a standing body, median) are 0.40, 1.20 and 2.06 cells at 1.0, 1.5 and 2.0 (95%: 2.9): the
  arm goes farther than the average part the figures above were taken on.
- **The body gets the raw end's stains even when it had no soil**, so its picture goes through the soiled path: 1 to 3 ms more a frame and body than a
  soiled whole one (6.5 ms), the solver's share being nothing.
- **Bodies that lie over each other** have each their own hair of height now, or a body and another's leg would flicker. A body alone lies where it did.
- **Drops stop at a wall too**, not only the pools, and no blood is drawn over open air or past the map.
