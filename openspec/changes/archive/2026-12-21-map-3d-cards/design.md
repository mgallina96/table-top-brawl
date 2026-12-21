## Context

The 3D view (`web/client/src/map3d/`) draws each fighter as a card: `cards.ts` builds the `Card`s from the node's
`living`, `lying` and `figures` (`cardsOf()`) and their pictures (`cardCanvas()`: the icon's mosaic or the built-in
PERSON shape, rimmed, in the card's colour, at 8 x 16 px a mosaic character for a person and 12 x 24 for an icon, so a
person's picture is 48 px square); `scene.ts` `stand()` puts the picture on a quad with, at its feet, a dark disc
(0.5 opacity) and a ring in the card's colour (outer radius 0.46 of the footprint, 0.1 of it thick, 0.2 in the side
overlay), and over its head a tag anchor; `labels.ts` lays the tags and callouts over the canvas as the page's text
(LABEL_PX 12, SIDE_TAG 1.5 in the overlay). A card is rebuilt only when its looks change (`setCards()`'s key);
`pose()` moves, turns and tints it every display frame.

On the flat map the soil is drawn by `bloodied.ts`: `labelStains()` and `figureStains()` read each fighter's soil from
`living` (entry `[col, row, key, soil, material, colour, label]`) and `lying` (`[col, row, key, side, soil,
material]`, the dead keeping the soil they died with), `coatsOf()` turns the shares into coats (none below LEAST 0.05,
full at FULL 0.5, STEPS 8), `lookOf()` reads the material, and `stainGlyph()` / `stainShape()` paint the coats over the
glyph's or the figure's ink (`source-atop`, seeded by a text: the fighter's key for a figure). `Map.svelte` does it
only with `n.gore` true, passes `wet.light` for the acid's tone, and leaves the actor (a cell flagged ACTOR, 4096)
clean. All of that is on the wire already and in `SceneData` (`living`, `lying`, `gore`, `wet`, `cells`).

The user's rule (`side-overlay`): diegetic things (soil, shade, fog, flames) may hide; the side of every fighter is
the player's on demand, through the overlay; controls stay on top.

## Goals / Non-Goals

**Goals:** the flat map's soil on the cards, from the same painter; the label on the chest as part of the picture;
the ring and the tag only in the side overlay; a marker for the actor that no darkness or fog hides.

**Non-Goals:** new soil looks or a new look for them in 3D; soil on the floor or the walls (other changes); a change
to the side overlay's own look in 3D (unlit, flat colour, ring and tag bigger: as `map-3d-motion` left it) or to
whether its cards are fogged; the flat map; the host and the wire.

## Decisions

**The stain is painted on the card's picture by `bloodied.ts`.** `cardsOf()` gives each card its `Stain` (or none):
`figureStains(living, lying, light)` keyed by the fighter, called only with `gore` true, the actor's left out.
`cardCanvas()` draws the mosaic, then the chest label, then `stainGlyph(g, w, h, key, stain)` (`source-atop`: over
everything drawn, nothing outside it), seeded by the fighter's key as their flat figure is. The painter scales its
blotches to the bitmap (`w / 64`, `h / 40`, the label box it was tuned on), so a card gets about as many blotches as a
label, sized to the card. *Alternative:* `stainShape()` with the picture as the mask, laid over: the same pixels with a
second canvas; `stainGlyph()` on the picture itself is one pass. *Alternative:* a 3D look of its own (decals on the
quad): a second painter to keep in step with the flat one; the user asked for the same stains.

**The picture is drawn at CARD_SCALE (3) times its size.** At 48 px for a 1.45-cell person, two letters on the chest
would be 7 px tall and a blotch a pixel or two. Drawn three times bigger (24 x 48 px a person's mosaic character, 36 x
72 an icon's; the rim scaled with it) a person's card is 144 px, about 99 px a cell, finer than the floor's 58: the
mosaic looks as before, the letters and the blotches have pixels. The ink test (`inkAt()`) reads shares of the
picture, so it is unchanged. Cost: a few 144 px canvases, rebuilt when a fighter's looks change.

**The chest label: a plate and two letters, in the picture.** On the chest, centred across the picture's ink and 0.4
of the way down its ink's box (the torso on the person shape), a dark plate (`PLATE` #16181a) CHEST_W 0.5 cells wide
and CHEST_H 0.28 tall, the label's text on it bold in the screen's font ("Fira Code"), CHEST_TEXT 0.22 cells tall, in
the card's colour. Both are drawn `source-atop`, so a plate wider than a thin figure is cut to its ink. Sizes are in
cells, so a dragon's label is a person's size, not three times it. *Why a plate:* the card is the side's colour, and
the label in that colour on it would not show; a dark patch reads as a jersey's number, and is part of the world.
*Why in the picture:* it then takes the soil (painted after it), the light and the shade (the card's shader), the fog
(the planes in front of it) and the fall (the picture turns with the card), with no code of its own. The label is the
living entry's (`overlay_label()`: a sleeper's initial and their sleep glyph); a body's is its cell's glyphs, as
`cardsOf()` takes it now, none for a body that shows none (no plate then). The overlay's unlit flat colour covers it,
as it covers the soil; the overlay's tag says the label there.

**The ring and the tag only in the overlay.** `stand()` builds the side ring and the tag anchor only when
`sideOverlay` is on (it already rebuilds every card when the overlay flips: `sideOverlay` is in the looks' key);
`setLabels()` lists no tag otherwise. The dark disc at the feet stays: a shadow is the world's. Ring and tag keep the
overlay's sizes (the ring 0.2 of its radius thick, the tag at 18 px), and a lying fighter's tag still comes down over
the lying card, a body getting none. *Alternative:* fade them in with the overlay: nothing else in the overlay fades.

**The actor's marker: a white ring, on top.** The card whose fighter's cell in the node's `cells` carries ACTOR (the
living entry's cell, or for a figure any cell of its footprint) gets ACTOR_RING: a ring on the floor from 1.04 to 1.14
of the side ring's outer radius (`0.46 * size`), `#ffffff` (the flat overlay's OV_ACTOR) at 0.85 opacity, a
MeshBasicMaterial (unlit), `renderOrder` 7 (after the cards 3, the fog 5 and the effect planes 2), depth-tested but
writing no depth, so the darkness, the fog and the flames never cover it while a standing cell or a card in front
still does. It is a child of the card's body, so it moves and lunges with the card; it stays while the fighter lies
(a prone actor still acts), outside the side ring in the overlay. Rebuilding is not needed when the actor changes:
`setCards()` sets each body's marker visible or not on every update. *Why a ring:* the flat map's actor highlight is a
cell painted under the label; a ring is that cell's outline on the 3D floor, and the side ring's shape without its
side. *Why on top while the flat map shades its actor (side-overlay's "Controls stay on top"):* on the flat map the
highlighted cell is big and bright enough to find in the shade; a thin ring under a card in the fog is not, and the
user asked for the actor to be marked in the normal view.

**The actor clean.** As the flat map draws its actor's label and figure without soil, the actor's card has no stain
while they act; it is rebuilt with it once the turn passes (the stain's key is in the looks' key).

**Test hooks.** The 3D canvas's dataset gains `soil` (each soiled card's `key=stainKey`, `;`-joined), `actor` (the
marked card's key, empty for none) and `chest` (each card's `key=label` printed on it); `tags` (the tags shown) and
`sides` exist.

## Risks / Trade-offs

- [The chest label is a picture of text in the scene, which "The 3D view is sharp" forbade for its text] → that
  requirement now names the tags and the callouts as the page's text and the chest label as part of a card's picture:
  diegetic, so it may blur, shade and soil as the card does.
- [Without the overlay, two fighters of the same shape are told apart only by their chest label and colour, which dirt
  and fog can hide] → the intent; the overlay is one key away and comes on by itself while the player picks a target.
- [Bigger card canvases] → a few hundred kB of texture for a full roster; rebuilt only on a change of looks.
- [The stain in the overlay is invisible (flat colour)] → as on the flat map's overlay: no soil, no shade, no fog.

## Open questions resolved

- **The label's colour on a side-coloured card:** the card's colour, on a dark plate (above).
- **Where an icon's chest is:** the middle of its ink's box across, 0.4 of the way down, a fixed size in cells; an
  icon author can't place it (a later change could add a chest point to icons).
- **The actor clean or soiled:** clean while acting, as the flat map.
- **The marker's colour:** neutral white, the flat overlay's actor colour; no side colour, so it reveals no side.
- **"Falls and strikes in 3D"'s knockdown scenario** still says the knocked-down fighter's "name tag still shown";
  this change doesn't own that requirement. Its browser test (`test_a_knockdown_in_chromium`) turns the overlay on
  before checking the tag, and the requirement's wording is left to the change that owns it (the tag shows in the
  overlay, by "The side overlay in 3D").

## Later: multicolour portraits

A later change (`fighter-portraits`) will make fighter icons from pictures: full-body, multicolour mosaics (octant
glyphs, resolution kept open to grow), not tinted by side. Keep this change compatible with that: the stains go over
the picture's ink whatever its colours, the chest label's plate reads on any colours, and nothing here should assume
the card's picture is one flat side colour except where the side overlay paints it so. A death ragdoll in 3D
(`map-3d-ragdoll`) will follow it.

## What changed in practice

- **No CARD_SCALE.** The design took a person's picture for 48 px square; it is 192 px (the mosaic is 24 x 12
  characters of 8 x 16 px for PERSON_SIZE 3), about 132 px a cell, already finer than the floor. Drawn three times
  bigger a person would be 576 px and a dragon 864 px wide for nothing; the pictures stay at the mosaic's size, and the
  plate (66 px), the letters (29 px) and the blotches have pixels enough. `RIM_PX` is unchanged.
- **The actor isn't in the looks' key.** `looksOf()` holds the stain's key, the label and the rest, not `actor`: the
  marker is set visible on every pose, and the actor's card rebuilds anyway when their stain comes or goes.
- **A new actor comes as a patch.** The turn's change reaches the client as a `cells` patch (the ACTOR flag moving),
  not a new node, and `cardsOf()` read `d.cells`, which a patch doesn't touch: the marker stayed on the last actor.
  `cardsOf()` now takes the cells as rows or as a lookup, the scene passes its patched grid (`artGrid`), and
  `Scene.cells()` runs `setCards()` again when a patch touches an ACTOR cell.
- **A label wider than the plate is narrowed** to 0.9 of its width (a sleeper's initial and sleep glyph, a wide
  creature label), rather than spilling past it.
- **A `rings` hook** (the cards whose side ring shows) beside `tags`, so "Sides shown" checks the rings too; the side
  ring's radius is the constant `SIDE_RADIUS` (0.46) the marker's sizes refer to.
- **Browser tests share fights**: "Printed" with "Two fighters and a dragon"; "Marked", "The next turn" and "Clean
  while acting" in one turn; "Down with the card" and "A fighter down in the overlay" in the knockdown test. "While
  picking a target" highlights the action once the page is open (opening resets the highlighted action) and presses an
  unbound key so the host sends the view again.
