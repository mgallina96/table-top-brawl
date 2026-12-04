# The AI and the strength rating

Behaviour: the `fight-ai` and `strength-rating` specs. The module docstring of `src/fights/engine/ai.py` is the
scoring guide; this file holds the reasons and the traps. Players' view: `docs/manual/ai.md`.

## The layers

1. **The rules say what a move does.** `R.expect()` (`src/fights/engine/expect.py`) returns the outcome classes of a
   command (stopped on the way, a miss, each margin band) with exact weights and the facts each effect step expects in
   them (`condition_facts()` applies the cancel rule to a condition, and `Damage.expected` adds the held object's
  conditions). The AI keeps no model of the rules: a new step type needs an `expected()` and nothing in `ai.py`
   (`docs/dev/engine.md`, adding a step). A fact with no event is an `Expect` whose `event` is a name (`"range"`).
2. **Worth is strategy.** `worth()` turns an `Expect` into `Part`s (label, amount, knob, harm); `trouble_of()` is the
   default, the overrides are the strategy parts (a hold's payoff, a compulsion, picking up, fleeing, a rescue).
   `value()` sums parts, styled by `STYLE_WEIGHTS`; `evaluate()` scores a state for the playouts on the same scale.
3. **Moves.** `moves()` lists `Move`s: an action plus where to stand, from `options()` and `place_score()`. It is
   pruned by a `Budget`.
4. **Choice.** `choose()` is the best heuristic move (the rating's AI). `suggest()` adds playouts and repeat and stall
   pressure (the fight screen's `i`, auto-play).

One scale: `trouble()` of a fighter, roughly HP. If a score looks off, find which part (`explain()`) and fix the
part, never add a bonus on top.

## Area actions

`area_moves()` lists an area action's Moves (`target` None, `aim` the cell) from where the actor stands only: the
aims that catch a foe, one per set of fighters caught, the `AREA_AIMS` catching the most foes first. `options()` and the
rest of `moves()` never see an area action (they would treat it as one aimed at someone). `area_parts()` values a move
as the sum of the one-target worths on each one caught (`R.one_target()` for the first, `R.bare_target()` after, so
the cost and the thrown object count once), each through `_rules_parts()` as for an opponent action, allies counting
against the actor as they do there. Summing is exact for the expected worth even though the damage is rolled once:
the mean of a sum is the sum of the means, and every worth here is linear in the damage's distribution per fighter.
What it misses: the cover and the dark are judged from the actor, not the area's origin (the odds the fight screen
shows use `R.area_opposed()`, which is exact); the playouts resolve the area for real. A move that walks first and
then sweeps is not offered (the destinations of `moves()` are for one-defender actions).

A burst may land off its aim (area-precision): `area_parts()` is `p x area_parts_at(aim) + (1 - p) x mean(area_parts_at(x))`
over `landing_sample()`, at most `PRECISION_SAMPLE` cells of `R.area_scatter_cells()` spaced evenly in reading order,
so the cost per aim is bounded whatever the distance and the same aim always gets the same sample (the frozen
snapshots stay deterministic). `p` is `R.area_precision_odds()`, the rules' own figure; a sure burst (`p` 1) costs what
it did. The `lost` dict of a spread barrage's shells is weighed the same way, so `share_hits()` sees a wild shell's
damage spread thin. A landing that catches nobody is worth 0, not minus the cost: the cost is counted only with the
first one caught, so a mostly-wild shot is a little overvalued by its cost; cheap next to what a shell does.

## Jumps

`jump_moves()` lists a few jumps (obstacle-courses), never on a map with nothing to jump over (`R.jump_over()`: open
air, cells with known `enter` effects, crossable obstacles), which is why the frozen snapshots didn't move: the
fixtures' duels are on open ground. Take-offs are where the actor stands and the reachable cells next to such a cell
with two or more speed left; aims are the legal cells whose line crosses one (`R.jump_cells(over=)`). Each is valued by
`jump_parts()`, the expectation over `R.jump_landings()` (every distance face, then precision met or each scatter cell)
of the end cell's terrain, or the fall priced as a shove off a ledge (`cells_harm(..., "shoved")`) and the goal parts
of where the fall lands; a clean landing carries on to `_jump_then()`'s cell nearest the goal. Their parts are not
`LATER`: the playouts resolve the jump for real, and `goal_sum()` adds the expected goal parts on top.

The goal's field counts a jump across a gap (`R.jump_links()`, `PathField.links`), but at its **risk-priced** cost
(`R.jump_costs()`: length plus `JUMP_RISK_STEPS` per expected failed try, only for jumps at least `JUMP_LINK_ODDS`
likely). At a cost of the bare length the field told a runner the gap was the way while the move's own expectation
(a 60% fall) said no: every walk then lost ground, the jump was worth less than waiting, and the runner stood at the
edge for thirty rounds. The two have to agree, so the field prices what the move prices. Only goal progress uses the
links; `path_steps()` and every other distance stay geometric. The field's key carries the costs, so two fighters of
one agility share it.

**Drops** (hard-course). The field also counts a drop into open air (`R.drop_links()`: from a standable cell next to
the air to where `R.fall_landing()` puts the faller, with nobody about), at `R.DROP_STEPS` a level fallen and as much
again when the landing has a known `shoved` effect (`R.drop_cost()`), only for a fighter who can jump
(`R.can_drop()`). The same rule as for jumps: what the field charges must agree with what the move is worth.
`jump_parts()` values a drop as its fall (about 3.5 HP and a prone chance worth up to 3) against the goal steps it
gains, at `GOAL_STEP` 0.5 a step: the design's 6 steps a level made a drop worth less than standing at the edge, so a
runner who couldn't jump stood there; 12 makes the drop pay for a weak runner and still lose to a pillar route a
strong one can jump. `drop_moves()` lists a drop only from a take-off whose field value is that drop's cost plus
the landing's, so a fighter without a goal never drops, and `jump_moves()` leaves open-air aims out (a long leap
into the air would otherwise be listed as a jump). `moves()` adds the leaps (`_leaps()`) even where there is
nowhere to walk: on a pillar top `reachable()` has one cell, and the early return left a runner catching its
breath there for good.

**Falls and pushes are priced with where they end.** `X.fall_events()` adds the `shoved` effects of the landing cell
(spikes under a ledge), as `R.fall()` records them. A cell effect with a `push` adds `X.push_events()`: the
`shoved` facts of the cells `R.push_way()` puts the fighter on (a fall included), at the effect's chance.
`X.stop_chance()` counts a push as a stop. A walk past a pushing cell is priced by `WayView` (the known pushing
cells on `R.move_path()` to the destination, the destination left to `hazard()`), and only on a map that has one
(`grid["push_cells"]`), so no other scores move: the frozen snapshots didn't.

## Budgets and the work limit

`DUEL` looks at the whole scene (the CLI, small scenes, the rating). `FIGHT` looks at the fighters within the
horizon and, with more than `SMALL` near, at the nearest enemies, allies and whoever holds or is held by them.
`MAX_UNITS` caps the work of one suggestion and binds only where the scene is pruned: a 2- to 6-fighter scene plays as
`DUEL` does. Past the cap, `suggest_near()` cuts the playout depth, then the branches. Raising a constant moves the
benchmarks: run `tests/bench_grid.py --check`.

The count is `_WORK`, a `ContextVar` (ai-speed): `suggest()` sets a fresh `[0]` with a token and resets it, readers
add to `_WORK.get()`. As a module global, a suggestion in one thread while the fight screen's worker thought in
another reset the worker's count (`TypeError: 'NoneType' object is not subscriptable`). The other per-suggestion
state went the same way for the same reason: `situation()`'s memo (`_CACHE`, and `expect.memo()`'s), `_MARCH` and
`neutral_styles()`. A potential cache hit charges the units the potential cost when it was stored
(`cached_potential()`), so the probes in `_near_sampled()` measure the same cost with a warm cache and the work limit
cuts in the same places. Nothing reads `_WORK` once `play_out()` starts: the playouts on the pool add nothing to it.

