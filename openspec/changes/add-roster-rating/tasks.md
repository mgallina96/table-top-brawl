## 1. Roster duels

- [ ] 1.1 Save the current roster ladder ratings as before-numbers
- [ ] 1.2 Add `ROSTER_DUELS` and `rate_roster(char, roster, pool, n, seed, stop, progress)` in `src/fights/engine/rating.py`: members
  sorted by name, the character left out, `duel(char, member)` with seeds `seed + 7_000_000 + 1000*j + i`
- [ ] 1.3 Result: `{"beats": k, "of": m, "share": s, "members": {name: score}}`; `progress` after each member, `stop`
  between duels
- [ ] 1.4 `describe()` prints "beats 7 of 12 fighters (61% of duels)"

## 2. CLI and editor

- [ ] 2.1 `python -m fights.engine.rating --roster DIR` loads the sheets in DIR and adds the roster line for each rated sheet
- [ ] 2.2 `editor.compute_rating()` passes the other in-memory sheets (`rating_input()` of each sheet owner) for a
  fighter sheet; cache key includes them
- [ ] 2.3 `render_rating()` shows the roster line under the level

## 3. Tests

- [ ] 3.1 Zoya (elite) beats more roster members than Irina or Marie-Claire (frail), with a small `n`
- [ ] 3.2 The rated sheet is left out of its own roster (by path, and by name for editor sheets)
- [ ] 3.3 Repeatable; `stop` aborts
- [ ] 3.4 Ladder levels identical to 1.1; `test_rating.py` still passes

## 4. Docs

- [ ] 4.1 `CLAUDE.md` strength rating section: the roster figure, its seeds, CLI flag and editor line
