## Context

After `ground-marks`, the fight state holds the marks. `map_text()` draws them, and the fog, into each cell, and the
web host copies those cells to the browser's canvas (`web/client/src/grid.ts`, `MapCanvas.paintCell()`: the
background, then the glyph, with lines and shades as shapes). Motions go as one `play` message, and a field change
on the `Map` node redraws it whole and ends the frames (`web-mapview`, "Animation played on the client").

The prototype (https://claude.ai/artifact/FD2yEKqHVKjaFdrKyT9Yfc; the source is this change's
`prototype.html`) settled:
- the shapes;
- the paint order: background and floor glyphs, then soot, then blood, then the other glyphs, then the glow;
- the per-kind offscreen images;
- newest on top;
- the 0.65 opacity;
- the raised-cell cut-out;
- the fog made of two pre-blurred tiling textures.

## Goals / Non-Goals

**Goals:**

- The same marks as the state's, drawn as shapes in the browser, the same for every viewer and every reload.
- Arrival animations and drifting fog on the client's own clock, with no server traffic for them.
- Clients that don't draw layers, and the TUI, unchanged.

**Non-Goals:**

- Marks on the TUI or in the cells beyond `ground-marks`.
- A setting to turn the animations off.
- Lighting the marks by the map's lights (multiply blending was considered; it can come later).
- Marks charring the top of a raised cell.

## Decisions

### Capability in the hello, not a guess

The client adds `layers: 1` to its `hello`. `server.session_for()` keeps it on the session, and the session's
presenters read it from their host. With it on:
- the map is drawn with `marks=()` and `fog=None`, so the cells hold neither;
- the `K.Map` node carries `ground`, `raised`, `living`, `fog` and `mark_style`;
- `MapState`'s fog clock doesn't start.

Without it, nothing changes, so old bundles and the side-by-side tests still match Textual cell for cell.

Alternative considered: always sending both the cells and the data, with the client painting over the cells. That
would draw each mark twice (the cell tint, then the shapes) and the fog twice.

### The data on the `Map` node, in map-text cells

All positions are in the node's own cell grid (columns and rows of its text, the window's first cell at 0,0, the
offset aside), so the client never needs the map's coordinates:

- `ground`: a list of `[col, row, kind, seed, dx, dy, ocol, orow]`, newest last, for the marks inside the window and
  one cell round it, so shapes spill across the window's edge. `dx`, `dy` are 0 without a direction; `ocol`, `orow`
  are -1 without an origin.
- `raised`: the window's blocking cells, `[col, row]` pairs.
- `living`: the cells of the living fighters on the shown level.
- `fog`: `{density, color}` or null.
- `mark_style`: `{opacity, blood, scorch}` from the tileset.

The overview (one character a cell) sends none of these and keeps the cells as `ground-marks` draws them.

### A floor flag on cells

`Cell` flags gain `16` (FLOOR): set by the renderer when the cell's text is the tile's own glyph on a floor cell with
no content. `paintCell()` becomes:
1. the background;
2. the glyph when it is FLOOR;
3. this cell's slice of the composed mark image;
4. the glyph otherwise.

Patches stay per cell: a changed cell repaints its own slice. The same paint applies to a `play` frame's cells.

### Shapes: seeded, in cell units, one image per stack step

`ground.ts` builds one element per mark from `rng(seed)` (mulberry32), in cell units, with an `under(g, age)` and an
optional `over(g, age)`, as the prototype does:

| Kind | Shape |
|---|---|
| `drip` | an ellipse, `rx = 1.35 × ry`, along `dir`, with satellites on a big one |
| `spray` | a fan of 26 droplets round `dir` |
| `blood` | 6 lobes |
| `pool` | 11 lobes with a darker rim |
| `scorch` | soft soot blobs, streaks, flecks, ash and charred specks. With an origin, it is drawn once per origin as a radial burst of radius `1.6 × max(1, its cells' extent)`, not per cell |
| `singe` | a small soft stain |

The elements are composited in the stack's order. A run of marks of the same kind is drawn into that kind's offscreen
image (so overlapping drops merge instead of darkening), cut out on the `raised` cells with `destination-out`, then
drawn on the map image at `opacity` (blood also × 0.92). So the newest is on top, and a run of one kind is one layer.
The composed image is redrawn only when `ground`, the size, the zoom or an arrival changes.

Alternative considered: one image per kind (blood always over scorch). The user chose newest on top.

### Arrivals on the client's clock

The client keys each mark as `kind:col:row:seed`, shifted by the window's offset in map cells, so panning isn't an
arrival. A key not in the previous `ground` of the same node starts at `age = 0`; marks present at the first draw
start fully arrived. The arrival behaviour is the prototype's:
- blood colour goes from `rgb(150,14,22)` to `rgb(78,8,12)` over 7 s;
- a pool grows over 2.4 s;
- a spray flies out over 0.25 s;
- a scorch with an origin flashes a glow that peaks at 0.15 s and decays by `exp(-1.3 t)`, with sparks for up to
  2.8 s, and also lights the fog over it.

