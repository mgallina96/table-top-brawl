## Context

A death is worked out by `ragdoll.ts`: a two-dimensional solver in the card's plane, ending at rest by 2.2 s, drawn by
`bodies.ts` on a card that lies flat. A dragged body needs three dimensions: it hangs, swings toward the viewer and lies over things of
different heights. The page's prototype has its own solver (`prototype/sim.ts.txt`), its own drawing (`draw.ts.txt`) and its checks
(`check.ts.txt`, `seen.ts.txt`). `prototype/drags.json` is the user's own drags, the ones that showed the twitching.

The approved numbers, in the fall's units (96 to a figure, `CELL` to a cell) and seconds:

| speed | brake | haul | strength | grip | gravity | stiff | air | face | hoist | carry | lean | toss |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 10 | 1100 | 1400 | 9000 | 1500 | 1300 | 10 | 2 | 20 | 3.2 | 2 | 15 | 9 |

## Goals / Non-Goals

**Goals:** the prototype's feel, in the game, on any fight's map; deaths that look exactly as before until a body is taken.

**Non-Goals:** a drag the server or another tab knows of; a replayable drag; bodies that push one another or the living.

## Decisions

- **A second solver, not a bigger first one.** `ragdoll.ts` must keep giving every old death the same pose; `drag.ts` takes its
  points once the fall is over. *Instead of* one solver in 3D for both: every body on every saved fight would move.
- **Taken, a body starts from the pose it shows.** The fall's points at rest go to the floor's plane at the card's place. Nothing
  is put right at once: a limit the pose is past is widened to hold it, and a part that reaches into a solid cell is eased out.
- **The hand has weight, not the body a spring.** The hand follows the mouse no faster than it can still stop, so the part held never
  passes the cursor; the body hangs from it exactly. A spring between them overshot and came back.
- **Limits are cones, and what a limb faces is remembered.** Angles worked out afresh each step have a pose where they turn over (a
  leg straight up), and the limb was kicked there at every step. The same goes for the picture: the way a part's picture looks is kept and
  turns at a limited pace, and a garment's sides follow the hips, not the legs. This was the twitching the user reported twice.
- **A joint past its limit is eased back, 150 degrees a second,** as put right at once it was flung.
- **The turn toward the camera acts on the trunk alone.** A portrait has only a front, so a body is turned to show it, gently; on
  the limbs too it stirred a hanging leg for ever.
- **The trunk has a thickness** (two points in front of it) and bends at the waist. With all its points in one plane nothing kept it
  from folding like card.
- **What stands is what `solids` says,** not what is drawn: a wall cut low still stops a body. A cell at least `CUT_FROM` (0.8) tall is
  a wall with no top; a lower one is a box to lie on. Open air, stairs and the map's edge are walls too: `falls.py` treats
  open air so already, and a body carried to another level is a feature of its own.
- **The mode is the page's,** beside `view3d` in `screen.ts`, answered with no server. It is not a setting: a fight never opens with it on.
- **The places live outside the scene** (in `Map.svelte`), by fighter and by fall entry, as the scene goes with each switch to the
  tactical view. A new or a missing `falls` entry (an undo, another death) drops the place.
- **Drawn as the prototype does,** on the same mosaic, palette and rim, over a net bent to what the body lies on. A body never taken keeps
  `bodies.ts`'s picture. Soil stays on the parts, as `bodies.ts` keeps it.
- **Pools and drops stay where the fall left them.** They are the floor's.
- **Pieces are the same solver with fewer points.** A limb is its bones; `half` is the chest, the arms and the head without the hips. The
  prototype never tried pieces nor bodies missing a part: look at them before calling it done.

## Risks / Trade-offs

- [The solver costs 0.3 to 0.6 ms a step, 480 steps a second, for each body that moves] → only bodies being dragged or falling are
  stepped, one sleeps within 4 s of being let go, and a late frame slows the drag instead of catching up. If it is still
  slow on a big map, cut the arrays the vectors make first; don't lower the steps, the feel changes.
- [A dragged body isn't where the fight says it is] → the hover, the click outside the mode and the tactical view all still say its own cell.
- [A coat's corner stretches to a point when the legs are wide apart] → seen in the prototype and accepted.
- [Shaken hard, hands and feet whip about] → seen and accepted; raising `air` calms it.
- [A corner of a tall cell can be brushed by a garment] → the garment's points are held out of solids, its triangles aren't.

## What changed in practice

- **The mouse is held inside the map**, 1.1 cells in from an edge where a wall stands and 0.1 where none does: the prototype's room had walls all round.
- **A change of the level shown lets the body go**: it would leave the view in the hand.
- **The mode stays on while another panel has all the room**, as the scenario "Esc leaves it first" asks; hiding the map with `q`, or a page too small for it, turns it off.
- **A body held when the view goes tactical** is let go in the air and stops there: it falls the rest of the way once the 3D view is back, since nothing steps without a scene.
- **Drawing the prototype didn't have:** the side overlay's border, the soil, the raw ends and the pieces. A piece's shadow is smaller by its weight.
- **A body on a raised floor starts at that height**, not at the level's.
- **The tests run fewer seeds** (one to five a part, never fewer parts), and the recorded drags have a file of their own; `DRAG_FULL=1` runs the prototype's all. The recorded drags jump in 0.2 to 1.6% of their pictures.