Path distances (`R.path_steps()`) are searched as far as asked and cached within a cells budget (`R.PATH_CELLS`), so a
big map costs what the fighters' distances cost, not its area: read a field with `get`, `in` or `[]`, and never
iterate it or take its length in the AI (that finishes the search over the whole map). See `docs/dev/grid.md`.

## Playouts: sampled is the default

A move's playout runs `SEARCH_RUNS` seeded runs of the `SEARCH_TOP` best moves, `SEARCH_DEPTH` turns deep, on named
rolls, each run on a working copy of the state. Every move gets the same seeds, so moves are compared on the same dice.
`Budget.exact` plays them out by exact branches (`BranchDice`, `explore()` in `dice.py`) instead. It was measured at
the `v2-ai-from-rules` checkpoint: it tied the sampled playouts at 2.2 times the cost and lost with the tie rule
`EPS` only, so it stays off. Its trade-offs, if you turn it on: the exact chance of a long shot counts (a 1% escape
from a bear hug is taken), and two lone fighters at the edge of each other's reach wait (the stall clock breaks it).
`bench_search.py` has `D...` (sampled) and `E...` (exact) candidates.

## Speed without moving a pick (ai-speed)

**The potential's key.** `evaluate()` sums `potential()` (a `moves()` and `value()` pass per fighter) over the scene,
and in a big fight that is most of a playout's cost. A potential is cached under `potential_key()`: what it can
read, so an equal key is an equal potential. The rule of the audit (the list is in the ai-speed change's design.md,
Decision 1): every read of the scene, the state and the map is either within the fighter's radius
(`potential_radius()`: its speed, jump, footprint and `THROW_RANGE`, plus `POTENTIAL_MARGIN`; an area action's aim
range, size and spread when farther) or in the key. What reaches the whole map is in the key whole:

