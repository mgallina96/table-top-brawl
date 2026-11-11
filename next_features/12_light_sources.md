# 12. Light that fighters carry or see by (2026-11-11)

Ideas the dynamic lighting opens up (`web-dynamic-lighting`). They're out of scope for now, and none is a change yet.

## Where things stand

- **The rules:** the engine's light model (`src/fights/engine/light.py`) lights a dark map's cells from its legend
  lights only. `R.lit_cells()` gives the darkness defense, the AI's liking for unlit cells and the terminal's
  shading.
- **The picture:** the web client draws the same model on the GPU (`web/client/src/light.ts`). The UI (selection
  shading, cursor, paths, callouts) stays under the darkness on purpose: a pitch-black area is as hard to navigate for
  the player as for the fighter.

## Ideas

- **Dark vision:** a sheet or creature trait that ignores the darkness defense for its own shots and throws. Perhaps
  it also sees the map lit around itself, which needs a per-viewer picture: whose turn it is, or the player's side.
- **Carried lights:** a flashlight, a torch or a lantern as an object, held or worn.
  - The rules: the light moves with its holder, so the light levels depend on the state, not only the map. Today
    they're cached per map, so this needs a per-state layer on top.
  - A flashlight could be a cone: a direction, kept as the fighter's facing or their last move.
  - The client: lights would come from the fighters as well as the map's `light` field.
- **Lights going out:** breaking a lamp, a spent torch, a fire that dies down. These need the legend lights to change
  with the trap state or the fight state.
