# 3. Smarter AI choices

## Why

`ai.value()` is a one-move-ahead estimate with hand-set weights. It plays reasonably (baselines rate at their
own level; the roster follows its tiers) but has blind spots that show up in real fights.

## Current blind spots (in `ai.py`)

1. **Objects:** `options()` offers `R.POOL[0]` for any pick-up. It should pick the best object the actor can
   use: `R.obj_unmet()` empty, then the highest `R.held_dice()`, and ranged objects if the actor has `shoot`.
2. **Compel "choose" target:** `options()` always names the actor. Better options: an ally of the actor who
   wants the fight, or the enemy's own ally (turning them against each other). Score each candidate.
3. **No lookahead:** it never values "pin now, choke next turn" except through the flat `HARM["pinned"]`, and it
   ignores the opponent's reply (a wild swing that leaves it off balance only costs the condition's weight).
4. **Compulsions at a flat rate** (`3 × min(3, turns) × p`): it overplays `fear` (67% of Pete's moves in the
   rating duels).
5. **Allies:** it never targets an ally with a buff that has a cost unless the ally is in trouble
   (`needs_help()` is only used for closing in).

## Approach

- **(1) and (2)** are local changes in `options()` / `value()`. Write the candidate generation in `options()`
  and score inside `value()`.
- **(3) A short simulation for the top few moves** (the big win, and accurate for any mechanic):
  - take the top 5 from the heuristic,
  - dry-run each through `R.resolve()` on deep copies, N≈100 times (see `balance.simulate()`, which already
    snapshots and restores `R.POOL`),
  - score the result state with a static evaluation: HP shares, `HARM` of the conditions on each side, the
    enemy done per lethality,
  - optionally let the enemy reply once with the heuristic.

  Use it for `suggest()` only (a one-off, under 1 s), not in rating duels (too slow), unless a "deep" rating
  mode is added.
- **(4)** Value a compulsion by the turns it is expected to last (`balance.analyze` already computes this with
  the resist check) times what it takes away from the enemy: their best move's value.

## Pitfalls

- Any change to `value()` moves the strength ratings. Rerun
  `uv run python rating.py fighters/*.json --creature wolf --creature cyclops --level 5 -n 30` before and after and
  compare. `tests/test_rating.py` checks the ladder (baseline N rates about N) and frail < elite.
- `suggest()` must stay deterministic (fixed seeds) so `i` gives the same answer twice.
- Keep `ai.py` free of Textual / UI code.

## Tests (`tests/test_ai.py`)

- Picks the heavy object when it can lift it, and the light one when it can't.
- A "choose" compel names someone sensible.
- With the simulation, a pinned enemy and a choke available: the choke wins over a jab.
- `suggest()` returns the same ranking twice.
