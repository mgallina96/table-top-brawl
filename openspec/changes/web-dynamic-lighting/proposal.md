## Why

The web map's lights are baked into the cells' backgrounds by the server: a flat, square brightening within `light: N`
of each legend light, and on a dark map every cell outside that square a fixed shade darker. Nothing flickers, nothing
casts a shadow, a fireball lights nothing, and a few lava pools can't light a cave. A prototype (branch
`changes/dynamic-lighting`, `web/client/proto/`) tried looks, falloffs, shadows, flicker and an adaptive eye on the
real client; the user picked a look ("Chosen": smooth light, a long falloff, hard shadows, the eye adapting to the
scene and to flames and flashes) and measured it at well under a frame.

The rules' darkness must follow the light: with a long falloff the old square of lit cells and the picture disagree,
so what looks dark has to be what the rules call dark.

## What Changes

- **One light model, in the engine.** A light of radius N reaches 3.5 × N cells (round, between cell centres), bright
  in a core of 0.6 × N and fading as an inverse square windowed to zero at the reach. Walls (opaque cells) stop it;
  a cover cell lets part of it through (cover 1: 65%, cover 2: 30%); lights on the same cell or next to each other add
  up. The model's numbers live in one place in the engine and are sent to the client.
- **The rules follow it.** On a dark map a cell is lit when its light level is at least 0.1 (for a lone light of
  radius 3: up to about 4 cells straight out, so the old square's corners stay lit). The darkness defense, the AI's
  liking for unlit cells and the terminal's unlit shading use the new lit cells. Fighters never block the rules'
  light. Tilesets' lights still never count (no shipped tileset has one).
- **The web client draws it on the GPU.** For a session with ground layers the server stops baking lights and the
  unlit shade into the cells and sends the map's light data (its bounds, walls, cover, lights, the model's numbers and
  the rules' lit cells). A WebGL2 pass works out the light at 4 × 4 samples per cell with hard shadows (fighters block
  half), upsamples it smoothly and lays two outputs over the map, fog and effects included: a darkness (multiply) and
  a glow (screen). Walls are never lit. Fire, lava, water, neon and strobe lights flicker (stepped at 20 Hz). A fiery
  area's cells light the map while they burn. On a dark map the eye adapts to the light it sees (shadows included),
  flames and flashes included. A map that isn't dark is never darkened: its lights only glow.
- **No WebGL2:** the client shades a dark map's unlit cells at the ambient level and draws no other light.
- The terminal (Textual) keeps its baked drawing, with the new lit cells.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `grid-movement`: "Darkness" (the lit cells from the light model).
- `web-mapview`: the map's light drawn on the client (new requirements: the light's data, the light pass, the eye,
  the fallback).

## Impact

- Engine: the light model and `lit_cells()` (`src/fights/engine/resolve.py`, or a new engine module it uses); the AI
  reads the lit cells as before, its frozen snapshots refrozen if its choices move.
- Presenters: `src/fights/present/map/draw.py` (`map_text()` with `floor_flag` bakes no light), `map/layers.py` (the
  light's data), `kit.py` (`Map.light`), `src/fights/web/tree.py`.
- Client: a new `web/client/src/light.ts` (the pass, the flicker, the transient lights, the eye), wired in
  `kit/Map.svelte` beside the fog and the fire; the bundle rebuilt.
- Docs: `docs/manual/maps.md` and `docs/manual/rules.md` (lights and darkness), `docs/dev/web.md` and
  `docs/dev/grid.md`. TUI screenshots of a dark map change only if their lit cells move.
- No data, state or save format change; existing maps keep their `light` and `dark` fields.
