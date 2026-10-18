## Why

The author's fight of 2026-10-17 (`logs/2026-10-17_233507.txt`) shows what goes wrong:

- **The setup:** 11 roster sheets on the warehouse, all on their own (a free-for-all), all AI-played. 640 acts over 987
  turns.
- **What they did:** 236 acts were catch breath and 195 cover up. Several fighters never left their cell. One dashed
  back and forth between two cells for 37 turns.
- **The end:** with five left standing, everyone waited until the author stopped it.

The log points to three causes:

1. **Downed enemies still pull fighters around.**
   - Zoie's back-and-forth was `close_in` "closer for the next turn" towards Hatsumi, then Luz, then Hatsumi... both of
     them down.
   - `moves()` lists every enemy on the grid (`foes` keeps the down and the unconscious), and the dash's worth and
     `advance()` don't check `done_with()`.
   - The attack scoring does check it, so nothing is ever done to them, but the walking keeps going.
2. **Downed enemies stop the march.** A fighter only marches (`advance()`, "nobody to fight this turn") when no enemy
   is within the horizon, and a downed body counts. So each of the five survivors had a body nearby: no march, every
   attack on the body scored as pointless, and cover up or catch breath was the best left.
3. **Standoffs.**
   - Lola and Aida started 6 cells apart, and both caught their breath or covered up for the whole fight.
   - With depth-1 playouts, whoever walks up takes the reply's blow first, so waiting scores better for both. Waiting
     costs nothing, because the AI has no notion that a fight should go somewhere.
   - Catch breath at full stamina still scores a little ("not winded"), and the playout's +1.7 to +2.9 comes from the
     opponent's reply.
   - The repeat penalty doesn't break it: the situation keeps changing slightly (someone's stamina, someone moving), so
     the count rarely climbs.

(1) and (2) are bugs. (3) needs something new: pressure that grows while a fight stalls.

## What Changes

- **Done-with enemies are not goals.** The dash's "closer for the next turn", `advance()`'s march and the "nobody to
  fight within the horizon" test only consider enemies the actor isn't done with (`done_with()` at their lethality),
  and who are on the grid. A body nearby no longer stops a march, and nobody dashes towards the downed.
- **Idle moves are recognised:** `ai.idle(move, actor)` is true for:
  - a self-targeted action with no move, flee, pick-up, heal or removal of a harmful condition;
  - one that gains stamina while the actor's stamina is at least half its max;
  - a `wait`, or any move, that doesn't bring the actor closer by path steps to an enemy they aren't done with.

  It is structural, so sheet variants like "hotel voice" (a cover up) count without being listed.
- **A stall clock:** `ai.Stall`, kept per fight by the fight screen like `ai.Repeats`. A turn is quiet when:
  - no living fighter lost HP or gained a harmful condition;
  - nobody got pinned, held or compelled;
  - the closest gap between live enemies hasn't reached a new low. It's a ratchet, so walking back and forth can't
    fake progress.

  `quiet` counts quiet rounds in a row; one full round is `len(order)` turns.
- **Stall pressure:** from `QUIET_ROUNDS` (2) quiet rounds on, `suggest(..., stall=n)` takes `STALL_STEP × (n −
  QUIET_ROUNDS + 1)` (`STALL_STEP` 1.0) off every idle move's score, growing each quiet round until closing in or
  attacking wins. The explanation says "stalling −2.0".
  - `suggest()` itself stays pure: the fight screen passes `stall`.
  - Duels and ratings (`choose()`) don't use it.
- **Measured.** A new bench scene replays the author's fight: the same 11 sheets, the same cells, all on their own,
  on the warehouse, 20 seeds. It reports:
  - the share of idle turns;
  - the longest quiet stretch;
  - rounds until one fighter is left standing (cap 200).

  Targets: idle share ≤ 25%, every seed finished within 200 rounds, no fighter stuck on two cells for more than 6 of
  its turns. Strength gate as `stronger-ai` set it: mirror fights (3 a side, 20×20, ≥ 150), stall pressure on against
  off, not measurably weaker.
- **The fixes for (1) and (2)** change some deep suggestions with downed enemies, so `tests/frozen_ai.json` may be
  refrozen. The commit must say which cases changed. Ratings are unaffected: a duel ends when someone goes down.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-ai`: done-with enemies aren't goals; idle moves; the stall clock and pressure (new requirements).
- `fight-screen`: the fight keeps an `ai.Stall` and passes it to suggestions; the explanation shows stalling.

## Impact

- **`ai.py`:** `moves()` (dash goals), `advance()`, the horizon test in `suggest()`, `idle()`, `Stall`, the stall
  term in ranking (next to `Repeats.rank()`).
- **`fight.py`:** `FightApp.stall` (updated after every turn, the user's too; not saved), passed in `think()`.
- **`tests/bench_quality.py`:** the `standoff` scene (the author's fight) and its metrics; mirror fights with
  `--param`.
- **Tests:** `tests/test_ai_grid.py` (no dash toward the downed; a body doesn't stop the march), new
  `tests/test_stall.py` (idle classification, the quiet ratchet, pressure growing until a closing move wins),
  `tests/test_fight.py` (the app passes the stall, the explanation shows it, with `tests/tui.py`).
- Ratings unchanged. `frozen_ai.json` may be refrozen (said in the commit).
