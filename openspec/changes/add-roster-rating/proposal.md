## Why

The ladder's reference opponents have only the common pool, while every real sheet carries 3–6 own actions, so
real fighters lean "stronger than their tier" against it. A second number against the actual roster ("beats 7 of
12 fighters") says where a character stands among the people it will really fight.

## What Changes

- Add a roster rating: fixed-seed duels against each sheet in the roster (the fighters folder, the character itself
  left out), reporting how many of them it beats (wins at least half the duels against), and the share of duels
  won overall.
- Roster opponents play with their own actions and tags (fresh status), exactly like the rated character does.
- CLI: `python -m fights.engine.rating data/fighters/x.json --roster data/fighters/` prints the line next to the ladder level.
- Editor: the rating panel shows the roster line for fighter sheets, using the in-memory sheets (unsaved edits
  count) and the same worker, `stop` and `progress` as the ladder.
- The ladder level stays exactly as it is.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `strength-rating`: adds a second figure measured against the real roster.

## Impact

- `src/fights/engine/rating.py`: `rate_roster(char, roster, pool, n, seed, stop, progress)`; `fresh()` already copies own actions;
  `describe()`.
- `editor.py`: `compute_rating()` collects the other sheets; `render_rating()` gets a roster line; the cache key
  includes the roster.
- `tests/test_rating.py`, `CLAUDE.md`.