While any mark is younger than 10 s, the map repaints on `requestAnimationFrame`. After that it repaints only on a
change.

The host holds a `ground` change back while a motion plays, and sends it in the patch the motion's end brings, so
the frames aren't cut short and the walk plays before the blood lands.

### Fog on its own canvas

`fog.ts` makes two 256 px tiling textures of soft blobs (fixed seeds 11 and 29) in the fog colour:
- the first is drawn at a scale of `cell / 14`, moving `(0.35, 0.06)` cells a second;
- the second at `cell / 24`, moving `(-0.2, 0.12)`;
- under both, a base haze of `0.16 × density`;
- round each `living` cell, the fog is thinned with a soft `destination-out` gradient (0.5 at the centre, 2.4 cells).

The canvas is absolutely placed over the map's canvas, takes no mouse events, and pauses with
`document.visibilityState === "hidden"`.

### Reduced motion

The client never reads `prefers-reduced-motion`. That was the user's call: their Windows has animation effects off,
and they still want the effects.

## Risks / Trade-offs

- [The browser's cells no longer match Textual's when layers are on] → The parity requirement is changed to compare
  them with the marks and the fog left out, which is exactly what the server sends. The side-by-side tests run
  without `layers`.
- [A held-back `ground` makes the marks lag the cells by one motion] → Intended: the walk plays, then the marks land.
- [Canvas cost on a big zoomed map] → The marks are composed only on change, and the fog is two pattern fills a
  frame.
- [Fog thinning round fighters reads as dark halos on light fog] → The thinning is soft (0.5). It can be tuned
  after play.

## Migration Plan

None. A bundle without `layers` keeps the old behaviour, and the server rebuilds the committed bundle in this change.

## Open Questions

None.

## What changed in practice

Decided while implementing, where the artifacts left a gap:

- **`ground_marks=`, not `marks=`** (ground-marks' own name): a layers map is drawn with
  `map_text(ground_marks=(), fog=None, floor_flag=True)`.
- **The hello comes after the first screen.** A session pushes its first presenter when it is made, before the
  server reads the hello's `layers`, so `Session.set_layers()` draws every map of the stack again when the flag
  changes. Presenters read it as `Presenter.layers` (the context's `layers`; Textual's and the harness's contexts
  have none, so they draw the marks in the cells).
- **Which maps carry layers:** the fight's map, the placement map and the replay viewer's map (the only maps that
  draw marks or fog). The editor's maps draw neither, so they send no layers.
- **The replay viewer** now passes the state's marks and the map's fog (`fog_of(grid)`: the viewer keeps no
  scenario) to its cells for an old client, still (no fog clock), and sends layers for a new one. It was a small step
  on the same path.
- **Rulers:** the node's cell grid includes them, so the window's first cell is at column `ruler[0] // 2`, row
  `ruler[1]` (0, 0 without rulers, as the spec's example).
- **No origin is -1, -1** as specified; an area's origin exactly one cell up and left of the window reads as none, and
  that burst is then drawn per cell. Accepted: it is a corner case of a corner case.
- **Arrival keys are `kind:seed`, counted** (two copies of a key arrive in order), not shifted by the window's
  offset: the seed already hashes the mark's map cell, so panning replays nothing and the client needs no map
  coordinates. Showing another level shows its marks arriving (they are new to the node).
- **"A run of one kind" is a run of one layer:** blood (drip, spray, blood, pool) or soot (scorch, singe), as the
  prototype groups them, so a pool and the drips round it merge; the newest run is on top.
- **The shapes per kind** (the prototype drew a story, not kinds): a drip is two or three drops along `dir` in its
  cell; a spray flies from the struck fighter's side (half a cell back along `dir`), all round with no `dir`; a scorch
  without an origin (a bottle's landing) is a smaller burst (0.9 cells) with a glow and no sparks; a singe is the
  prototype's burning step with its small glow. An area's burst has the radius of the design (1.6 × extent) and
  lights the fog with a glow of 2.2 × its radius.
- **Tileset colours:** `mark_style.blood` and `scorch` shift the prototype's colours by their distance from the
  defaults (`#6a0d0d`, `#060403`), so the default tileset draws exactly the prototype's.
- **The light image** (glows, sparks, the sheen on blood) is composed apart and added to each cell's slice with
  `lighter`, after the glyph; the marks' image is cut on raised cells, the light isn't.
- **The fog canvas** is placed at the map canvas's offset in its box (the box is `position: relative`) and clipped to
  the node's cells, so a small map's padding stays clear.
- **Client tests on a real canvas:** `@napi-rs/canvas` is a new dev dependency; `ground.ts` and `fog.ts` take a canvas
  maker so Vitest reads pixels back. "Reduced motion" is tested with `matchMedia` stubbed to report it, and a check
  that the sources never call `matchMedia`.
- **`RULES` unchanged:** the new pytest tests are in `tests/test_web_mapview.py`, a core file that every selection
  runs, and the new client tests are Vitest's (`npm test`), which pytest doesn't select.
