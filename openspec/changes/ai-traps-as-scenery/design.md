## Context

`R.fixed(c)` marks a fixture: a creature that takes turns and never walks (`data/common/creatures/traps.json`: `blade_trap`, a `swing` at striking distance; `crossbow_turret`, a `bolt` at any distance with line of sight; both on side `traps`). The engine and the screens already treat it as part of the ground: no zone of control, no flanking, no nerve, it doesn't count for objectives (`objectives.able()`) or for the end of a fight (`FightApp.alive_chars()`). The AI handles a fixture's *threat* specially (`foe_rows()` gives it no reach; `fixed_shot()` / `shot_threat()` make a turret a shooter; `threat_cells()` / `exposure()` mark the cells it hits), but it treats a fixture as a *target* like anyone else:

- `live_foes()`: every non-allied fighter on the grid not done with, fixtures included: the goals of `advance()` (walk to the nearest by path steps) and of `idle()`.
- `value()`/`body()`: harm on a non-allied target (damage, conditions) counts in full, signed by side.
- `evaluate()`: every non-allied character's `trouble()` counts for the actor; a fixture's lost HP is trouble.
- `potential()`: a fighter's best move against any non-allied character counts as their side's position worth: a fighter next to a trap has "potential" from hitting it.
- `decided()`: a playout is over when one side has nobody left able to act; a standing trap keeps it going.

Death Match puts two blade traps between the gates. Red and Blue each advance to the nearest "foe", which is a trap, and then score hitting it.

## Goals / Non-Goals

**Goals:**
- Fighters fight each other; they walk around traps and avoid trap cells as today.
- A trap that keeps hitting them, or that blocks the only way to the enemy, is still broken when that is the best thing to do.
- Fights with traps finish.

**Non-Goals:**
- No change to the engine's rules for fixtures, nor to traps on cells (terrain traps: `hazard()`, unchanged).
- No change to the AI in fights without fixtures: duels and ratings play the same.
- No per-scenario switch.

## Decisions

### `foes_of()`: real enemies, one definition

A helper, `real_foe(actor, o, sides)`: not allied and not `R.fixed(o)`. `live_foes()`, `potential()`'s target list and `decided()` use it. `allied()` itself is unchanged: a trap is still an enemy for threat, for exposure, and for legality (it can be attacked).

### Harm on a fixture is worth the threat it removes

In `body()`, when the target is fixed and not allied, the harm parts (damage, conditions) are replaced by one part, `"breaks the trap's threat"`:

```
removed = p * min(per_hit, hp) / max_hp     # share of the fixture taken away by this blow (expected)
worth   = removed * menace * TRAP_TURNS
menace  = the fixture's threat to the actor's side: its threat() (or fixed_shot() for a shooter) times the number
          of the actor's side in its reach or line of shot now (0 if none)
```

with `TRAP_TURNS` (start: 3, the turns that threat would otherwise go on), plus a kill bonus of `menace * TRAP_TURNS` when the blow would break it outright (`ts["hp"] - per_hit <= 0`). A trap nobody of the actor's side is next to (or in sight of, for a turret) is worth 0, so the AI never goes out of its way to break it. A blade the actor is pinned next to and can't step away from is worth breaking.

Alternative: a flat discount (a trap worth a quarter of a fighter). Rejected: it still makes an idle fighter trap-hunt, and it doesn't grow when the trap really is the problem.

### `evaluate()` ignores a fixture's trouble; its threat stays through `potential()`

A fixture's `trouble()` and its done-with score are left out. Its own `potential()` (what it can do to the actor's side from where it stands) still counts against the actor's side with `POSITION_WEIGHT`, so a playout where the trap is broken, or where the actor stands out of its reach, scores better. That is the "threat removed" in the evaluation's terms, consistent with `value()`.

### A trap in the way

`advance()` looks at `live_foes()` (now without fixtures). When none can be walked to (`seen` empty) but some real foe exists, the path field is computed again with fixtures treated as passable; if a real foe becomes reachable, the fixture on that shortest path nearest the actor becomes the goal: `advance()` returns a march to it, and its harm worth uses `menace` as if it threatened the actor (it stands between them and the fight). This is rare (a corridor plugged by a trap), and when it doesn't apply the AI behaves as above.

### The gate: a Death Match benchmark