- **every enemy's status.** The common pool's `taunt` and `fear` reach anyone in sight, and so does any gun, and
  sight has no radius: an enemy's HP is read wherever they stand. So a potential misses whenever an enemy of the
  fighter changed; the cache's gain is in the allies far off, in scenes that come back (the same pick asked again,
  the next pick's untouched corners) and in the probes.
- an ally's status within the radius or within `FLANK_GAP` of an enemy (flanks, a held ally), off the map, or with
  a fixture in the scene, levels on the map or a spread action the fighter can use (`in_the_way()`,
  `trap_worth()` and a barrage read allies anywhere); else only its cell, whether it is down and whether it can act
  (`leader_of()`, occupancy). Who is in the scene, in order, is in the key too.
- the home scene's ground, grapples, traps, sides, env and hidden-trap view; the definitions, library and map by
  `id()` (pinned by the cache, so no id is reused while it lives); the overrides in force (attitudes, goals,
  all-aggressive, neutral styles, the actor's style); the fighters of the fight outside the scene within the radius
  (`R.scene_statuses()`: `reach_of()` sees them). With `area_scene_in()` or a march in force nothing is cached.

`FIGHTS_AI_CHECK_CACHE=1` (`check_cache()`) computes every hit again and raises `StalePotentialError` naming the
fighter and the parts of the scene that differ from when it was stored, units included. The cache tests, the pool
tests and `bench_grid.py --big` run in it. It found two memos of `situation()` that weren't pure: `in_the_way()` kept
the fixture of another working copy (now its id, looked up in the scene asked about), and `pushers()` /
`shove_exposure()` keyed on `id()`s of fighters that a later working copy could reuse (the objects are now kept with
the entry).

**The lasting cache.** `PotentialCache`: LRU, `POTENTIAL_CACHE_SIZE` entries. The fight screen owns one per fight
(`FightLogic.potentials`, made in `_init_ai_state()`: a new fight, a reset, a resume) and passes it from `think()`
and `action_ai_suggest()`, or the AI turn stream's worker in a presenter host (below); one suggestion at a time uses it. Undo needs nothing: the key is the
situation, not the turn. Everything else (duels, ratings, the CLI) passes none and gets a fresh one per call.

**The pool** (`src/fights/engine/playpool.py`). Only a pruned `FIGHT` suggestion with a pool uses it: `play_out()`
sends each stage's moves (the race stage, the leaders' rest, a promoted move) as one task a move, and the values come
back in task order, so the scores are the in-process ones (each run is its own `Dice(seed + i)` on its own working
copy). Moves, not runs, are the unit: chunks of runs were measured no faster (they lose the worker's caches the runs
of one move share). The fight's definitions travel by name (`persistent_id`): pickled once here, unpickled once per
worker and kept, so a worker's caches keyed on the map (paths, sight, cover) and its own lasting `PotentialCache`
(one per caller's cache token) stay warm. A `LiveFighter` pickles as a plain `Fighter` of the current state. A pool
that breaks (`BrokenProcessPool`) is dropped by `shared()` and the call plays in-process; a task that fails plays
this call in-process. Workers are `spawn`ed (no fork of a Textual process) and never write to the terminal; the
tracker starts in `fight.py`'s `main()` before an app owns stderr (`start_tracker()`), the pool on a big fight's
`start()` in a thread (`warm_up()`); `action_ai_suggest()` on the main thread takes `ready()` and never waits.
The tests set `FIGHTS_AI_JOBS=1` (conftest): only `tests/test_playpool.py` makes a pool, one per module.

**The pick process** (`src/fights/engine/pickproc.py`, ai-pick-process). The pool only took the playouts: move
generation, the potentials, the ranking and every small suggestion still ran in the screen's worker thread and held
the GIL against the screen (on the grocery store fight a map toggle went from 0.15 s to 0.3 s while a pick ran). Now
`Inputs.suggest()`, the one entry of the screen's three callers (`think()`, the suggest key, the stream's worker),
sends the whole `ai.suggest()` to one spawned worker per program and only waits for it.

