## Why

A fighter who dies in the 3D view tips over whole, like a cardboard cut-out: the same stiff body every time. With a
portrait on the card that shows even more. A body that crumples the way the blow threw it makes a death read as one, and
gives each its own end. The fall was tuned with the user on a moving prototype (`prototype/ragdoll.html`: open it in a
browser), which they approved as it is.

## What Changes

- **Parts in the portrait file:** an optional `parts`: ten body parts (head, torso, upper and lower arms and legs) cut
  from a T-pose at twice the mosaic's detail, in the portrait's own palette, with the joints between them.
- **The importer takes a second picture:** `fights-portrait NAME PICTURE --t-pose PICTURE` adds the parts.
- **How a fighter fell is kept:** the fight records the side they lie on, and on a death the blow's force and way and
  whether they were standing, next to the cell they died on. So a reload no longer lays everyone to the right. For the map only; no rule reads it.
- **The ragdoll:** in 3D, a fighter with parts who is killed on their feet collapses: the knees give way, the blow throws the
  body to its side, the card tips to the floor meanwhile, and the pose it ends in is the body from then on. One killed while already down, the
  most frequent death, is jolted by the blow and goes limp where they lie. The same
  death always gives the same body, also after a reload, an undo or in a replay. The gore on the
  card (blood, char, acid, poison) stays on the parts it is on.
- **Content:** Hatsumi Masane's parts.

Not in this change: knockdowns (a fighter who will get up tips over as today), parts for fighters with no T-pose (the
person shape, the icons and portraits without parts tip over as today), the flat map, an editor screen.

## Capabilities

### New Capabilities
- `map-3d-ragdoll`: how a death is recorded and sent, the fall, and the body it leaves.

### Modified Capabilities
- `fighter-portraits`: the file's `parts`, the importer's T-pose, the parts on the wire.
- `web-map-3d`: the tip-over leaves those deaths to the ragdoll.

## Impact

- Engine: `portraits.py` (the file), `session.py` (the record), `schemas/`.
- Tools: `portraiter.py`, `portraitmaker.py`.
- Presenters and web: `layers.py`, `kit.py`, `tree.py`, `host.py`, `replay.py`.
- Client: a new solver and redraw beside `cards.ts`, `scene.ts`, the bundle.
- Data: Hatsumi's portrait file; the manual, `docs/dev/web.md`, `next_features/13_portraits_ragdoll.md` (done with this).
