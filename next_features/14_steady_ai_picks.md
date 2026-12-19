# 13. Steady AI picks: the same wait every turn

## Why

The AI isn't slow on average, but how long it takes to choose a move varies: under a second on some turns, much more
on others. In the fight screen that variation reads as lag or a freeze. The goal: a pick takes about the same time in
every situation, and spare time on fast turns goes into work for later turns.

## What already exists (as of 2026-12-19)

- **The AI turn stream** (`src/fights/present/fight/stream.py`, `docs/dev/ai.md`): while a turn animates and waits,
  it computes the AI's picks for up to `STREAM_AHEAD` turns ahead. This is already "work ahead when there's time".
- **The delay counts from the turn's start**: a pick ready before the auto-play delay is never seen as lag.
- **`MAX_UNITS`** caps one pick's *work* (units, not seconds), and only where the scene is pruned (`FIGHT` budget,
  more than `SMALL` fighters near): a 2- to 6-fighter scene runs uncapped.

So the wait you notice should come from:
1. **The stream stops**: before a fighter the user plays, at waves and objectives, at a fight's first pick. The next
   AI pick starts from nothing.
2. **One pick takes longer than the delay**: big fights, or small scenes that `MAX_UNITS` never cuts.
3. **Equal work, unequal time**: the work cap is fixed, but the seconds behind it vary with the scene, the caches
   and the map.

## Step 1: measure (do this first)

A throwaway script in `.scratch/`: time every pick and note whether the stream had it ready, in a small duel, the
Battlefield, the grocery store and a fight where the user plays a fighter. Look at where the slow picks fall:
- mostly stream misses → work ahead during the user's turn (below);
- mostly slow picks → the pick with a deadline (below).

## Idea A: a pick that can stop at any time

- **The cheap ranking first.** `choose()` (the heuristic, no playouts) gives a playable pick in milliseconds.
- **Playouts in rounds.** Today a move's `SEARCH_RUNS` runs go one after another. Interleave them: one run per
  candidate move per round, so every round ends with a complete ranking.
- **A deadline** (e.g. 1.5 s): play the best ranking finished so far. **A floor** too, so fast picks don't look
  different from slow ones; auto-play's delay already gives one.
- **Nothing changes when there's time.** If every round finishes before the deadline, the pick is exactly today's.

**The catch: determinism.** With a clock cut, the same fight plays differently on a busy machine than on an idle one.
Replays are fine (they replay `fight.commands`, not the AI). What relies on a repeatable AI:
- the frozen AI snapshots (`tests/test_frozen_ai.py`);
- the stream's exact-match rule and its tripwire `test_identical_with_and_without()` (`tests/test_ai_stream.py`);
- the strength ratings and duels.

Fix: two modes. Clock mode only in the fight screen in a presenter host; the current work-unit mode for the tests,
the rating, duels and the CLI.

## Idea B: work ahead during the user's turn

While the user chooses, the AI can't compute its next pick: the state depends on the user's command. Options:
- **Fill the cache** (`PotentialCache`) for the AI fighters who act next. Safe: it's keyed on the situation, so a
  wasted entry costs nothing and no pick moves.
- **Guess the user's likely move** and compute the next pick for it. More complex; a wrong guess only costs time,
  as a stream miss does today.

## When it turns into work

A change (`/opsx:propose`), with the measurement's numbers in its design.md. Any change to the AI's picks needs the
frozen snapshots refrozen (`uv run pytest tests/test_frozen_ai.py --snapshot-update`).
