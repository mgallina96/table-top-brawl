## Context

`ai.suggest(deep=True)` ranks moves by `value()`, plays the best `SIM_TOP` (5) `SIM_RUNS` (100) times through `resolve()`
and ranks them by the average change of `evaluate()`; moves the playouts can't tell apart (`apart()`) are ordered by
the heuristic and marked `tied`. `evaluate()` is only called from `lookahead()` (`ai.py`), and duels (`choose()`) never
use it. Probing the Ghoul vs Julia opening at `apart`: heuristic "close the distance" +2.8 (first), played out -0.2
(last); taunt +0.2, cover up +0.1. At `striking` the Ghoul's dirty claw is +5.4, Julia's best move +2.1.

## Goals / Non-Goals

**Goals:** closing in (or keeping away) is judged by what the fighter can do at the new range; a loop of unproductive
moves breaks up by itself; the strength rating and duels are untouched.

**Non-Goals:** opponent replies or multi-turn rollouts; noise in `suggest()`; changing `value()`, `choose()` or any
rating; hard "skip after N repeats" rules.

## Decisions

**1. Position term in `evaluate()`, not a change to `value()`.** `value()` is shared with `choose()`, so any change there
moves the ratings. The flat `closing in +3.0` and `backing off -2.0` parts stay: they decide which five moves are played
out (without them closing in would be about sixth of seven for the Ghoul and never played). `evaluate()` then overrules
them with what the playout sees.

**2. What "potential" is.** `potential(c, scene, env, sides, lethal)` is, for a fighter who `can_act()`, the maximum of
`value(..., shallow=True)` over `options(c, ...)` moves that have an opponent target (not allied) and no `set_range`
(so the flat closing parts don't inflate it); 0 when there is none. `shallow` stops compulsions recursing into
`options()`. `evaluate()` adds `POSITION_WEIGHT * (sum of potential over the actor's side - sum over the enemies)`.
Start with `POSITION_WEIGHT = 1.0` and tune on the Ghoul/Julia case: potential is an expected value per turn while
`trouble()` is accumulated state, so the weight is the one number that trades them off.
Worked example, Ghoul vs Julia: closing in raises the Ghoul's potential by about 5.7 and Julia's by about 2.0, so the
move is worth about +3.7 to the Ghoul and about -3.7 to Julia.

**3. Plumbing.** `evaluate()` takes `env` (legality needs it: `flee` wants `open`, walls); `lookahead()` and `suggest()`
pass it. `suggest()` creates a cache keyed by the situation (every fighter's HP, range map, condition names, held
object, stamina) so the 500 playouts, which reach only a few distinct states (hit, miss, crit), compute potential a
handful of times. `before` in `lookahead()` is evaluated with the same function, so differences cancel what
doesn't change.

**4. Kiting.** With a position term backing off pays for the weaker side. If it backs off and the stronger one closes
in again, they could cycle. Add a test with a strong and a weak fighter that plays both to a result; the position term
is bounded by `POSITION_WEIGHT` and the anti-loop penalty (decision 5) also applies, because backing off repeated in
the same situation loses score. The risk is documented; the weight is the knob.

**5. Anti-loop in `fight.py`, history-based and growing.** `FightApp.history` counts, per
(fighter name, action id, situation fingerprint at the time of choosing), how many times that move was played. It is
filled from every real turn that goes through `do_action(dry=False)` (the user's too, so mixed control works), kept in
memory and not saved: a resumed fight starts clean. The fingerprint is, for everyone in the scene: name, HP, range map,
condition names without timers and without `guarding`/`bracing`, because `cover up` creates and clears a stance every
turn, and a timed condition expiring and being reapplied shouldn't count as progress. Keyed on the situation at choice
time, an alternating loop (taunt, cover, taunt, cover) is a repeat, and a cycle returning to an earlier situation is too.
The penalty is `REPEAT_STEP * n * (n + 1) / 2` for a move already played `n` times in this situation (`REPEAT_STEP`
0.5: 0.5, 1.5, 3.0, ...), without a cap, so a very good move survives a few retries and nothing survives forever.

**6. Where the penalty applies.** `action_ai_suggest()` gets `ranked` from `AI.suggest()` unchanged and then re-ranks it
through `rank_with_repeats()`: only the simulated block (the first `SIM_TOP`) moves, on playout scores, and the
non-simulated moves stay behind it. A move's effective score is its played-out score minus its penalty; moves marked
`tied` count as the best move's score (the heuristic's ordering among ties is kept), and ties between equal scores keep
`suggest()`'s order. With no penalty anywhere the order is exactly `suggest()`'s. Both the `i` key and auto-play use
this path, so the hint matches what the AI will do. The explain line of a penalized pick says so (for example
`repeat -1.5`) in the dimmed log.

**7. Determinism.** `suggest()` stays seeded and history-free; the same fight history gives the same picks.

## Risks / Trade-offs

- Speed: potential needs `options()` per fighter per distinct state. Measure `suggest()` on a two-fighter scene and a
  pack scene before and after (now about 20 ms); the budget is 100 ms for two fighters, and the cache is the first
  lever, then `SIM_RUNS`.
- A bad `POSITION_WEIGHT` makes the AI too eager to close in or too shy. Tune with the Ghoul/Julia pair and one
  symmetric pair (no change of behaviour expected).
- Existing suggestion tests may legitimately change (the playout order now sees range); update their expectations with
  a reason, never weaken them. `tests/test_rating.py` must pass unchanged.