- **The pool lives inside it.** The worker passes `playpool.shared()` of *its* process, so its picks are as parallel as
  before; the screen's process makes a pool only on the in-process fallback (`Inputs.suggest(pool=)` is a callable,
  asked only then). A big fight's `start()` warms the pick process when `pickproc.in_use()`, else the screen's pool.
- **What crosses.** The task is a playout task's shape: the definitions by name (`playpool.Names`, shared with the
  pool; the worker's `keep_consts()`), the scene and `Inputs.arguments()` as values (the budget too: a test that
  patches `AI.FIGHT` reaches the worker), the repeat counts (`Repeats.counted()` rebuilds the penalty, no closure
  crosses) and `playout_context()`. The ranking comes back pickled with names for what the caller holds itself:
  the scene's fighters by index, the ground's objects by index, the actor's pool actions by index
  (`R.all_actions()` is the same list on both sides) and the named definitions. So `target is` a fighter of the
  caller's scene, `action is` its pool's dict and `object is` its ground's entry, as `select_pick()` and
  `actions.check()` expect; anything else is an equal copy. The worker keeps a lasting `PotentialCache` per caller's
  token (`playpool.worker_cache()`), as the pool's workers do.
- **Cancelling.** A shared number (`PickProcess.stop`) names the task to stop; the worker's flag for task n reads
  `is_set()` as "the number is n", so a stale cancel never hits the next task (a `multiprocessing.Event` would need
  clearing, and could stop the suggest key's task queued behind a dropped stream's). The waiting thread polls its
  `threading.Event` every `POLL` and raises `Cancelled` at once; the worker stops at its next `value()`.
- **The suggest key** takes `pickproc.ready()`: up and idle only. It never waits for a start-up, nor queues behind a
  stream's pick (it computes in-process then, as before).
- **Fallbacks.** `FIGHTS_AI_PROCESS=0` (`false`, `off`): none. A process that can't start or breaks
  (`BrokenProcessPool`, `OSError`, a pickling error) is dropped by `shared()` for the program; any other task error
  computes that one pick in-process (logged at info).
- **Tests.** conftest sets `FIGHTS_AI_PROCESS=0`; `tests/test_pickproc.py` starts one process per module (with
  `FIGHTS_AI_JOBS=2` while it spawns, so its own pool comes up) and hands it to the screen through
  `pickproc._SHARED`. The tracker starts in `fight.py`'s `main()` (`pickproc.start_tracker()`).

## The AI turn stream (ai-turn-stream)

In a presenter host (`FightLogic.streams`: `FightPresenter` sets it, `FightApp` clears it) the AI's picks for the
turns ahead are computed while the current turn animates and waits: `src/fights/present/fight/stream.py`, driven by
`AutoPlay.stream_think()` and friends in `auto.py`.

- **Picks, not turns.** The stream keeps suggest()'s ranking per turn with the `Inputs` it was computed from; the
  screen still resolves, saves and animates every turn itself. Committing turns ahead would mean the screen's whole
  turn loop (skips, rounds, scenario ticks, narration, logs, saves) in two places that must agree; keyed picks can
  only cost time when the stream guesses wrong.
- **The exact-match rule.** A pick is taken only when `Inputs` built from the screen now equal the pick's (`==`: the
  state compared by `same_scene()`, the rest by value, the map by identity). That is the only thing correctness rests
  on, so anything suggest() reads must be in `Inputs`: a new argument of suggest(), or a new global or cache that
  changes its result, goes there too, or the stream could hand over a ranking a live call wouldn't give.
  `test_identical_with_and_without()` (`tests/test_ai_stream.py`) plays one seeded fight with and without the stream and
  compares `fight.commands` byte for byte; it is the tripwire.
