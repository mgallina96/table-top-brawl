## Context

The fight map has a three.js 3D view (`web/client/src/map3d/`: `scene.ts`, `Map3D.svelte`) laid by `kit/Map.svelte`
over the flat map's canvases. `3` (`action_view_3d()` in `present/fight/logic.py`) flips `view3d`, writes `map_3d`
and redraws the map; the client mounts or unmounts the 3D view on the next node. The two views get different drawings
from the host:

- **3D**: `MapState.scene` is `draw.level_window(window)`, so `drawn`, `drawn_pad`, `drawn_ruler` are the whole level
  shown with no rulers and no padding; the node's `cells` are that level, its `offset` is `(0, 0)`, and the window
  goes as `cam` (`[col, row, cols, rows]` in the node's cells, `Board.map_3d()`), with `floor` (the bare drawing) and
  `solids`. The camera (`Scene3D.steer()`) fits `cam` (`fit()`: a perspective camera, `FOV` 26, `TILT` 38, the window
  inside `MARGIN` 0.92 of the view) and glides there (`GLIDE_MS` 110).
- **Flat**: `drawn` is the window, the text framed by `pad` and with `ruler` (its first cell is at the text's column
  `pad[0] + ruler[0]`, line `pad[1] + ruler[1]`), the node's `offset` is `pad`. `MapCanvas.cellRect(x, y)` puts node
  cell `(x, y)` at device pixels `round((offset[0] + 2x) * cw * dpr)` .. and `round((offset[1] + y) * lh * dpr)` ..,
  with the metrics `zoom` times bigger (`zoomed()`).

The pane's height is the flat map's in both views (`map_pane()`), and the flat canvas and the 3D canvas sit in the same
box (Frame's inner element; the 3D canvas at its corner, sized to whole device pixels by `Scene3D.resize()`, at most 2
a CSS pixel). While the 3D view draws, the flat map idles (`PausableCanvas`, its light, fog, flames and side overlay
given nothing). The floor texture is the bare `floor` at `FLOOR_DPR` 3 with the ground's layers; the flat map draws
`cells` (fighters' labels, callouts, rulers) at the page's ratio.

## Goals / Non-Goals

**Goals:** `3` moves between the views over about half a second, with no jump at either end; the last frame of the
3D view is the tactical view (cells on the same pixels, same picture but for the few things that are drawn
differently); `3` mid-way reverses; any other input ends it; no host waiting on the client.

**Non-Goals:** a transition for the overview, the editor, the replay viewer or the no-WebGL2 fallback; keeping the 3D
scene alive while the tactical view shows (it is built again on the way back, as today); rotating the camera to
other headings; changing either view's look at rest.

## Decisions

**The host switches at once; the client holds both views through the transition.** On `3` the host draws the other
view straight away, as now. The client keeps what it needs from the view it leaves:

- *Toward the tactical view* (`view3d` true → false, `cw` 2 both times): `Map.svelte` keeps the last `SceneData` and
  keeps `Map3D` mounted until the transition ends. The flat map stops idling at once and paints the new node (the
  window, the rulers, every layer) under the 3D canvas, which covers it until the handoff.
- *Toward 3D* (false → true): before the flat canvases take the new node (a `$effect.pre` on the switch, which runs
  before the effects that set up and paint them), the client draws the flat map's look into a still canvas over its
  layers: each flat canvas at its place, with its page blend as the composite operation (`multiply` for the darkness,
  `screen` for the glow and the fire). The 3D canvas fades in over the still; the still goes when the fade ends, and
  the flat map then idles as before.

*Why not delay the host's switch until the client says the transition ended:* every patch in between (a timer, the
AI) would be drawn for the old view, the host would need a new message and a timeout for a hidden tab, and a reversal
would cross messages in flight. The client already has both drawings for a moment; holding them is local. *Why a
still and not a frozen flat map:* the flat layers follow the node (`setup()` resizes the canvas and clears it, the
light and the fog re-place on the node's cells); freezing a dozen reactive layers is far more code than one
composited picture.

**The host sends where the tactical view draws the window: `tactical`.** With the 3D fields, `Board.map_3d()` adds
`tactical: [chars, lines]`: the window's first cell's top-left on the flat map's text, `pad[0] + ruler[0]` and
`pad[1] + ruler[1]` (what `drawn_pad` and `drawn_ruler` are when `scene` is None, for the same window). With the
node's `cam`, `zoom` and the client's metrics this is the whole tactical layout: node cell `(c, r)` of the 3D view
lies on the flat text at column `tactical[0] + 2 (c - cam[0])`, line `tactical[1] + (r - cam[1])`. The window doesn't
move when `3` is pressed, so the last 3D node's `cam` and `tactical` aim the camera toward the tactical view, and the
first 3D node's aim it from there: the client never needs the flat node to place the 3D camera.
*Alternative:* read the target off the flat `MapCanvas` once it is set up. It doesn't exist yet when a transition
toward 3D starts, and it is set up a round trip after the key toward the tactical view; one pair of numbers from the
host makes both directions the same pure function.

**The key's name: `view_key`.** The map node of the fight screen carries `view_key: "3"` (the key of the `view_3d`
binding) in both views, in the detail view of a layers client. `settleMaps()` gets the key's name with reason `key`;
a key equal to a map's `view_key` doesn't end that map's transition (the host's answer reverses it), every other key
ends it. *Why not end on the answer:* a key with no visible answer would leave the transition running, and the
client would end it a round trip late for every key.

