## Why

The AI treats a fixed creature (a blade trap, a crossbow turret) as one more enemy. The objectives and the fight's end checks already ignore fixtures (`objectives.able()`, `FightApp.alive_chars()`), but every part of the AI's judgement still counts them:
- `live_foes()` makes the nearest trap a goal to walk to (`advance()`, `idle()`);
- `value()` scores damage to a trap like damage to a fighter;
- `evaluate()` counts a trap's lost HP as the enemy's trouble;
- `potential()` counts a fighter's chance to hit a trap as position worth;
- `decided()` keeps a playout going while a trap stands.

In the Death Match scenario (two blade traps by the spikes, Red and Blue on opposite gates) the AI-played fighters walk to the blades and trade blows with them instead of each other. A trap is part of the ground: worth avoiding, worth breaking only when it is in the way.

## What Changes

- **A fixed creature is a hazard, not a goal.** The AI never walks towards one, an idle check ignores it, and its HP and conditions count for nothing in the evaluation.
- **Hitting a trap is worth only the threat it removes.** The worth of harm on a fixture is the share of its threat to the actor's side that the blow takes away (its HP lost against its max, times what it would deal to them over the next turns). It is therefore zero for a trap that can't reach anyone of the actor's side, and real for one that keeps hitting them.
- **A trap in the way is a goal.** When no real enemy can be walked to (`advance()` finds none) and a fixture blocks the path, the fixture blocking the shortest way counts as a goal until it is broken.
- **Playouts end when the real fight does.** `decided()` and `potential()` ignore fixtures as enemies; a fixture's own potential (its threat) still counts against the side it threatens.
- The AI's avoidance of trap cells (`threat_cells()`, `exposure()`, `fixed_shot()`) is unchanged.
- A new benchmark mode replays Death Match with both slots AI-played and reports the share of acts aimed at a fixture and how often the fight finishes. It is used as the gate for this change.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `fight-ai`: how fixed creatures count in goals, move values, the evaluation, potentials and playouts.

## Impact

- `engine/ai.py`: `live_foes()`, `value()`/`body()` (harm on a fixture), `evaluate()`, `potential()`, `decided()`, `advance()` (a blocking fixture as a goal), `idle()` through `live_foes()`.
- `tests/test_ai*.py`: new tests on the Death Match layout and synthetic traps; `tests/bench_quality.py --what deathmatch`.
- The strength gate (`--what versus`) is run for the record: mirror duels have no fixtures, so it should not move. `frozen_ai.json` is refrozen if any frozen position contains a fixture. Ratings: fixtures aren't rated and rating duels have none, so no rerun is needed, which the change confirms with `tests/test_frozen_ai.py`.
- Docs: `docs/dev/ai.md`, `docs/manual/ai.md` (what the AI does with traps), `docs/manual/creatures.md` (fixed creatures).
