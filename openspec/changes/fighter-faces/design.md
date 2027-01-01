## Context

`roster_cards()` makes a `FighterCard` per fighter, for the fight screen and the replay viewer; `cards_json()` sends them; `FighterBar.svelte`
draws them. The bar is `BAR_ROWS` (5) rows with its border: at 16 px a row is 19.7 px, so 59 px are left inside. A portrait file is palette
and digit rows, checked by `portraits.py`; the map's node carries it whole (`Portrait.wire()`).

Two status keys already say how a fighter was hurt. `soil` is HP by look (`blood`, `burnt`, `acid`, `poison`), and healing takes it off.
`rips` is the list of hits, oldest first, each with its damage type and HP; a heal doesn't touch it, a night's rest clears it.

The look was settled on mock-ups, in `prototype/`: `styles.png` (A was taken), `parts.png` (each face, its parts, its closed eyes), `wounds.png` and
`wounds-more.png`, `looks.png` (fire, acid, poison), `dead.png`, `bar.png`. Its scripts are the recipe to port, not code to ship: their paths are a scratch
folder's. `parts.py.txt` is the importer's side, `gore.py.txt` the client's. A first round was rejected: it laid the wounds over the whole figure as if
it were one flat surface, and its closed eyes were a line on a patch.

## Goals / Non-Goals

**Goals:** a hurt fighter is known at a glance and the weapon can be read off the face; the same fighter's wounds stay where they are from
one turn to the next; faces look like the cards on the map.

**Non-Goals:** wounds only where a hit landed (most hits land on the body: the face stands for the whole fighter); a beheaded card;
expressions; faces on the map, in the editor or in the start menu.

## Decisions

1. **56 x 56, one to one.** It is what fits in the bar's three inner rows. 64 needs a sixth row, taken from the map; 48 shown at 56 would
   have uneven pixels. The size is in CSS pixels, drawn with `image-rendering: pixelated`.
2. **Flat tones, not a small photograph.** The first mock averaged the render down to 40 colours and read as low resolution. Instead: each
   pixel the median of its area (never the mean), local contrast raised, at most 24 colours, shared out by part (skin, open eyes, hair and cloth each have their own), a vote with the neighbours so that
   no pixel is alone, and a black rim, drawn by the client and not stored. Grouted tiles were tried and turned to mud at this size.
3. **The lens fringe is undone, not painted over.** The renders have red and blue shifted by a pixel or two against green. Aligning the two
   channels to green on the crop (the shift whose edges match best) removed it; the cut's edge is then taken a few pixels in. A blue still left
   where hair meets skin takes its own part's colour, its light kept, and less colour the darker it is (or a dark lock turns maroon).
4. **Five points and an outline, by hand.** The eyes, the nose, the mouth and the chin, and the face's outline, in the hints' `close_up`. The outline is the one the
   T-pose's hints have already. The points frame the crop (the eyes at 47% of the height, the side 2.15 times the eyes to the chin) and place the wounds. `glasses` says
   there are dark frames. No face detector. `prototype/points.json` has all of it for the twelve.
5. **The file says what each pixel is.** `face` is `{palette, rows, parts, closed, points}`. `parts` is a second grid: skin, neck, hair, eye, lip, glasses, cloth. The
   importer works it out at the render's full size, where it is easy: inside the outline or beside it and nearer the skin's colours than the hair's is face; skin
   under the jaw is neck. The client couldn't tell a fringe from a forehead in 56 pixels.
   `closed` holds only the pixels that change when the eyes shut. They are modelled on the full-size render, then reduced with the same palette: a ball under the skin
   (lit in the middle, darker to the edge), the crease over it, a lash line that hangs, soft inside and firm at the outer corner, a shade under it. Drawn at 56 pixels
   they were flat. Each lid takes the slant and the width of its own open eye (off its dark pixels; one the hair hides mirrors the other) and its colour from the skin round it: one tone
   for all made them bright patches on pale faces.
6. **Wounds are derived, not saved.** `soil.blood` says how much, `rips` of what kind. Healing leaves `rips` alone, so the blood is given to
   the newest hits first and what it doesn't reach has healed; what no hit explains (bleeding) is shared among the kinds in proportion; blood
   with no hit at all (an older save) is blunt. At the cap of `soil.blood` (max HP) the walk would drop old cuts under a last great blow, so there
   every hit counts. An own status key was considered: it would need writing, cleaning, carrying and migrating for the same picture.