**The transition's time.** One number `p` from 0 (the 3D view at rest) to 1 (the tactical view), and a direction.
`TRANSITION_MS` 480 = the morph, `MORPH_MS` 380 (`p` 0 to `M` = 380/480), then the handoff, `HANDOFF_MS` 100 (`M`
to 1). Toward the tactical view `p` rises, toward 3D it falls; a reversal keeps `p` and flips the direction, so a
reversal at 30% takes 30% of the time back. `p` moves by each display frame's gap, at most `STALL_MS` (50 ms, the
player's), so a hitch slows it and never skips it. Toward 3D the clock starts at the 3D view's first render (building
a large level's floor takes a few frames, which would otherwise be skipped). The morph's shape is `e = smoothstep(p /
M)` (`3e^2 - 2e^3`).

**The camera: a dolly zoom ending straight down, one projective camera all the way.** `morph.ts` (no three.js)
computes a pose per frame: the look point `L` (the window's centre on the floor, `cam`'s centre: the same at both
ends, since `fit()` centres the window), the pitch, the distance and the camera's intrinsics (focal lengths `fx`,
`fy` in buffer pixels and the principal point):

- pitch from straight down: `TILT (1 - e)`; distance `r0 (1 + (DOLLY - 1) e)`, `DOLLY` 8, `r0` the 3D eye's;
- scales at `L` (pixels a cell): `ax = fx / r`, `ay = fy / r`, each moved from the 3D view's (`fx0 / r0`, square
  pixels, `fx0 = fy0 = (h / 2) / tan(FOV / 2)`) to the tactical view's (`2 cw zoom pr` across, `lh zoom pr` down, `pr`
  the 3D canvas's buffer ratio) geometrically: `a0^(1-e) a1^e`;
- the principal point (where `L` shows) moved from the canvas's centre to the window centre's place in the tactical
  layout, linearly in `e`.

The scene's camera gets that view (position from `L`, pitch, distance; orientation as a rotation about x, not
`lookAt()`, which is undefined straight down with `up` (0, 1, 0)) and that projection, written into
`projectionMatrix` and its inverse; `near` and `far` from the distance. At `e = 1` the camera looks straight down,
so the floor's plane is parallel to the image: its projection is exactly affine, and with the scales and the
principal point above it maps cell corners onto the tactical view's cell edges whatever the distance. Nothing stands
up by then (below), so nothing depends on the distance at the end. *Alternatives:* blend the perspective and an
orthographic matrix element-wise, or blend the projected positions in the vertex shader: neither is a projective
camera between the ends (large quads like the floor warp mid-way), and three.js's own materials (the embers' Points,
the shots' Sprites) would need the same patch. A perspective camera that snaps to an orthographic one at the end
needs no snap here: straight down is already affine on the floor.

**What folds, on `e`.** Every standing cell's height times `1 - e` (one uniform in the solids' shader: tops come down
with their texture, sides shrink to nothing), cut walls included; each standing card turns down about its foot onto
the floor, to the north, shrinking to its footprint, so it ends lying where the flat map writes the label (a lying
card and a body stay as they are); rings, name tags, callout tags and embers fade over the morph's second half
(`e` past 0.5); the fog's planes come down with the heights, the upper two fading out, so one plane lies on the floor
at the end, drawn from the fog layer's canvas as the flat fog layer draws it; the least light of a light-giving cell
(0.75) and of a card (0.5) eases to none, so a cell is lit at the end as the flat light layer lights it; every point
of the level outside the window is mixed toward the map's background (the node's `bg`) over the morph's second half,
so at `M` nothing of the level shows beyond the window. Toward 3D all of it plays backwards.

**The handoff: the tactical view shows through.** From `M` to 1 the 3D canvas (and its labels' layer) fades out by
its CSS opacity, the camera held at the end pose; under it the flat map is the real, live tactical view (toward the
tactical view) or the still of it (toward 3D). At `M` the cells of both are on the same pixels and the same floor
drawing, light and fog, so a pixel that is the same in both doesn't change; what does is what the two views draw
differently: a card lying on its footprint becomes the label, the rulers and the flat callouts come in, and the
floor's glyphs go from a texture read at three times the page's ratio to the page's own drawing (a grey level or two
on the edges of letters). At 1 the 3D canvas is gone (unmounted, as now) and the page shows only the flat map: the
seam is exact by construction. *Alternative considered:* drawing the flat canvases into a texture laid on the floor
for the last frames: the same picture, a copy of each canvas every frame and a second set of blend rules in a shader,
for no gain over the page compositing the real canvases. *Why the morph doesn't end on the flat `cells` texture:* the
3D floor would then show labels under folding cards (each fighter twice) for the whole fold.

