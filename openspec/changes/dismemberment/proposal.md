## Why

A kill far past death leaves the same whole body as one that barely made it, while the floor's gore and the narrator already
follow the overkill. The user asked for limbs that come off, and for bodies cut in half; they tuned it on a moving
prototype (`prototype/dismemberment.html`: open it in a browser) and approved its look.

Builds on `free-falls`: implement that one first.

## What Changes

- **Parts come off a kill with an overkill of 1.0 or more**: one, or several from 2.5. Slashing takes a limb or the head, or cuts the
  body in half at the waist, cleanly; blunt tears limbs off, ragged. Other harm takes nothing.
- **They are thrown as hard as the overkill**: the throw is the overkill itself, held between 1.0 and 2.0.
- **They bleed**: the stumps spurt, the pieces trail, and both leave a pool where they lie.
- **Only with the gore flags** `gore` and `gore_overkill` on, and only in 3D for a fighter whose portrait has parts.

Not in this change: any rule (a severed arm does nothing in play), limbs lost while alive, the narrator (it already hears the overkill's
band, not which part came off), the flat map, harm other than slashing and blunt.

## Capabilities

### New Capabilities
- `dismemberment`: what a kill takes off, how it is recorded and sent, how it flies, looks and bleeds.

### Modified Capabilities

## Impact

- Engine: `falls.py` (`lost` in `fell`), `session.py` (the outcome reaches it).
- Presenters and web: `layers.py`, `kit.py`, `tree.py`.
- Client: `ragdoll.ts`, `bodies.ts`, `scene.ts`, a new module for the wounds, the bundle.
- The manual's `map.md` and `settings.md`, `docs/dev/engine.md`, `docs/dev/web.md`.