`tests/bench_quality.py --what deathmatch [-n N]`: Death Match with two roster sheets in the slots, both AI-played, lethality from the scenario, fixed seeds (as the standoff mode does), up to a round cap. It reports the share of acts aimed at a fixture, the share of fights that end with a side standing, and the mean rounds. The change's acceptance: the fixture share drops from today's figure (recorded in the change before and after) to below 10% over at least 100 seeds, and the finish rate does not drop. The strength gate (`--what versus`) is run once to confirm mirror duels are unchanged (no fixtures, so the same moves); `tests/test_frozen_ai.py` must pass without refreezing (no frozen position has a fixture).

## Risks / Trade-offs

- [A fighter stands in a blade's reach because the trap no longer looks worth hitting] → exposure (`threat_cells()`) is unchanged, so standing next to it still costs; and a trap that reaches the actor's side is worth breaking through `menace`.
- [`TRAP_TURNS` is a guess] → the benchmark reports the fixture share; tune it there.
- [The "in the way" path search costs time] → only when `advance()` finds no real foe to walk to, which is rare; the timing benchmarks (`tests/bench_grid.py --check`) are run.
- [A scenario where breaking traps is the goal] → none exists; an objective for it would be its own change.

## Results

`uv run python tests/bench_quality.py --what deathmatch --seeds 100` (seeds 2000-2099, two different roster sheets per seed in Red and Blue, the ghoul wave at round 5, everyone on the fight screen's AI, 60-round cap).

| | acts at a fixture | first blow at a trap | finished | mean rounds | won by |
|---|---|---|---|---|---|
| before (main, 949696d) | 26.5% of 5360 | 84% | 100/100 | 22.4 | ghoul 78, blue 11, red 10, nobody 1 |
| after (`TRAP_TURNS` 3, the in-the-way turns below) | 0.4% of 3937 | 1% | 100/100 | 16.6 | ghoul 75, blue 10, red 10, nobody 5 |

The ghoul still wins most fights: Red and Blue now wear each other down instead of the blades, and the ghoul of round 5 finishes the one left. Fights end sooner (16.6 rounds against 22.4).

Strength gate, for the record: `--what versus --param SCENERY=false,true`, 400 mirror duels: NEW wins 50.0% (95% 45.1% .. 54.9%), draws 3.5% (no fixtures in duels: the same moves). `tests/test_frozen_ai.py` passes unchanged (no frozen position holds a fixture: no refreeze). Ratings: nothing to rerun (fixtures aren't rated, rating duels have none). Timing, `tests/bench_grid.py --check` run on this branch and then on main on the same machine: the same single target missed on both (`camps10` 50x50, 48 fighters: 1353 ms here, 1482 ms on main, target 250 ms), every other target met.

### What changed from the design, and why

- **The "in the way" detection.** `R.path_steps()` ignores fighters, so a fixture never makes a foe unreachable by path steps and "`seen` empty" never happens: the fighter walked to the cell before the trap and stopped there (no progress). `in_the_way()` instead asks `R.reachable()` (no step limit, zones of control aside), which does stop at a standing enemy: no real foe can be got next to with the fixtures there, one can without them, and the first fixture on that way is the goal. It is cached per suggestion on everyone's cells.
- **What a blow on a trap in the way is worth.** With `TRAP_TURNS` (3) alone a blow on a 30 HP blade is worth about 0.5, against 1.6 of exposure for standing next to it: the fighter never went to it (it taunted from afar). A trap in the way threatens the fighter for as long as breaking it takes, so its blows count over `max(TRAP_TURNS, max_hp / (p * per_hit))` turns (about its threat per blow), and `moves()` leaves it out of the exposure (standing next to it is why they go, as with the march's own target). Traps not in the way keep the design's formula.
- **The threat part is a `LATER` part** (`"later: breaks the trap's threat"`): the playouts can't see a threat that only ends when the trap breaks, so it is added on to their runs.
- **`menace` counts the actor on the cell they start from**, not where the blow is struck: otherwise walking up to a far trap would make it a danger and worth hitting.
- **The march** (nobody within the horizon) takes a trap in the way to the far enemies as its one target (`rank_moves()` passes those enemies to `trap_worth()` through `_MARCH`), and `gap()` (the stall clock) skips fixed actors: a fighter walking up to a trap is no progress.
- **`SCENERY`** (True) keeps the old AI behind a parameter for the strength gate.
