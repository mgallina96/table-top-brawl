## Context

Shipped by `fighter-portraits` and `map-3d-ragdoll` (both archived 2026-12-26): a 96-row portrait of 16 colours, a hex digit
a pixel; ten rigid parts at twice the detail; `ragdoll.ts` solves a fall, `bodies.ts` draws the mosaic again for each pose and
carries the gore on the parts.

The look was settled by a prototype, in `prototype/`, the reference for behaviour and numbers, not code to move as it is:
- `garments.html`: the approved falls of all three fighters, at 128 rows and 32 colours.
- `sim.js.txt`: the solver with the garments (`wear()`, `hang()`, `flap()`) and the redraw (`mosaic()`).
- `look.py.txt`: the portraits' colours (`calm()`, `tones()`, the palette's face share) and the places on the pictures (`F`).
- `cut.py.txt`: the parts, the thighs and the garments (`G`: joints, outlines, garments, `start` = `stand`).
- `wide.py.txt`: how it patched the shipped importer to 32 colours and more rows, with the face's blur.
- `check.cjs.txt`, `conn.cjs.txt`: its measurements. `parts.png`, `sizes.png`: the pieces, and 96, 128 and 192 rows side by side.

The places in `F` and `G` are pixels of copies of the pictures scaled to 1400 px on the longer side; as fractions of the figure's
box (`frac()` in `look.py.txt`; `box` in `G`) they are the hints.

## Goals / Non-Goals

**Goals:** the approved look; the same body for the same death; falls of the portraits already made unchanged, number for number.

**Non-Goals:** a cloth simulation (no self-collision, no tearing); garments that move on a standing card.

## Decisions

- **128 rows, 32 colours.** The user compared 16 and 32 colours (little gain, no cost) and 96, 128 and 192 rows. 192 stops being a
  mosaic, starts to show eyes and a mouth, and takes 10 ms a frame to 128's 5 and 96's 3.
- **One digit a pixel, still:** `0`-`9` then `a`-`v`. A hex file reads the same, so nothing is migrated. *Not chosen:* two digits,
  twice the size for colours nobody asked for.
- **Sizes come from the portrait's `height`,** as they do already (`Cut.size`): the fall runs in 96ths of the figure whatever the rows. The canvas
  stays 290 x 210 at 96 rows and grows with them (387 x 280). `votes` in `drawn()` holds 16 colours today: 32.
  The rim and the border keep their widths in the picture's pixels, so on a finer portrait they are a quarter thinner.
  The gore painter works on a card's canvas, now 256 px plus the rim: check that its stains cover the same share as at 192.
- **`MAX_PART` goes to 384:** at 256 rows, a T-pose may be wider than tall.
- **A garment is a bent picture:** `{x, y, rows, follow, behind?, closed?}`. A 6 x 6 net over the picture; each net point hangs from the torso at the
  top and, further down, from the thighs (`follow`: `left`, `right`, or `both` shared by how far to each side it is). A damped spring pulls each to its place, softer
  toward the hem, so the hem lags and swings. The top row is fixed to the body. Every fold comes from the
  fall's seed through a generator of its own, so the body's own chances, and every fall without garments, stay as they are.
- **A skirt is `closed`:** the knees stay within the hem's width (one more limit in `round()`, by the masses, as the others); it keeps
  its width when the legs cross, and always spans both thighs with 8 units to spare. Coat panels are not: they part and show the
  legs, with the lining (`behind`) drawn before the legs.
- **Covered thighs aren't drawn under a closed garment.** The top 60% of an upper leg is left out of the mosaic. In the prototype a few
  pixels of thigh showed beside the skirt for a moment (38 at worst); left out, there are none, and in 1120 frames no leg came
  loose from the body.
- **Draw order:** garments `behind`, legs, torso, the other garments, arms, head. A garment's edge shades the leg beside it,
  as an arm shades the body.
