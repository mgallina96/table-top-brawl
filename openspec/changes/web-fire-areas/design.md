## Context

The pieces this change builds on:

- **Area actions:** `R.area_cells()` gives an area's cells. Walls stop it (line of effect through `sees()`), and
  blocking cells and the actor's own cells are never in it. `AreaStruck` carries `actor`, `shape`, `origin`, `cells`
  and `caught`. A cone's origin is the actor's cell nearest the aim; a burst's is the aimed cell; a line starts next
  to the actor.
- **Fiery actions:** `marks.fiery(state, actor, action)` (ground-marks) says whether an action sets targets
  `burning`, through its steps or the held object's `inflicts`. It already decides which areas leave `scorch` marks
  with an `origin`.
- **The web's motion:** a turn's motion goes to the client as one `play` message: frames of cell patches with their
  milliseconds (`web-mapview`, "Animation played on the client"). The server ends the motion when the frames' total
  time has passed, and a `ground` change is held back until then (`Session.hold_ground()`), so marks arrive after the
  motion.
- **The client's canvases:** the client already draws a fog canvas over the map (`fog.ts`) and seeded shapes in
  `ground.ts`. The scorch with an origin is drawn as a radial burst of radius `1.6 × extent`, so a cone's scorch
  makes a circle round the dragon.
- **Cover:** walls stop areas, and the user is fine with that; cover keeps adding to the defence. No rule changes.

## Goals / Non-Goals

**Goals:**

- Flames that start at the origin and spread over exactly the area's cells, in the attack's direction, for every
  fiery area in a browser that draws ground layers.
- A scorch the shape of its area.
- No rule, AI or TUI change.

**Non-Goals:**

- Animations for areas that aren't fiery.
- A TUI fire animation.
- Smoke that stays, and fire that keeps burning on the ground.
- Changing how cover works.

## Decisions

### Effects ride on the `play` message

`PlayMessage` gains `effects: [{at, kind, origin, cells, aim}]`:

- `at`: milliseconds from the start of the motion;
- `kind`: `"fire"`;
- `origin`, `cells`: in the map node's cell grid, as `ground` is (the window's first cell at 0,0), with cells
  outside the window kept (one cell round it), so flames run in from the edge;
- `aim`: the cell the attack was aimed at, or null for a burst.

The server builds them from the outcome's `AreaStruck` events whose action is fiery. `at` is the end of the frames
of the move before the action. `build_animation()` adds a hold of `FIRE_MS` (900 ms) after that point, so the
server's motion clock and the hit flashes wait for the flames, and the scorch arrives after them.

Alternatives considered:
- A separate message: it would need its own clock and could drift from the frames.
- A `Map` node field: a field change redraws the map and cuts the frames short.

### The flame front follows the area's distance from the origin

`fire.ts` gives each cell of the effect a start delay of `distance(origin, cell) × STEP` (Chebyshev, the area's own
metric), so the fire spreads out from the origin. A cell then flares for about 450 ms and dies down.

- For a cone and a line, the origin is at the attacker. The flames are drawn as tongues pointing along
  `aim - origin`, so the fire visibly flows away from the dragon.
- For a burst, the tongues point outward from the origin.

Cells are drawn as soft additive blobs (`lighter`), orange to yellow. Each cell's blob is clipped to that cell and its
neighbours in the area, so the flames never show on cells the area didn't reach: behind a wall, behind the dragon.
The pattern of tongues and flicker is seeded from the effect (its origin and cells), like the marks' shapes.

The flames are drawn on an effects canvas over the map canvas, under the fog canvas, and also brighten the fog over
them, as a scorch's arrival glow does. It takes no mouse events, and it's cleared when the effect ends.

### The scorch covers the area's cells

`ground.ts` draws a run of `scorch` marks that share an origin as one stain built from the run's cells:

- soft soot blobs on each cell, merged into one layer as runs already are;
- darker toward the origin, as `1 - distance / (extent + 1)`;
- the streaks pointing away from the origin.

It is clipped to the run's cells, feathered by about a quarter of a cell. A burst's run looks much as it does now,
since its cells surround the origin, and a cone's is a wedge in front of the dragon. A `scorch` with no origin (a
bottle's landing) keeps today's small burst.

### Who sees it

Only a session whose client draws ground layers (`layers: 1`) gets `effects`. The TUI and older clients get the
same frames as today, plus the hold, which is just the last frame lasting a little longer. The hold is the only
change for them; it's 900 ms and is cut short by any key, as frames are.

## Risks / Trade-offs

- [A hold in the TUI's motion for flames it doesn't show] → It's short and skippable. If it's annoying, the hold can
  apply only in a layers session; record that choice in the implementation.
- [Flames over many cells cost frames on a big zoomed map] → They're additive blobs from a cached sprite, and the
  canvas is cleared when the effect ends.
- [A dragon's cone and a turn's other effects at the same moment] → `effects` is a list, and each one plays at its
  own `at`.

## Open Questions

None. The user decided that every fiery area animates, with direction, from the origin into the area, and that cover
rules stay as they are.
