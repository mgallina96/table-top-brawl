## Context

- **The log** (`logs/2026-10-17_233507.txt`): 11 sheets on the warehouse, no sides (all on their own), all AI, delay
  0.8 s. The worst cases:
  - **Lola (4,8) and Aida (3,2):** 6 apart, both catch breath every turn ("too close to call", played out ±1.7).
  - **Britney (46,9):** catch breath ×90 ("+2.9 played out").
  - **Aria:** cover up ×86.
  - **Zoie:** `close_in` toward Hatsumi, then Luz, alternately, both down, between 6,33 and 6,35.
  - **The last 5 standing** all wait.
- **The code:**
  - `moves()` builds `foes` from everyone on the grid not allied, the down included.
  - The dash's `closer for the next turn` part and `advance()` use those foes and `threat()`, with no `done_with()`
    check.
  - `suggest()` takes the advance-only path when no enemy is within the horizon, counting the down.
  - `done_with(target, level)` exists and the damage scoring uses it.
  - `ai.Repeats` (the fight screen's) penalises the same move in the same fingerprint.

## Goals / Non-Goals

**Goals:**
- Nobody walks towards, or is held in place by, enemies they're done with.
- Stalled fights resolve: pressure grows while nothing happens, until someone engages.
- No loss of strength in normal fights, and no change to ratings.

**Non-Goals:**
- Changing the free-for-all's logic otherwise. Letting two others weaken each other is still allowed while the fight
  progresses elsewhere: the clock is per fight, not per fighter.
- Duels (`choose()`): a duel ends at the first down, and its standoffs are bounded by `MAX_TURNS`.

## Decisions

### 1. Live enemies

`live_foes(actor, scene, sides, lethal)` returns enemies on the grid who aren't `done_with()` at the actor's lethality
for them (`lethality_of()`). It is used by:

- **the dash goals** in `moves()`: a dash towards a done-with target gets no "closer" part. The move is still listed
  (so it stays legal), but is worth only its own parts;
- **`advance()`:** it marches only towards live foes;
- **`suggest()`'s horizon test:** "no enemy within the horizon" means no live foe within it.

Everything else (exposure, threat, playouts) keeps every fighter who can act: a downed enemy can't act anyway.

### 2. Idle moves

`idle(move, actor, scene, sides, lethal, grid)` is true when the move changes nothing that brings the fight forward:

- **the action** is self-targeted with no `move`, `flee`, `picks_up`, `heal`, and no `remove_self_conditions` of a
  condition with `HARM > 0` (getting up from prone isn't idle);
- **resting:** if it has `stamina_gain`, the actor's stamina is at least half its max (resting when spent isn't
  idle);
- **moving:** a `wait` or any move with `to` is idle unless the destination is closer by path steps
  (`path_steps()`) to the nearest live foe than the start is.

Opponent actions are never idle.

### 3. The stall clock

`ai.Stall` keeps `quiet` (quiet rounds in a row), the `best_gap` ratchet, and a turn counter. `Stall.note(before,
after, order_len)` is called after every turn, the user's and skipped ones included:

- `before` / `after` are light snapshots: each fighter's HP, whether they can act, pinned or held, and the gap.
- **The turn is active** if any living fighter lost HP, went down or out cold, or became pinned or held; or if
  `gap(after)` (the smallest path distance between two live enemies, over all such pairs) is below
  `best_gap`, in which case `best_gap` is lowered.
- **The count:** an active turn resets `quiet` to 0. After `order_len` quiet turns in a row, `quiet` += 1, and so on
  per round.
- **The gap** is computed from path fields already cached per map (`path_steps()`), bounded to each fighter's
  nearest live foes. It costs well under a millisecond with 11 fighters.

### 4. Stall pressure

`suggest(..., stall=0)`: when `stall >= QUIET_ROUNDS` (2), each idle move's score (played out or heuristic) loses
`STALL_STEP × (stall − QUIET_ROUNDS + 1)` (1.0, so 1, 2, 3 …), with a part `("stalling", −x)`.

- **When:** it is applied after the playouts and before the repeat re-rank, so ties and `Repeats` work as today.
- **Purity:** `suggest()` stays pure. Only the fight screen passes `stall=self.stall.quiet`.
- **`bench_quality` fights** pass it too, so the benches see what the screen sees.

*Why growing instead of a flat penalty:* a flat one large enough to break every standoff would also push fighters out
of sensible waits (guarding when outnumbered for a turn). A growing one only bites when the whole fight has stalled.

### 5. The fight screen

- **The clock:** `FightApp.stall = ai.Stall()`, noted in `after_turn()` (and for skipped turns), not saved (a resume
  starts fresh, like `Repeats`).
- **Explanations:** `explain_pick()` shows the stalling part.
- **The log:** the sub-title isn't changed. A log line "The fight has stalled (N rounds): idle moves cost more" is
  written once when pressure starts, and again whenever it grows by a whole step.

### 6. Measurement

`tests/bench_quality.py --what standoff [--seeds 20]`:

- **The scene:** the author's fight, read from a fixture (`tests/fixtures/standoff_warehouse.json`: the 11 sheets'
  names and start cells, no sides, lethality down). The sheets come from `fighters/` and are read only.
- **How it's played:** the fight-screen AI (`FIGHT`, `Repeats`, `Stall`) up to 200 rounds per seed.
- **What it reports:** the idle share, the longest quiet stretch, rounds to the last fighter standing, and the worst
  "stuck on two cells" streak, with stall pressure off (today) and on.

**Targets** (on): an idle share of 25% or less, every seed finished, no two-cell streak over 6 turns.

**The strength gate:** `--what versus --param STALL_STEP=0,1.0 --with-fights`. Mirror fights, 3 a side on 20×20,
≥ 150, and the interval must reach 50%.