- **The thighs are made up** from the leg's own rows just under the hem, laid up to the hip, mirrored back and forth so no
  seam shows, between the thigh's edges. It needs `hem` in the hints: where the cloth ends on the legs.
- **The lining is one colour:** nothing in a T-pose shows it whole. The hint `fill` is a box it is read from, darker along the hem.
- **Limits hold the pose they start in.** Marie-Claire's hand is at her chin: the elbow is bent 150 degrees, past the limit of 130. A limit is widened to
  `stand`'s angle and 5 degrees more when the angle is past it, else the first step throws the arm open.
- **Skin by outline, when given.** The importer finds skin by colour and marks *pale cloth* with outlines. A tan coat is skin's
  colour all over, so the opposite hint, `skin`, says where skin is and everything else keeps its own colours; `face_outline` replaces the
  face found by colour. Hints without them work as today, Hatsumi's too.
- **Tints evened among like colours, not like lightnesses:** by lightness alone, Julia's red jumper mixed with her coat into brown. Only with `skin` given, or Hatsumi's
  approved look moves.
- **The face keeps its colours:** 5/16 of the palette is kept for the face, or a coat and hair in many browns leave it two tones. No pixel outside the
  face and the skin outlines takes one. **No eye, brow or mouth is drawn; the render's own light and shade stays, softly**: the user turned
  down both painted features ("it looks like a smile") and flat faces. The blur on both faces is that of
  `wide.py.txt` (0.35) at 128 rows. Glasses only read as a shade: `tones()` in `look.py.txt` lifts what they darken.
- **Shadows keep their tint:** with 32 colours the nearest darker colour to a white was a hair's highlight. `darkerOf()` weighs
  tint much more than light when it picks (the prototype's: eight times a channel, in OKLab). At 16 colours Hatsumi's old table must not change for the worse: look.
- **Gore on garments:** as on the parts, the starting pose is stained once and each stained pixel is carried onto the garment's pixel under it. A garment
  has no inverse turn, so the redraw notes the piece's pixel under each sample as it draws, and the stains are read from that.
  What the garment hides at the start (the thighs, the lining) stays clean.

## What changed in practice

- **Where the hair ends** is the T-pose's `head` outline, not a hint of its own: with `skin` given, the head is the face and what has the
  hair's colours inside that outline.
- **A dim face is lifted by at most 0.2 in lightness:** the prototype's lift had no limit.
- **Near-white cloth is judged by the lightness round a pixel,** not its own: by its own, the shaded folds of a white sleeve kept their tint.
- **The shin above the hem is made up too,** not only the thigh: a skirt past the knee left bits of itself on top of the lower leg.
- **How much of a thigh is left out follows the garment's length:** 60% at most, less under a short one (two thirds of what it covers).
  The preview keeps the plain 60%. The preview draws garments hung from the body with no swing; in the widest pose their edges are ragged there, not in the game.
- **Gore through a triangle's inverse,** not a pixel noted while drawing: each triangle of the net is an affine map, so the parts' own way works.
- **Garments count in the body's middle** (what the canvas is centred on), but not in how it lands, or a skirt would move where the body rests.
- **The browser test** is `test_a_ragdoll_in_chromium`: the one killed lying now wears a skirt; no page load was added.

## Risks / Trade-offs

- [White on white: Marie-Claire's arm across her dress is hard to see] -> the shadow beside it is all there is; accepted.
- [Her hand blends into her chin, with a few dark specks at the hand's edge] -> clean the specks through the hints; if it still reads badly, leave it and say so.
- [Pink pixels on her sleeves in some falls: a warm tint in the picture] -> the rule on skin's colours, and low tints on near-white cloth dropped.
- [A small jump when the portrait becomes the moving figure] -> accepted before.
- [A frame takes 5 ms, not 3] -> only while someone falls; at rest nothing runs. No test on time.
- [Tuned on two garments] -> the hints are per fighter; `--preview` shows the pieces and some falls.
