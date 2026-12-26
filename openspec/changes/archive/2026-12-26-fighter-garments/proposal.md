## Why

The ragdoll is cut for a fighter in trousers. A skirt or a long coat would be cut as legs: it splits down the middle when they
part, and what it hid of the legs is missing, so such fighters tip over whole. The portraits are also coarse: at 96 rows
and 16 colours, hands, lapels and shoes are a few blocks. Both were tuned with the user on a moving prototype
(`prototype/garments.html`: open it in a browser), whose look they approved at 128 rows and 32 colours.

## What Changes

- **Garments:** a portrait's `parts` may have `garments`: a skirt, a coat's panels, its lining. Each is a picture that bends,
  hung from the hips and the thighs, that lags behind the body, swings and settles, with the fighter's gore on it.
- **The legs under them:** the importer makes up the thighs a garment hides, from the leg just under the hem.
- **Finer portraits:** the importer makes them 128 rows tall with at most 32 colours. The ones made before stay valid
  and look and fall as they do.
- **Colours that hold:** new hints say where the skin is and the face's outline, for clothes near skin's colour (a tan coat) and for
  white ones; a red jumper stays red beside a brown coat; the shadow on a white sleeve is grey, never pink.
- **Content:** Hatsumi Masane's portrait made again; Marie-Claire Girardot (a white dress with a skirt) and Julia Hartman (an open
  long coat) get theirs, with parts and garments.

Not in this change: faces with drawn features (never: soft light and shade only), glasses, cloth on the standing card
(the portrait is a still picture), capes and long sleeves, garments on the flat map, an editor screen.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `fighter-portraits`: 32 colours in the file, `garments`, the importer's size, colours, hints, thighs and garments.
- `map-3d-ragdoll`: how garments hang, move, rest, are drawn and are soiled.

## Impact

- Engine: `portraits.py`, `schemas/`.
- Tools: `portraiter.py`, `portraitmaker.py`, `portraitparts.py`.
- Client: `ragdoll.ts`, `bodies.ts`, `cards.ts` (the digits), a new module for the garments, the bundle.
- Data: three portrait files, two sheets. The manual, `docs/dev/web.md`.
- On the wire a portrait with parts grows from about 15 to 25-37 kB, sent once.