If the targets aren't met at `STALL_STEP` 1.0 / `QUIET_ROUNDS` 2, the bench tries 1.5 / 1 and records both. The
chosen values go in the Results.

## Risks / Trade-offs

- **Reckless play when stalled:** that's the intent, and it's bounded. Pressure resets as soon as anything happens, so
  a fight that's going stays as it is.
- **A free-for-all's "let them fight" logic** is weakened while everyone waits, and untouched while someone fights.
- **Frozen cases with downed enemies** change, so they are refrozen with the reason in the commit.

## Open Questions

None.

## Results

### Before

`uv run python tests/bench_quality.py --what standoff --seeds 20 --stall ""` on today's AI (no live-foes fix, no
pressure; the clock only counted), 20 seeds of up to 200 rounds, 20 968 acts:

- **Idle share:** 62.5% (cover up 6 087, catch breath 2 612, brace 2 498, wait 1 833, a sheet's wait 68).
- **Finished:** 0 of 20 seeds within 200 rounds.
- **Longest quiet stretch:** 151 rounds (median over seeds 92; 1 664 turns in a row).
- **Worst two-cell streak:** 153 turns (Luz Avalos, seed 1007).

The author's fight is reproduced: nobody finishes, most turns are idle, and the fighters who do move go back and
forth.

### After

The same bench, 20 seeds of up to 200 rounds each (`--stall 1.0/2,1.5/1`):

| setting | idle share | finished | rounds (median) | longest quiet stretch | worst two-cell streak |
|---|---|---|---|---|---|
| before (today) | 62.5% | 0/20 | 200 | 151 rounds | 153 |
| live foes only, pressure off | 36.8% | 13/20 | 88 | 18 rounds | 6 |
| pressure 1.0/2, playout pick unchanged | 36.6% | 11/20 | 118 | 12 rounds | 7 |
| pressure 1.5/1, playout pick unchanged | 33.6% | 13/20 | 79 | 133 rounds | 5 |
| pressure 1.0/2, pick ordered, march as before | 31.6% | 17/20 | 94 | 8 rounds | 5 |
| pressure 1.5/1, pick ordered, march as before | 27.7% | 16/20 | 81 | 145 rounds | 5 |
| **pressure 1.0/2 (shipped)** | **30.4%** | **17/20** | 94 | 8 rounds | 8 |
| pressure 1.5/1 | 25.9% | 16/20 | 73 | 11 rounds | 5 |

- **Most of the gain is the live-foes fix**: bodies no longer stop the march or pull anyone around.
- **The pressure also orders the playout pick (an implementation reading of Decision 4).** Taken off the idle moves
  only after the playouts, it changed nothing: the moves played out were still the three idle ones (cover up, brace,
  catch breath ahead of a `break free` at -0.4), so a penalty on all three left the order between them as it was.
  The pressure is therefore taken off the heuristic score that picks the moves to play out, and added to each run of
  the ones played out. The playout itself, the ties and `Repeats` work as before.
- **No march for one who can't walk.** A fighter clinched with a body and with no live foe near took the march
  path, which lists no target, so `break free` was never offered. Now one under `move_block()` thinks as usual.
  That is the last two rows.
- **Chosen values:** `STALL_STEP` 1.0, `QUIET_ROUNDS` 2: the most seeds finished. 1.5/1 has a lower idle share and
  a shorter fight, but finishes one seed fewer.
- **Targets: missed with both settings the design names.**
  - Idle share: 30.4% (1.5/1: 25.9%) against ≤ 25%.
  - Seeds finished: 17/20 (16/20) against all of them.
  - Worst two-cell streak: 8 (Luz Avalos, seed 1007) against ≤ 6. 1.5/1 meets it with 5.
- **Strength gate:** `--what versus --param STALL_STEP=0,1.0 --duels 0 --with-fights --fights 160 --per-side 3
  --size 20`, run before the move_block change. Pressure on wins 49.4% of 160 mirror fights (95% 41.6% .. 57.1%,
  28 draws). The interval reaches 50%: **passes**.
- **What is left** (traced on seeds 1000 and 1005): the survivors are clinched with downed fighters. `cleanup()`
  releases a downed holder's pin but keeps the clinch, and clinched fighters can't move (`move_block()`), so they
  stay next to a body. Two of them two cells apart then trade taunts and "call them out" compulsions. Each success
  (`rattled`, `compelled`) is an active turn by the clock's rules and resets it, while nobody's HP moves. Breaking
  free of a body is now offered and wins under pressure, but whoever is left can still be held in place by the
  verbal exchange. These are rules outside
  this change (the clinch with a body, verbal conditions counting as progress), for the author to decide.
- **Other checks:**
  - `tests/test_frozen_ai.py` passes unchanged: no frozen case changed, nothing refrozen.
  - The roster rating (`rating.py fighters/*.json`) prints identically to main.
  - `bench_grid.py --check`: the same single miss as main (`camps10` 50x50 n=48, 1 401 ms against main's 1 259 ms
    on the same machine). The other deep timings are within a few percent of main.

### Follow-up rules (approved after the measurements, not re-measured)

From the traces above, the user approved two rule changes. They were added to this change without re-running the
benches:

1. **A clinch ends when one of the pair goes down or out cold.** In `R.cleanup()`, alongside a downed holder letting
   go, every clinch of a fighter who can't act becomes striking (`relate()`, which also ends a pin or hold between
   the two, whoever held whom). So the one left standing can move.
2. **Only harm resets the stall clock:** HP loss, going down or out cold, becoming pinned or held, or the gap's new
   low. Words no longer reset it: harmful conditions alone (a taunt's `rattled`) and compulsions ("call them out").

`frozen_ai.json` didn't change.
