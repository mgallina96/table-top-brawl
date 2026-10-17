## Why

The fight screen's AI is repetitive. A fighter lands the same strike turn after turn, for two reasons:

- **Ties always break the same way.** When several moves score within the playout noise of the best, they are
  marked `tied` and broken by the heuristic score, which is the same every turn.
- **A clearly better move is always played.** That's strongest, and also dull to watch. The author would rather the
  AI were slightly less strong than predictable in the fight screen.

`ai.Repeats` only penalises the same move in the very same situation, which rarely recurs exactly.

## What Changes

The fight screen's picks get two pieces of variety. Ratings, duels and the CLI are unchanged.

- **Close calls are shuffled.** Among the played-out moves tied with the best (not `apart()` from it), plus any whose
  score is within `CLOSE_MARGIN` (0.5) of the best's, the pick is random. Each candidate is weighted by `exp((score −
  best) / CLOSE_TEMP)` (`CLOSE_TEMP` 0.5), so the higher scores stay more likely.
- **Recently used actions weigh a little less.** Before the pick, a move whose action the fighter used on their last
  turn loses `RECENT_STEP` (0.75). Two turns back it loses half that. This applies in every situation, so a clearly
  better move still wins when the gap is large, while a move only slightly ahead gets alternated.
- **The random generator** is the fight's own AI generator, `random.Random(f"{seed}:ai")`. It is separate from the
  dice, so variety never shifts a roll, and the same `--seed` gives the same fight.
- **The order:** playouts → stall pressure (`ai-breaks-standoffs`) → repeat penalty (`Repeats`) → recency → the
  close-call pick.
- **The explanation** says what happened: "picked among 3 close calls", "(used last turn −0.75)".
- **Measured** with mirror fights (≥ 150, 3 a side, 20×20), variety on against off.
  - **The shuffle alone** must not be measurably weaker: the interval reaches 50%.
  - **With recency,** a slight cost is accepted, recorded, and bounded: the interval must reach 45%.

  Plus a variety metric on the standoff scene and on 3-a-side fights: the share of a fighter's turns that repeat
  their previous action, before and after.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-ai`: close calls and recency (new requirements).
- `fight-screen`: the AI's generator and the explanation.

## Impact

- **`ai.py`:**
  - `pick_varied(ranked, rng, recent)` (a pure function on the ranked list);
  - `Recent` (each fighter's last two actions);
  - `CLOSE_MARGIN`, `CLOSE_TEMP`, `RECENT_STEP`.
- **`fight.py`:** `FightApp.ai_rng`, `FightApp.recent` (updated after every real turn, not saved), applied in
  `thought()` and `select_pick()`; `explain_pick()`.
- **`tests/bench_quality.py`:** the mirror-fight gates with `--param`, and the repeat-share metric.
- **Tests:** new `tests/test_variety.py`, plus `tests/test_fight.py` (seeded, the explanation, dice unaffected).
- No rule change. Ratings and `tests/test_frozen_ai.py` (`suggest()` stays deterministic and pure) are unchanged.
- **Order:** after `ai-breaks-standoffs` (the same ranking code).
