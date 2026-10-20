## Why

`src/fights/engine/rating.py` only plays one-on-one duels, so creatures built to fight in groups (wolves, the rat with
`swarm_bolstering`) can't show their worth: the rat "loses to every rung" even though a swarm of them is a real
threat. A narrator needs to know how many of a creature make a fair fight for one person.

## What Changes

- Add a group rating: several characters on one side against one `balance.baseline(N)` opponent, walking the same
  ladder as `rate()`, and reporting the level the group fights at.
- Generalize the duel loop to more than two fighters: initiative order, `upkeep()` for fighters who can't act or are
  `compel_stuck`, `cleanup()` after every turn, end when one side is all out (down, dead, out cold or fled).
- Report "how many of these equal one level-N person" by rating groups of 1, 2, 3... of the same creature until the
  group reaches the reference level.
- CLI: `python -m fights.engine.rating --creature wolf --pack 3` (and `--pack` for sheets); the editor's rating panel shows the pack line
  for creatures.
- Single ratings (`rate()`) stay exactly as they are.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `strength-rating`: adds rating a group of fighters as one side, and the "how many make one level-N person" figure.

## Impact

- `src/fights/engine/rating.py`: new `rate_group()` / `pack_size()`, a multi-fighter `skirmish()` loop next to `duel()`, sides
  generalized from `DUEL_SIDES`; `describe()` gains a pack line.
- `src/fights/engine/ai.py`: no scoring change; `options()` / `choose()` already take a scene and sides.
- `editor.py`: `render_rating()` shows the pack figure for creature templates (computed in the same worker, with
  `stop` / `progress`).
- `tests/test_rating.py`: new group tests; the existing ladder and roster tests must not move.
- `CLAUDE.md`: strength rating section.
