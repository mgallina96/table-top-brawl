## Context

- **Maps:** `schema.LegendEntry` is `{name, tags, blocks}`. `R.load_map()` builds `grid["cells"]` as {(x, y): entry},
  and `blocking(grid, cell)` reads `blocks`.
- **`reachable()`** is a breadth-first search by steps, up to `speed(c)`:
  - 8 directions, no corner cut between two blocking cells;
  - through allies, the down, the unconscious and the dead, never through a standing enemy, never ending on a taken
    cell;
  - zone of control: starting next to an enemy who can act allows one step, and entering a cell next to one ends the
    move.
- **`move_cells()`** gives a dash 2× speed and a disengage freedom from the starting zone.
- **`path_steps(grid, goal)`** is a breadth-first search cached per map and goal (`_PATHS`). Its docstring already
  says "a search with terrain costs would only change this function".
- **Pushes, drags and throw landings** are cell by cell, stopped by blocking cells and fighters.
- **Distance gates:** opponent actions are gated by `range` (apart/striking/clinch). Throws are capped at
  `THROW_RANGE` (6, "too far to throw"). Nothing checks line of sight.
- **Dice order** (`conftest.ScriptedRNG`): the action's attack, defense, damage, heal and nerve dice, then a
  submission's, then in `end_turn` a hold's damage and nerve, then a compulsion's resist. Movement draws nothing.
- **Places in words:** `place_of()` names the nearest feature by `cell_dist`, through walls.

## Goals / Non-Goals

**Goals:**
- Slow and crossable cells, line of sight, and cell effects, all from the map file.
- The rules stay predictable: legality never depends on a roll that hasn't happened.
- The narration, the editor, the fight screen and the AI all follow the terrain.

**Non-Goals:**
- Cover (+N defense behind a feature), reach weapons, vaulting as an action with a check, fog of war (the screen
  shows everyone).
- New conditions (burning, freezing): they come as their own changes, and effects can use them once they exist.
- Terrain on the rating arena.

## Decisions

### 1. Cost: the steps to enter a cell

`LegendEntry.cost: int ≥ 1` (absent = 1; floor `.` is 1 unless its own entry says otherwise).

- **`reachable()`** becomes a cheapest-first search (Dijkstra with a heap). The budget is in cost units, `{cell:
  spent}` is returned, and entering costs the cell's cost. Allies, taken cells and the corner rule stay as they are.
- **Zone of control:** starting in an enemy's zone allows **one cell**, whatever its cost as long as it fits the
  budget. Entering a cell in a zone still ends the move. With costs, "one step only" becomes "one cell only": a step
  into a 2-cost crowd next to an enemy is allowed.
- **Movement actions:** `move_cells()` (dash 2× speed, disengage) and `default_destination()` use it unchanged.
- **`path_steps()`** becomes weighted: cost-to-goal, the cost of entering each cell along the path. It is still cached
  per map and goal, and `UNREACHABLE` stays.
