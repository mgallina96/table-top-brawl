## Why

Every fighter stands on exactly one cell, so a dragon, a bear and a rat take the same room, and size exists only as
the tags `small`, `medium` and `large` that one action reads (`hold_creature`: a large actor, a small or medium
target). A big creature can't block a corridor, be surrounded by four people or be kept out of a narrow alley, and
nothing stops a person from throwing a cyclops. Size should be a real attribute that decides how much room a fighter
takes and what can be done to whom.

## What Changes

- **A `size` on sheets and creatures**: `small`, `medium` (default), `large` or `huge`. The footprint follows from it:
  small and medium take 1 cell, large a 2×2 square, huge 3×3. `position` stays the footprint's top-left cell, so
  files and fight states keep their shape.
- **BREAKING (data, migrated):** the tags `small`, `medium` and `large` are replaced by `size`. Sheets and creature
  templates are migrated on load (`medium` dropped, `small` / `large` become `size`), and the shipped data is rewritten;
  `hold_creature`'s tag requirements become size requirements through the action migration.
- **Room on the map**: a fighter's cells must all be on the map, walkable and free to stand, move or be placed there,
  so a 2×2 creature can't pass a one-cell doorway. Distance between fighters is the distance between their nearest
  cells: reach, the range bands, clinches, zone of control, flanking, sight and shots all measure that way.
- **Terrain**: an `enter` trap fires when any of a fighter's cells enters it; `stay` and `shoved` effects and soft
  ground apply when any of their cells is on one; large and huge fighters can't take stairs.
- **An engine floor**: throwing, dragging, pushing, pinning and holds refuse a target bigger than the actor in every
  action (as they refuse a fixed creature), with the reason "cyclops is too big to throw". Clinching a bigger
  creature stays allowed.
- **Size in `requires`**: `self_size` and `target_size` (`{min, max}` on the scale) and `target_vs_self` (`smaller`,
  `not_larger`, `same`, `not_smaller`, `larger`), for actions only some sizes can do or suffer.
- Size changes no dice: stats do that.
- **Screens and tools**: the fight map draws a big fighter as a block with its label; placement, the scenario placer,
  wave arrivals and `fights-resolve` place by the top-left cell and check the whole footprint; the editor's sheet and
  creature forms get a `size` field and the action form the three requirement keys.
- **The AI** paths with the footprint (it plans around gaps it can't pass) and measures threats and reach from every
  cell.

## Capabilities

### New Capabilities

- `fighter-size`: the size scale, the footprint, the engine floor on moving and holding someone bigger, and the
  size requirements of actions.

### Modified Capabilities

- `grid-movement`: footprints for standing, moving, distance, pushes, sight, terrain effects and stairs.
- `creatures`: `size` on creature templates, the size tags migrated.
- `scenarios`: presets, slots and wave fighters placed by the top-left cell with the whole footprint checked.
- `fight-screen`: a big fighter drawn as a block; placement of a big fighter.
- `editor`: the `size` field and the size requirement keys.
- `fight-ai`: paths and reach with footprints.

## Impact

- Engine: `schema.py` (`size` on `Sheet` / `CreatureTemplate`, the requirement keys), `vocab.py` (`SIZES`,
  `FOOTPRINT`), `resolve.py` (`cells_of()`, distances between fighters, `place_problem()`, `move_block()`,
  `reachable()`, `move_path()`, `push_way()`, `sees()` and shots, `enter_cell()`, `terrain_effects()`, soft ground,
  stairs, `occupant()`, `spots()`, `entry_cell()`), `steps/` (`against_bigger` on the steps that move or hold,
  `bigger_problem()` beside `fixture_problem()`, three predicates), `steps/migrate.py` (and the skill's byte-equal copy),
  a sheet and creature migration in the loaders, `ai.py` and `expect.py` (footprint-aware reach, threat and paths),
  `balance.py` (scenario and wave footprints in the lint, `scenario()` sizes).
- Data: every shipped creature and sheet (`size`, size tags removed), `hold_creature`, the skill's references and
  `SKILL.md` (size instead of size tags), `tests/fixtures/data/`.
- UI: the fight map and the editor's map views (a block per fighter), placement, the scenario placer, the forms.
- Docs: `docs/manual/characters.md`, `creatures.md`, `map.md`, `rules.md`, `actions.md` (generated keys),
  `scenarios.md`; `docs/dev/grid.md`. AI snapshots refrozen if they move (the fixtures' creatures are medium or small,
  so they should not).
