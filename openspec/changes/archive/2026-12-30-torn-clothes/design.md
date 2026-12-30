## Context

The rules keep a fighter's `soil` (how much of each look) in their status, and the client spreads it over the picture. A tear needs more: where, how, in what order, since what is under a hole depends on what was there
before. The portrait of a body is ten pieces and its garments at twice the card's detail (`real-backs` adds their backs); the standing card is a picture of its own, in another pose.

The prototype has `tears.ts.txt` (the model: a hit to pixels), `shoes.ts.txt`, `pic.ts.txt` (holes in what hangs), `main.tpl.txt` and `controls.txt` (the page), `layers.py.txt` and `spec.py.txt` (the import). Its pictures are the user's: Daisy Murray with 2 layers,
Marie-Claire Girardot with 3 (dress, tights, underwear).

The numbers, approved by the user by eye (don't tune them without looking):

| what | value |
|---|---|
| a point of damage tears | 34 of the parts' pixels, times `tearing` (2), times the kind's share |
| the kinds' shares | slashing 1, piercing 0.4, blunt 0.3, fire 1.5, acid 1.25 |
| through to the next garment | the middle 40% of the hit |
| a garment loses at most | 40% of each side |
| a stab that comes out behind | from 5 HP, at 0.4 of its size |
| a hit with no aim | 15% the head, else the trunk 46%, each arm 10%, each leg 17%; 65% on the front |
| blood from a fist in the face | from 3 HP |
| a shoe's hold (the portrait's `fit`) | Daisy's boots 1.8, Marie-Claire's slip-ons 1; each shoe 0.7 to 1.3 of it by its seed |
| a hit knocks one off | 1.2% a point of damage, 6% on that foot or shin, times `shoes_slip`, over its hold |
| a swing loosens it | over 70 cells a second, a second, of the foot's speed smoothed over 0.04 s: 0.045 a second for each over |
| dragged by the shoe | 0.5 a second for each cell a second of the hand |

## Goals / Non-Goals

**Goals:** clothes that show the fight that was fought, the same on the card, on the body and in a replay; any number of layers.

**Non-Goals:** cloth that hangs in strips; tears that change a rule; undressing a fighter.

## Decisions

- **The state keeps the hits, not the pixels.** A fighter's status gets `rips`: a short list of what tore, each its kind, its HP, a seed, the part, the side and the cell. The client works the holes out from it. *Instead of* pixels in the save: they belong to one version of one portrait, and would be large.
  *Instead of* amounts as `soil` has: a hole must not move when the next hit comes.
- **The same hits, the same holes.** The places a hit tears come in one order, drawn from its seed, and its damage and `tearing` say how many are taken. More of either only makes the same hole larger.
- **Seeds never come from the dice.** They are made of the fighter's id, how many rips they have and the damage, as `soil.clean()` does: a fight plays as it did.
- **Small ticks grow a hole.** Fire, acid and other damage that isn't a hit adds its HP to the last rip of its kind instead of a new one, so a list stays short. At 40 rips a hit does the same.
- **Every place is a pixel of the T-pose.** The card and the body then show the same tears. The card's pixels are brought there along the bones, by joints the importer keeps for its pose. It is approximate on a bent arm; the user saw it and accepted it.
- **What shows at a pixel** is the first garment that covers it and isn't torn there, else the innermost layer, which never tears. In a garment that hangs, a hole shows what is really behind it, and its own dark inside where nothing is.
- **The edge of a hole is darker,** on dark cloth lighter, in the palette's own colours: white on white can't be read otherwise.
- **The hits' marks** (blood round a cut, char round a burn) are the gore's: with `gore` off the tears show and the marks don't.
- **Shoes are cut from the first layer** at one line across the shins. Everything under the line is the shoe's while it is on. *The prototype's bug, found by the user:* it stayed so after the shoe had gone, and tights didn't tear on the feet. So a rip knows if the shoe was on when it
  came, by the order of the list: marks on a shoe go with it.
- **Whether a hit knocks a shoe off is the client's to work out,** from the rips in their order. The rules don't know who wears shoes, as they don't know who has parts (dismemberment).
- **A dead body's loosening shoes are the hand's,** as its place is: never sent, forgotten when the page is loaded again.
- **Up to 62 colours.** The layers need the dress, the tights, the skin and two pictures' faces. `0`-`9`, `a`-`z`, `A`-`Z`: a file of at most 32 reads capitals as before, one of more reads them as colours of their own. *Instead of* a palette a layer: the drawing, its shadows and its rim work on one.
- **A night mends, a heal doesn't.** Nobody sews in a fight; after a night they have changed. The user asked for the second; the first is this design's choice, as a night already takes the soil off.
- **`tearing` and `shoes_slip` in `settings.json`,** beside `gore_most_covered`: they are the prototype's two sliders, and 0 turns each off.

## Risks / Trade-offs

- [Pictures of two layers that don't match] → outside what a layer takes off, the user's differ in 1.6% of the pixels at most. The importer refuses a layer whose figure covers less than nine tenths of the first one's body.
- [A picture made again at each hit] → only the card or body whose `rips` changed; measure it with twelve fighters.
- [A finer palette loses the mosaic's look] → the portrait's own picture keeps at most 32 of the colours; the layers and the backs share the rest.
- [A soaked fighter's tears can't be seen] → the soil covers half of the ink at most, and lies over what the hole shows.
- [Heavy acid on the prototype covers a body in green] → that was the page's own marks; the game's marks stay a thin ring round the hole, and its acid is the soil's.
- [An old save] → no `rips` reads as whole clothes.

## What changed in practice

- **The rips are fields of the map node of their own,** `rips` (by fighter id), `tearing` and `shoes_slip`, not more elements of the `living` and `lying` entries: those are lists read by
  place, and a shoe may lie on a level its fighter isn't on. Only a fighter whose portrait has layers has an entry.
- **The importer's check of a layer's pose lets the outline move by three of the T-pose's pixels** (one of the portrait's). The user's own pictures of Marie-Claire failed the plain nine tenths: a loose sleeve stands off the arm.
- **The first layer's body under a skirt is the next layer's picture, in the file.** So the holes in a skirt need no second look at the layers.
- **A slit grows from the middle of the smaller ones.** Its shape widens and lengthens with its HP, so the places of the smaller hits come first in its order; else a slit that grows would close some of its pixels.
- **"Three times longer than wide" holds for a slit that is all on the body.** One that runs off the edge of the body is cut short there and tears as many pixels, so it comes out wider: with the
  approved numbers, 16% to 23% of the seeds of a 6 HP cut on the torso of the two portraits. Fewer pixels would have changed the approved table, so it was left.
- **The card has the 40% limit on its own pixels too.** It shows one part of a side, and at the limit of the model 47% of what showed was gone.
- **The acid's ring is thinner than the prototype's,** 0.9 to 1.15 of the hole, as the risk above asks, and its ink the soil's.
- **A foot without its shoe keeps the shoe's outline.** The border, the rim and the click stay those of the whole clothes, as the spec says, so there is a little more black round it.
- **A shoe off a hit leaves slower when it would end beyond the next cell,** as one off a table did, so it always lies in or beside the rip's cell.
- **5.1 waits for the user's eye:** the pictures were imported in a copy of the data and looked at there. The shipped portraits have no layers yet, so the manual has no picture of a torn fighter.
- **An aim now changes a state,** the place of the rip. narration-output said an aimed hit leaves the same state as another, so this change has a delta for it too.
- **A rip's place uses no random generator,** only a hash of its seed: the AI's playouts play hits, and must draw no random number.