- **The model of the turn flow** (`Ahead.begin()`, `Ahead.play()`, `Ahead.command_of()`) only decides how often the
  stream hits. It mirrors begin_turn() / do_action() / after_turn() as the screen plays an auto turn, the turn
  bookkeeping included (`Ahead.sync()`): ground marks are stamped with the state's turn number and round, and without
  the `turn` entries every turn after a blood mark missed. It stops where the screen must act itself (a wave, an
  objective, a flight, a user-played fighter, a pause) and where the screen's panes would choose something the pick
  doesn't name (a loot's content, a container). A presenter subclass with its own turn flow (a tournament match, a
  campaign step) gets the stream too; where its flow differs, picks are wasted, never wrong.
- **Who owns `potentials`.** The stream's worker is the fight's only user of `FightLogic.potentials` while it runs;
  `Stream.lock` (an RLock: a host without a loop runs a worker inline, from a post) keeps a dropped worker and its
  successor off it together. The suggest key (`i`) takes the stream's pick when it matches, else runs suggest() with a
  throwaway `PotentialCache`.
- **Cancelling.** `suggest(cancel=)` raises `Cancelled` where `value()` counts its work and between the in-process
  playout jobs (`_lookaheads()`); a batch already on the pool finishes there. `value()` checks a `ContextVar`
  (`_CANCEL`), set only inside a cancellable suggestion: measured, it costs nothing visible (the twenty-wolves test
  11.9 s with it, 12.2 s without). A dropped stream bumps `Stream.gen`; its posts and its end carry the old one and
  are ignored.
- **Only its suggestions moved to a process** (ai-pick-process). The stream's `inputs.suggest()` goes to the pick
  process with its cancel flag; the play-ahead (`Ahead.play()`, a `resolve()` a turn) stays in the thread: it is
  milliseconds a turn.
- **Thread, not process** (the design's open question). Measured with a throwaway script (the shipped Battlefield,
  every fighter AI-played, motion on, delay 0.8 s, a web Session with a running loop and the server's pool of four
  threads, 15 acts each): act to `play` took a median of 954 ms (max 1066) without the stream and
  1035 ms (max 1574, the first act, while the stream computed its first eight picks) with it, about 8% more;
  nearly all of it is drawing the motion's frames on the host. The turn-to-turn gap was 3.6 s either way (the motion
  and the delay dominate there). Not a noticeable slowdown, so the stream stays a thread; a spawned process (fed an
  `Ahead`, returning `Pick`s) remains the fallback if a bigger fight shows otherwise.
- **The limit and its end.** `STREAM_AHEAD` counts the picks beyond the *screen's* turn, read by the worker as it
  goes (`play_ahead(now=)`): when the AI is the bottleneck (a big fight, picks slower than the delay) the screen
  stays right behind and one stream runs all fight long; ahead of it, the stream stops with its `Tail` and the next
  landed pick tops it up. A turn waiting for a stream that ends without its pick starts it again from that turn;
  only a stream that started from that very turn (`Stream.origin`) and ended without it pauses auto-play, naming the
  `Tail`'s error when there is one. (Counting from where the stream started made a caught-up screen race the
  stream's end at every limit, and the race read as a broken stream.)
- **The delay counts from the turn's start** in a presenter host: `start_auto()` starts the delay's timer, and a pick
  landing after it ran out plays at once (`delay_over`). The Textual app keeps the delay after the pick.

## Determinism

The AI draws no dice of the fight: playouts use their own `Dice(seed + i)`. Choice among equals is by list order;
`pick_varied()` is the AI's one use of a `random.Random`, and only for the fight screen's variety (`tournament.py` draws from its own seeded `random.Random`). A change that
moves any pick moves `tests/test_frozen_ai.py`.

## Strategy that bites

- **Sides and lethality.** `side_of()` (the fight's override, the sheet, the template's pack, else alone) and
  `lethality_of()` decide who is a foe and when to stop; a harmful move on an enemy who is `done_with` costs
  `DONE_PENALTY`, so the AI turns elsewhere. Scenario objectives may override both per fight.
