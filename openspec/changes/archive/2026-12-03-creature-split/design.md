## Context

A fight is a `FightState` value; `resolve()` is pure and never adds fighters. Fighters enter a running fight only
through the hosts: a wave's creature is written into the fight's creature folder by `R.spawn_creature()` (numbered
names, `<uuid4>.json`), joined (`Session.join()` / `SS.joined_state()`), given initiative (`roll_initiative()`,
`slot_in_order()`) and placed (`PO.wave_cell()`, `auto_cell()`). That happens in two places:
`FightLogic.bring_wave()` (`src/fights/present/fight/logic.py`, which the web fight uses) and `Playout.bring_wave()`
(`src/fights/engine/playout.py`, which writes nothing: in-memory `R.creature_sheet()`s). A fighter leaves through
`FightLogic.remove_fighter(fled=...)` / `_Run.leave(fled=...)`, which today know two ways out: fled and finished.

Traits (`fire_traits()`, end of the turn) react to the turn's `Died` and downs of *other* fighters and give a
condition. `settle()` emits `Down` when HP crosses 0 and `Died` when it crosses -max/2. The AI's default lethality
is `down`, so most beaten creatures never reach `Died`.

Sizes: `small`/`medium` 1x1, `large` 2x2, `huge` 3x3 (`vocab.FOOTPRINT`).

## Goals / Non-Goals

**Goals:**
- A creature that splits into pieces, of one or several templates, when it goes down or dies.
- The pieces always have room: they stand only on the parent's own footprint, and the lint refuses a split whose
  pieces don't pack into it.
- One code path for making and placing the pieces, shared by every host; replays and undo work from the log as they
  do for waves.
- A split never ends a fight by itself.

**Non-Goals:**
- Pieces inheriting the parent's damage, conditions or a share of its HP (they are fresh from their template).
- Pieces spilling outside the parent's footprint. A medium (1x1) creature can therefore split into one piece only (it
  shrinks); small fighters take a whole cell too (`place_problem()`).
- Splitting on other triggers (a hit, a damage type, a threshold above 0) or merging back.
- Teaching the AI or the encounter difficulty that a splitter is worth more than its own sheet (it plays out right
  in ratings; the estimate can come later).
- The frozen TUI beyond what it gets for free through `FightLogic`.

## Decisions

**`split` is a field of its own, not a trait.** Traits are about someone else (`trait_hears()` skips the bearer) and
must give a condition; a split is about the bearer and gives fighters. A new top-level `split: {into, count, text}`
on a creature template or a sheet keeps both schemas honest. `into` is a list of pieces `{creature, count}`
(`creature` a template id, what `spawn_creature()` takes; `count` 1 to 9, default 1), so a huge blob can become one
large and two medium; `text` optional narrator words with no digits.

**Pieces stand on the parent's footprint, never elsewhere.** The parent leaves first, so its cells are free and were
standable a moment ago (no blocking terrain, no one else on them). The pieces go largest first (ties as listed), each
with its top-left on the first square, in reading order, that lies inside the footprint and that no earlier piece
took. Rejected: the nearest free square anywhere (pieces could land far away, across a wall, on a cramped map) and
spilling to adjacent cells (a piece could still be lost when they are taken). Because the packing is that greedy
rule and nothing else, the lint runs the same rule on an empty footprint and refuses what doesn't fit; at run time a
piece without room (only from a sheet that skipped the lint) is logged and skipped.

**Trigger: down or died, whichever first; once.** The rules look at the turn's `Down` and `Died` events (not
`PassedOut` or `WantsToYield`: an out-cold blob stays a blob). A fighter who goes down and dies in the same turn
splits once. Since the parent leaves at once, it can never split twice.

**The rules emit, the hosts act.** An end-of-turn pass in `_resolve()`'s close, next to `fire_traits()` (and in the
skipped-turn path that calls `fire_traits()` too), emits `Split(who, into, count, text)` for each subject in event
order. Rejected: adding the fighters inside `resolve()`. It would need sheet files written from a pure function, and
initiative and turn order are host state, not `FightState`.

