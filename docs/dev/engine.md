# Engine

Reasons, invariants, pitfalls and recipes for the rules. Behaviour is in the specs (`action-resolution`, `grappling`,
`compulsion`, `objects`, `creatures`, `fight-state`, `data-validation`); the model and the module map are in
[architecture.md](architecture.md).

## The state value

- **Nothing mutates a `FightState`.** `replace()` and `with_status()` make new ones; `thaw(ids)` is the working copy
  the rules change (a `Scene`), `view(ids)` a read-only scene over the state's own dicts. `tests/invariants.py`
  checks after every turn of the random fights that the input state is unchanged.
- **`copy_status()` copies the known nested keys by hand and the rest with `deepcopy`.** A new status key that nests
  (a dict or list) is added to it. A new status key also gets its default in `fresh_status()`; a key an older
  `fight.state` lacks is filled by the migration chain, not by `.get()` at the readers.
- **`Fighter` is a view** (`Fighter(sheet, status, scene)`): it reads like the sheet and `R.st(c)` is its status.
  `c.scene` is where the rules find the ground, the traps, the map and the library, so a rule never reaches module
  state for a fight. `LiveFighter` (`session.fighter(id)`) always shows the session's current status.
- **A `Command` names fighters by id**; a ground object is an index (`ground_slot()` turns a dict into its index by
  identity, so callers may hand the state's own entry).
- **Out of the state on purpose:** the display map (`fight_map()`, set by `open_fight()`) and what the screen shows of
  the traps (`seen_traps()`, a `ContextVar`): both are display. The rules reach the ground and traps through
  `c.scene`. `turns` and `scenario` are carried by the state and read by no rule (the AI's and the rating's states
  leave them None).
- **Spills are rule state, not marks** (acid-splash). `FightState.spills` is a tuple of records `{at, kind, by, left,
  turns, effect}`, one a cell (a new one replaces it): the rules read them (`R.spills_of(c)` through `c.scene`), so
  they are in the state, the record and the AI's view, and undo, replay and fork take them along. The marks only get
  the `etch` a dried one leaves (`marks.stain()` from `SpillDried`). A spill's `effect` is a copy of the step's at the
  time it was laid: editing the action later changes no puddle already on the floor.
- **A spill checks through the cell-effect path** (`R.spill_check()` builds the cell's effect and calls
  `apply_effect()`, rolls `cell_check` and `cell_damage`), so it emits a `TerrainEffect` whose `feature` is the kind
  ("acid") and whose `when` is enter, shoved or start. The once-per-cell-per-turn rule is the `seen` set of `(id,
  cell)` in the turn's scratch, shared by the start check, the moves and the shoves. The start check runs before the
  turn's stance reset (and on a skipped turn); a burn that leaves them unable to act ends the turn there.
- **Drying is at the end of a turn** (`R.dry_spills()`): the actor's spills count down, except the ones laid this
  turn (remembered in the scratch); an orphan's (its spitter dead, gone or out of the fight) counts down on everyone's
  turn, so a puddle never outlives its spitter for good.
- **Hazards short-cuts look at spills too.** Many readers skip work when `grid["hazards"]` is empty; for a spill they
  must ask `R.hazardous(c, grid)` instead (hazards, or a spill that would hurt `c`), and the path searches take
  `R.spill_hot(c)` so a non-immune mover's tie-break avoids a puddle. A new reader of cell effects does the same.
- **`present` may hold ids with no sheet** (kept in the file, `ids()` returns only those with one), so "no sheet for
  X, its entry is kept" works.
- **`Library`** is keyed by folder paths (`R.library()`, `R.reload_library()`); `fight.py`, the editor and
  `balance.main()` build one from their options and make it the default with `R.use_library()` (kept across
  `reload_library()`, `conftest` resets it).
- **Ids** (`R.fid(c)`, `c["_id"]`, set by `load()`, never saved; the editor strips it) raise `KeyError` without one:
  there is no fallback to the name. In-memory sheets get one (`creature_sheet()`, `balance.fighter()`). `check_scene()`
  refuses two fighters with one id or one name (the narrator tells fighters apart by name). `name_in(i, chars)` says an
  id as a name. Migrating a name-keyed `fight.state` goes through `name_index()` (the sheets given, then the ones the
  folder's settings list, then the fighters folder); a name nothing resolves is dropped with a note on stderr.

## The session and the log

- One method per operation, each making a state and appending exactly one `fight.commands` entry, then writing
  `fight.state` with the entry's number as `seq`. A pure state function never writes; the session does.
- An `act` entry records the dice as `[name, who_id, spec, value]` per roll (`RecordingDice`); `ReplayDice` checks
  the roll's name and spec, not who rolled it. A `ReplayError` changes nothing.
- A `turn` entry carries only the fields that differ; `begin: true` marks the start of a playable turn, and an
  `acted` mark inside the actor's own turn keeps a quit from giving the actor a second turn. Undo of a turn takes
  the entries after the `begin` that precedes the last `act`.
- Opening a folder whose `fight.state` is behind the log catches up. Refused runs (a bad sheet set) write nothing.
- `read_state()` migrates older records in memory and an older record keeps its command log; `fights-uuid-names`
  rewrites ids in the fight files as text so layout survives.
- **Ground marks are the session's, not the rules'.** `marks.stain()` runs in `session.stained()`, which both the
  play path (`Session._play()`, `Session.upkeep()`) and the `act` / `upkeep` operations of `OPS` call, so a replay,
  an undo (a replay from the opening) and a fork rebuild the same marks: a mark made anywhere else would be lost or
  doubled on replay. `resolve()` never writes them, so the AI's playouts don't carry display data and the frozen
  snapshots never see them; `ai_view()` strips them besides. `Scene.freeze()` copies the origin's marks through, like
  `turns`. A map change (`_moved()`) and a reset clear them: their cells mean nothing on another map. The record's
  shape (`at`, `kind`, `seed`, `round`, `dir`, `origin`) is read by the web's drawing too, so change it with both.
- **Marks only stack (stacking-marks).** `marks.merged()` appends: no replacement on a cell, no cap. The web relies
  on it (it appends a turn's entries instead of resending the window's, and `fresh_from` is a count). A second mark
  of a kind on a cell in one `stain()` call gets its own seed (`seed_of()`'s `copy`), so stacked copies differ and
  the client's `kind:seed` keys don't collide. Every mark carries the round it was made in (`round_of()`, from the
  state's scenario progress after the change; 0 without one; `from_record()` reads a missing one as 0).
- **`scuff` is the one mark made for walls (map-3d-wall-stains).** A push stopped short (`Pushed.blocked`) or a slide
  whose next cell blocks leaves a `scuff` on the end cell, `dir` toward the blocker, but only when a blocking cell is
  there (a fighter in the way is no wall; a diagonal counts either orthogonal step). A mark never lies on a blocking
  cell, so it goes on the floor before the wall and the 3D view finds the wall from `dir`. It is dust, not gore: made
  and drawn whatever the gore flag. Neither flat map draws it (`draw.ground_stains()` keeps only `MARK_SHARES`'
  kinds; `ground.ts` has no shape for it), and the stainer's `bursts()` still gives the motion's transient dust.

## Dice

Every die is `dice.roll(name, who, spec)` or `tiebreak(name, who)`; a name outside `dice.ROLLS` is a `ValueError`.
A rule that rolls adds its name to `ROLLS` (named for what the roll is for, not the stat). A seeded `Dice` calls
`randint(1, sides)` once per die in the same order a bare `random.Random(seed)` did, so seeded fights, the AI
snapshots and the ratings kept their numbers through the rename. Not dice: the tournament's draws and coins,
`ai.pick_varied()` and `tests/invariants.py`'s chooser stay plain `random.Random` (they choose, they don't roll for a
rule). `Dice(..., record=True)` keeps every roll in `asked`; `draws` counts them (the AI's lookahead asks "was
anything rolled").

## Actions, requirements and steps

An action is a plain dict (`schema.Action` only validates it): action-level fields, an optional `roll`, `requires`,
and the lists `before`, `always`, `on_hit`, `on_crit`, `on_miss` of `{"step": TYPE, ...}`.

- **Add a step type** (the recipe): a class in `steps/` with a `kind`, the lists it may sit in, `SLOT` (or
  `slot(p, where)` when it depends on the list or on `on`), `check`, `apply`, `describe`, `expected`, `arrange`; its
  `Params` model in the schema (`STEP_MODELS`; every field has a `Field` description, which is the help the editor,
  the manual's `action-steps` block and the skill show); a line in the registry; `generate.py` rewrites the manual's
  list and refuses an undocumented step or field. `tests/test_steps.py` fails for a class without a model, a slot,
  help or `arrange()` (unless `arranged = False` with a reason). A new `requires` key is a `Predicate` class the
  same way. A mechanic that needs setup is taught to `balance.scenario()` through `arrange()`.
- **The order is decimal slots, owned by the core** (`_resolve()`): dash 2, the free move, close-in 4, the cost, the
  roll, throw-held 7, miss 8, damage 9, the moves 11.x, a fall, the defender's conditions together 12 (`_flush()`), 13
  break-holds, the actor's conditions 14.x (pick-up 14.4, stow 14.5, draw 14.6, wear and take-off 14.7), heal 16,
  use-held 16.5, the damage dealt, kill 17 (`R.slay()`: a `Damaged` of cause `EV.KILL`, which is no hit, so the marks,
  the soil and the overkill skip it), submission, compel, flee 18. A self action runs
  14 to 15 and then 16 to 17, so `use_held` plays there too. The conditions of a side are
  queued by the step and applied together; the held object's extra conditions go after the action's own, and the
  flush runs even with no condition step. List order in the JSON means nothing
  (`test_the_steps_play_in_the_engines_slots_not_the_lists_order`).
- **An area action is the one-defender slots run per one hit.** `_resolve_area()` replaces `_contest()` and
  `_resolve_hit()` for `target: area`: one `attack` die with `_area_attack_side()` (no flank, charge, range or
  height: those need one defender; height and cover are judged per defender from the area's origin in
  `_defense_roll(origin=)`), then a `defense` die per one caught in `caught_in()` order, an `Attacked` each. Every one
  hit then runs `_hit_lands()`, the walk of slots 9 to 19 `_resolve_hit()` uses too, on a `dataclasses.replace()`
  copy of the `StepCtx` (fresh `conds`, `extra`, `dmg`; the same `extras`, `trail`, `ev`). Slot 9.5 (`break_held`) and
  the actor's own slots (`_own_steps()`, 14 to 15) run once after everyone, so in an area the actor's conditions come
  after the defenders' damage, not between their conditions and their damage as for one defender. The dice order is
  attack, the defenses in catch order, then `damage` on the first one hit: `Damage.apply()` keeps the roll in
  `ctx.extras["area_damage"]` and the others reuse it. A `push` reads `extras["area"]["push_from"]` (the burst's cell,
  else the actor's footprint); a burst on someone's own cell pushes them nowhere (`push_way()` returns no cells).
- **Several hits are the one-defender walk per hit** (`_resolve_multi()`, `_resolve_shells()`). The cost, the
  charge's spending and `close()` run once around them; per hit a `HitBegins`, then `_contest()` and `_hit_lands()` with no
  `own` (or slots 8 to 9, that hit's `on_miss`) on a `dataclasses.replace()` copy of the ctx, as for an area's each
  one hit; `_own_steps()` once after the last, when any landed. The dice per hit: `attack`, `defense`, then `damage`
  (a shell: `attack`, the defenses in catch order, `damage` on its first one hit). A shell is `_area_strike()` plus
  `_area_hits()`, the body `_resolve_area()` runs once, so a one-shell area's events are as they were. Pitfalls: the
  copies share `extras`, so `extras["area_damage"]` is popped before each shell (each rolls its own) and a step that
  keeps per-target state there must key it by target; `ctx.charged` is the first hit's only. A later hit re-checks
  only death, flight and the action's range (`hit_lost()`), never the whole `why_not()`: the cost is paid. The
  outcome's `target` is the first target; readers that need a hit's own events cut the outcome at each `HitBegins`
  (`narration._hits_record()`, `draw.hit_segments()`). `R.one_hit()` / `R.later_hit()` are the expectations' (and
  the AI's) view of a hit, cached by identity like `one_target()`.
- **An aimed area lands before it strikes** (area-precision). `_area_strike()` asks `_area_land()` first (a burst
  only): `area_precision`, then `area_scatter` only with two or more cells to land on, then the area's own dice; the
  rest of the strike, and everything after it, works from the landing (`_resolve_area()` sets `ctx.aim` to it, a
  shell's loop variable is rebound), so pushes, `throw_held`, scorch marks and the map's frames need no change: they
  read the event's origin and cells. A later shell's `HitLost` check still looks at the aim, before any die. One
  distance rule serves jumps and areas (`precision_dc()`, `precision_spread()`): its first four cells are the jump's
  old `2 + 2 x length`, so jumps (at most 4 cells for any sheet the fixtures or the data have) play as before and their
  tests didn't move; a jump keeps its own one-cell scatter (`scatter_cells()`), not the spread. Tests that resolve a
  burst script `area_precision` (a met check: `always(10)`) where they assume a sure landing.
- **What an area may carry is the steps' own `targets`.** A step whose `targets` has `area` may sit in an area action;
  any other is refused by `_place_problem()` naming it. The requirements on one defender and `range` are refused in
  `schema.Action._area_problem()` (`AREA_REFUSED_REQUIRES`). `R.one_target()` (the same action on one defender) and
  `R.bare_target()` (that, without the cost and the actor's own steps) are what the AI, `expect()` and `opposed_scene()`
  read an area through; both are cached by identity, as `Q.plan()` caches their steps.
- **Two `remove` semantics, on purpose:** on the actor in an opponent action it frees a pin or drops the condition
  silently; in a self action it reports `ConditionRemoved`.
- **Legality is `steps.problem(stage, check)`** over `CHECKS` (stages `actor`, `own`, `range_first`, `range_apart`,
  `kind`, `conditions`, `hold`, `late`); the order is the precedence of the reasons, which tests and the AI
  rely on. `movement_problem()`, `base_problem()`, `why_not_free()` stay as thin entries because the AI and
  `test_ai_speed.py` call them.
- **`steps.query` (`Q`) is the one place anything reads an action** (the AI, screens, `balance`, `rating`).
  `Q.plan(a)` caches each action's first step of every type by identity (the AI asks millions of times): an action
  edited in place needs `Q.forget(a)` (`balance.lint()` and `scenario()` call it).
- Cell effects and falls are map data applied by the turn, not steps.
- **A cell's push reuses `push()`** (hard-course): `effect_push()` gives it a source one step against the
  direction (the fighter's whole footprint shifted), so `snap()` returns exactly that direction and walls, fighters,
  corners, slides and the first open-air cell work as for a shove; `apply_effect()` emits the `TerrainEffect` (with
  `push`, `pushed`, `push_blocked`, `fell`) before the `Fell`, so the narration can hang the fall on the effect that
  caused it (`fell["trap"]`, which keeps `_ground_effects()` from telling it twice). A `shoved` effect can't push
  (the schema's `NO_CHAINED_PUSH`): `terrain_effects()` applies the cells a turn put someone on once, at the end, so a
  push onto a pushing cell would either be lost or need a loop with no end on a ring of plates.
- **A push on the way is an interruption, not a stop**: `enter_cell()` returns the stop at once with `pushed` (the
  rest of the cell's effects are left: the fighter is gone from it), `walk()` then never calls `step_back()` (the
  fighter isn't on the way any more), and `ev.scratch["pushed_at"]` ends the `Moved` on the plate, else
  `describe_move()` would tell a fall as "goes down the stairs". A `stay` push has no turn trail to wait in
  (`terrain_effects()` has applied the shoved cells already, `upkeep_scene()` has none), so `shoved_now()` applies
  the cells it put them on at once.
- **The jump is a step whose legality lives in `why_not_scene()`** (obstacle-courses): `R.jump_problem()` needs the
  move before it (`to`) and what it cost, which the step's `check()` never sees (the "own" stage runs on a copy already
  moved to `to`), so `_jump_command_problem()` asks it beside `then_problem()`, after `base_problem()`. A `jump` makes
  the action aimed (`Q.aims()`), so `aim` travels through the command, the CLI and the AI's moves with no new field;
  the code that means "an area's aim" asks `Q.area()`, not `Q.aims()`. The move after it is judged from the aim, with
  the speed less the jump's length (`then_budget(jump_to=)`, `_then_from()`), and `moved` is always true: a fighter
  caught at the start moves one cell in the whole turn.
- **The jump's order:** `jump_distance`, `jump_precision`, then `jump_scatter` only with two or more cells to scatter
  to, then the landing's own dice (the cell's `enter` check, or the fall's). The cells flown over are never entered:
  no trail entry, no `enter_cell()`, so no trap springs or is revealed and nothing is spent; a short landing on a
  crossable obstacle goes on the cell before it and records the obstacle in the trail's `shoved` cells (its `shoved`
  effects at the end of the turn, like a slam). A landing in open air is `move_to()` then `fall()`, and the trail's
  `then` is dropped: a fall is not an `Interrupted`, so nothing else would stop the move after it.
- **A drop is a jump aimed at open air** (`_jump_down()`): `_jump_aim_problem()` lets open air through before
  `blocking()` (which counts it as blocking), `jump()` hands it over before any die, and the `Jump` has `drop` true
  and no checks (`distance` and `precision` None). A jump's diagonal step squeezes between two cells only when both
  are walls (`_jump_cut()`): open air is blocking to `_corner_cut()`, which would refuse every diagonal leap between
  pillar tops.
- `Event.to_json()` writes every field, so the new `TerrainEffect` and `Jump` fields moved the step goldens
  (`tests/__snapshots__/test_steps_golden/`) by their default values only: refreshed with `--snapshot-update`.
- `resolve_scene()` tells the move before a jump only up to its take-off (`ev.scratch["jump_split"]`): the `Jump`
  event tells the leap, the narration its words (`_jump_sentences()`; a self action's fall is told there, since
  `_ground_effects()` tells one only with a defender).
- **Old actions** load through `steps/migrate.py` (`migrate_action()`: pure, idempotent, stdlib only; the skill keeps a
  byte-equal copy, a test checks it; `fights-migrate-actions` rewrites files keeping indent and newlines). It runs
  in every loader and in the editor.
- Editing base's `data/settings/base/common/actions/` or `objects/`: mirror the folder into the skill's `references/common_actions/` /
  `common_objects/` (`test_shipped_data.py` checks), so new sheets don't duplicate common moves.

## The lint and the scenario builder (`balance.py`)

`lint()` returns `(errors, warnings)`: errors are `schema.action_errors()` (the same check `tests/test_data.py`
runs) and the scope rules; the editor must never save data the tests reject, and
`test_shipped_data_lints_clean_in_its_scope` checks the converse. `scenario()` builds a state in which an action is
legal: it places the pair, then lets the action's predicates and steps arrange the rest through
`steps.arrange(a, sc, phase)` (phases `sheets`, `range`, `near`, `conditions`, `hands`, `scene`).
`test_scenarios_make_every_shipped_action_legal` fails when a new `requires` key or step isn't taught to it.
Odds use the same modifiers `resolve()` rolls with; the rest comes from `simulate()`, which resolves the same state
n times (resolve is pure). Object, tileset and map lints live beside it (`lint_object()`, `lint_tileset()`,
`lint_map()`). `map_regions()` (the "can't be reached" warning) joins walking groups by a jump across a gap up to
`LINT_JUMP` and by a fall (`R.jump_links()`, `R.drop_links()`): a course's pillar tops are reached by leaping only.

## Conditions and status keys

- **A new condition** touches together: `CONDITIONS` (modifiers, `vocab.py`), `BEAT_COND` (the beat's words),
  possibly `STANCES` (guarding and bracing absorb categories), `vocab.SPEED` (a speed factor; 0 means rooted), and
  `ai.HARM` (its price to the AI; a gain is negative).
- A pin is a grapple relation, not a condition: `has(c, "pinned")` reads it and `remove_condition()` frees it.
- **A damage-over-time kind** (bleeding, burning, poisoned) is an entry of `vocab.STACKING`: its stored value is a list
  of remaining turns, one per instance. `instances()`, `_damage_instances()` (1 HP per instance, kind after kind,
  `Damaged(cause=kind)`) and `_tick_instances()` read the table: a new kind is a table entry.
- **`wet` and `burning` cancel in `apply()`** (`vocab.CANCELS`): every source of a condition calls it (hit steps, a
  held object's `inflicts`, a hold, a cell effect, a spread), so a new source must too, never write `conditions[...]`.
  It is also where worn gear stops a condition (`_gear_stop()`): an immunity needs nothing, a resistance rolls
  `gear_check` with the `dice=` the caller passes, and without dice it is silently not rolled. So every rule call
  passes its dice (`test_every_rule_passes_its_dice_to_apply` sweeps `resolve.py` and `steps/`), and a caller that
  reports the condition itself (`given()` after a fall's prone, a push's cornered) reports it only when `apply()`
  returned True.
  It returns False when nothing was given (a wet fighter is dried instead of burning) and `apply_all()` reports only
  what was given. `_spread()` runs in `end_turn()` after the damage and before the timers.
- `slippery_term()` and `wet_term()` are all of `wet`'s footing and grip (the AI's `fail_chance()` reads them).
- **A new status key**: see the state value above. A sheet file has no status. An optional key that reads as empty
  when absent can skip `fresh_status()` and the migration chain, as `provoked_by` does (`R.provoked_by()`, set by
  `provoke()` at the two places an `Attacked` is emitted): saved states and the steps golden stay as they were, and
  `test_steps_golden.py` leaves it out of its dumps (`LATER_KEYS`).
- **`mended` and `charges_used`** are such optional keys: absent reads as "not mended" and "no charge spent", so a
  fresh status (a new fight) has every charge. A rest pops them (`rest.RECHARGED`: `tournament.recover()`, which
  `campaign.carry()` calls, and `rest.slept()`); a world's `settle()` keeps them, so a world's fights never recharge.
  A charge is spent in `_resolve()` once the action is taken (after the approach, hit or miss); `base_problem()`
  refuses one with none left, so the AI never picks it.
- **`soil` is status written by the rules and read by none** (`soil.py`, fighter-soil): `hurt()` and
  `_damage_instances()` add what was actually taken (after `defended()`), so every typed source is covered by
  construction and the untyped costs (`self_damage`, an object's `hurt`) are left out; `restore_hp()`,
  `rest.short_rest()` and `campaign.carry()` clean as many points as the HP they really gave back, `rest.slept()` and
  `tournament.recover()` clear it. The cleaning picks come from a `random.Random` seeded by the fighter's id, the soil and the amount, never
  the fight's dice: a seeded fight draws exactly what it drew before soil existed (`test_soil.py`'s "Same dice" plays
  a duel with the writer stubbed out). It is an optional key (absent reads clean), copied by `copy_status()` and left
  out of the steps golden (`LATER_KEYS`). Only the browser reads it (`layers.soil_shares()`).
- **`rips` is status written by the rules and read by none** (`rips.py`, torn-clothes), as `soil` is, and next to it in `hurt()`. It is a list of hits
  and not amounts, because a hole must not move or change when the next hit comes, and what is under one depends on what
  came before; and not pixels, which would be large and belong to one version of one portrait. The rules know neither who wears what nor who has
  shoes: whether a hit knocks one off is the browser's to work out from the list. A rip's seed is made of the fighter's id, how many rips they have and the damage,
  never of the fight's dice. A tick (any cause but a hit) grows the last rip of its type, so a burn doesn't fill the list, and past `MOST` a hit does the same.
  `at` is a cell of this fight's map: whatever carries a status to another fight calls `rips.lift()`, or a shoe would lie on the wrong map.
- **The wounds on a face are derived, not status** (`wounds.py`, fighter-faces): `wounds_of()` divides the soil's `blood` among the `rips`, the newest first, because
  healing takes the oldest off. The two lists can disagree and both readings are wanted: blood no rip explains (a bleeding cut's, an old save's) is shared out or blunt, and rips with no soil (a tournament
  between matches) show nothing. At the soil's cap the newest first rule would let one great blow hide every other, so there each hit keeps its own HP.
- **The rules read a sheet's `attitude` in one place**, `freezes()` (a passive fighter cornered or pinned gives up
  when hit, no nerve die). The fight's attitude overrides are AI settings the rules never see.

## Traits

- **One pass at the very end of the turn** (`R.fire_traits()`): in `_resolve()`'s `close()`, after `close_turn()`
  (so after `end_turn()` and the spills drying), and at the end of `upkeep_scene()`. Running after `end_turn()` is
  what makes a condition the actor's own trait gives them last its full turns: their timers have already ticked, so
  no `fresh` list is needed. It also hears the deaths `end_turn()` causes (bleeding, a hold's damage).
- The pass reads the turn's events, not the states: a turn with no `Died`, `Down`, `PassedOut` or `WantsToYield` costs
  one scan of the events, and a scene with no trait bearer nothing more. It draws no die of its own; the only roll it
  can cause is `apply()`'s `gear_check` against a bearer's worn piece, so a fight without traits draws exactly the
  same dice (`test_nothing_changes_without_traits`).
- Only the fighters of the command's scene react: a `Command` with `others=()` (tests, balance) has no bystanders.
- The subject's place is their cells, else `died_at`: the pass runs before `cleanup()` buries anyone, so the dead are
  still on their cell when it runs; `died_at` is only the fallback.
- A new trigger is an entry of `vocab.TRAIT_ON`, the events that mean it in `fire_traits()`, and a word for it in
  narration's `_trait_words()`.

## Who lies and how they fell (map-3d-ragdoll)

- **`fell` is status written by the session and read by no rule** (`falls.py`). `falls.recorded()` compares the
  state before and after the turn beside the turn's marks, so a replay and a redo write the same. `side` is there from when
  a fighter starts lying until they get up; a death adds `force`, `stood`, `push` and `room`, and so does being downed alive, with `at`. It is recorded, not worked out by the
  screen, because the actor's cell at that moment is gone afterwards.
- **A living fighter's fall is only for show**: their position never changes. `at` ties it to the cell it was recorded on, so
  whatever moves them (a crawl, a drag, the host's `place`) ends it with no hook of its own. A blow doesn't; one that kills them there keeps that fall in
  the death's `after`, as the client starts the body from it. Lying down on one's own turn is no fall.
- **`drop` comes from the turn's `Fell` event, not from the two states**: a change of level would take a stair for a fall. It counts only if its `to`
  is the cell the fighter ends the turn on; one moved on afterwards lies as with none. Who lies at the turn's end decides, not the event's `prone`: the
  landing's own effects come after the check. It is an offset from the landing cell, rows within a level: the engine's levels are bands of one grid
  while each map node counts its own rows, and an offset means the same in both. `side` and `push` are from the cell they went over for the same reason. One who lay thrown already has that fall in `after`, with its `at`: the seed is the cell's.
- **`share` is the damage that caused the state, not the last blow's**: it sets how strongly the client has them twitch. So a blow to one
  already down leaves it, while passing out on a later turn than the fall rewrites it alone: rewriting the rest too would throw them again.
  A save from before it has none, and `layers.share_of()` guesses from `force`.
  It alone outlives a move, and only for who is down for good: their face still tells how they were felled (fighter-faces), while `force` and the
  rest describe a pose that held on the old cell. The map asks for `force`, so it still draws them as never thrown.
- `room` (the free cells on each side) is recorded for the same reason: a map whose walls change later must not move an
  old body. It counts along the row and the column only, so a corner met diagonally can be overlapped, and from the
  one cell in `died_at`, a big creature's too. Open air counts as solid: a body over a hole would float.
- Who died standing (not who was downed) has always lost over half their max HP in that turn, so their `force` is always heavy; light and
  normal are for the ones downed or killed on the ground.
- **`lost` (dismemberment) is chosen once, at the death, and recorded whatever the gore flags**: they only hold it back from the
  client (`layers.lost_of()`), so turning them on later shows it, and a replay is the same either way. It takes the turn's
  overkill from `marks.overkills()`, so a death no hit caused has none, and its chances from the fall's own seed, not
  from the fight's dice: a roll there would change every fight after it. The parts' names are the portrait's; the engine doesn't
  know which portrait has parts or a garment, the client does.
- Both keys of the body on the map (`died_at`, `fell`) go together where a fighter stands again somewhere else
  (`R.forget_body()`).

## Splits (creature-split)

- **The rules only say it.** `R.fire_splits()` runs right after `fire_traits()` (in `close()` and `upkeep_scene()`):
  one `Split` per fighter with a `split` whose `Down` or `Died` is in the turn's events, once each, in event order,
  no dice. The state still has the parent: taking it out and bringing the pieces in is the host's job, because only
  the host can make sheets (`spawn_creature()` writes files, the playout keeps them in memory).
- **The hosts.** `FightLogic.after_turn()` and `_skip_turn()`, `Playout`'s `_Run.take_turn()` (which finds a skipped
  turn's splits by scanning the state: `play_turn()` returns no outcome for a skipped turn), and the CLI's `cmd_act`
  through `Session.split()`. Each: the parent leaves with `how="split"` (`ScenarioState.split_off()`), then the
  pieces join on the parent's side, placed by `split.place_pieces()`.
- **Pitfall: the after-turn order.** The split is handled before waves and objectives (and before the flee check),
  so a `defeat` never sees a side empty for the moment between the parent leaving and its pieces joining. A host
  that checks objectives first ends the fight too early.
- **One packing.** `split.packed()` (the pieces' order is `R.split_pieces()`, in resolve because split imports
  resolve) is both the lint's `fits()` and the hosts' placement, so linted data always fits; a piece without room
  (unlinted data, or someone standing in the footprint) is logged and skipped, never an error.
- Rating duels (`skirmish`) don't split: they rate the creature as it is.

## Death actions

- **One pass before the traits and the splits** (`R.fire_death_actions()`): in `_resolve()`'s `close()` and at the
  end of `upkeep_scene()`. Firing first is what lets `fire_traits()` and `fire_splits()` stay unchanged: they scan the
  turn's events, which by then hold every `Died` the chain caused.
- **The chain is a queue over the turn's events**: the pass walks `ev` by index while it emits into it, so a `Died`
  a death action causes is reached later in the same walk. The `done` set (each fighter fires once) ends it.
- **The dead actor's area is its own entry, not a relaxed check.** `why_not()` is never asked (it refuses the dead and
  every death action: `ONLY_DYING` in `base_problem()`, which is what keeps the AI and every option list off them).
  `_death_area()` builds a `StepCtx` for the dead fighter and plays the area slots with `area_cells(..., dying=True)`
  (`death_cells()`: their cells, else the footprint at `died_at`; their own cells included). It never touches
  `ev.result` or the scratch: those stay the turn's actor's.
- **No dice without one.** A turn with no `Died`, or a scene with no death action, scans the events and returns: a
  fight without death actions draws exactly what it did (`test_nothing_changes_without_death_actions`).
- **The readers cut the events.** A death action's events run from its `LastAct` to the next `LastAct`, `TraitFired`
  or `Split` (`EV.last_act_spans()`). The record (`narration._core()`), the marks' own-area checks and the map's
  animation read the turn's actor's events without them (`EV.without_last_acts()`), then tell, scorch and animate
  each death action on its own (`marks.struck_areas()` says which action struck each `AreaStruck`).

## Down, out and dead

- `can_act(c)` (hp above 0 and not unconscious) is the single "may take a turn" test: `why_not`, the fight screen and
  the simulation use it. Skipped turns go through `upkeep()`, which ticks the unconscious timer.
- Unconscious goes through `pass_out()` from every source (a blow, a hold); the blow's own damage doesn't wake.
- `settle()` / `knock_down()` run inside `hurt()`; `bury()` needs the other sheets, so it runs only from `cleanup()`:
  the dead leave the map (`died_at` keeps the cell), anyone who can't act lets go of what they hold, and
  `end_holds_by()` ends their pins and locked holds whether or not the held sheet is in the scene.
- **Clinches end once.** A clinch made with someone who can't act records them in its `while_out` and stays (re-clinching
  a downed opponent to pin or choke); `cleanup()` takes them out of `while_out` when they can act again, so going down
  again lets go again. A hold may lock on a victim who is out, as long as the holder can act. A submission hit on
  someone already out counts for progress and lock but rolls no pass-out or yield check.
- A clinch with someone who can't act doesn't block movement (`move_block()`); the partner is found in `others`, else
  in the fight the fighter is in (`scene_statuses()`).

## Objects and creatures

- An object is the same dict on the ground, in `holding` and in a sheet's starting hands: whenever one is copied (drop,
  pick-up) copy the whole dict. A template never carries `at`. `inflicts` reaches `_held_hit()` as (condition, turns)
  pairs filtered by the margin; `margin_thresholds()` adds their `min_margin`s so the AI sees the bands. Every place a character loses a held object calls
  `drop_held()`; breaking destroys it. A pick-up command carries an index into the ground or a new object.
- **A consumable's effect lives in the object** (`use`), read by one step (`use_held`) through two common actions,
  like `inflicts` on a hit: a new consumable is data, never a new action, and the AI sees one move, not a dozen
  near-copies. `use` is a record, not a list of steps, because steps have slots and margins that mean nothing here and
  `Q.plan()` caches an action's steps by identity. The schema keeps the tag `consumable` and `use` together, so the
  actions find a consumable through `holding_tag` and nothing else learns a new predicate.
- `use_held` plays benefits before downsides (heal, stamina, remove, then gives, hurt), so an item that ends and gives
  one condition ends up giving it; `unconscious` is taken off first whatever the list order, so the daze waking up
  brings is cleared by a `dazed` in the same list. Its rolls are named `use` (the healing, apart from a `heal` step's
  `heal`) and `use_check` (each downside's check, in list order, `hurt` last); a check is d10 + the stat + the wet
  term like a cell effect's, and `fail_chance()` in `steps/objects.py` is the AI's copy of it (expect imports the
  steps, so it can't be shared from there).
- `use_held` changes only the actor's own held copy, and writes a new dict (`{**held, "uses": left}`), so a sheet's
  starting hands or the ground are never touched; `uses` is written even where it was absent (3 becomes 2), and the
  last use leaves `holding` None: gone, never dropped. `hurt` lowers HP directly (no `hurt()`, so no nerve roll) and
  never below 1.
- `balance.scenario()` gives the actor a made-up `consumable object` (`MADE_UP_CONSUMABLE`) when the pool has no
  consumable: `object_with()`'s made-up one has the tag but no `use`, which the step refuses. It is never saved.
- The AI prices a stamina gain as `"stamina"` with a negative value (`what="use"`, kept apart from the action's cost
  by `facts()`'s grouping); on the actor `stamina_gain_worth()` gives catching breath's worth per `BREATH` points when
  they are low, so a big swig beats a breather and a small sip doesn't.
- **The pack is the same record as the hand and the ground** (`pack` in the status, a list): moving an object between
  them copies the whole dict (`uses` left included) and drops `at`. Every fit check is one function,
  `R.pack_problem()` (bulky first, then the weight against `R.capacity()`); `draw` asks it with the drawn item counted
  as gone. A command names a pack item by its index (`Command.item`); `_command_object()` turns it into the actor's
  own entry, and the steps read it as `ctx.obj` / `Check.obj`, the field a pick-up's ground object uses, so the AI
  and the screens carry it like a pick-up's object. An index outside the pack is `NO_ITEM`, which no pack holds.
- **A status without `pack` carries nothing** (`R.pack_of()`): `fresh_status()` keeps a sheet's starting pack and adds
  none, so a fight where nobody carries anything has the statuses (and the seeded results) it had before packs. A
  `fight.state` from before version 6 gets `pack: []` for everyone in `read_state()` (`_with_packs()`), the migration
  chain. `pack_tag` sees only "something in the pack has the tag": the predicates' stage runs before the command's
  item is known (`base_problem()`), so which item is the step's check ("nothing to use in the pack").
- Death drops the pack after the hand (`drop_pack()`, one `PackDropped`); going down or prone drops only the hand.
- **Stacks merge only when a record is added** (`R.add_to()` for a pack or a container's contents, `R.add_to_ground()`
  for a cell, `R.merged()` for a starting pack at join): commands index the pack, the ground and a container's
  contents, and a merge happens after the command has resolved, so no index moves under a command. A merge or a
  partial take writes a new dict in the list (`R.with_count()`, `R.split_stack()`): a state's own entries are never
  changed in place, which is also what makes an undo restore a stack exactly. `R.weight()` is the stack's weight;
  `R.unit_weight()` one of it (the editor's placeholder). Stowing and drawing move a whole object (`pack_problem()`);
  picking up, stashing and looting take part of a stack (`R.fits_count()`). The `trade` change builds give and split on
  `split_stack()` and `add_to()`.
- **Containers are ground objects**, so a fight state saves them and a peaceful place's `ground` fact remembers their
  contents, lock and `tried` with no new chronicle field. The three steps (`unlock`, `loot`, `put_in`) never change the
  container in place: they put a new record in its ground slot (`R.replace_on_ground()`). The command's `content` is
  threaded like `aim` (`Command.content`, `Check.content`, `StepCtx.content`). Their `expected()` is empty and money's
  `weapon_worth()` is 0, so the AI never plays them; its self options pass no object for them, so they are never even
  listed as legal.
- A scenario's object may carry its own `count`, `contents` and `lock` (`schema.OBJECT_OVERRIDES`,
  `R.object_overrides()`), laid over the common object's by `spawn_object(fields=)`: that is how the Lantern's till
  holds money while the common `till` is empty. A creature template's `pack` is each spawned one's starting pack.
- **Worn gear is a list beside the pack** (`worn`, `R.worn_of()`), not a flag on pack items: commands index the pack
  (`item`), and a draw or a stash would shift a flagged piece's index; the pack keeps meaning "what you could draw".
  `Command.item` indexes `worn` for an action with a `take_off` step (`Q.item_list()`, `R.item_entries()`), the pack
  otherwise. `pack_load()` adds what is worn, so putting a piece on or off never changes the load; `drop_pack()`
  spills it after the pack in the same `PackDropped`. A status without `worn` wears nothing (as for `pack`); the
  version-6 to 7 migration (`_with_worn()`) fills it for older records only.
- **Gear's stats are the `Fighter` view's `stats`** (`Fighter.geared_stats()`): one source every rule already reads
  (`R.stat()`, `Roll.stat()`, damage stats, checks, `speed()`, `capacity()`). With nothing worn it is the sheet's own
  dict, so nothing changes and nothing is copied; else it is computed again only when the worn pieces change (by
  identity). `R.base_stats()` is the sheet's own (the editor, the rating's sheet figures). A rule never writes
  `c["stats"]`: with gear on it is a copy. Max HP and stamina are in the status and stay what they were.
- **One mitigation path.** Damage is a list of `(type, amount)` from the roll to `R.hurt()`, the single place
  immunity and halving happen (`R.defended()`, which `fall()` also calls for the number `Fell` reports). Soft ground
  (`R.softened()`, in `_cushion()` and `apply_effect()`) runs before it because only those paths have it, and touches
  physical parts only. Same-type parts merge before the halving so rounding happens once per type. A hit stopped
  altogether emits no `Damaged`, and rolls never depend on the target's defenses, so a fight whose fighters have none
  draws the same dice as ever.
- **Ticks use timer parity**, not `hurt()`: halving 1 HP is either 0 or 1, so a resisted instance costs its HP when its
  remaining turns are even (`_damage_instances()`). It halves over the instance's life with no new status, so undo and
  replay carry nothing. No `DamageResisted` for a tick: a line every turn is noise.
- **Immunity sits at the top of `R.apply()`**, before the `CANCELS` rule, so a fire-immune wet fighter stays wet, and in
  `R.pass_out()` too, because a submission's knockout reaches it without `apply()`. `GEAR_UNSTOPPABLE` is outside the
  rule, and the direct writes of `down`, `wounded` and `compelled` stay direct for that reason.
- **Adding a damage type** is an entry in `vocab.DAMAGE_WORDS` (its word for the narrator): `DAMAGE_TYPES`, the
  `resist_<type>` condition, its beat words and `ai.HARM` price are generated from it. Add it to `PHYSICAL_DAMAGE` if
  soft ground should soften it, to `DOT_DAMAGE` if a condition deals it, to `vocab.SOIL_LOOKS` (the look it leaves on
  a fighter: an existing one, or a new one the browser's `bloodied.ts` learns to paint), and to the skill's
  `build_character.py`.
- The AI sees defenses in `Damage.expected()` (`defended_dist()`: the parts convolved after immunity and `halved()`),
  the conditions through `R.immune_to()` and `R.gear_through()` in `condition_facts()`; a piece's roll terms come from `R.worn_parts()` inside `_attack_side()` and `_defense_roll()`,
  so the log, `opposed()` and the odds carry them with no code of their own.
- The seeded random fights of `tests/invariants.py` choose among every legal action, and a pick-up draws a random
  object of its own, so a new common action moves every later choice of a seed: the narrator's frozen fights play
  from the pool they were frozen with (`frozen_pool()`), while the other random fights play the new actions.
- `creature_type()` filters the pool (`self_type`, `target_type`); `construct` is what traps are. Spawned creatures
  are numbered from 1 even when alone; when the bare name is taken the numbers start at 2.
- **A fixed creature** (`fixed: true`) takes turns and never walks, and its special cases are spread out:
  `move_block()` says "fixed" first, `push()` leaves it, `why_not_free()` refuses a drag, throw, clinch, submission,
  pin or compel on it, there is no zone of control, flanking or nerve check, `fixed_idle()` skips its turn when
  nothing is legal against someone not on its side, and the fight screen counts only non-fixed fighters for its end
  checks. When you add a rule that moves, holds or scares a fighter, ask what it does to a fixture.
- **Someone bigger** has a floor of its own beside the fixture's: a step's `against_bigger` ("throw", "move",
  "hold"; the `pinned` condition counts as "pin") is refused by `bigger_problem()` when the target's `size_rank()` is
  above the actor's, in the same "kind" slot as `fixture_problem()` (so every reason between fighters of one size
  keeps its precedence). A new step that moves or holds its target sets `against_bigger` too; `clinch` has none on
  purpose (you can hang on to a cyclops). `bigger_problem()` reads the size through `vocab.SIZES`, not the rules,
  because `steps/` loads before `resolve.py`.
- Compulsion: a hit sets the `compelled` condition and its record; `compel_stuck()` means the compelled fighter has
  nothing legal and callers run `upkeep()` instead; a forced target who dies or leaves is dropped by
  `forget_target()`; the resist roll runs in `end_turn`, `broken_by_damage` in `hurt()`.

## Data and files

- The JSON Schemas in `schemas/` (for text editors) are generated from the models by `schemas/generate.py`, never
  edited. pydantic can't see into a `PlainValidator` or a `BeforeValidator`, so the script has a table of their
  shapes, and it stops on one it doesn't know or on a field with no help: after adding a validator or a field to
  `schema.py`, give it its shape or a `description` there and rerun. A schema may be looser than the model (cross-field
  rules), never stricter: `tests/test_json_schemas.py` alters the fixtures at random to check. A new kind of file also
  goes in `.vscode/settings.json`. Zed's settings aren't committed: `schemas/generate.py --zed` writes them with this
  checkout's whole `file:///` addresses (Zed 1.32 hands its JSON server a relative one as a bare Windows path, which the
  server refuses).
- Schema models are strict (unknown keys are errors) except sheets and status, which carry prose and fight-time
  keys; `LooseAction` is the load-time subset. Messages are the project's own one-liners (`fail(text)`). `vocab`
  imports nothing of the project.
- A sheet, map, scenario, tournament or tileset is `<uuid4>.json`; the record's `name` is what people see, so a
  rename never moves a file or breaks a link. Any file name still loads (fixtures keep readable ones). Common
  actions, objects and creatures keep free file names (entries are found by id).
