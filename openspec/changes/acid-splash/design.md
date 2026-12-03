## Context

A turn's ground hazards today are map data: a legend entry's `effects` (`schema.CellEffect`: `when` enter / stay /
shoved, an optional `check`, `conditions`, `damage` with `damage_type`, `push`, `once` traps), applied by
`enter_cell()` (each `enter` effect once per turn, on entry), `terrain_effects()` (the shoved fighters' `shoved`
effects and the actor's `stay` ones at the end of `resolve()`) and `stay_effects()` (skipped turns too), each a
`TerrainEffect`. They never change during a fight except a trap being spent. The ground's marks (`marks.py`: blood,
scorch, gore) do change, but they are the session's display data and no rule reads them.

An area action with `shape: "cone"` already exists (`vocab.AREA_SHAPES`, `_in_cone()`); fire areas already play
flames in the browser (`marks.fire_areas()`, `layers.fire_effects()`, `fire.ts`); shallow wet floors are already
drawn as a film (`wet.ts`, wet-surfaces).

The user asked for: an acid splash for the ghouls, a small cone that deals acid damage at once and surely coats the
floor; fighters walking on the acid pass an END check or take acid damage; damage and lifetime configurable in the
action; its own visual effects for the cone and the puddles; marks on the ground once it evaporates. Answers to the
questions asked up front:

