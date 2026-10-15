## Context

`ai.options()` enumerates (action, target, object, named character) through `why_not`; `value()` scores one move in HP
terms; `suggest()` plays the `SIM_TOP` best out `SIM_RUNS` times through `resolve()` on `R.fork()` copies and adds
`POSITION_WEIGHT` × (`potential()` of the actor's side − the enemies'), where `potential()` is a fighter's best shallow
`value()` at the current range. `choose()` (duels) uses the heuristic only, 85% best. About 25 ms per suggestion.
After `add-grid-movement` / `add-grid-features`, `why_not(..., to=)` judges an action from any cell and
`R.reachable()` gives the cells; a 10×10 room gives up to about 40 reachable cells per turn.

## Goals / Non-Goals

**Goals:**

- The AI walks up, flanks, backs off, runs for the door, fetches objects, drags to the wall, all with the existing
  scoring style (HP terms, one move ahead, lookahead for the top moves).
- Suggestions stay around today's speed on 12×8 / 10×10 rooms; duels stay deterministic for a seed.
- Ratings mean something again, with the calibration tests passing.

**Non-Goals:**

- Multi-turn planning (paths over several turns) beyond `LATER` parts.
- Big rooms (`optimize-grid-ai`).

## Decisions

### Destinations per action, not cells × actions

```
 for each action a, target t:
     cells = [d in reachable ∪ {here} if why_not(a, t, to=d) is None]
     keep the DEST_PER_ACTION best by place_score(d)      ← cheap, no resolve()
 + intents: stay, safest, toward exit, toward object, beside ally in trouble
```

`place_score(d)` (cheap, cell lookups only): +`FLANK_WORTH` if flanking the target from d, −`EXPOSURE` × enemies
adjacent to d other than the target, +`WALL_WORTH` when the action needs `target_near`, + for a charge run-up,
tie-break by fewest steps (don't wander), then cell order. `why_not` per (action, target, cell) is the cost:
around 40 cells × 20 actions × targets. Pruning: only cells at distances the action's `range` allows from the target
(adjacent ring for striking/clinch, distance 2 for closing, ≥ 2 for apart), computed before calling `why_not`.
Alternative: score every (cell, action). Rejected: 10× the `value()` calls for moves that differ by one cell.

Pure movement intents (score = what the destination makes possible next turn, `LATER`): stay; safest (fewest enemy
threats in reach, `exposure`); toward the nearest exit (with `wants_to_yield` or a flee-only compulsion); toward the
best object (`weapon_worth()` as today, discounted by turns to reach); next to an ally who is held (`RESCUE`).

### Exposure

`exposure(d)` = Σ over enemies who can act and could reach a cell next to d on their next move (their `reachable()`
from where they stand, cached per turn) of their `potential()` × `EXPOSURE_WEIGHT`. It makes the AI stop standing
between two wolves. Subtracted in `value()` for moves that end at d; the lookahead sees it through the position term.

### Potential at the destination

`potential()` today is "best move at the current range". On the grid it becomes "best move from this cell, with one
free move" (the actor's own `reachable()`), which is what makes closing in pay for the fighter who is better close.
Cached per (fighter, cell, situation) like today.

### Lookahead

Unchanged in shape: the played-out move carries `to`/`away`/`land`. Since movement draws no dice, two moves that
differ only by destination see the same rolls with the same seed, which makes `apart()`'s noise test sharper for
them.

### Ratings

`duel()` places A at (3, 4) and B at (7, 4) on the arena (4 apart, the arena's door on the south wall, so flee is
possible), swapping who starts west every other duel. Seeds unchanged. The before numbers (today's) and after
numbers are recorded in this design when the change lands.

### Rebalance knobs

In order of preference (tune the least invasive first): `speed` formula; `close_in` (dash) cost 1 → 2; `back_off`
(disengage) cost; closing actions dropping `apart` from `range` when free movement makes them too strong; flanking
+1 → keep; `EXPOSURE_WEIGHT`, `FLANK_WORTH`. Each change is mirrored to the skill's references.

## Risks / Trade-offs

- [Option explosion slows duels] → range-based pruning before `why_not`, `DEST_PER_ACTION`; budget 1.5× today's
  roster rating time, else `optimize-grid-ai` first.
- [Tuning chases noise] → fixed seeds, 30+ duels per rung for the roster rerun, compare levels with their `low`/`high`.
- [The AI kites forever (hit and step away)] → move-then-act + zone of control make it impossible in v1;
  `add-act-then-move` revisits it.

## Open Questions

- Should auto-play show the planned destination on the map before acting (during `delay`)? Likely yes; small UI
  task here or in `add-grid-fight-screen` follow-up.
