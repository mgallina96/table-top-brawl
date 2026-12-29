## Context

`drag-the-fallen` steps a body 480 times a second and knows what each of its points rests on. The 3D floor's blood is one raster at 16 pixels a cell (`onepool.ts`),
worked out again only in the boxes that changed. The sides' stains are slots of one canvas (`stains.ts`). The tops show the floor's own canvas, where
the raised cells are cut out of the blood. The prototype has both views and a slider for each amount: `smears.ts.txt` is
the model, `tone.ts.txt` and `flat.ts.txt` the two drawings, `scheck.ts.txt` its checks.

The user chose: blood from the body and from the floor; a trail that fades and stops; drips, prints on landing, tops and walls, all four.

The amounts, approved by the user by eye on `prototype/smears.html` (don't tune them without looking):

| what | value |
|---|---|
| a full load lasts | 4 cells of sliding |
| streaks from | half a load down |
| a stump holds | 3 loads |
| the pool that soaks a part | 0.05 of a cell of full pool |
| one pass wipes off | 0.3 of what is there; a stain of 0.22 stays |
| drips | every 0.25 s at a full load, 1.2 s near the end; 1/12 of a load each |
| a print from | 2 cells a second against the surface; drops round it from 5 |
| the biggest print of a part | 0.6 of a cell |
| a print costs | 0.2 of a load |
| the longest run down a side | 0.5 of a cell |

## Goals / Non-Goals

**Goals:** smears that look like the blood already there; no slower drag; a map that can't be painted red with one body.

**Non-Goals:** blood as a fluid; smears that the server, another tab or the replay know of.

## Decisions

- **Each part carries a load, from 0 to 1, and an ink.** Trails, drips and prints all spend it, so they run out together. *Instead of* a
  length for each trail: a new drag would start it again.
- **A body's own blood is given once,** when it is first taken: each part with a blood stain starts at the level of its `blood` soil. Letting go and taking it again
  gives nothing more. A stump's three loads fill its part up as it empties.
- **What a body picks up, the pool loses** (the user's call). A pass wipes a share of the blood under the part; the part keeps what it has room for and pushes the rest ahead of it, still
  pool. Nothing is made or lost, so a pool feeds only so many trails.
- **Smears never load a body.** Only the ground's marks and the pools of torn bodies do: a trail is too thin to soak anything, and two bodies would otherwise trade the same blood for ever.
- **The fight's marks aren't touched.** The page keeps how much was wiped off each pixel, by body, over the marks as they are; a mark made after the wipe shows whole.
- **One state, two drawings** (the user's call: the views must not jump). The flat map, the tactical view and the 3D view's tactical sheet read the same rasters, turned into the flat map's
  characters (`mosaic.ts`). *Instead of* a 3D view of its own: at every switch the trails went and the pools were whole again.
- **Laid along the way each touching point went, not at the points.** At 10 cells a second a point crosses a cell in six frames: dabs would leave a dotted line.
  The width is the part's own, and the streaks are fixed across it, so they run along the trail instead of flickering.
- **One raster a level:** how much, its ink and its round by pixel, made for the cells touched alone. Where trails cross, the thicker stays: never a sum.
  `onepool.ts` reads it beside the marks and gives it the same tones, a thin load the film's. *Instead of* a mark for each dab: a long drag would make thousands.
- **A top's blood is drawn on the floor's canvas,** in its cell, over its drawing, as the top is textured from there.
- **A side's is a stain in `stains.ts`,** a kind of its own, placed after the marks' and spills'. What touched the side in one go is one stain that grows, so a slot isn't filled
  with hundreds.
- **Kept with the moved bodies' places,** outside the scene, by the body's key and `falls` entry. An undo that takes the death takes all that body laid.
- **Bone and ash leave nothing:** they are no liquid. Ichor and oil do.
- **Seeded by the body's key and by how far it went,** never by the clock or `Math.random`.

## Risks / Trade-offs

- [The floor worked out again on every frame of a drag] → only the boxes touched, at the young marks' pace (`YOUNG_FRAME_MS`); the trail may be a step behind the body, which
  covers it. The canvas is sent to the GPU whole: measure it on the largest map before anything else.
- [A landing's print barely grows past a fall of one cell] → seen and accepted with the numbers.
- [The prototype has no levels, puddles, loose pieces, torn bodies' pools nor ageing] → look at each in a real fight.
- [The tactical view shows a trail that leads away from its body's label] → the body still counts, and is labelled, on its own cell (map-3d-drag); the 3D view has it at the trail's end.
- [The flat map's caches: its settled floor is baked once] → smears are a layer of their own over it, and a wiped cell bakes its part again; measure a switch on the largest map.
- [`drag-the-fallen` was built after this was first written] → read its merged code first, and "What changed in practice" in its design.

## What changed in practice

- **A trail breaks into clean lines a cell or two later than the scenario said.** With the approved amounts a part starts to streak under half
  a load, after two cells; whole clean lines show in the fourth or fifth cell. The prototype does the same, measured the same way.
  The scenario "It fades and stops" now asks for them at the trail's thin end; the amounts are untouched.
- **What a push finds no room for stays where it was.** The prototype dropped it (its checks counted it as lost); the spec says none is lost.
- **One stain a side, not one a contact.** `stains.ts` gets one stain of the kind `smear` for each side, that reads the side's raster from the
  smears' own state and grows with it: every body's in one, no slot more, and an undo needs nothing of its own.
- **The step says nothing of what it touches.** Task 1.1 had `drag.ts` tell it; as in the prototype, the smears read the solver's points
  after the step instead and `drag.ts` isn't changed at all, which keeps the drag the same to the bit.
- **Marks and wipes have epochs.** A mark made after a wipe shows whole, though both lie on one pixel, since a wipe only acts on the
  marks known when it was made.
- **The flat map's formula is scaled.** The prototype drew its pools through the smears' formula; the game's flat pools are in their plain ink, so the
  formula is scaled for a full smear to match them (thin to thick, its proportions are the same).
- **Seen in a real fight** (shipped maps and portraits, headless Chromium on the GPU), beside the prototype's pictures: a soaked body pulled out of its
  pool, one that lost a leg, that leg alone, a coat, a lifted one over tables, one thrown at a wall, ichor, oil, both dark tilesets, two levels, water
  and a puddle. At the end of the switch the scene's sheet and the flat map differ only by the body and its label.
- **Cost** on the largest map (64 x 40) with five trails, a 60 Hz page: dragging takes a median of about 5.1 ms of script a frame (main: 4.6), 95% under
  9.1 (main: 7.0), and keeps 60 frames a second. The first switch to the tactical view has one frame of about 55 ms (main: 33), the next ones none; the way back has
  one of about 440 ms with and without smears.
- **Known limits.** There is no light tileset to look at. A torn body's own pool isn't on the flat map, as before this change, so only what was dragged
  out of it is there. A drop that falls through open air is gone, it doesn't land on the level below.
