## Why

A dragged body has only a front: the solver keeps turning it to the camera, so a body can't be rolled over and never lies on its face. The user now exports the back of
each T-pose too. With a real back that trick can go. How it should turn was settled on a moving prototype (`prototype/turnover.html`: open it in a browser).

## What Changes

- **A back in the portrait:** `fights-portrait` takes a picture of the T-pose from behind (`--t-pose-back`) and keeps the back of each part, of each garment, and the hair
  that hangs over the back.
- **Bodies turn over:** in the grab mode `f` turns the body in the hand onto its other side, in one quick movement. Dragged along the floor by a limb, a body can roll over too.
  Held up, it keeps its side: only `f` turns it.
- **Front or back, never the side:** a body with a back always faces the camera or looks away from it. A flat picture seen from the side looks wrong, so it is passed through in a few frames and never held.
- **No spinning in the hand:** a held body no longer turns round and round by itself.
- **A portrait with no back** is dragged exactly as today.
- Daisy Murray and Marie-Claire Girardot get their new pictures, backs included. The others get theirs as their pictures come.

Not in this change: clothes that tear and shoes that slip off (`torn-clothes`, built on this one), deaths face down (a fall still ends on the back), the back of a living fighter's
card, any rule.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `fighter-portraits`: a portrait's parts may have a back; the importer makes it.
- `map-3d-drag`: a body with a back has two sides, how it turns from one to the other, how each is drawn.
- `keyboard`: `f` while a body is held.

## Impact

- `fights/engine/portraits.py` (the file and the wire), `fights/portraiter.py` and `fights/portraitparts.py` (the importer), the portraits' JSON.
- Client: `map3d/drag.ts` (sides, turning), `dragpicture.ts` and `bodies.ts` (the back drawn and stained), `hand.ts`, `App.svelte`, `screen.ts`, the bundle.
- The manual's `command-line.md`, `map.md`, `fight-screen.md`; `docs/dev/web.md`.
- No engine rule, no save, no message to the host, no new dependency.
- `drag-the-fallen` and `smears-of-the-dragged` are merged but not archived. Archive both, in that order, before this one: its deltas start from theirs.
