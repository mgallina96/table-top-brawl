# A 3D death ragdoll

`map-3d-ragdoll`: the half of the "portraits and ragdoll" note that is left (`fighter-portraits` did the pictures:
`fights-portrait` makes one from a render, [docs/dev/web.md](../docs/dev/web.md)). Decided with the user on
2026-12-21, the T-pose findings from the portrait's prototype on 2026-12-25.

## A 2D ragdoll on death, 3D view only

- On death the card breaks into its parts, which crumple in the card's own plane while it tips onto the
  floor, then settle flat; that pose is the body from then on (the tactical view keeps today's body marker).
- The killing blow's direction and the fall side (the motion's frames already carry them) give the impulse; a small
  fixed-step solver of our own (gravity, joint limits, the floor), seeded by the fight and the fighter, so a replay or
  a reload gives the same body.
- Fighters without parts (the default person, the icons, a portrait with no T-pose) get them fitted from the
  shape's outline, or keep the current tip-over.

## The parts, from a T-pose

- **Two pictures a fighter:** the posed one is the portrait; a neutral T-pose of the same character gives the parts, since
  in a pose the arms cover the body and there is nothing behind them to show. The importer takes the T-pose as a
  second picture and adds the parts and joints to the same portrait file, optional.
- **Ten parts:** head, torso, upper and lower arms, upper and lower legs; each an outline on the T-pose and a pivot (the
  neck, shoulders, elbows, hips, knees; the pelvis is the root), as fractions of the figure's box. In the prototype
  they were drawn by hand on one render; a T-pose is regular enough to try the same fractions on every fighter.
- **Outlines overlap** past each joint, or a gap opens when it bends; draw the far limbs first, then the torso, the head last.
- **Turn the full picture, then reduce it:** rotating the mosaic's own pixels tears them. The prototype turned the parts
  at the render's size and made the mosaic of the result, one a pose; the client can't, so decide between a few larger pixels a
  part, turned and resampled on the card's grid, and poses made by the importer.
- **One palette:** the portrait's, also for the parts, so the fighter doesn't change colour as they die.
- **The face** goes with the head: the same rule (face or hair a pixel, soft skin tones, no drawn features).
- The prototype (`openspec/changes/`, `fighter-portraits`, `prototype/`: `tune2.py.txt`'s `POLY`, `PAR` and `ragdoll()`,
  `face.py.txt`'s `rag()`) has the outlines, the joints and four test poses that looked right.
