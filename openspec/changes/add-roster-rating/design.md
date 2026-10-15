## Context

`rating.rate()` compares a character with `balance.baseline(N)`: every stat N, `actions: []`, so only the common
pool. Real sheets add 3–6 own actions (made by the brawl-character builder), which the baseline never has, so sheets
rate above their tier more often than below. `rating.fresh(c, name)` builds a duel copy with `B.fighter()` (which
now keeps tags) plus the sheet's own actions; `duel(a, b, seed, pool)` already plays any two characters.

## Goals / Non-Goals

**Goals:**

- A second, easy-to-read figure: "beats 7 of 12 fighters (61% of duels)".
- Deterministic, cancellable, quick enough for the editor (the roster is about 13 sheets).

**Non-Goals:**

- Replacing the ladder level (it stays the absolute scale, and its tests stay).
- An Elo-style rating of the whole roster.

## Decisions

- **Primary: duels against the real roster.** Each sheet in the roster (minus the rated character, matched by
  path, or by name for unsaved editor sheets) is an opponent; `ROSTER_DUELS` (default 20) fixed-seed duels each;
  "beats" means a win share of at least 50% (draws count half, as on the ladder). Real opponents have their own
  actions, so the comparison is like for like.
- **Alternative considered: a "trained" baseline** with a few generic own actions at every rung. Rejected as the
  primary approach: which actions, and how many, is an arbitrary design choice that would itself need balancing,
  and it would shift the ladder all sheets are measured on. It stays an option if the roster gets too small to say
  much.
- **The roster is the fighters folder.** CLI: `--roster DIR`; editor: the sheet owners it has loaded (unsaved edits
  count, like the common pool does). Creatures are not part of it (they are rated on the ladder and with packs).
- **Seeds:** duel `i` against roster member `j` (sorted by name) uses `seed + 7_000_000 + 1000 * j + i`, so the figure
  only changes when the character or the roster changes.
- **Fresh status for everyone**, regardless of the sheets' current fight state.

## Risks / Trade-offs

- [A small or lopsided roster makes the figure noisy] → show the count ("of 12") and the duel share, not a level.
- [The figure changes when someone else's sheet is edited] → expected; the editor's cache key includes the roster.
- [About 13 × 20 duels adds a few seconds in the editor] → computed after the ladder, cancellable with `stop`,
  progress shown per opponent.

## Open Questions

- Should the roster line also name the closest peers ("between Aida and Luz")?
