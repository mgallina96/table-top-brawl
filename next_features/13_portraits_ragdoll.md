# Fighter portraits and a 3D death ragdoll

Two changes to write after the four 3D map changes (`map-3d-cards`, `map-3d-wall-stains`, `map-3d-vfx`,
`map-3d-tactical-transition`) are implemented. Decided with the user on 2026-12-21.

## `fighter-portraits`: icons from a picture

- **Input:** a full-body picture of the character, dropped in the editor. Fully automatic: the background is removed
  (rembg: onnxruntime plus a model of about 170 MB downloaded on first use), the pose is detected for the armature
  (MediaPipe pose landmarks: shoulders, elbows, wrists, hips, knees, ankles, the head), and the mosaic is generated.
  The editor lets the user adjust the crop, the palette and the joints.
- **Look:** the mosaic look kept, but multicolour, and not tinted by side (the side shows in the side overlay and on
  the chest label: `map-3d-cards`). A palette of about 12 to 16 colours per fighter, edge-preserving downscale, a
  contrast boost and the dark rim kept, so face, hair and outfit read.
- **Detail:** start with octant glyphs (2 x 4 sub-pixels per character, two colours a character, chosen per character
  as chafa does), about 24 x 48 px for a person. Keep the resolution open: the glyph set and the character grid are
  parameters, so it can grow if fighters aren't recognisable enough.
- **The armature** (for the ragdoll): head, torso, upper and lower arms, upper and lower legs; each bone owns a region
  of the picture and a pivot, with joint limits; stored with the icon.

## `map-3d-ragdoll`: a 2D ragdoll on death, 3D view only

- On death the card breaks into its armature's parts, which crumple in the card's own plane while it tips onto the
  floor, then settle flat; that pose is the body from then on (the tactical view keeps today's body marker).
- The killing blow's direction and the fall side (the motion's frames already carry them) give the impulse; a small
  fixed-step solver of our own (gravity, joint limits, the floor), seeded by the fight and the fighter, so a replay or
  a reload gives the same body.
- Fighters without an armature (the default person, today's icons) get one fitted from the shape's outline, or keep
  the current tip-over.
