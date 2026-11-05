## Why

A fight leaves no trace on the map: when a fighter bleeds across the room, a firebomb bursts, or someone falls, the
floor looks the same afterwards. Marks on the ground (blood, pools, scorch) and a fog layer over a map would make
fights read better at a glance. They are purely visual: they change no rule.

## What Changes

- The fight state gains `marks`: the blood and scorch marks left on the ground, in the order they were made. Like
  `turns`, the rules never read them. They are kept in `fight.state`, and they are rebuilt the same way on replay,
  undo and fork. They never fade.
- One pure function turns a turn's events into new marks:
  - a bleeding fighter's steps leave drips;
  - bleeding damage leaves blood on the fighter's cell;
  - a crit or a heavy hit leaves a spray behind the target;
  - a death leaves a pool under the body;
  - a fiery area action scorches its cells;
  - a burning fighter's steps and burning damage leave singe marks.
  The session calls it for every `act` and `upkeep` entry, both when the turn is played and when the log is replayed.
- The map draws marks as a layer between the tile's light and the overlays. Each mark tints the cell's background,
  and on an empty floor cell it shows a faint glyph. When marks share a cell, the newest one shows. Marks are drawn
  at 0.65 opacity by default, and a tileset can change that and the colours (`marks`). A blocking cell never gets
  a mark.
- Maps and scenarios gain `fog` (`density`, `color`). It is drawn as a veil over the map's content, under the cursor
  and the selection, and it drifts one step a second while the map is showing. Fog never changes sight or any rule.
- The editor's map form and scenario form get the fog fields. The manual's map pages describe marks and fog.
- The web front end gets all of this through the cells it already copies. The richer canvas drawing is the separate
  change `web-ground-layers`.

## Capabilities

### New Capabilities

- `map-effects`: ground marks (what makes them, how they are kept, how they are drawn) and fog (the map and scenario
  field, how it is drawn and moves), all display only.

### Modified Capabilities

- `fight-state`: the fight state file keeps `marks`.
- `editor`: the map form and the scenario form edit `fog`.

## Impact

- Engine:
  - `src/fights/engine/state.py`: a `marks` field on `FightState`.
  - `src/fights/engine/session.py`: `state_record()`, `state_from_record()`, `_play()`, `upkeep()`, and the `act`
    and `upkeep` operations in `OPS`.
  - A new module `src/fights/engine/marks.py`.
  - `src/fights/engine/schema.py`: `fog` on `Map` and on `Scenario`.
  - `src/fights/engine/tilesets.py` and the tileset lint (`balance.lint_tileset()`): the `marks` keys.
- Drawing:
  - `src/fights/present/map/draw.py`: the marks layer in `draw_cell()` and `_ground_content()`, and the fog pass in
    `map_text()`.
  - `src/fights/present/map/state.py`: the fog's clock.
  - The fight board passes the marks and the fog to `map_text()`.
- Editor: the map form and the scenario form (`src/fights/present/editor/`).
- Docs: `docs/manual/map.md`, `docs/manual/maps.md`, `docs/manual/scenarios.md`, `docs/dev/engine.md`,
  `docs/dev/ui.md`.
- No AI decision changes, because the rules never read `marks` or `fog`. The frozen AI snapshots stay as they are.
