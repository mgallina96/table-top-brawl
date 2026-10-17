## Context

- **`suggest()`** returns ranked entries, the played-out block first. Moves not `apart()` from the best by `NOISE` (2)
  standard errors are marked `tied`, ordered by their heuristic score.
- **The fight screen** (`think()` → `thought()`) applies `Repeats.rank()` and, after `ai-breaks-standoffs`, the stall
  part, then takes the first entry. `select_pick()` selects it, and `auto_fire()` plays it.
- **`FightApp.rng`** (`random.Random(seed)`) rolls the dice and initiative.
- **Ratings** use `choose()`, unaffected.

## Goals / Non-Goals

**Goals:**
- Less repetitive fights in the fight screen, at no strength cost for close calls and a small, bounded one for
  recency.
- Reproducible with `--seed`, and the dice never shifted.

**Non-Goals:**
- Styles per fighter (`add-ai-personalities`).
- Variety in ratings, duels, the CLI or `suggest()` itself, which stays pure and deterministic.

## Decisions

### 1. Where it applies

A pure function, `pick_varied(ranked, rng, recent, name) -> (entry, info)`, runs in the fight screen after the stall
and repeat adjustments:

1. **Recency:** for each played-out entry whose action id is `recent[name][0]`, subtract `RECENT_STEP`; for
   `recent[name][1]`, subtract `RECENT_STEP / 2`. The entry gets a `("used last turn", −x)` part. Re-rank the
   played-out block.
2. **Close calls:** the best entry b, then the candidates: played-out entries with `tied` true, or whose adjusted
   score ≥ b's − `CLOSE_MARGIN`.
3. **The pick:** with one candidate, take it. Otherwise draw one, each weighted by `exp((score − b.score) /
   CLOSE_TEMP)`, with `rng`. `info` = the candidate count.

Unplayed entries (heuristic only) are never candidates. A forced pick isn't touched: a compulsion's forced target,
or a single legal move.

### 2. The generator

`FightApp.ai_rng = random.Random(f"{seed}:ai")` (with `seed` None it is `random.Random()`, like the dice).

- **The dice stay put:** `FightApp.rng` is never drawn for variety, so the dice sequence of a fight doesn't move.
- **Reproducible:** with `--seed`, the same picks repeat.
- **Resume:** it doesn't restore the generator's state. Initiative is rolled again on a resume anyway.

### 3. Recent actions

`ai.Recent`: `{name: (last_action_id, before_that)}`, noted after every real turn of that fighter, the user's
included, in `after_turn()`. Skipped turns don't count. It isn't saved, so it starts empty on a resume, like
`Repeats`.

### 4. The explanation and the `i` key

- **The explanation:** `explain_pick()` adds "picked among N close calls" when N > 1, and the recency part.
- **The `i` key** shows the same pick the auto turn would make. The draw is made once per turn and cached on
  `turn_no`, so pressing `i` twice shows the same move and the auto turn plays it.

### 5. Measurement

- **The close-call shuffle alone:** `bench_quality.py --what versus --param RECENT_STEP=0 --variety off,on
  --with-fights` must reach 50%.
- **The shuffle plus recency:** `--param RECENT_STEP=0,0.75 --variety on` must reach 45%. The measured cost is
  recorded.
- **Variety:** on 3-a-side fights and the standoff scene, the share of each fighter's turns that repeat their
  previous action id, and the number of distinct actions per fighter per 20 turns, before and after.

If recency at 0.75 misses 45%, the bench tries 0.5 and records both. The chosen value goes in the Results.

## Risks / Trade-offs

- **"Slightly weaker" is a choice:** the author asked for it. It is bounded by the 45% floor and stays out of ratings.
- **Shuffling can look erratic** if the margin is too wide. `CLOSE_MARGIN` is small (0.5 HP of score), and the
  weights favour the best.
- **Interaction with `Repeats`:** both lower repeated moves. Recency is per fighter and situation-free, `Repeats` per
  situation, and they add up. The bench's repeat share shows whether the sum is too strong.

## Open Questions

None.
