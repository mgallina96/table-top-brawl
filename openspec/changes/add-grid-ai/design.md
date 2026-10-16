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

## Implementation notes

What landed, and where it differs from the plan above.

- **`moves()`, not a changed `options()`.** `options()` still lists (action, target, object, named character) from where
  the actor stands (the compulsion code, `compel_worth()` and the old callers use it as is); `moves()` returns `Move`
  tuples (action, target, object, compel_target, to, away, land, extra, note): the same moves from other cells, a dash
  or a disengage with destinations of its own, and the pure moves. `away` and `land` stay `None` (the engine's pick:
  the farthest cell for a slip-away, behind the actor for a throw). A drag leaves `to` empty: the engine's default
  drag already prefers a cell next to a wall, and `value()` adds a `LATER` part when that sets up a slam.
- **Pure moves are a `wait` with a destination** (free movement, then the common `wait`), so they need no engine
  support. They only exist where the actor has `wait`. The safest-cell move is offered only when two or more enemies
  can reach the actor: against one enemy a retreat out of reach looked like kiting and cost the duels their pace.
- **Pruning.** Cells within 2 of a target or 1 of a loose object (plus cells next to an exit for someone who wants to
  yield) are candidates; cells that stand in the same relation to everyone (same flank/run-up/wall score, same
  distances, same objects in reach, same exit) are one choice, and so is the cell the actor stands on already. Each
  candidate cell gets one `R.fork()` copy with the actor on it and the whole action list judged there (only the
  actions `usable()` from anywhere: no stamina, wrong type, a stance that bars it, are dropped before any cell is
  tried). A destination is kept only when its `place_score()` beats standing still, one per distinct score, at most
  `DEST_PER_ACTION` (including the stay-put move).
- **Exposure** is `EXPOSURE_WEIGHT` x `threat()` of each enemy who can act and is adjacent to the end cell or can step
  next to it (`speed + 1` cells away, walls ignored); one who has to move to get there counts `REACH_SHARE`, unless
  they are already next to the actor (stepping back doesn't shake them off). It is the end cell's value relative to
  where the actor stands (the stay-put move has none), a `LATER` part, so the lookahead adds it to the playout.
  `threat()` is the hardest blow without a precondition (not a submission or a finisher that needs the target in a
  state) times 0.6.
- **Closing in.** The flat "closing in +3" part is gone (a free move now covers the gap whenever a blow can follow). A
  dash is worth `NEXT_TURN` x the actor's threat x the share of the ground it gains towards being in reach, but at
  least `CLOSE_FLOOR` of it against a harder hitter, minus the exposure: the strong close in, the weak don't (two
  equal fighters out of each other's reach may both wait; the fight screen's repeat penalty breaks that).
- **Potential** is the best shallow `value()` of `moves()` with `POTENTIAL_CELLS` candidate cells (no dash, no pure
  moves): a free move counts, so being a few cells off is the same as being next to them. The cache key
  (`situation_key()`) already carries every sheet's position. The lookahead plays `to`/`away`/`land` through
  `resolve()`; for someone who wants to yield, fleeing is worth `YIELD_FLEE` instead of -20.
- **Fight screen.** `select_pick()` sets `dest`/`away` from the pick (the map shows it, the log says "A moves ...");
  `fingerprint()` for the repeat penalty includes cells; `suggest()` gets the fight's map.
- **Ratings.** `duel()` was already on the arena 4 cells apart; it now swaps who starts west on odd seeds.
  `balance.analyze()` reports `speed` and `reach` (`balance.reach()`), shown by the editor.

### Numbers (`uv run python rating.py fighters/*.json --creature wolf --creature cyclops -n 30`)

| Sheet | before | after |
|-------|-------:|------:|
| aida_grassi | 5.4 | 5.1 |
| aria_calder | 5.1 | 4.6 |
| britney_rogers | 5.3 | 5.1 |
| daisy_murray | 5.3 | 5.2 |
| hatsumi_masane | 5.7 | 5.3 |
| irina_prikhodko (frail) | 3.7 | 3.3 |
| julia_hartman | 5.3 | 5.2 |
| lola_corredor | 5.0 | 4.8 |
| luz_avalos | 5.9 | 5.9 |
| marie_claire_girardot (frail) | 3.8 | 3.6 |
| pete_rammer | 7.9 | 8.2 |
| zoie_ross | 5.7 | 5.5 |
| zoya_mitchell (elite) | 9.8 | 9.5 |
| wolf | 6.2 | 5.9 |
| cyclops | 11.3 | 11.6 |

Time for that run: about 41 s before, about 92-105 s after (2.2-2.5x; the budget was 1.5x). A first version took
4 min 15 s; pruning cells by kind, dropping actions no cell can make usable, and replacing the dash's potential
lookup with a threat-based estimate got it there. What is left is mostly the legality checks (`why_not_free()` about
a quarter) and `value()` over about 20 more moves a turn. The calibration holds without a data change (baselines 5
and 6 within 0.6 of their level, the frail sheets under 4.5, the elite one 6 levels above them), so **no action data,
speed formula or weight needed tuning**; the weights above are the ones the rerun was made with. Over budget on time,
so `optimize-grid-ai` is the next step before larger rooms (the candidate-cell prune and the fork per cell are where
to cut).

