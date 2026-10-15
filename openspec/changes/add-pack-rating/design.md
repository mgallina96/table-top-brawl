## Context

`rating.rate(char, pool)` plays `DUELS` fixed-seed duels per rung against `balance.baseline(N)` (every stat N, common
pool only) and interpolates the level where the win share crosses 50%. `rating.duel()` is strictly two fighters:
`order[turn % 2]`, `foe = y if actor is x else x`, sides forced by `DUEL_SIDES`. The fight loop in
`tests/test_simulation.py::fight()` already handles any number of fighters (order by initiative, skip with
`upkeep()`, remove those who fled), and `ai.side_of()` / `allied()` already understand sides, including
`pack:<creature id>` for spawned creatures. `R.fork()` copies characters cheaply.

## Goals / Non-Goals

**Goals:**

- Rate N copies of a character (or a list of characters) as one side against one baseline opponent.
- A "pack size" figure: the smallest group of a creature that fights at or above the reference level.
- Deterministic results (fixed seeds) and the same cost profile as today in the editor (worker, `stop`, `progress`).

**Non-Goals:**

- Groups on both sides (N wolves vs M people). One opponent keeps the ladder meaning "a level-N person".
- Changing `ai.value()` or the single-fighter ratings.
- Mixed groups in the editor UI (the CLI can take several sheets; the editor rates a template's pack only).

## Decisions

- **A separate `skirmish()` loop, `duel()` untouched.** Rewriting `duel()` to handle groups would risk moving every
  existing rating (initiative draws, rng order). A new loop for 2+ fighters on a side keeps `rate()` byte-for-byte
  identical; `rate_group()` reuses the ladder walk by passing the play function in. Alternative considered: make
  `duel()` the 1-member case of `skirmish()` — cleaner, but changes the rng stream and so every number in the roster.
- **Sides by name, like `DUEL_SIDES`:** members are named `Fighter`, `Fighter 2`, ... on side `fighter`, the
  baseline `Opponent` on side `opponent`. The AI targets enemies and helps allies (`swarm_bolstering` reaches a
  packmate) without new code.
- **End condition:** a side is out when every member is down, dead, out cold or fled; the other side wins.
  `MAX_TURNS` scales with the number of fighters (turns are per fighter) so a pack fight isn't cut short.
- **Pack size:** rate groups of 1..`MAX_PACK` (default 6) at the reference level only (score at level 5), stop at
  the first group with score >= 50%. Reported as "about 3 wolves fight like one level-5 person", or "more than 6".
  Rating the whole ladder for each group size would be too slow for the editor.
- **Seeds:** duel `i` of rung `level` for a group of `k` uses `seed + 1000 * level + 100_000 * k + i`, so group
  sizes don't share dice with each other or with the single ratings.

## Risks / Trade-offs

- [Pack fights take longer] → only the reference rung for pack size; `stop` is checked between fights; fewer
  `DUELS` per group in the editor if needed.
- [AI focus-fire is crude with 2+ enemies on the other side? Here the baseline faces several] → `FOCUS` and
  `RESCUE` already exist; the baseline's choices are what they are, and the figure is relative anyway.
- [A creature that can't hurt the baseline at all never reaches 50%] → "more than MAX_PACK" is a valid answer.

## Open Questions

- Should the editor compute the pack figure automatically for every creature, or behind a button (it roughly
  doubles the rating time)?
