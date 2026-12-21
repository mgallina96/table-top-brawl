## Why

In the 3D view the fighters are clean cards with a side-coloured ring at their feet and a name tag over their head,
always. That breaks the rule the flat map keeps since `side-overlay`: what belongs to the world (dirt, shade, fog) may
make a fighter hard to read, as in real life, and what is the player's right to know (who is on which side) is shown
on demand, by the side overlay. On the flat map the label is the fighter, printed in the side's colour and soiled with
their blood, char, acid and poison; in 3D the soil is missing and the tag and ring are a permanent overlay.

## What Changes

- **Soiled cards.** With the gore flag on, each card's picture carries the fighter's soil as the flat map's label or
  figure does: the same coats (blood in the fighter's material and colour, burnt, acid, poison), the same levels by
  share of max HP, the same seeding by the fighter, drawn over the picture's ink only. A body keeps the soil it died
  with; the acting fighter is drawn clean while they act, as on the flat map. Gore off: no soil.
- **The label on the chest.** The fighter's label (two letters) is printed on the card's chest, in the card's colour
  on a small dark plate, as part of the card's picture: it takes the soil, the light, the shade and the fog with the
  rest of the card, and lies with the card when the fighter is down.
- **Ring and tag on demand.** The side-coloured ring at the feet and the name tag over the head show only while the
  side overlay shows (`S`, or on by itself while the player picks a target on their own turn). In the overlay the
  cards stay as `map-3d-motion` made them: unlit, flat in the side's colour, a thick ring, a big tag. The soft dark
  shadow at the feet stays in the normal view.
- **The actor's marker.** The acting fighter gets a thin white ring around their feet in every view, unlit and drawn
  over the darkness, the fog and the flames: a control, not the world, as the flat map's controls stay on top.
- No host change: `living` and `lying` already carry each fighter's soil and material, `gore` the flag, and `cells`
  the ACTOR flag on the acting fighter's cells.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `web-map-3d`: cards soiled (new requirement), the chest label (new), the actor's marker (new); "Fighters as standing
  cards" and "The side overlay in 3D" move the ring and the name tag to the overlay only; "The 3D view is sharp" names
  the chest label as the one text drawn in a card's picture and shows the tags with the overlay on.

## Impact

- Client (`web/client/src/`): `map3d/cards.ts` (the card's stain, the chest label, the picture drawn at a scale that
  holds them), `map3d/scene.ts` (the stains from `living` and `lying` with the gore flag, the ring and tags only in the
  overlay, the actor's marker, new dataset hooks), `bloodied.ts` (its stain painter reused, possibly a small export);
  the committed bundle in `src/fights/web/static/`.
- Python: none in the host; a check that `cells` carries ACTOR while 3D shows.
- Tests: `web/client/test/map3d.test.ts` (the cards' pictures on a real canvas), `tests/test_web_map_3d.py` (the
  scene in Chromium, skipped without WebGL2).
- Docs: `docs/manual/map.md` (the 3D view's cards, the overlay, the marker), the `map-3d` screenshot;
  `docs/dev/web.md` (the 3D view's section).
- Unchanged: the rules, the AI, the flat map, the wire.