**One helper, three hosts.** An engine function (a new small module, e.g. `engine/split.py`) gives the pieces in
order and the top-left cell of each in the parent's footprint (None for one with no room), and the lint calls the same
packing. Each host then does what it does for a wave's creature:
- `FightLogic` (`after_turn()`, first thing after the turn's flee handling and before waves and objectives):
  `remove_fighter(parent, how="split")`, then `spawn_creature(piece, place=...)` per piece with the parent's side,
  `auto` membership, lethality, attitude and goal. The pieces land in the log as `join` entries, so replay, undo and
  the web replay viewer need nothing new.
- `Playout` (`take_turn()`, before `tick()`): the same with in-memory `R.creature_sheet()`s, numbered through
  `entry_sheet()`'s naming, initiative from `self.dice`.
- `fights-resolve act`: a `Session.split(parent_id, pieces)` that spawns into the fight's creature folder,
  joins, places and leaves the parent; the CLI has no turn order to slot into.

**A third way out: split.** `remove_fighter()` / `_Run.leave()` take `how` in `fled | finished | split` (replacing
the `fled` bool). Split is neither getting away nor finishing: `ScenarioState` records the parent as split (its id
kept in `names`), `escape` never sees it, `protect` counts it down, `defeat` and `last_side` count the side's
standing fighters, which by then include the pieces. Objectives are checked after the pieces joined.

**Initiative order.** Pieces roll initiative and slot in as a wave's arrivals do; the parent's slot goes. If the
parent was the actor, the turn passes on exactly as when the actor leaves today.

**Lint.** `balance` (and `fights-balance`'s lint) reports a piece that names no creature template in the setting, pieces
that don't pack into the parent's footprint, and a chain that comes back to a template already in it. Schema validation checks shape only (the template
pool depends on the setting).

## Risks / Trade-offs

- [The order of after-turn work in `FightLogic` is delicate (animation, flee, finish, waves, objectives)] → split goes
  right after the flee handling, and a test covers a split in the same turn as a wave and as an objective.
- [A medium splitter can only shrink into one piece] → accepted: the blob chain uses it as a last life; a bigger
  spread needs a bigger parent.
- [Area damage downs several splitters in one turn, many joins at once] → handled one subject at a time in event
  order; a footprint holds at most nine pieces.
- [AI snapshots] → no AI decision changes for fights without `split`; refreeze only if a snapshot moves.

## Migration Plan

None: an absent `split` changes nothing, and saved fights replay the same.

## Open Questions

None: the implementer decides gaps and records them in "What changed in practice" below.

## What changed in practice

- `Split` also carries `names` (the pieces' display names, from the templates), so the narration needs no library.
- The pieces' order (`R.split_pieces()`) lives in `resolve.py`: `split.py` imports resolve, and the emission pass
  needs the order. `split.pieces` is an alias.
- The fight presenter handles a `Split` before the flee check in `after_turn()`, and in `_skip_turn()` as well (a
  creature bleeding down on its own skipped turn splits too).
- The playout finds splits by scanning the state for a split-bearer that is down or dead (a skipped turn's
  `play_turn()` returns no outcome); rating duels don't split.
- The CLI (`fights-resolve act`) spawns the pieces into the fight folder.
- A piece is placed only on footprint cells that are free (on the grid, not blocking, nobody standing there); with
  linted data that is always the case, otherwise the piece is logged ("no room for X where it split: it doesn't
  come") and skipped.
- The split lint runs only when the other templates are known (`lint_creature(..., others)`: the setting's library
  lint and the editor pass them).
- The editor's `split` is a JSON field that takes a record (the JSON field took only lists before).
- The blob chain: the piece counts are fixed (each split fills the parent's whole footprint, by design); the chain is
  balanced only through the creatures' strength (stats, HP, dice, costs), never the number of pieces. A quick rating
  (duels, no splitting): colossal 5.9, great 4.0, blob 2.2, blobling below 1: each piece alone is weak, the crowd is
  the threat. The blob's grab is `cling` (not `smother`, a common action's id).
