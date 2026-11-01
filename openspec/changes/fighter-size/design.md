## Context

A fighter's place is one cell, `R.position(c)` (the status's `position`), read about 220 times, mostly in
`resolve.py` and `ai.py`. Between two fighters the rules measure `reach_dist()` / `cell_dist()` of their cells
(`band_between()`, `dist()`, flanking, zone of control, the AI's crowd checks), and `place_problem()`, `occupant()`,
`move_block()`, `reachable()`, `move_path()`, `push_way()`, `enter_cell()`, `terrain_effects()`, soft ground, sight and
shots each take one cell. Size exists only as the tags `small` (rats, the swarm bot), `medium` (everyone else) and
`large` (cyclops, devil), read by one action, `hold_creature` (`self_tags: [large]`, `target_tags_any: [small,
medium]`). Fixed creatures already have an engine-wide floor: `fixture_problem()` refuses an action whose steps carry
`against_fixed` "moved" or "grappled".

No shipped scenario, map or tournament places a cyclops or a devil. The benchmarks use the cyclops; the frozen AI
fixtures don't.

## Goals / Non-Goals

**Goals:**
- One size scale that decides the footprint and what can be done to whom.
- Every rule that reads a fighter's place reads the footprint, through one helper, so the work is mechanical and a
  1-cell fighter behaves exactly as today (same seed, same outcome).
- Size requirements in data, with an engine floor for the moves where ignoring size would be absurd.

**Non-Goals:**
- No rectangles or facing, no sizes that change mid-fight (growing, shrinking), no squeezing through gaps.
- No size modifiers to the dice, reach or speed (a sheet's stats and speed do that).
- No big objects (an object stays on one cell), no riding or climbing onto a creature.

## Decisions

**1. A named scale with a derived footprint.** `vocab.SIZES = ("small", "medium", "large", "huge")`,
`vocab.FOOTPRINT = {"small": 1, "medium": 1, "large": 2, "huge": 3}`. `size` is a field of `Sheet` and
`CreatureTemplate` (default `medium`, written only when not medium). `R.size(c)` and `R.size_rank(c)` (its index) read
it. *Alternative:* the footprint number as the size. Rejected: a rat and a person would be the same size, so
"something smaller" couldn't be said.

**2. `position` stays the top-left cell; `R.cells_of(c)` is the footprint.** The square of `FOOTPRINT[size]` cells
from `position`, on its level (a map with levels is one tall grid, so the square's rows stay within the level as long
as the footprint never crosses a separator row: placement and moves check all its cells are on the map). Files, fight
states and commands keep a cell where they had one. `cells_of()` of a 1-cell fighter is `(position,)`, so every rule
rewritten onto it gives today's answer for today's fighters.
*Alternative:* the centre cell as the position. Rejected: an even square has no centre cell.

**3. Distance between fighters is the distance between their nearest cells.** `R.fighter_dist(a, b, grid)` =
min `reach_dist()` over the pairs of `cells_of(a)` × `cells_of(b)` (and `fighter_cell_dist()` with `cell_dist()` for
the rules that don't reach across stairs). `band_between()`, `dist()`, `reach_of()`, flanking, zone of control,
`not_in_reach`, close-in (2 cells from the nearest cell), throw range and shot distance use it. A big fighter's
nearest pair is computed once per call; footprints are at most 9 cells, so 81 pairs at worst.

**4. Standing and moving: every cell.** `place_problem(c, cell)` checks the footprint whose top-left is `cell`: all on
the map, none blocking, none taken by another fighter's footprint (`occupant()` checks footprints). `reachable()` and
`move_path()` search top-left positions whose whole footprint is walkable and free; the cost of a step is the highest
`cost` among the cells the footprint enters, and an `enter` effect applies for each cell newly covered
(`enter_cell()` per new cell, in the order the cells are entered: row by row). A 2×2 creature therefore can't pass a
1-cell gap. Pushes and drags (only of a fighter not bigger than the actor, Decision 6) move the whole footprint and stop
at the first step where any cell would block. `stay` and `shoved` effects and soft ground apply when any covered cell
has one; a cell effect applies once per fighter, not per cell.

**5. Stairs and levels.** A large or huge fighter can't take a stair link (`move_block()`'s stair branch refuses it)
and is never placed so that its footprint crosses a level's edge. Stairs still count as adjacent for melee between a
big fighter's nearest cell and someone on the other end.

**6. The engine floor: `against_bigger`.** Steps gain a class attribute `against_bigger` (like `against_fixed`):
`throw`, `push`, `drag` "moved"; `submission` and the `pinned` condition "held". `steps.bigger_problem(a, actor,
target)` beside `fixture_problem()` refuses an action carrying either when `size_rank(target) > size_rank(actor)`:
"cyclops is too big to throw" / "... to move" / "... to pin" / "... to hold". `clinch` has no `against_bigger`: you
can hang on to a bigger creature. It runs in the same legality stage as `fixture_problem()`, so the precedence of
reasons is unchanged for everyone of equal size.

**7. Size requirements.** Three predicates in `steps/requires.py` (stage "kind", like the type predicates):
- `self_size: {min?, max?}` and `target_size: {min?, max?}`, sizes by name, inclusive;
- `target_vs_self: smaller | not_larger | same | not_smaller | larger`.
Their words: "you: large or bigger", "defender: smaller than you". `balance.scenario()` arranges them by setting the
pair's sizes in the `sheets` phase (a huge actor and a small target satisfy `smaller`, and so on).

**8. Migration.** `steps/migrate.py` (`migrate_action()`, pure and idempotent, the skill's copy byte-equal) rewrites
`self_tags` / `self_tags_any` / `target_tags` / `target_tags_any` entries that are size words: an all-of list with
one size becomes `{min: s, max: s}`, an any-of list of sizes becomes `{min, max}` over them, and `hold_creature`'s pair
(`self_tags: [large]` + `target_tags_any: [small, medium]`) becomes `self_size: {min: large}` + `target_vs_self:
smaller` (the rule for that exact pair; any other mix keeps the min/max form). A new `migrate_sheet()` (sheets and
creature templates, in every loader and the editor) moves a size tag to `size` (`medium` dropped) and removes the
size words from `tags`. The shipped data and fixtures are rewritten once with the migration, so files carry `size`.

**9. AI.** It plans with `reachable()` / `move_path()`, so footprints come with them. Its own distance checks
(crowding, threat maps, `step_in_cell()`, flank cells, `shove_cells()`) go through `fighter_dist()` / `cells_of()`;
threat overlays mark every cell a big fighter reaches from. Search caches keyed by cells include the size where a
footprint can differ (a cache keyed by situation already includes the fighters).

**10. Screens.** The map views draw a big fighter as a block of `FOOTPRINT` cells with its label in the top-left
cell and the side colour on all; the cursor on any of its cells selects it. Placement (the placement screen, the
scenario placer, waves, `fights-resolve place`) takes the top-left cell and shows the whole footprint, refusing with
`place_problem()`'s reason. The editor's sheet and creature forms get `size` (a select, default medium); the action
form's requirements get the three keys.

## Risks / Trade-offs

- [A missed call site reads one cell for a big fighter] → `cells_of()` is the one source; a test sweep places a
  large fighter in each geometry test (reach, bands, flanking, zone of control, push, drag, sight, traps, soft ground,
  stairs) and a random-fight invariant (`tests/invariants.py`) checks no two footprints overlap and every footprint is
  on walkable cells after every turn.
- [Speed: 81 pairs per distance] → only big fighters pay it; the 1-cell path stays a single `reach_dist()` (a fast
  branch when both footprints are 1). `tests/bench_grid.py --check` on demand.
- [Same seed, same outcome] → for size-1 fighters every helper returns today's value; the steps golden snapshot and
  the frozen AI snapshots must not move (no fixture creature in them is large; refreeze only if one does).
- [A large creature stuck on a map] → the scenario lint checks every preset's and wave fighter's footprint and warns
  when a large or huge fighter's cell has no path to any other fighter.

## Migration Plan

Load-time migration for sheets, creature templates and actions (idempotent); the shipped data, the skill's references
and the fixtures rewritten with it in the change; `fight.state` needs none (positions are top-left cells already).

## Open Questions

None blocking. Area-of-effect actions (a later change) count a big fighter once however many of its cells are in the
area, through `cells_of()`.

## What changed in practice

- **Stages.** `self_size` is checked in the "actor" stage with the other actor predicates (where the pair stands
  doesn't matter for it); `target_size` and `target_vs_self` in "kind", after the fixture and size floor.
- **Reasons** name the fighter as the sheet does: "Cyclops is too big to throw" (the floor uses the target's `name`,
  as `fixture_problem()` does). The pinned condition's refusal is "... too big to pin", a submission's "... to hold",
  a push's and a drag's "... to move".
- **Big searches beside the old ones.** Rather than generalising `_bfs()`, `_cheapest_first()`, `_straightest_way()`,
  `push_way()`, `drag_paths()`, `land_cells()` and `flank_ally()`, a footprint bigger than a cell goes through its own
  search (`_big_search()`, `_big_push_way()`, `_big_drag_paths()`, `_big_land_cells()`, `_big_flank()`,
  `_big_step_in()`); the 1-cell code is untouched apart from reading other fighters' footprints, so 1-cell fights give
  the same seeds the same outcomes.
- **A drag with a big fighter** moves both squares by the same steps (`drag_shift()`): the 1-cell rule (the defender
  into the cell the actor left) would overlap two squares.
- **Push direction and flanking with footprints** are measured between the footprints' middles: a push goes the
  snapped way from the actor's middle to the target's; an ally flanks when their middle is at least about 135 degrees
  round the target's middle from the actor's (`FLANK_COS`), which is the old opposite cell and its two neighbours for
  one cell. A throw lands a big defender on the free square beside the thrower nearest "behind", then clockwise.
- **Path fields with footprints.** The AI's `path_steps()` takes the footprint (`n`): the advance, the idle check and a
  dash's default destination use it, so a cyclops walks to the 2-cell opening. Other AI heuristics (perches, rescues,
  objects, the crowd neighbourhood) still measure from the top-left cell: approximate, not wrong for 1-cell fighters.
- **The scenario lint** labels a creature preset as the fight will ("Cyclops 1: cell 4,4 blocks (the wall)"), and the
  "can't reach anyone from where it starts" warning is for presets only: a wave fighter arrives on the nearest free
  square anyway.
- **The placement screen** lets the cursor go to every free cell for a big fighter (the cells where the square fits are
  marked green under the cursor, the others red), so Enter on a refused one says why; for a 1-cell fighter it is as
  before.
- **Spawning** a big creature with no free square is refused by the fight screen's `spawn_creature()` before the sheet
  is written (`R.room_problem()`: "no room for a large creature").
- **Falls** from open air look at the top-left cell only (no shipped map puts a big fighter by a level's edge).
- **Snapshots.** The steps golden snapshot moved for `hold_creature` only: its arranged scene now makes the attacker
  large (a 2x2 footprint) instead of tagging it, which changes where the pair stands. `tests/test_tags.py` uses
  other words than sizes for its generic tags, since size words are no longer tags.