- **No attack on an ally, by filter.** `options()` never offers an action `attacks()` says is an attack on an ally
  (the same test `victims()` makes for enemies). Signing alone isn't enough: a grab or a trip on an ally changes
  nothing the signed parts see, so its score is only the move's own terms (a flank, a cell), and in a stall, where
  idle moves pay `stall_pressure()`, it beat waiting. Help is category `recovery`, so a new helping action needs that
  category (or no harmful step) to be offered on an ally.
- **Fixtures are scenery**, hazards not goals (`SCENERY`): a blade trap or turret is avoided, broken only for the
  threat it removes (`TRAP_PART`). A hidden trap the fighter can't see doesn't count (`cells_harm()`).
- **Control is a threat.** `threat_of()` counts the `HARM` of `CONTROL` conditions an action gives, plus a snare's
  clinch; without it, a grapple-only fighter looks harmless and nobody stands off it.
- **Next turn's blows are the ones they can pay for.** `threat()` is cached per sheet and ignores stamina: right for
  an enemy's exposure, wrong for what a move makes possible next turn. Closing in and advancing use `ready_threat()`
  (the opening actions affordable then), and `breath_worth()` values catching breath by what it unlocks; with
  `threat()` there, a Ghoul Omega on 1 stamina (every claw costing 2 or more) walked about for ten turns.
- **Words are idle.** `idle()` counts an action that only gives `WORDS` conditions (rattled, compelled) like waiting.
- **Stalls.** `Stall` (kept by the fight screen) counts quiet rounds, where only harm and a new low `gap()` count;
  from `QUIET_ROUNDS`, `stall_pressure()` taxes idle moves. Duels and ratings use no clock.
- **Repeats.** `Repeats` penalises doing the same thing again; when every played-out move is penalised and the
  heuristic's best is clearly better, `promoted()` brings it back. Without it a sunk repeat loop persists.
- **The pack.** A pack item a command names travels as the move's `object`, the pack's own dict (`pack_choices()`:
  one per name); the rules find it in the actor's pack by identity, else by equality (`R.pack_slot()`), so a copied
  scene still finds it. A draw is worth what the drawn object adds over the held one less `SWAP_PRICE`: without the
  price the AI swaps between two equal weapons every turn. `stow` has no worth of its own on purpose: it is worth only
  what it unlocks, which the playouts see; a worth would make it a move the AI likes for itself and the dithering the
  price prevents comes back. A stash is `STASH_SHARE` of the object in hand (or of a consumable used now).
- **Gear.** Putting a piece on is worth `gear_worth()`, a static estimate (a flat value per damage type halved or
  stopped, per point of roll term and stat, a share of the harm an immunity to a condition stops): the playouts can't see a helmet pay off later in the fight. It is offered
  only with no foe within reach (`wear_choices()`), so the AI never dresses in someone's face, and `take_off` has no
  worth, so it never undresses (the dithering `SWAP_PRICE` prevents for draws). Everything else gear does reaches the
  AI through the rules (damage after resistance, roll terms, conditions that get through), with no pricing of its
  own. A damage-over-time condition is priced by `dot_share()`: half for a resistant bearer, nothing for an immune one.
