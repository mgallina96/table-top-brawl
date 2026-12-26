## Context

A 3D card (`scene.ts`) holds a picture (`cards.ts`) and turns on the lying clock (`lying.ts`): standing at LEAN 20
degrees, or flat, rotated to the side the fighter fell to. The node's `lying` lists the fallen and the dead, a dead one
being in `lying` and not in `living`. It is held back while a motion plays (`HELD_LAYERS`), so a fall starts after the
blow. The side comes from `remember_sides()`, kept by the screen: a reload forgets it and everyone lies to the right.

The look was settled by a prototype, in `prototype/`: `ragdoll.html` (the approved falls, beside today's), `sim.js.txt`
(the solver and the redraw, commented), `parts.py.txt` (the cut; it runs on the older portrait prototype's modules, now
in the archived `fighter-portraits` change), `parts.png`, `sheet.png` and `sheet_down.png` (six falls each by time, from standing and from the ground). It is the reference for the
behaviour and the numbers, not code to move as it is.

## Goals / Non-Goals

**Goals:** the approved fall; the same body for the same death, wherever it is seen; no cost when nobody falls.

**Non-Goals:** knockdowns; bodies pushed, dragged or piled on each other; collisions with walls and furniture; parts
guessed for a fighter with no T-pose; ragdolls on the flat map.

## Decisions

- **Deaths only, from standing or from the ground.** A knocked down fighter gets up again, which a crumpled pose can't do
  cleanly, so they tip over whole. Most deaths come to someone already down (the user's point), so those have a fall of their
  own: the same solver, started from the tipped card's pose with the card flat. No gravity acts in its plane; the blow
  jolts the chest and hips, the limbs lag, and what held the pose lets go (`lying()` in the prototype). It rests in about 0.6 s.
- **The fight records the fall.** After a turn, where it writes the marks, the session keeps a status key `fell` for who
  lies: the `side` from when they went down (a body killed on the ground must start on the side it lies on, also after a
  reload), and on a death `force`, `stood` and `push` (two signs: on the floor a blow can come from any way), beside `died_at`, which
  `bury()` already keeps "for the map only". Being in the state, it survives a save, goes with an undo and comes out the
  same in a replay. Side: `remember_sides()`'s rule (away from the actor by column, else right), one function for both.
  Force: the share of their max HP the turn took from them: under 0.15 light, from 0.4 heavy. `stood`: not lying before
  the turn, by `is_lying()`'s rule. The rule lives in the engine, which can't import the presenters. *Not chosen:*
  working it out in the screen from the last change (lost on a reload, as the side is today).
- **The numbers of a fall come from few inputs:** the parts, the side, the force, the push and a seed, `crc32` of the fighter's id
  and the cell they died on. The client gets `falls`: `{fighter id: [side, force, seed, push]}`. Nothing of the pose is sent.
- **The solver is ours, small and fixed-step** (`sim.js.txt`): points at the joints with masses, bones of fixed length, a
  rigid torso, limits at each joint, a floor with friction, 240 steps a second, 14 rounds a step. It runs in the card's
  own plane while the card tips from its lean to flat (0.62 to 0.7 s, starting 0.1 s in), and gravity along the plane
  fades with the tip. Arms get 0.35 of the gravity and spread when the card lands, or the body looks propped up on
  them. It is at rest at about 1.1 s, and always by 2.2 s.
  - **Limits must keep momentum.** Turning only the outer part back at a limit pumped energy in and threw the body off
    the screen: correct all three points by their masses.
  - **No clock, no `Math.random`:** time comes in as an argument, randomness from the seed. Steps are counted, so a slow
    page ends in the same pose as a fast one.
- **The mosaic is drawn again each frame, never rotated.** Turning mosaic pixels tears them. The parts are kept at twice
  the detail (192 rows to the portrait's 96); each pixel of the card takes four samples through the parts' inverse
  turns, is drawn when at least two hit, and takes the commonest colour. About 1.5 ms a frame. This answers the note's
  open question; poses made by the importer were the other way, and would allow only a few fixed bodies.
- **Draw order:** legs, torso, arms, head; the arms in front, or a hand peeks out from under the waist. Where an arm
  crosses the body, the body's pixels beside it take a darker colour of the palette, or skin on skin is one shape.
- **The start:** the figure takes the portrait's pose by fixed angles (`START`), standing or turned a quarter; there is a small jump from the picture.
  Accepted by the user. The angles are Hatsumi's: `parts` keeps them as `stand`, from the hints, and none given means arms down.
- **The body on its cell:** the canvas is larger than a card (230 x 190 mosaic pixels at the card's scale: a body on the
  ground reaches 84 from its middle), and while the card tips the body slides so that its middle ends on the middle of its cell. One killed
  lying starts where its card lies and keeps the blow's shove, at most half a cell.
- **What a card does, a body does:** light, shade, fog, the side overlay's border, the click on its ink, levels
  and the tactical transition work on the picture as it is now.
- **The gore goes with the parts** (asked for by the user; the prototype has none). Painting the soil over each pose would
  make it slide across a moving body. `bloodied.ts`'s painter stains the starting pose once, as it stains the standing
  card; each stained pixel goes back through the inverse turns onto the part's pixel it covers, and from then on is that
  part's own colour, voted on with the others. So nothing jumps at the start, and a body opened again, solved from the
  same start, has the same stains. What the start hides (the torso behind an arm) stays clean.
- **At rest nothing runs.** The last picture stays on the card. A body first seen at rest (a reload, a pan, another level, a
  jump in a replay) is solved to its end at once and cached by its inputs.
- **The parts are cut by the importer.** A T-pose is regular: default outlines and joints as fractions of the figure's
  box (`POLY` and `J` in the prototype), which hints can replace. Clean-up as in `parts.py.txt`: the head keeps hair and
  face, bare arms keep skin, the torso is filled in where the hair covered it, each part is its largest piece. The colours are the
  portrait's palette and the face follows the same rule: **no eye, brow or mouth is drawn**.

## What changed in practice

- **The canvas is 290 x 210 mosaic pixels, not 230 x 190:** in about 3% of the heavy standing falls a hand was cut off.
- **A death with no blow** (`push` `[0, 0]`): the random throws of the limbs have their mean taken off. As in the
  prototype the body drifted up to 15 units, past the spec's tenth of a cell (6.9); now at most 6.8. Every other fall is
  the prototype's, number for number.
- **The stains aren't voted on:** the mosaic votes on the parts' own colours, then each canvas pixel takes the stain of
  the part's pixel under it. A stain is finer than the mosaic on a card too, and voting would have coarsened it. At the
  start under 0.5% of the stained pixels differ from the card's (two canvas pixels can cover one part's pixel).
- **The arms' shadow** takes the palette's nearest colour to a darkened one, by one rule for every palette; the prototype
  had a table for Hatsumi's.
- **The torso** is also filled at the hair's edge: the blended pixels there left a dark smear on the chest.
- **`force` is always heavy for a death from standing** (they lost over half their max HP at once).
- **A replay's jump** from a turn where the fighter lives to one where they are dead plays the fall, as today's cards
  tip over; opened on a later turn, the body is at rest.

## Risks / Trade-offs

- [A skirt or a long coat] -> not handled: cut as legs it splits down the middle when they part, and what it hides of the legs is
  missing. Such a fighter gets no T-pose for now and tips over as today; the manual says so. The way to do it later is one more, optional
  piece drawn over the legs, its top following the hips and its hem both legs, bent as a small mesh rather than turned
  whole, and the thighs filled in under it. The file can take that piece without breaking the ones made before. It needs
  a render of a fighter in a skirt to be tuned on.
- [Tuned on one fighter] -> the fractions and `stand` can be given as hints; `--preview` shows the parts and some falls.
- [An arm across the chest looks a little crowded in some falls] -> accepted; seen in the prototype.
- [The body reaches over the next cells] -> so does today's lying card (1.45 cells long).
- [Older saves have no `fell`] -> those bodies lie as today.
- [About 10 kB more a portrait on the wire] -> sent once a portrait and kept by the tree's patches.
