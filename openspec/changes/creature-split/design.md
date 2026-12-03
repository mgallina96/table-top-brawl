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
- A creature that splits into `count` creatures of another template when it goes down or dies.
- One code path for making and placing the children, shared by every host; replays and undo work from the log as
  they do for waves.
- A split never ends a fight by itself.

**Non-Goals:**
- Children inheriting the parent's damage, conditions or a share of its HP (they are fresh from their template).
- Splitting on other triggers (a hit, a damage type, a threshold above 0) or merging back.
- Teaching the AI or the encounter difficulty that a splitter is worth more than its own sheet (it plays out right
  in ratings; the estimate can come later).
- The frozen TUI beyond what it gets for free through `FightLogic`.

## Decisions

**`split` is a field of its own, not a trait.** Traits are about someone else (`trait_hears()` skips the bearer) and
must give a condition; a split is about the bearer and gives fighters. A new top-level `split: {into, count, text}`
on a creature template or a sheet keeps both schemas honest. `into` is a creature template id (what
`spawn_creature()` takes), `count` an integer 1 to 4 (default 2), `text` optional narrator words with no digits.

**Trigger: down or died, whichever first; once.** The rules look at the turn's `Down` and `Died` events (not
`PassedOut` or `WantsToYield`: an out-cold blob stays a blob). A fighter who goes down and dies in the same turn
splits once. Since the parent leaves at once, it can never split twice.

**The rules emit, the hosts act.** An end-of-turn pass in `_resolve()`'s close, next to `fire_traits()` (and in the
skipped-turn path that calls `fire_traits()` too), emits `Split(who, into, count, text)` for each subject in event
order. Rejected: adding the fighters inside `resolve()`. It would need sheet files written from a pure function, and
initiative and turn order are host state, not `FightState`.

**One helper, three hosts.** An engine function (a new small module, e.g. `engine/split.py`) works out the
children's cells for the parent and the current state: the first child's footprint at the parent's top-left when it
fits (the parent being off the map by then), then each next child on the free square nearest the parent's footprint
(Chebyshev distance between footprints, ties in reading order); a child with no free square doesn't come (the host
logs it). Each host then does what it does for a wave's creature:
- `FightLogic` (`after_turn()`, first thing after the turn's flee handling and before waves and objectives):
  `remove_fighter(parent, how="split")`, then `spawn_creature(into, place=...)` per child with the parent's side,
  `auto` membership, lethality, attitude and goal. The children land in the log as `join` entries, so replay, undo and
  the web replay viewer need nothing new.
- `Playout` (`take_turn()`, before `tick()`): the same with in-memory `R.creature_sheet()`s, numbered through
  `entry_sheet()`'s naming, initiative from `self.dice`.
- `fights-resolve act`: a `Session.split(parent_id, into, count)` that spawns into the fight's creature folder,
  joins, places and leaves the parent; the CLI has no turn order to slot into.

**A third way out: split.** `remove_fighter()` / `_Run.leave()` take `how` in `fled | finished | split` (replacing
the `fled` bool). Split is neither getting away nor finishing: `ScenarioState` records the parent as split (its id
kept in `names`), `escape` never sees it, `protect` counts it down, `defeat` and `last_side` count the side's
standing fighters, which by then include the children. Objectives are checked after the children joined.

**Initiative order.** Children roll initiative and slot in as a wave's arrivals do; the parent's slot goes. If the
parent was the actor, the turn passes on exactly as when the actor leaves today.

**Lint.** `balance` (and `fights-balance`'s lint) reports a `split.into` that names no creature template in the
setting, and a chain that comes back to a template already in it. Schema validation checks shape only (the template
pool depends on the setting).

## Risks / Trade-offs

- [The order of after-turn work in `FightLogic` is delicate (animation, flee, finish, waves, objectives)] → split goes
  right after the flee handling, and a test covers a split in the same turn as a wave and as an objective.
- [A split while the board is full drops children silently] → each one that can't come is logged
  ("no room for Blob Spawn"), like a wave's.
- [Area damage downs several splitters in one turn, many joins at once] → handled one subject at a time in event
  order; the count cap of 4 keeps the numbers small.
- [AI snapshots] → no AI decision changes for fights without `split`; refreeze only if a snapshot moves.

## Migration Plan

None: an absent `split` changes nothing, and saved fights replay the same.

## Open Questions

None: the implementer decides gaps and records them in "What changed in practice" below.
