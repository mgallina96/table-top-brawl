## Why

Some creatures should not just fall: a blob that is beaten tears apart into smaller blobs that keep fighting. The
pieces are almost all there (creature templates, footprints from `small` to `huge`, waves that bring creatures into a
running fight, traits that react to downs and deaths), but nothing lets a fighter's own fall bring new fighters in.

## What Changes

- A creature template (and a sheet) can carry `split: {into, text}`, `into` a list of pieces `{creature, count}`:
  when that fighter **goes down or dies**, whichever comes first, it splits into fresh instances of those templates
  (a huge blob into one large and two medium).
- The pieces always have room: they stand only on the parent's own footprint (largest first, reading order), and the
  lint refuses a split whose pieces don't pack into it.
- The rules emit a typed `Split` event at the end of the turn it happened in; they do not add fighters themselves
  (`resolve()` stays pure and writes no files).
- The hosts that play turns act on it before anything else after the turn, exactly as they bring in a wave's
  creature: the fight presenter (the web fight, and the frozen TUI through the same logic), the playout (ratings,
  balance, simulations) and `fights-resolve act`. The parent leaves the fight, counted as **beaten** (not fled, not
  finished); each piece is spawned, takes the parent's side, AI, lethality, attitude and goal, rolls initiative,
  slots into the order and is placed on the parent's freed cells.
- Pieces have the HP and status of their own template (fresh); the parent's grapples end; what it held or carried
  falls as it already does.
- Objectives are checked only after the pieces joined, so beating the big blob never wins a `defeat` by itself.
- The narrator tells a split ("Colossal Blob 1 tears apart into a Great Blob and two Blobs"); no digits.
- Validation and lint: every piece names a known creature template, the pieces fit the footprint, a split chain
  must not loop.
- Content (a task, not a requirement): a blob chain in base's monsters, Colossal Blob (huge, 3x3) into one Great Blob
  (large, 2x2) and five Blobs (medium); a Great Blob into four Blobs; a Blob shrinks into one Blobling (small);
  Bloblings don't split. Each split fills the parent's whole footprint. All built on acid, grappling and entangling.

## Capabilities

### New Capabilities

- `creature-split`: the `split` field, the `Split` event, how a host brings the pieces in, objectives and
  narration around it, validation and lint.

### Modified Capabilities

(none: the split is a new field and a new event; traits, waves and objectives keep their requirements, and the new
spec states how a split meets them)

## Impact

- `src/fights/engine/`: `schema.py` (the `split` field), `events.py` (`Split`), `resolve.py` (the end-of-turn pass
  that emits it), a shared helper for placing and making the pieces (used by every host), `playout.py`,
  `objectives.py`/`ScenarioState` (a third way out: split), `narration.py`, `balance.py` (lint: unknown `into`,
  loops), the `fights-resolve` CLI.
- `src/fights/present/fight/logic.py`: after a turn, splits before waves and objectives.
- The editor keeps `split` on a creature saved without touching it.
- Docs: `docs/manual/creatures.md` (the field, the chain example), the generated field and event references,
  `docs/dev/engine.md` (the recipe and the host contract).
- Data: the blob chain in `data/settings/base/common/creatures/monsters.json`.
