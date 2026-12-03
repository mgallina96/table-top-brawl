## Why

The ghouls fight only up close: a claw, a maul, a sweep, a shriek. The user wants them to spit acid: a small cone that
burns whoever it catches at once and leaves the floor coated, so the fight keeps hurting after the spit. Nothing in the
engine can lay ground that hurts for a while and then goes away: map cell effects are fixed map data, ground marks are
display only, and there is no `acid` damage type. The new mechanic is the **spill**: an effect laid on cells during a
fight, carried in the fight state, that hurts whoever enters it and dries after a set number of turns, leaving an etch
on the floor.

## What Changes

- **A new damage type `acid`** (not physical, so soft ground doesn't soften it); `immune` / `resistant` /
  `resist_acid` come with it as they do for every type.
- **A new effect step `spill`** (in an area action's `always`): it coats every floor cell of the area, hit or miss,
  with a spill of a `kind` (`acid`, the only one for now). The step says everything about the puddle: `turns` (how long
  it lasts), `check` (`{stat, dc}`, END by default), `damage` (dice), `damage_type` (default `acid`) and
  `damage_also`. A cell holds one spill: a new one replaces the older.
- **Spills are part of the fight state** (`FightState.spills`): saved in `fight.state`, replayed, undone and forked
  with the fight; an older `fight.state` loads with none.
- **When a spill hurts**: on every spill cell a fighter enters on their own move (each cell crossed, its own check), on
  a cell they are shoved, dragged or thrown onto, and on the cell they **start their turn on** (a skipped turn too):
  being spat on and standing there counts as entering. One check per cell per fighter per turn. A met check
  (d10 + stat >= dc) avoids it; otherwise the damage goes through `hurt()` (immunity and resistance apply). It is a
  `TerrainEffect`, so the narrator, the log and the AI's stop rules read it as they read a cell effect.
- **Drying**: a spill counts down at the end of its spitter's turns (played or skipped); once the spitter is dead or
  gone, it counts down at the end of every turn. At 0 it dries: a `SpillDried` event, and the session leaves an
  **etch** mark (a new ground-mark kind) on each of its cells.
- **The AI** sees spills: walking through one it isn't immune to costs it what the check and damage are worth,
  starting a turn in one makes it want to leave, and the spill step is worth the foes it leaves standing in acid.
- **The browser**: the spit plays as a green spray from the spitter across the cone (with the motion, as fire areas
  do), the puddles are drawn as a sickly acid film (the wet-surfaces film, inked acid, with a slow fizz, thinning as
  it dries), a fighter burnt by a puddle gets a puff of fizz, and a drying puddle fades out over its new etch: pitted,
  bleached, corroded floor.
- **Data**: `acid_splash` for the Ghoul, the Ghoul Alpha and the Ghoul Omega; every ghoul (the Ravager too) is
  immune to acid.

## Capabilities

### New Capabilities
- `spills`: effects laid on the floor during a fight: the `spill` step, the state, what triggers a spill, drying, the
  etch mark, the AI, the narration and the browser's drawing.

### Modified Capabilities
- `damage-types`: the type table gains `acid`.

## Impact

- Engine: `vocab.py` (`acid` in `DAMAGE_WORDS`; `start` beside `EFFECT_WHEN` for the event), `schema.py` (the
  step's params), `steps/` (the `spill` step class and its registry line), `state.py` (`spills` on `FightState`,
  `Scene`, thaw/freeze/view), `resolve.py` (the triggers in `enter_cell()`, `terrain_effects()`, the turn's start in
  `_resolve()` and `upkeep_scene()`, the drying at the end of the turn, the `hazards` short-cuts that must now also
  look at spills), the migration chain, `events.py` (`SpillLaid`, `SpillDried`), `marks.py` (`etch`),
  `narration.py`, `ai.py` / `expect.py`, `balance.py` (`arrange()` for the step).
- Web: `present/map/layers.py` (the node's `spills`), `kit.py`, `web/tree.py`, the animation (`build_animation()`'s
  spray frames), `web/client/src/` (the acid film beside `wet.ts`, the spray beside `fire.ts`, the etch in
  `ground.ts`), the bundle.
- Data: `data/settings/base/common/creatures/monsters.json` (the action, the immunity); the skill's
  `build_character.py` (the type).
- Docs: the manual (the generated step, event and damage references; the page on cell effects and hazards; the
  creatures page), `docs/dev/engine.md`, `docs/dev/web.md`.
- Tests: the spill rules (`tests/test_spills.py`), validation, the AI, narration, the web node and the client.
