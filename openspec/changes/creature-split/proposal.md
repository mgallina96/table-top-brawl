## Why

Some creatures should not just fall: a blob that is beaten tears apart into smaller blobs that keep fighting. The
pieces are almost all there (creature templates, footprints from `small` to `huge`, waves that bring creatures into a
running fight, traits that react to downs and deaths), but nothing lets a fighter's own fall bring new fighters in.

## What Changes

- A creature template (and a sheet) can carry `split: {into, count, text}`: when that fighter **goes down or dies**,
  whichever comes first, it splits into `count` fresh instances of the creature template `into`.
- The rules emit a typed `Split` event at the end of the turn it happened in; they do not add fighters themselves
  (`resolve()` stays pure and writes no files).
- The hosts that play turns act on it before anything else after the turn, exactly as they bring in a wave's
  creature: the fight presenter (the web fight, and the frozen TUI through the same logic), the playout (ratings,
  balance, simulations) and `fights-resolve act`. The parent leaves the fight, counted as **beaten** (not fled, not
  finished); each child is spawned, takes the parent's side, AI, lethality, attitude and goal, rolls initiative,
  slots into the order and is placed on the parent's freed cells first, then the nearest free squares.
- Children have the HP and status of their own template (fresh); the parent's grapples end; what it held or carried
  falls as it already does.
- Objectives are checked only after the children joined, so beating the big blob never wins a `defeat` by itself.
- The narrator tells a split ("the blob tears apart into two Blob Spawn"); no digits.
- Validation and lint: `into` must name a known creature template, `count` 1 to 4, and a split chain must not loop.
- Content (a task, not a requirement): a blob chain in base's monsters, Blob Colossus (huge, 3x3) into 2 large (2x2),
  each into 2 medium, each into 2 small that don't split; all built on acid, grappling and entangling.

## Capabilities

### New Capabilities

- `creature-split`: the `split` field, the `Split` event, how a host brings the children in, objectives and
  narration around it, validation and lint.

### Modified Capabilities

(none: the split is a new field and a new event; traits, waves and objectives keep their requirements, and the new
spec states how a split meets them)

## Impact

- `src/fights/engine/`: `schema.py` (the `split` field), `events.py` (`Split`), `resolve.py` (the end-of-turn pass
  that emits it), a shared helper for placing and making the children (used by every host), `playout.py`,
  `objectives.py`/`ScenarioState` (a third way out: split), `narration.py`, `balance.py` (lint: unknown `into`,
  loops), the `fights-resolve` CLI.
- `src/fights/present/fight/logic.py`: after a turn, splits before waves and objectives.
- The editor keeps `split` on a creature saved without touching it.
- Docs: `docs/manual/creatures.md` (the field, the chain example), the generated field and event references,
  `docs/dev/engine.md` (the recipe and the host contract).
- Data: the blob chain in `data/settings/base/common/creatures/monsters.json`.