7. **The server sends shares, the client paints.** A card has `face` (the portrait's name) and `wounds` (`{look: share}`: `blunt`, `slashing`,
   `piercing`, `burnt`, `acid`, `poison`, rounded to 0.05 as the soil's are); the bar has `faces` by name, once each, as the map has
   `portraits`. With the gore flag off `wounds` is left out. `stain_look()`'s material and colour go along, so a fighter with their own blood colour
   bleeds it.
8. **Every effect asks which part it is on.** An ink is laid with the pixel's light *relative to its own part's* median, so the nose, the lids and the lips show through
   char and bruises alike, and is scaled by the skin's depth, or a bruise glows on dark skin. Blood is a walk, a pixel a row: pushed out of the eyes' ellipses and off
   the nose, drawn in a little toward the chin; at the jaw it gathers, skips the shadow and goes on thinner and darker; it stops under hair and frames, and soaks cloth.
   In hair it follows the columns of the locks, with hard edges: a soft stain there read as a red lamp.
9. **Each wound has a threshold, a growth and a generator of its own.** They start at a share and are full about 0.35 later, as in `gore.py.txt`. Each wound, and each run
   from it, seeds its own generator with the fighter's id and its own name, and a run's length only says where it stops: with one generator for all, every run moved as
   the share grew. A cut's drips have their places on the whole cut and start once it has opened that far. `grow.py.txt` checks it: 912 steps of 0.05 over the twelve
   faces, no pixel lost. The worse wounds, and the acid, go to the side whose eye the hair leaves free.
10. **Painted once.** A 56 x 56 canvas a card, painted again only when its key changes (face, id, wounds, material, dead).

## Risks / Trade-offs

- [A wide bar in a crowded fight] Few fighters have portraits, and the bar scrolls already; the actor is kept in view.
- [A kind's share can shrink when HP are healed and lost again] The newest hits are shown first, which is what is expected.
- [Dark skin hides blood] Kept as the render has it: the user saw it and likes it. The wounds' lightest ink is the brightest red.
- [The parts are wrong on a new face] The preview shows them in flat colours beside the face; the outline is what to correct.
- [`image_sets/` isn't in the repo] The faces are made once, on the machine that has it, and committed in the portraits.

## What changed in practice

- **No names in the importer.** What the prototype did for one fighter became a rule on the picture's own colours, or a hint:
  - hair so like the skin that only the outline tells them apart (Aria): the outline is trusted when the face's own tones are near the hair's;
  - a pale collar (Hatsumi), a red one (Julia): light and far less red than the skin, or redder than it, under the chin; a blue one too, from the drawn test picture, which none of the twelve has;
  - glasses (Daisy, Julia): `close_up`'s hint `glasses`, then the dark pixels round the eyes;
  - Marie-Claire's taller eyes: dropped, every eye is as tall for its width; hers come out a little smaller than in the mock;
  - added: a tone outside the outline that is the skin's in shade isn't hair (Zoya's neck), and what is between the face and the neck is the neck.
- **k-means keeps the best of 12 tries.** With one, the tones depended on the draw, and small changes before it moved them. Some tones differ a little from the mock's (Britney's and Aria's lips redder, Britney's
  collar whiter).
- **The channels are aligned on the edges' slopes, moved**, not on the picture moved and its edges found again: the same numbers, several times faster.
- **Wounds at the soil's cap.** Every hit counts there, each look up to the max HP; blood that no hit explains is shared there too.
- **Inks from the blood's own.** The mock had red only. Every blood ink is now worked out from the fighter's (`bloodOf()`), so blue blood has a blue rim to its cuts.
- **The wounds' small irregularities and their side aren't the mock's**: they come from the client's generator and the fighter's id, so a fighter may be hit on the other cheek than in the pictures.
- **Burnt hair leaves no tuft in the air**: what is no longer joined to the head goes too.
- **A card is 60 pixels wider with a face** (56, and a gap of 4), and the dead's content is dimmed but not their face, which is drawn grey already. The down's is dimmed whole.

After the merge, three things of the look were changed:

- **The fringe is measured on the features** (the eyes to the mouth), not on the head and all round it: on a face it is up to twice as wide (3 pixels against 1.5 on Hatsumi), and what was left put
  orange over her dark eyes and blue in them (they are brown), and a red pixel over each of Irina's.
  That is a little too far for the hair, whose dark locks came out navy: none of them is bluer than its usual tone.
- **The lips have three tones of their own**, the skin and the neck eight: with the fringe gone, a shared red fell under the nose, as if it bled.
- **Blood in the hair opens at the parting** (or the top of the hairline) and takes the shortest way along locks of one light, not an ellipse beside the face's middle; a run goes down the brow from
  there. A pixel's way never changes, so more blood only adds to it.
