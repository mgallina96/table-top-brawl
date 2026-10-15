# 7. Better strength ratings

## Why

`rating.py` rates a character by duels against humanoids with every stat at N and only the common pool. Known
biases:

- **One-on-one only:** pack and support creatures (the rat's `swarm_bolstering`) can't show their worth; the rat
  "loses to every rung".
- **No scene tags:** `wall` / `blinding` actions never come up.
- **Reference opponents have no own actions,** so every sheet (3–6 own actions) leans "stronger than its tier".
- **No tags:** actions that require a defender tag never get used (the editor's rating panel lists them).
- **AI taste:** weights in `ai.value()` shape the result. The duels use the heuristic only, not `suggest()`'s
  lookahead (too slow for hundreds of duels: see `13_faster_simulations.md`).

## Approach (pick what's worth it)

1. **Pack rating:** rate a group, e.g. "3 wolves" as one side vs one baseline(N). Add a `rate_group(chars)`
   that builds the scene with sides (`ai.side_of`, `DUEL_SIDES` generalized). The duel loop in `rating.duel()`
   needs to handle more than two fighters: order by initiative, skip turns with `upkeep`, end when one side is
   all out. The fight loop in `tests/test_simulation.py` is a good model. Report "how many of these equal one
   level-N person".
2. **Scene tags:** run each rung with and without `{"wall", "blinding"}` and report both, or add a `--env`
   option to `rate()`.
3. **Fairer ladder:** optionally give the baselines a few generic own actions (a "trained" variant), or rate
   against a sample of real sheets (the roster) as a second number: "beats 7 of 12 fighters".
4. **Tags:** give baselines the tags the character's actions ask for (like `balance.scenario` does), or report
   the share of the action list that is never usable.

## Pitfalls

- Keep `rate()` deterministic (fixed seeds) and quick enough for the editor (2–5 s today; it runs in a worker
  with `stop` and `progress`).
- `tests/test_rating.py` pins the ladder (baseline N rates about N) and frail < elite; group ratings need their
  own tests.
- The editor's rating panel (`editor.render_rating`) and the CLI (`rating.describe`) both render results;
  update both.

## Tests

- Two wolves rate higher than one wolf.
- A pack creature with an ally-buff action rates higher in a pack than alone.
- Ratings stay the same with the new options off.