- **Charges and closing steps:** `charge_run()` (a straight run of 2+ cells) counts cells, not cost. The closing step
  of a tackle is one cell, legal whatever its cost (it's part of the action, like the slip-away step).
- **Pushes, drags and throw landings** ignore cost: being shoved through a crowd isn't slowed by it.

*Alternative:* a speed multiplier per cell (0.5 = half speed). Rejected: costs compose cleanly along a path and keep
integers. The user's "walls are 0" idea is kept as `blocks`, because a 0 cost would read as "free".

### 2. Crossable cells

A blocking cell with a `cost` is crossable: it can be entered and left during a move for its cost, but never ended
on.

- **Corners:** for the corner rule a crossable cell counts as blocking, so no diagonal between a table and a wall.
- **Pushes and drags:** a push or a drag stops before it, as before. It is still a wall for `driven_back` when tagged
  `wall`.
- **Paths:** `path_steps()` goes through it, and the goal cell itself must not block.
- **Effects:** a crossable cell may have `enter` effects ("climbs over the table": none by default).

### 3. Line of sight

`R.sees(a, b, grid) -> bool`, a symmetric check between two cells:

- **The lines:** two Bresenham lines are drawn, a→b and b→a. Sight is clear when either line crosses no opaque cell
  strictly between the endpoints, so `sees(a, b) == sees(b, a)`.
- **Diagonals:** a diagonal step between two opaque cells blocks.
- **What doesn't block:** fighters and objects.
- **Caching:** results are cached per map in `_SIGHT[(id(grid), a, b)]`, on the same pattern as `_PATHS` (an LRU of
  pairs). A 50×50 map has at most a few thousand distinct pairs in a fight.

`opaque` defaults to the cell's `blocks`. An explicit `opaque: false` on a blocking cell is a window; `opaque: true` on
a walkable cell is a crowd or a curtain.

**Who needs it:** `why_not_free()`, after the move, refuses an opponent action used at distance ≥ 2 when the
actor's cell can't see the target's, unless it is:

- a movement action (`move` dash or disengage), which goes there;
- or a closing action (`closing()`), which steps in first and is then adjacent.

The reason is "can't see <name>". This covers throw, shoot, taunt, the compels and creature `fear`, with no new
`requires` key. At distance 1 sight is never checked.

`fork()` copies don't affect it, and the AI's legality goes through `why_not()`, so it follows.

### 4. Cell effects

Each effect in a legend entry's `effects` list (`schema.CellEffect`) is:

```json
{"when": "enter", "check": {"stat": "AGI", "dc": 7}, "conditions": ["prone"], "text": "trips over a chair"}
{"when": "enter", "conditions": [{"cond": "bleeding", "turns": 2}], "text": "cuts a foot on the glass"}
{"when": "shoved", "damage": "1d6", "text": "is shoved into the fire"}
{"when": "stay", "damage": "1d4"}
```

- **`when`:**
  - `enter`: cells the actor moved into on their own turn (free move, dash, disengage, the closing step, a slip-away,
    the drag's own path for the dragger);
  - `stay`: the cell the actor ends their turn on, skipped turns included (`upkeep()`), so a fighter downed in the fire
    keeps burning;
  - `shoved`: cells a fighter was put on by someone else (push, drag, throw landing).
- **`check`:** optional `{stat, dc}`, rolled as d10 + stat (the better of two for `STR|AGI`) against dc. Meeting it
  avoids the effect. With no check, the effect always applies.
- **What it does:** `conditions` use `on_hit`'s entries (`cond_entries()` / `apply_all()`); `damage` is dice, applied
  through `hurt()`. At least one of them is required.
- **`text`:** optional, for the narrator. It must contain no digits.

**When and in what order:** at the end of `resolve()`, after the action's own effects and `cleanup()`-relevant
bookkeeping, and before `end_turn()` (bleeding ticks, holds, the compulsion resist).

- **Who goes first:** the actor's `enter` effects, then each shoved fighter's `shoved` effects in scene order, then the
  actor's `stay` effects.
- **How often:** an effect applies once per fighter per turn, even if several of its cells were entered. A fighter
  who is already dead is skipped.
- **The dice:** each effect draws its check d10, then its damage dice. The new dice therefore go after everything
  `resolve()` drew for the action and before `end_turn`'s draws. The `ScriptedRNG` docstring and CLAUDE.md are
  updated.
- **Skipped turns:** `upkeep()` applies `stay` only, before its own end-of-turn work.

**Why at the end of the turn:** `why_not(..., to=)` judges the action on copies with the actor already at the
destination. If a trip on the way could make them prone first, the legality of the turn would depend on an unrolled
die. At the end of the turn the action happens as planned, and the consequence follows.

**What the outcome records:** `ev["terrain"] = [{name, feature, when, check: {roll, need, ok}, conditions, damage}]`,
and a flag `<name>:<condition>` for each condition, as `on_hit` does.

### 5. Narration

- **Places:** `features()` keeps instances. `place_of(cell, grid)` considers only instances with at least one cell
  `sees()` from the cell (the cell itself or a neighbour counts as seen). With nothing visible it is `open`.
- **Effects:** a terrain record says "<name> <text>." when the effect has a `text`. Otherwise the conditions'
  sentences are said as for a hit, plus "<name> is hurt by <feature>" for damage, with the severity word as for any
  damage.
- **Moves:** a move with an `enter` effect on a crossable cell may say "climbs over <feature>" (a row of the movement
  table, after `object`). The table in `describe_move()` gets a `climb` row.
- **The checks:** the simulation's no-digits / no-"turn" check covers terrain sentences. Feature names are removed
  first, as today.

### 6. Validation and lint

`schema.LegendEntry` gains `cost` (strict int ≥ 1), `opaque` (bool) and `effects` (a list of `CellEffect`).
`CellEffect` is strict: `when` in enter/stay/shoved, `check.stat` a stat or `A|B`, `check.dc` an int, `conditions`
checked like `on_hit`, `damage` as dice, `text` a non-empty string with no digits, and at least one of conditions or
damage.

`balance.lint_map()`:

- **Errors:** everything the schema rejects.
- **New warnings:**
  - a crossable cell with no walkable neighbour on two opposite sides (it can't be crossed);
  - a `stay` effect on a blocking cell (nobody ends a turn there);
  - an `enter` effect on a cell nobody can enter.

### 7. The fight screen and the map editor

- **The fight screen:**
  - The legend item for a slow feature reads "crowd (slow 2)", and a crossable one "the table (climb 3)".
  - The details' "Moves to X,Y" line adds the destination's place and what may happen on the way: "through the
    chairs: AGI 7 or prone".
  - The shading already comes from `reachable()`, so slow cells are shaded only within budget.
  - A ranged action blocked by sight shows the reason like any other.
- **The map editor:** `LegendRow` gets a cost Input (empty = 1, removed) and an opaque checkbox, which is
  three-state: unset means "as blocks". Effects stay in the JSON tab, and the summary lists each entry's effects in
  one line.

### 8. The AI

- **Free:** `reachable()`, `path_steps()` and `why_not()` carry costs and sight, so moves, dashes, the advance and
  legality follow.
- **`exposure()`:** an enemy only counts with a ranged action when they can see the cell, through `sees()`.
- **Hazards:** they depend on `deeper-ai-search`:
  - **If it shipped rollouts with depth ≥ 1:** effects show in the playouts (they happen in `resolve()`). `value()`
    only gets the expected cost of `enter`/`stay` effects on the destination (`HARM` of the conditions × the fail
    chance, plus mean damage), as a `place_score()` term so candidate cells don't favour glass.
  - **If it didn't:** the same term goes in `value()` itself.

  Task 5.2 decides, from that change's archived design.

- **`potential()`:** it uses `moves()`, so it follows.

### 9. The bar map

`maps/bar.json`, 24×16:

| Feature | Glyph | Properties |
|---|---|---|
| walls | `#` | |
| a long bar | `B` | blocks, tagged wall and bar, crossable cost 3 |
| tables | `T` | crossable cost 2 |
| chairs | `h` | cost 2, enter: AGI vs 6 or prone, "trips over a chair" |
| broken glass by the bar | `g` | enter: bleeding (no check), "steps on broken glass" |
| a crowd | `%` | cost 2, opaque |
| a window | `W` | blocks, not opaque, tagged wall |
| a fireplace | `F` | blocks, tagged wall; shoved: 1d6, "is shoved against the fireplace" |
| the door | `D` | exit |
| the back door | `d` | exit |

`test_data.py` lints it clean. The simulation runs a brawl on it.

## Risks / Trade-offs

- **Dijkstra is slower than breadth-first** for `reachable()`. Speeds are 2-8 and budgets small, so the heap stays
  tiny. `path_steps()` is cached, so the cost is one search per goal. `bench_grid.py` gets a terrain scene; if
  `--check` regresses, costs are bucketed (costs are small integers: a bucket queue).
- **Sight checks in `why_not()`** run thousands of times per AI turn. The cache per pair of cells and the early exit
  for distance 1 keep it cheap; measured in the bench.
- **Effects at the end of the turn read oddly sometimes:** a fighter trips "after" landing a blow. The narrator
  orders sentences anyway, and the summary says the trip after the action. Accepted for predictability.
- **Once per effect per turn** undercounts long walks through glass. Accepted: simpler, and a map can use
  `stay` for persistent hazards.
- **AI exploitation:** the AI may learn to shove into the fireplace. That's wanted, and the ratings don't see it (the
  arena has none).

## Open Questions

None. The AI hazard term (Decision 8) is decided by the evidence from `deeper-ai-search`.

## Implementation notes

- **Task 0.1 / 5.2:** `deeper-ai-search` is merged and archived (`openspec/changes/archive/2026-10-17-deeper-ai-search`).
  It shipped rollouts with depth 1 for `DUEL` and `FIGHT` (ratings stay on `choose()`), so the hazard term went in
  `place_score()` (Decision 8's first branch): `ai.hazard(c, cell, grid)` is the destination's `enter` (when the actor
  moves there) and `stay` effects, fail chance × (`HARM` of the conditions + mean damage), × `HAZARD_WEIGHT`. It also
  lowers the candidate cells' `rough()` score and goes in the move's `extra` as a `terrain` part (not `LATER`: the
  playouts see the effect happen in `resolve()`), so two mirror destinations are told apart. Cells crossed on the way
  are left to the playouts. `value()` itself is unchanged.
- **Exposure (Decision 8):** `exposure()` had no ranged term, only who can reach the cell on foot, so "a ranged
  threat counts only with `sees()`" has nothing to filter. Adding a shot's share to every cell a shooter sees moved
  `tests/frozen_ai.json` (the roster has a shooter), although the arena has no terrain. It is a cover discount instead:
  beyond their reach and within `THROW_RANGE`, a cell an enemy holding a ranged weapon can't see counts
  `REACH_SHARE` of their shot less (`shot_threat()`). Without the range limit the cover term doubled the 48-fighter
  `camps10` pick on the bench's walled 50x50 map (more distinct destinations, more playouts). On a map where every cell sees every other (the arena, but for the door's three corner pairs, all
  within reach) nothing changes; the frozen reference and the roster ratings are unchanged.
- **Reachable (Risks):** the cheapest-first search is a bucket queue (costs are small integers); on a map with no
  costs and no effects it is the breadth-first search as before (`_bfs()`), so the arena's cells come out in the same
  order and as fast. Sight is checked only at range apart (distance 1 never needs it) and cached per pair of cells.
- **The way taken:** cell effects need the cells a move entered. `move_path()` gives the cheapest way; among equally
  cheap ones, the one entering the fewest cells with `enter` effects (a player walking round the glass when it costs
  nothing more).
- **Flags (Decision 4):** `on_hit` raises no `<name>:<condition>` flag (its conditions go in the outcome's lists), so
  terrain doesn't either: the records in `ev["terrain"]` carry the conditions, and the summary and beat say them.
  Damage goes through `hurt()`, whose flags (`down`, `dead`, `wants_to_yield`) are raised as for any damage.
- **The bar map (Decision 9):** the extra tags (`bar`, `table`, `chair`, ...) were dropped: no action asks for them,
  and `lint_map()` warns about tags nobody asks for; the map lints with no warnings. The bar, the window and the
  fireplace keep `wall`.
- **The arena's sight:** the door is a gap in the bottom wall, so from it the Bresenham lines to 1,8, 7,8 and 8,8 both
  run through the wall: a throw from the doorway to those corners is refused. No duel or frozen case hits it (the
  ratings and `frozen_ai.json` are unchanged).


## Results

Measured on the author's machine (Apple M1), main (`d0fd911`) and this branch run one after the other with nothing
else running. `tests/bench_grid.py --check`, deep picks on 50x50 (the scenes `--check` judges):

| Scene | main | branch | target |
|---|---|---|---|
| camps10, 48 | 1224 ms | 1270 ms | 250 ms (missed on main too) |
| camps10, 24 | 798 ms | 617 ms | |
| melee, 12 | 737 ms | 723 ms | 1.0 s |
| melee, 24 | 1096 ms | 1089 ms | 2.0 s |
| melee, 48 | 1249 ms | 1603 ms | 2.5 s |
| bar 24x16, 6 (new) | | 779 ms | 1.0 s |
| bar 24x16, 12 (new) | | 1452 ms | 2.0 s |

The only miss is the one main already has. The melee-48 rise comes from the cover term (the bench's maps have
sparse walls, so shooters lose sight of some cells and more destinations differ); with it off the pick takes 1224 ms.
On the arena nothing changed: the duel loop runs as fast as on main (3.53 s against 3.50 s for 108 duels), the roster
rating (`rating.py fighters/*.json --creature wolf --creature cyclops -n 30`) prints the same levels, and
`tests/frozen_ai.json` passes untouched. On the bar the terrain costs about 10% against the same layout without it
(6 fighters 754 against 683 ms, 12 fighters 1400 against 1325 ms).

Task 5.4, `bench_quality.py --what versus --param HAZARD_WEIGHT=0,1 --duels 0 --with-fights --map maps/bar.json
--per-side 2 --fights 60 --rounds 30`: the hazard term wins 50.0% (95% 37.3% .. 62.7%) of 60 mirror fights, 6 drawn.
Terrain awareness is no weaker than ignoring it, and no measurably stronger in fights this short: the playouts
already see the effects happen.