- Lifetime counts the **spitter's turns** (as a condition counts its bearer's).
- Triggers: entering (on one's move, and shoved onto), and **starting one's turn on a puddle counts as entering**
  (ghouls will often spit under someone). **Every cell crossed is checked on its own**: crossing a big puddle rolls a
  check (and the damage) per cell.
- Ghouls are **immune** to acid.
- Who gets it: the Ghoul, the Ghoul Alpha, the Ghoul Omega.

## Goals / Non-Goals

**Goals:**
- A general mechanic (a spill laid by a step, kept in the state, with its own effect and lifetime), of which acid is
  the first kind: a later oil slick, a fire carpet or a caltrop scatter is a new `kind` plus its look.
- Everything about the puddle in the action's data, nothing hard-coded but the defaults.
- Replays, undo and forks rebuild spills exactly (they are rule state, unlike marks).
- The AI neither walks blindly through acid nor ignores what spitting under someone is worth.

**Non-Goals:**
- Spills from cell effects, objects (a thrown acid flask) or one-target actions: the step sits in an area action only
  for now (a later change can widen `targets`).
- Spills that spread, flow downhill, mix (acid on water) or touch the ground objects (no corroding items).
- Stains on a puddle (blood landing on acid) treated as on a wet surface: they are drawn as on dry floor.
- The terminal UI (frozen at `tui-last`): it gets nothing new to draw; the engine change must only not break it.

## Decisions

1. **A spill is rule state, not a mark.** It is read by the rules (enter, start, drying) and the AI, so it lives in
   `FightState.spills` beside `ground` and `traps`, thawed into the `Scene` and frozen back, never in `marks`. The
   record: `{"at": [x, y], "kind": "acid", "by": <fighter id>, "left": <turns>, "effect": {check, damage,
   damage_type, damage_also}}`, one per cell, in the order laid. Its `effect` is a `CellEffect`-shaped dict with
   `when: "enter"`, so `apply_effect()` applies it unchanged (the check, `hurt()`, immunity, the `TerrainEffect`). The
   effect is copied from the step, not referenced by action id, so editing or deleting the action mid-fight never
   changes a puddle already on the floor. An older `fight.state` reads `spills` as empty: an optional key, read as
   empty when absent (the `provoked_by` pattern), so no `STATE_VERSION` bump and the steps goldens don't move; if the
   implementation finds the migration chain cleaner, bump it and say so.
   *Alternative:* a dynamic legend entry in the map. Rejected: the map is a definition shared by every fight.
2. **Which cells.** The area's cells as `caught_in()` / the `AreaStruck` cells give them, less blocking cells and
   open air (no puddle on a wall or in the void), hit or miss (the step is in `always`, slot after the hits so a
   fighter caught in the cone takes the splash's damage and is not also checked by the puddle that same turn). A cell
   already holding a spill gets the new one in its place (fresh `left`, the new effect, the new spitter).
3. **Triggers, once per cell per turn.** A turn keeps the set of (fighter, cell) spill checks already made
   (`ev.scratch`, or the trail): entering on one's own move (`enter_cell()`, per cell: unlike a map effect, which
   applies once per turn whatever the cells), shoved / dragged / thrown onto (`terrain_effects()`'s `shoved` walk), and
   the start of the turn (`_resolve()` after `start_turn()`, and `upkeep_scene()` for a skipped turn: an unconscious
   fighter lying in acid burns). No `stay` trigger: with "starting counts as entering" and one check per cell per turn,
   a stay check would only repeat one made that turn or the next. The start check comes before the free move, so a
   fighter can't step out first. A spill doesn't stop a move by itself; `stopped()` still ends a move when its damage
   downs the mover. The `TerrainEffect` carries `when` "enter", "shoved" or "start" (`start` added for the event and
   the narration only; a map effect can't use it) and `feature` the spill's name ("acid").
4. **The check is rolled whatever the defenses**: rolls never depend on the target's defenses (damage-types), so an
   immune ghoul crossing its own acid rolls `cell_check` and takes nothing. The roll keeps its name `cell_check` and
   the damage `cell_damage`, so scripted tests read as for any cell.
5. **Drying.** At the end of a fighter's turn (`end_turn()` path of `resolve()` and `upkeep_scene()`), each spill
   `by` that fighter counts down by 1, and, if the spitter is dead (`dead()`) or not present, each of theirs counts
   down at the end of every fighter's turn instead. A spill laid this turn doesn't count down this turn (as fresh
   conditions don't). At 0 it is removed and one `SpillDried(kind, cells, by)` is emitted per kind and spitter for the
   cells that dried together. Faster drying for an orphan is accepted: the rules don't know the turn order.
6. **The etch is a mark.** `marks.stain()` turns `SpillDried` into an `etch` on each cell (a new entry of
   `marks.KINDS`, `round` and `seed` as any). Like every mark it is made by the session, so replay and undo rebuild it,
   and it stacks.
7. **The AI.** `hazard()` and the path costs learn spill cells: for a fighter not immune to the spill's damage type,
   a cell's cost is the effect's expected harm (the check's fail chance, `fail_chance()`, times the damage's mean,
   resistance halving it), per cell crossed; starting the turn in one makes staying put cost that much again. The
   spill step's `expected()` is the expected harm to each foe left standing on a coated cell (they will be checked at
   the start of their turn), so a ghoul prefers to spit under people. Short-cuts that test `grid.get("hazards")` to
   skip the hazard work must also look at the scene's spills. Refreeze the AI snapshots if they move.
8. **Narration.** `SpillLaid` gets a clause in the area's line ("and the floor hisses with it"); a puddle's
   `TerrainEffect` reads like a cell effect's ("X splashes through the acid, and it eats at them", "X's feet burn in the
   acid"; a met check: "X picks a way through the acid"); `SpillDried` gets a short beat ("the acid fizzles away").
   No digits, no "turn".
9. **The browser.**
   - *The node*: a layers client's map node gets `spills`: `{acid: [[col, row, left, turns], ...]}` in the node's
     cells (as `wet` is), `turns` being the spill's laid lifetime so the film can thin.
   - *The spray*: an area action with a `spill` step (`marks.spill_areas()`, as `fire_areas()`) adds a frame of
     SPRAY_MS (about 450 ms) to the motion: green droplets in a fan from the spitter's mouth across the cone's cells,
     with a little scatter past the edge, on the effects canvas (beside `fire.ts`, its own module `acid.ts`). The film
     fades in where the spray lands, at the end of the frame.
   - *The film*: `wet.ts`'s field and film (one puddle over adjacent cells, ragged fbm edge), inked acid: a sickly
     yellow-green (`#9ccc2c` dark tileset / `#6a9a10` light), a darker olive rim, composited a bit stronger than water
     (0.45). Unlike water it **fizzes**: a few small bubbles per cell rise and pop, seeded per cell, stepped at most
     every 120 ms (cheap: the film itself is cached; only the bubbles redraw). Its alpha scales with `left / turns`
     (down to 0.5 at the last turn), so a puddle visibly thins before it dries.
   - *A burn*: a puddle's `TerrainEffect` with damage gets a puff of pale green fizz on the fighter's cell (a short
     effect on the frame of that move).
   - *Drying*: the film fades out over 800 ms, revealing the etch that `SpillDried` added at the same time.
   - *The etch*: a pitted, bleached patch: irregular pocks of pale grey-yellow with dark corroded rims, its shape
     from the mark's seed, one per cell, no `dir`. It ages like scorch (mark-ageing).

## Risks / Trade-offs

- [Per-cell checks make a big puddle brutal] → it is what was asked; the action's numbers (dc, dice, cone size) are
  the dial. The AI pays it per cell too, so it walks around.
- [The start check adds a roll at the start of turns] → only when a spill is under the fighter: fights without spills
  draw exactly the dice they did, so seeded results and the frozen snapshots stay unless the hazard short-cut change
  moves them.
- [A new state field touches thaw/freeze/view, the record and the AI's view] → the invariants' random fights cover
  "the input state is unchanged"; a test round-trips a state with spills through `fight.state` and the log.
- [Fizzing costs paint] → only the bubbles animate, at a low step rate, and only while a puddle is in the window.

## Data

The action, copied on the three ghouls (numbers are the implementer's starting point; tune by play):

```json
{"id": "acid_splash", "name": "acid splash", "category": "dirty", "target": "area",
 "description": "hawks up a gout of burning bile and spits it in a spray, spattering whoever is in front and the floor around them",
 "area": {"shape": "cone", "size": 2}, "cost": 4,
 "roll": {"attack": "AGI", "defense": "AGI"},
 "on_hit": [{"step": "damage", "dice": "1d6", "type": "acid"}],
 "on_crit": [{"step": "condition", "cond": "blinded"}],
 "always": [{"step": "spill", "kind": "acid", "turns": 3, "check": {"stat": "END", "dc": 11}, "damage": "1d4"}]}
```

`"immune": ["acid"]` on `ghoul`, `ghoul_alpha`, `ghoul_ravager` and `ghoul_omega` (kept with their other defenses).
If the cone's `size` semantics or a field name differ from this sketch, follow the schema.

## What changed in practice

- **The step's slot.** `spill` is SLOT 19.5 in `always`, area actions only (`targets` area), run once per area (in
  both branches of `_resolve_area()`) and once per shell of several hits (`_resolve_shells()`, at the shell's aim),
  after everyone's hits. It lays on the cells of the last `AreaStruck`, less blocking cells and open air. An area-only
  step put on another action gets "only in an area action" (engine and the skill's builder). It needs no setup
  (`arranged` False), so `balance.scenario()` builds its action as it is; `balance.lint()` is clean.
- **The record carries `turns`** (`{at, kind, by, left, turns, effect}`): the browser thins the film by `left / turns`,
  which `left` alone can't give.
- **No new field on `TerrainEffect`:** its `feature` is the spill's kind ("acid") and its `when` "start" for a
  start-of-turn burn (with `during` "start", told first in the summary).
- **A start burn that leaves the fighter unable to act ends the turn there**, as an `enter` trip does.
- **Path tie-breaks avoid a puddle.** Spill cells that would hurt the mover (`R.spill_hot()`) count as cells with
  `enter` effects in `move_path()`'s searches, so a player's move and the AI's walk round a puddle at equal cost; a
  ghoul walks straight through. `expect.cells_events()` includes spills for every `when`; every `hazards` short-cut
  asks `R.hazardous(c, grid)`.
- **The details pane** lists a puddle on the way ("through the acid: END 11 or 1d4 acid").
- **The step editor** knows the spill's fields (`kind`, `damage`, `damage_type`, `damage_also`) and a new spill's
  defaults (`acid`, 3 turns, 1d4).
- **`acid_splash` has a `narration`** ("spits a spray of burning bile"): its description is over lint's 100
  characters.
- **The browser (task 5.4, tuned by eye on screenshots of a replayed fight):**
  - the spray is a frame of its own (SPRAY_MS 450) before the hit's flash; the burns' puffs go on the existing frames
    (the one showing the fighter on the cell; a start burn: the first);
  - the film appears when the motion ends (`spills` is in `HELD_LAYERS`) and fades in over 400 ms; the spray's splats
    linger SPLAT_MS (450 ms) so there is no gap between them;
  - ACID_FILM is 0.55, not 0.45: at 0.45 the film read as a dull stain on the dark tileset;
  - the film has glow swirls and a little froth, a bitten edge (BITE 0.6) and stray drops past it, so it reads as a
    corrosive splash rather than a flat tile;
  - the bubbles are rings with a darker middle and a glint (two a cell, one when thin), popping as four specks;
  - a dried cell crossfades out over 800 ms over its etch;
  - the etch is drawn on the soot layer, its inks shifted by the tileset's scorch, and doesn't age (as scorch); its
    first try, a few big pale blots, read as blocky khaki squares, so it is now a faint bleach that reaches past the
    cell (so a puddle's etches merge into one stain) with many small pits, each a dark rim round a fainter pale
    centre.