- **Attitudes filter, they don't weigh.** `by_attitude()` drops moves from `moves()` (a non-fighting attitude's
  attacks, a defensive fighter's walk towards someone who never attacked it) and `_attitude_goals()` adds the intents
  (away, next to the leader); the exit intent and the flee worth go through `heads_out()`, which is `wants_out()` for an
  aggressive fighter. A weight (like a style's) only leans, and a bystander who throws a haymaker once in a while is
  the bug attitudes fix. Because the filter sits in `moves()`, `choose()`, the playouts and `explain()` see it with no
  code of their own.
- **The overrides travel in a `ContextVar`, not a parameter.** The design threaded an `attitudes` dict wherever
  `lethal` goes; `lethal` is a parameter of some forty functions, so the attitudes are instead set by the entry points
  (`suggest()`, `moves()`, `choose()`, `play_turn()`, `play_turn_scene()`, each taking `attitudes=`) through
  `attitudes_in()`, and read by `attitude_of()`. A worker thread sets its own (the fight screen's `think()`), so
  there is no shared state; `None` keeps the ones in force, so nested entry points don't reset them.
- **Goals are place parts, added on to the playouts** (goal-zones). A fighter's goal zone (`goal_of()`, the fight's
  `goals` through `goals_in()`, a `ContextVar` set by the same entry points as the attitudes, so the playouts play
  everyone with their own) gives every move's end cell the parts of `GoalView.parts()`: "advancing on the goal",
  `GOAL_STEP` per path step (cost, so wading counts) gained towards the zone (`R.zone_steps()`, a field seeded on the
  zone's cells, cached with the others), "reaches the goal" (`GOAL_ARRIVE`) and, for a fighter already in it, "leaves
  the goal" (`-GOAL_LEAVE`). They ride `Move.extra` like the exit's part (`onward()` in `_moves()`) and also go into
  `rough()` and the kept destinations' score, else a cell on the way never beats standing still and a move-then-shot
  is never listed; `_goal_cells()` adds the cells nearest the goal to the candidates. evaluate() can't see a goal, so
  `play_out()` / `play_out_exact()` add `goal_sum()` to every run, whatever `budget.later` says (the parts aren't
  LATER: they are this turn's ground). The march: `_add_intents()` drops advance()'s walk when it is a march (no blow
  possible this turn) and the fighter has a goal, and `_goal_walk()` walks to the zone instead (netting at least
  `ADVANCE_FLOOR`, as a march does); `suggest_near()` marches on a goal even with no enemy beyond the horizon. A move
  gaining ground on the goal is not idle (`idle()`) and is allowed to a defensive fighter (`_defensive_ok()`).
  Only aggressive and defensive fighters have a goal: `goal_of()` reads none for the others, so their moves are
  untouched. No style scales the parts: there is no advancing knob, and the advance's own parts aren't styled either.
- **The goal's constants were tuned on the Battlefield** (scratch runs of its west platoons, FIGHT budget, no
  waves): with `GOAL_STEP` 0.5 a rifleman in the trench's mud (speed 3, cells of cost 2 and 3) gains half a point to
  a point and a half a turn by moving before he shoots, so he steps forward and fires every turn; the platoon is at
  the river's edge in six to eight rounds, and the colossus has taken about the damage it takes from a platoon that
  holds the trench. A pure step is worth less than a shot, so nobody walks past a target in reach; a finishing blow
  (`FINISH_WORTH`) beats a whole move of progress. `GOAL_LEAVE` (5) is above a full move's progress for a speed below
  ten, so a fighter in its zone steps out only for a much better blow. The proposed 1.5 a step made the riflemen walk
  instead of shoot (by round six the colossus had taken less than half the damage).
- **Death actions** (ai-death-actions). Two prices, both one blast deep (a chain is the playouts' business):
  a kill's blast is a part of the move's own worth (`blast_parts()`, "sets off explode", added in `_rules_parts()` so
  one-target, multi-hit, area and spread moves all get it), and standing in a ripe bearer's blast is a place cost
  (`BlastView`: in `place_score()`, `rough()`, and as a LATER part beside the exposure in `exposed()` and the
  then-moves). Who is caught comes from `R.death_area()`, the code `_death_area()` fires with, and the harm from
  `X.expect_death()` (attack on stat and `to_hit` only, `R.death_opposed()`): two copies of the area rules would
  drift, and the blast would catch someone in the AI's head that the rules spare. The kill chance (`kill_chance()`)
  is by each class's expected damage against the death line, the footing `FINISH_WORTH` uses. **No double count**:
  for the bearer a move strikes, the standing cost is paid only for the share the move doesn't kill them
  (`BlastView.kill_share()`); skipping the struck bearer outright let a feint walk into a ripe mech's blast for free,
  and two brawlers danced in and out of it for twenty turns. A then-move that strikes and walks off gets the actor's
  own share of the blast back (`then_blast()`): the blast fires at the end of the turn, after the walk. **Ripeness**
  (`ripe()`): 1 below 0 HP with a damage-over-time condition; else 1 less the HP above the death line over what can
  take it in a round (those losses and the `threat()` of the bearer's foes within a move, the stander left out: the
  stander's own kill is the kill part). A cell out of the blasts may be nobody's "near" cell, so `BlastView.escapes()`
  adds `BLAST_CELLS` such cells to the candidates; without them a shooter next to a bleeding mech had nowhere to shoot
  from but where it stood. No constant was tuned: both prices are the plain expected harm. Every new term is behind a
  scene with a living bearer (`BlastView.of()` is None, `R.death_actions()` is empty), so the frozen snapshots didn't
  move; `evaluate()` caches no potential while a bearer lives (`_bearers_in()`): a blast's reach and a bearer's
  ripeness read past `potential_key()`.
- **Ratings ignore attitudes** (`all_aggressive()` in `rating.duel()`), as they ignore styles: a rating measures the
  sheet. Aggressive is the default and `by_attitude()` returns the list untouched when nobody holds back, so the
  frozen snapshots don't move.
- **Harmless foes last** is `harmless_last()` in `live_foes()` and in `_moves_foes()`, plus `by_attitude()` dropping a
  move whose every victim is harmless while someone who fights back is in the scene or the march. In a big fight
  "on the map" is the neighbourhood plus the march: a bystander next to a thug whose real enemy is beyond the horizon
  is left alone only if that enemy is in the march.
- **Styles** (`style_of()`, brawler, grappler, dodger, trickster, tank) multiply gains, divide costs. The rating plays
  everyone neutral (`neutral_styles()`).

## The strength rating

`src/fights/engine/rating.py`. `rate()` plays `DUELS` fixed-seed duels per rung against `balance.baseline(N)` along
`LEVELS`, jumping `BIG_STEP` rungs while a rung is one-sided, and interpolates where the score crosses `EVEN`.

- **A duel is a fresh state** of two copies (`DUEL_SIDES`: enemies whatever their sheets say), turns played by
  `choose()` through `pick_choose()`; `MAX_TURNS` without an end is a draw. Fixed creatures aren't rated
  (`FIXED_UNRATED`).
- **Parallel.** `rate(..., jobs=)` plays a rung's duels in a `ProcessPoolExecutor`; `duel_task()` takes everything in
  its arguments, so there is no module state to ship. Results keep duel order, so `jobs` never changes the rating. The
  editor rates in a worker thread after a debounce, `RATING_JOBS` processes (and starts multiprocessing's resource
  tracker before Textual owns stderr); editor tests rate only through the `rating` fixture.
- **Calibration**: `tests/test_rating.py`; `uv run fights-rating --report` lists the roster.
- **`skirmish()` sits beside `duel()`, never instead of it** (`src/fights/engine/playout.py`). A duel as the
  one-member case of a skirmish would draw its dice in another order and move every rating on the roster; the two
  loops share `AI.play_turn()` and the picker, nothing else.
- **One ladder walk.** `rating.walk()` takes the rung function, so the duel rating, the party level and the scenario
  level (`src/fights/engine/difficulty.py`) climb, jump and interpolate the same way. A new scale is a new rung
  function, not a copy of the walk.
- **Seeds never overlap**: a duel rung `seed + 1000 * L + i`, a scenario level the same (another kind of fight), a
  difficulty run `seed + i`, a party level `seed + PARTY_SEED + ...`, a pack `seed + PACK_SEED + ...`, a roster
  `seed + ROSTER_SEED + ...`. A new figure takes a new offset, or two figures share their luck.
- **Styles and attitudes: neutral in ladders, own in playouts.** Ladders, skirmishes, rosters and packs measure a
  sheet (`neutral_styles()`, `all_aggressive()`); a scenario playout predicts a fight, so each fighter plays its own
  style, attitude and lethality, as the fight screen would.
- **Map and scene tags** reach both the state and the picker (`pick_choose(env=)`): a requirement checked only by the
  rules and not by `moves()` (or the reverse) would make the AI offer moves the rules refuse. With neither given, a
  rating is the one it always was (`test_default_unchanged` pins the numbers).
- **Results in task order** for every parallel figure (`difficulty._played()`): a batch's partial result is then the
  result of the smaller `n`, and the number of jobs never shows.
- Lookahead bought no strength in duels at 8 times the cost, which is why the rating uses `choose()`.

## When the AI changes on purpose

1. `uv run pytest tests/test_frozen_ai.py --snapshot-update` (that file only, never under `-n`). One command, no
   justification needed in the PR.
2. Nothing else is required: no roster rerating, no strength gate, no speed gate. On-demand tools:
   `uv run fights-rating --report` (`-j` for speed), `tests/bench_quality.py --what versus` (mirror duels against a
   reference), `bench_rating.py`, `bench_search.py`, `bench_grid.py --check` (timings).

## When the AI plays oddly

Reproduce with a fixed seed in the CLI or a test, print `explain()` for the move picked and the one expected, and check
in order: the part's worth (is a fact missing from a step's `expected()`?), the candidates (`moves()` pruned it away:
`Budget`), the legality (`legal()`), then the playout pressure (repeats, stall). Most oddities are a missing or
mis-weighted part; a few are the horizon (two fighters at the reach edge).