**Input during the transition.** A key ends it at its destination (the camera at that end's pose, the 3D canvas gone
or opaque) before the key is sent, except the view key (above). A press or a wheel turn on the map ends it the same
way and is then taken by the view it ended in: toward the tactical view the 3D canvas takes no pointer events from
the start, so the press reaches the flat canvas, whose mousedown already settles the maps; toward 3D the 3D canvas
ends the transition and then picks with the 3D camera. Pointer moves send nothing while it runs (no hover on a moving
camera). A `play` arriving ends it at its destination, then plays there. A new pane size or a `cam` change during it
is followed: the poses are computed from the current layout on every frame.

**Where it doesn't run.** The switch must be `3`'s: the node's `cw` is 2 before and after (the overview's `cw` is
1, so `z` stays a switch at once) and the 3D view draws (`drawing3d`; without WebGL2 the client sent `no3d` and the
host draws the window: nothing changes on the page). The first node of a map (a fight opening) has no view before it.

**Test hooks.** On the 3D canvas's dataset: `morph` (`toward,p`: `tactical` or `3d`, `p` to three places; empty at
rest); `window.__fights.holdMorph = true` stops a transition at `M` (the end pose, the 3D canvas opaque) until it is
set false, so a browser test can read the 3D canvas's pixels at the handoff (the canvas keeps its drawing:
`preserveDrawingBuffer`); on the still canvas `still` (the flat canvas's `draws` when it was taken).

## Risks / Trade-offs

- [The flat canvases repaint before the still is taken, and toward 3D the first frame shows the level drawn flat]
  → the still is drawn in a pre-effect; a browser test asserts the flat canvas's `draws` hook equals the still's.
- [The 3D canvas's buffer is capped at 2 device pixels a CSS pixel; on a ratio-3 display the end frame is coarser than
  the flat map] → accepted: the seam shows as a sharpening at the handoff there; desktop displays are 1 to 2.
- [A canvas on a fractional device pixel: the page resamples the flat canvas there, the 3D projection doesn't] → the
  layout uses the flat canvas's measured place; within half a device pixel, which the handoff's fade covers.
- [Building the 3D scene of a large level takes frames before the transition can start toward 3D] → the clock starts
  at the first render; the still covers the wait, so the press shows nothing for those frames.
- [Fog density: three planes coming down versus the flat layer's one] → the upper planes fade out; checked by eye on
  a foggy fixture, the pixel test samples a fog-free room.
- [A patch toward the tactical view lands on the held scene] → it doesn't: the held scene keeps the last 3D node for
  under half a second, and the live flat map under it has the patch at the handoff.

## Open Questions

None left. Decided: the key's description "3D / tactical view" and the notices "3D view" / "Tactical view"; the
transition is not a setting (no way to turn it off); the overview keeps its switch at once.

## What changed in practice

- **The tactical sheet.** Projecting the same corners was not enough for a pixel-identical end: the floor's texture is
  minified about three times at the end pose, so its glyphs came out blurred and up to half a pixel off (82% of the
  pixels equal on the first try). The window's bare floor is now drawn by a MapCanvas of its own with the flat map's
  zoomed metrics and the flat canvas's characters, lines and offset (its own Ground instance), laid on a quad just
  over the floor (`SHEET_Y`), faded in with the outside mix, and read texel for pixel (nearest filtering) once the
  morph's shape is at its end. The floor and the tops also supersample (an `AREA` define, 3x3 reads) while they
  flatten, which softens the minification during the move. The sheet's liquids don't animate (it is redrawn only when
  the floor changes).
- **Device pixels.** Two placements had to be matched to what Chromium does: the 3D canvas is nudged inside its box
  onto a whole device pixel and shown `pixelated` (a WebGL canvas at a fraction of a pixel is resampled by the page);
  the flat canvas's box is read as the page shows it, measured at pixel ratios 1, 1.25, 1.5, 1.75 and 2: across from
  its left edge rounded to its right edge rounded, down from its top floored to its bottom floored, its buffer
  stretched over that box (`flatBox()` in Map.svelte replaces the design's "corner": the size matters too).
- **What fades.** Beyond the rings, tags and callouts: the actor marker, the cards' shadows, the embers, the floor
  halos, the cracks, the shots and every effect piece of map3d/vfx (a `fade` uniform on their materials). The fog's
  bottom plane comes down to the floor, the upper ones fade out.
- **The pitch for the browser test** is read from the `view` hook's matrix (no separate hook).
- **The still** draws each visible flat canvas with its blend as the composite operation; the fire's WebGL canvas
  (shown only while flames burn) keeps no drawing buffer, so the still may miss its flames for the few frames it
  shows; accepted.
- **Measured handoff** (light plain room, the end held, the 3D canvas against the flat map, all pixels of the map's
  box): 99.6% equal at ratios 1 to 1.5 (the rest is the fighters: the folded card against the flat glyph), 98.4% at
  ratio 2 (where the page squeezes the flat canvas by a row its own way); in a dark room 98.4% within 12 levels (the
  3D light against the flat light layers). The pixel test samples the bare floor and a wall at ratio 1: 99.9% equal,
  every cell's mean within 6 levels, the wall's edges at 0 px.
