## 1. Engine-side loop

- [ ] 1.1 Save the current roster ratings (
  `uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30`) as the before-numbers
- [ ] 1.2 Add `skirmish(group, opp, seed, pool)` in `src/fights/engine/rating.py`: names `Fighter`, `Fighter 2`, ... vs `Opponent`, sides
  by name, initiative order, `upkeep()` / `compel_stuck`, `cleanup()`, fled fighters removed, `MAX_TURNS` scaled by
  fighter count, `R.POOL` saved and restored
- [ ] 1.3 Record per fight: winner side, how it ended, damage dealt/taken by the group, actions used by the group

## 2. Group rating and pack size

- [ ] 2.1 Factor the ladder walk of `rate()` so it takes a play function; `rate()` keeps calling `duel()` unchanged
- [ ] 2.2 Add `rate_group(chars, pool, n, seed, stop, progress)` using `skirmish()` with seeds
  `seed + 1000*level + 100_000*k + i`
- [ ] 2.3 Add `pack_size(char, pool, max_pack=6, ...)`: group sizes 1..max at the reference rung only, first score >=
  50%
- [ ] 2.4 `describe()` prints a pack line ("about 3 wolf fight like one level-5 person" / "more than 6")

## 3. CLI and editor

- [ ] 3.1 `python -m fights.engine.rating --pack K` rates K copies of each given sheet/creature as a group; `--pack-size` prints the pack
  figure
- [ ] 3.2 `editor.render_rating()` shows the pack figure for creature templates; computed in the rating worker,
  honouring `stop`, `progress` and `rating_cache`

## 4. Tests

- [ ] 4.1 Two wolves rate higher than one wolf (`tests/test_rating.py`, small `n`)
- [ ] 4.2 Rats as a group use `swarm_bolstering` on a packmate and rate higher than one rat
- [ ] 4.3 Group rating is repeatable; `stop` aborts it
- [ ] 4.4 `pack_size` is 1 for the cyclops and >= 2 (or "more than max") for the rat
- [ ] 4.5 Rerun the roster: every single rating identical to 1.1; `test_rating.py` ladder and frail < elite still pass

## 5. Docs

- [ ] 5.1 `CLAUDE.md` strength rating section: group rating, pack size, seeds, CLI flags, editor panel
