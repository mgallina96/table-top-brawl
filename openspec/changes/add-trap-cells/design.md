## Context

After `add-grid-terrain`:

- **Effects:** a legend entry may have `effects`: `[{when, check?, conditions?, damage?, text?}]`. They are applied at
  the end of `resolve()` (`enter`, then `shoved`, then `stay`), once per effect per fighter per turn, with the dice
  after the action's own. `upkeep()` applies `stay`.
- **Narration and the AI:** `features()` / `place_of()` name visible feature instances, and the AI's hazard term
  scores a destination's `enter`/`stay` effects.
- **Playouts:** the AI's playouts run `resolve()` on `R.fork()` copies, so cell effects fire in them.
- **Fight state (`split-sheet-and-fight-state`):** `fight.state` holds `{status, ground}`. `open_fight()` loads it,
  `save_all(..., pool=True)` writes it, dry runs restore `R.POOL`, and resets clear it.

## Goals / Non-Goals

**Goals:**
- Traps that fire once per cell, and traps nobody sees until they fire.
- A fight remembers which traps have fired and which have been seen, across resumes.
- The AI is never told where a hidden trap is.

**Non-Goals:**
- Spotting traps before stepping on them (a perception action). A later change could add a `search` action that
  reveals cells nearby.
- Disarming. Rearming. Traps that trigger at a distance (tripwires along a line).
- Active traps, which are `add-fixed-creatures`.

## Decisions

### 1. Where the state lives

`R.TRAPS = {"spent": set[(x, y, i)], "revealed": set[(x, y)]}` is module state like `R.POOL`, where `i` is the
effect's index in its entry's list.

- **Load and save:** `open_fight()` loads it from `fight.state`'s `terrain` key (absent = empty), and `save_all(...,
  pool=True)` / `save_pool()` write it with the ground (the ground and the traps are both "the room's state").
- **Cleared by:** `close_fight()`, `--resume --reset`, the CLI's `reset` (with the ground) and the map picker's
  `use_map()`.
- **Restored by:** dry runs (`fight.py`), `lookahead()` and `rating.duel()`, which save and restore it as they do
  `R.POOL`.
- **Copies:** `R.fork()` doesn't copy it (it isn't a sheet's). The AI's playouts restore it after each run.

*Alternative:* store spent and revealed on the grid dict. Rejected: grids are cached per map and shared across fights
and tests.

### 2. `once`

When an effect with `once: true` triggers on a cell, `(x, y, i)` goes into `spent`, whether the check was met or not:
the plate clicks either way. A spent effect never triggers again on that cell. Other cells of the same glyph are their
own traps.

A trap cell whose effects are all spent still counts as its feature for words, since its name stays. An entry may set
`spent_name` ("a sprung trap"), used for that cell once every one of its once-effects is spent.

### 3. `hidden`

`hidden: true` on a legend entry.

**The schema rule:** a hidden entry must not `blocks`, must have no `cost` (or 1), must not be `opaque`, and must have
at least one effect. Otherwise it would give itself away. The message is "legend 'p': a hidden entry must look like
floor (no blocks, cost or opaque)".

**Unrevealed cells** are those of a hidden entry not in `revealed`. Everywhere the fight can be seen, they read as
floor:
- `mapview` (pane, expanded map, overview, placement screen) draws `· ` and leaves them out of the legend;
- the details and the shading list nothing for them;
- `features()` / `place_of()` treat them as floor;
- `positions_prose()` and `status --prose` follow from that;
- `options` lists nothing about them.

Cell lookups for movement are unaffected, since a hidden cell is plain floor for movement by the rule above.

**Revealing:** a cell is revealed when one of its effects triggers on it, check met or not. From then on it is
drawn and named as its entry.

**Feature caches:** `features(grid)` is cached per grid, so caching on the grid alone is now wrong. It gets the
revealed set as part of the key: `features(grid, revealed=frozenset)`, with a small LRU per grid, since reveals are
rare in a fight.

### 4. The AI doesn't know

- **The hazard term** (`add-grid-terrain` Decision 8) skips unrevealed hidden cells.
- **Playouts:** while `suggest()` plays out (`lookahead()` and any rollout), `R.HIDE_UNREVEALED` is set. The effect
  step then ignores unrevealed hidden cells, so the playouts see the room as the fighter does.
- **The real turn** runs without it, so the trap fires.
- **Where it's set:** `HIDE_UNREVEALED` is a module flag set and reset by a context manager in `ai.py`, which is used
  in the thread worker too, since playouts run on copies on one thread at a time. A `contextvars.ContextVar` is used
  instead of a plain global, so the fight screen's worker thread and the main thread don't share it.
- **Ratings** are unaffected: the arena has no traps.

### 5. Narration

- **Setting it off:** `ev["terrain"]` entries for a hidden cell that this turn revealed get `sprung: true`, and the
  summary says "<name> sets off <feature>." before the effect's own sentence. For a `once` trap that isn't hidden it
  says the same when the effect fires.
- **Not setting it off:** a met check on a hidden trap still reveals it, and says "<name> sets off <feature> but
  <avoids it>". The avoid wording comes from the effect's optional `avoid_text`, else "but gets clear".
- **Digits:** the no-digits check covers both texts.

### 6. The editor

- **The legend row** gets a "hidden" checkbox. The form refuses to check it while the entry blocks, has a cost or is
  opaque, with the schema's message.
- **The painter** draws hidden cells with their glyph, dimmed (the author always sees them).
- **The summary** counts hidden cells.

### 7. The bar map

A `p` "a pressure plate" entry (`hidden: true`, `spent_name: "a sprung trap"`) one cell inside the back door. Its
effect: `{when: enter, once: true, check: {stat: AGI, dc: 7}, damage: "1d6", conditions: ["prone"], text: "is thrown
off balance by a hidden plate", avoid_text: "jumps clear"}`.

## Risks / Trade-offs

- **Leaks:** any code path that reads legend entries directly for display would show a hidden trap. Mitigated by
  routing display through one function, `shown_entry(grid, cell)`, and by a test that renders the bar map with an
  unrevealed plate and finds no trace of it: no glyph, no legend item, no name in the prose.
- **A user who knows the map file knows the trap.** Accepted: the fiction's secrecy is about the fighters and the AI.
- **Common dice:** a hidden trap that fires in the real turn but not in the playouts makes the AI's estimate wrong for
  that turn. That's the point.

## Open Questions

None.
