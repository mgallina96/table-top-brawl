# Scenarios, objectives, waves, tournaments and campaigns

Behaviour: the `scenarios`, `tournaments` and `campaigns` specs (the editor's forms: `editor`). Files and fields:
`docs/manual/scenarios.md`, `docs/manual/tournaments.md`, `docs/manual/campaigns.md`. Code:
`src/fights/engine/objectives.py`, `src/fights/engine/tournament.py` and `src/fights/engine/campaign.py` (engine, no
screens), `src/fights/present/tournament.py` and `src/fights/present/campaign.py` (the screens). The
module docstrings say what each function does; this file keeps the reasons and traps.

## Scenarios

- **Files name things by id and file name.** A preset's `sheet` is `fighters/<uuid>.json` against `data/`, a map is a
  file name; both resolve through `fights.engine.filenames`, and a link follows a file moved to a subfolder of its
  kind's folder (`find_moved()`). `_`-prefixed keys are notes, kept.
- **The map is found by name beside the maps folder, never in the scenario's folder**, so a scenario named like its
  map can't stand in for it (`scenario_map_bases()`).
- **Lint is the balance module's** (`balance.scenario_errors()` and `tournament_errors()`, run by the loaders and the
  editor): two slots on two different sides, no preset or wave fighter on a side no slot has, objectives and waves
  that refer to existing sides and zones. Add a check there, with the message the editor shows, when a new field can
  be inconsistent.
- **A scenario fight is a normal fight** plus a `ScenarioState`; presets come in through the same `join` /
  `spawn_creature` as any fighter, with their side, lethality and auto-play set by the entry.

- **The playout shares the screen's placement and turn order.** `src/fights/engine/playout.py` owns the zone
  placement (`place_in_zones()`, `nearest_zone_cell()`), auto-placement (`auto_cell()`), a joiner's and a wave's cell
  (`entry_cell()`, `wave_cell()`) and the turn order (`roll_initiative()`, `slot_in_order()`); `fight.py` calls them
  with its Session and widgets. Change a placement or turn-order rule there, once: a copy in the screen would make the
  difficulty rate a different fight than the one played. The playout's loop mirrors `begin_turn()`, `after_turn()` and
  `_skip_turns()` (the dead skip without upkeep, a fled fighter leaves the order, the objectives after every turn and at
  a round's start); a change to that order in the screen needs the same change in `play()`.
- **A playout writes nothing.** Presets and wave creatures are `R.creature_sheet()`s named as `spawn_creature()` would
  name them, with ids from their names; the editor's difficulty panel passes its own grid, so unsaved map edits count.

- **A `count` expands on read, in one place.** `R.expand_counts()` runs in `load_scenario()`, in `lint_scenario()` and
  in the difficulty panel's `loaded()`; everything past it sees one plain entry per fighter, so names come from the
  usual numbering, `fight.settings` saves plain waves and `scenario_attitudes()`'s zip with `sc["fighters"]` holds. A
  new reader of loaded data needs no change; a new reader of a raw document (the editor's) must use `entry_count()`.
- **`R.preset_status()` is the one place a loadout becomes a status.** Three callers: the fight's setup, the
  playout's setup, and both `bring_wave()`s (`FightLogic.join()` and `spawn_creature()` take the wave's `entry`, since
  they are the ones that load or spawn the sheet; `Playout.bring_wave()` uses it where it would use `fresh_status()`).
  It returns None for an entry with nothing to apply, so that entry takes the old path. A peaceful place's `holding`
  may be None and goes on the entry after validation (`peace.setup()`), which is why the schema can refuse a null.
- **The lint reports a message once.** It runs on the expanded record, so six clones would say the same thing six
  times; `lint_scenario()` drops repeats of an identical message. A clone's label is its creature's name, not "Woman
  3", exactly so that the loadout's messages come out identical.
- **A preset's zone is not a deploy zone.** Only a slot (it has a `label`) writes `zones[side]` in `place_in_zones()`:
  a preset's would overwrite its side's slot zone, pull exit-less reinforcements into it, and crash on a preset with no
  side. Placement is centre-first and greedy, so two 2x2 in a 4x2 zone strand the second: the lint places them by the
  same rule and reports it (`balance` reaches `playout` by a local import: `playout` imports `balance`).

- **A goal's fallback is resolved at setup, never in the AI** (goal-zones). `OB.goal_for()` (the entry's `goal`,
  else the side's first `reach` zone) runs where a fighter enters a scenario fight: `FS.scenario_goals()` (presets and
  slots, zipped with `sc["fighters"] + sc["slots"]` as `scenario_attitudes()` zips the presets), `playout.setup()`, and
  both `bring_wave()`s. The fight's `goals` (`fight.settings` `"goal"`, zones as the file writes them, by fighter id)
  are then the one source: a resume reads them, never the scenario, and the AI never reads objectives. A goal is kept
  in file form (a fifth number its level) so the settings stay readable; `ai.goal_rect()` turns it into engine cells.

## Objectives and waves

- **Finishing lives in the scenario layer** (obstacle-courses): the rules know nothing of a finish line. After a played
  turn the screen (`after_turn()`, `cross_the_line()`) and the playout (`_Run.take_turn()`) ask `OB.finishing()`,
  record the runner (`finish_runner()`), then take them off the map through the same path as a fleer
  (`remove_fighter(fled=False)`, `_Run.leave(fled=False)`), before the objectives are checked. Only the actor's own
  turn counts: a skipped turn never finishes anyone, and a shove into the zone doesn't either.
- **Finished is not beaten.** The finished are gone from `chars`, so every objective that reads who is standing reads
  `ScenarioState.finished` too: `last_side` and `survive` count them for their side, `defeat` never counts them out,
  `protect` finds nobody down, `escape` never sees them in `fled`. Without it the guards' `last_side` of a chase was
  met the moment the runners got home.
- **A course runs with one fighter.** `too_few()` (screen) and `stalled()` (playout) don't end a fight with one
  fighter left when an objective is a `finish`; `finished` is written only when someone finished, so the states saved
  before courses are byte for byte what they were.

- `able()` is who counts: in the fight, alive, able to act, not fixed. A fighter who fled is not able but is in
  `seen`; `defeat` and `escape` need `seen` and `fled`, which is why `note()` runs on every join, not once at the
  start.
- `check_outcome()` runs after every played or skipped turn and at each round start (`survive` and `round` triggers
  depend on the round beginning). `protect` is the one objective that **loses** for its side.
- `due_waves()` returns each wave once (`waves_done` holds indexes); a wave arrives in `bring_wave()`, placed at its
  `at`, else the nearest free cell (Chebyshev, then nearest the map's centre), else its `zone`.
- **State is saved with the fight.** `ScenarioState` is the `scenario` record of `fight.state` (version 4 and up):
  everything is keyed by fighter id, with `names` (id to name) so an outcome can still name someone gone from the
  scene. `migrate_state()` rewrites an old name-keyed state through the fight's name index; a name it can't map is
  dropped. A resume keeps the saved turn order and actor and the scenario state; it never re-rolls initiative or
  restarts the waves. `undo` takes the scenario state back with the turn (the `turns` and `scenario` records are part
  of the state, `docs/dev/ui.md`).
- `done` means play went on after an outcome: no objective is checked again (the player chose to continue). A
  tournament's high-risk match uses `aftermath*` for the extra turns after the outcome; the cycle is fixed at the
  outcome so each extra round starts from the same order.
- The summary line of an outcome follows the narration rule: words, no digits (`docs/dev/narration.md`).

## Tournaments

- **Entrants versus fighters.** The schedule, draw, table and bracket speak entrants (a participant is an entrant of
  one, a team of its members); statuses, control, sheets and recovery speak fighters, by id. Names are numbered across
  the whole tournament ("Wolf", "Wolf 2") and unique, which the state relies on for display only.
- **One seed, counted draws.** Draw number k uses `random.Random(f"{seed}:{k}")`; the state stores `draws`, so a
  loaded state continues exactly as one that never stopped. Never share a generator across draws, and make a new draw
  only through `draw_stage()`. A tournament without a seed gets a random one, recorded in the state.
- **The state file** is `tournament.json` in the tournament's folder beside each match's fight folder;
  `TournamentState.current` names the match under way. `--resume` on the folder shows the bracket, or reopens the
  match through `resumed_match_fight()`, which keeps the saved settings (the high-risk lethality is laid over a fresh
  match's settings by `match_fight()`, never on a resume). A recorded match is not undoable past its start
  (`saved_match()` reads the tournament record).
- **Recovery between rounds** (`recover()`): half max HP back, knockdowns heal one a round, the dead forfeit; with
  `full_recovery` everyone starts fresh, except a death in a high-risk round, which sticks (`killed`). Soil goes, rips
  stay in both (`carried()`); `campaign.carry()` uses `recover()` too but keeps the soil, cleaned by the HP given back.
- **A match with no outcome** by `round_limit` is decided by the referee: the larger share of max HP (`side_share()`,
  a dead fighter is below anyone alive), then a coin (`tiebreak()` on the state's seeded generator). A side that can't
  field anyone loses by walkover.
- **Eligibility.** Knockouts take 2, 4, 8, 16 or 32 entrants, round robins 3 to 16; every team the same size, at
  least 2; each round's scenario needs slots for both sides at the team size; one scenario per round (log2 of the
  entrants, one per matchday, one per playoff round). The editor's help text is `FIELD_HELP`, which the manual's
  generated reference reads: a new field needs its entry, or `generate.py` refuses.
- **The code asks a round's type, not the tournament's format.** In the points formats (`schema.POINTS_FORMATS`) the
  draw, the lint, the match and the bracket all go by `round_type()` / `match_type()`; a free for all or an agility
  tournament is just a mixed one whose rounds are all of one type. Only the files and the editor look at the format.
- **`decided()`, never `winner`.** A lone run and a match of many entrants are over without a winner (`done`, with
  `places` or `turns`), so whether a match is over is always `decided(match)`.
- **The order of falling** is what `objectives.able()` sees after each turn (`ScenarioState.fallen`, kept only when a match
  starts it as a list). It lives in the scenario state, not in the match, because that is what is saved and undone with
  the turn; the HP share is noted at the fall, since bleeding or a high-risk beating would change it by the match's end.
  The AI turn stream checks the same outcome ahead, so a new argument of `check_outcome()` must go to both callers.
- **One pot formula** (`pot()`, `team_shares()`): what a duel or a random team pays is a share of what the ladder would
  have paid the same fighters, so the types of a mixed tournament weigh alike whatever the number of fighters.
- **A points round is drawn among those who can field anyone**, so it has no walkover; a stage's own `teams` (random
  teams) come before the tournament's entrants in `members()`, and their names mean nothing outside that stage.
- **A lone runner on the AI** has nobody to fight, which is when auto-play normally pauses: `lone_run` tells it, and the
  stream, to go on. The run's limit (`RUN_LIMIT` without a `round_limit`) is what ends it. The extra rounds of a
  high-risk match go on likewise, though its winner may be the only one able to act.
- **Old states load.** `migrate_state()` (no `version`: fighters by name) rekeys status, control, killed and each
  match's fighters through the record's ids. `STATE_VERSION` moves only with a format change and a migration.
- **Unattended AI tournaments** run the same loop with every entrant on auto; the pause switch is one flag carried
  from the bracket into each match and back, so a test that sets it never needs the clock (`ManualTimers`,
  `docs/dev/testing.md`).

## Campaigns

- **One state base for two kinds of run.** `RunState` (in `src/fights/engine/tournament.py`) holds what a tournament
  and a campaign share: fighter records, `sheet_for()` (a creature or a renamed copy written once into the run's
  `participants/`), `control`, `set_control()` and the atomic `save()`. `CampaignState` names its own `STATE_FILE`
  and its records (`people`); a change to the base must keep the tournament tests green unchanged.
- **Flags only accumulate**, so the order steps are played in can't unset what an earlier one decided, and the lint
  can reason about a step without simulating the campaign. Branching that needs "unless" is `not_flags`.
- **Preset fates are read at the outcome**, from the step's `ScenarioState` (`refs`, `fled`) and the fight state's
  statuses (which keep a fled fighter's): `objectives.preset_fates()`. A fight that was resumed reads the same saved
  records, so a fate never depends on the screen having stayed open. Fates count only presets with an `id`.
- **The fallback-per-result rule** (`balance.fallback()`): every step needs a `next` option without flags for a win
  and one for a loss, so `next_go()` always finds a way on; a cycle is allowed, and a party with nobody alive ends at
  `party_lost` whatever the options say. The engine still ends at `party_lost` if no option matches (an old file).
- **The step is recorded at its outcome**, inside the fight (`StepApp.record_step()`): quitting after the outcome
  loses nothing, and undo is refused from then on. A step begun whose fight folder has no settings yet (the app never
  started) is dropped back to the campaign screen by `unfinished()`.
- **Who sits out keeps their status untouched**: only the fighters of the step are carried (`carry()`), so a fighter
  left out heals nothing either.

## Worlds and chronicles

Code: `src/fights/engine/world.py` (no screen), `src/fights/present/world/` (the world screen, a place's fight),
`src/fights/present/editor/wdform.py` and `worlds.py` (the form); the lint is `balance.world_lint()`.

- **A chronicle is a log of facts, never a copy of the world.** `chronicle.commands` holds a header (the opening state
  among it) and one entry per command; `chronicle.state` is the state after the last entry. The world file is read
  fresh on every load, so an author's edit reaches a chronicle under way; ids (maps, entries, places) are what the
  state keeps, so renaming a map file or a scenario never breaks a save.
- **Load trusts the facts written.** `Chronicle.load()` takes the state file when its `seq` matches the log and
  applies only the entries after it; it folds the whole log from the opening state only when the state file is gone
  or doesn't match. Replaying an old `enter` against a world whose entry was deleted would silently skip it and put
  the party somewhere it never was, so the written facts win; `apply()` skips what the world no longer has instead of
  failing, and `reconcile()` says what doesn't fit.
- **The reconcile entry keeps replays exact.** Each fix of the load check is written as one `reconcile` entry by the
  DM, holding the new values of the state keys it changed (`changes`) and its warnings (`notes`): replaying the log
  gives the fixed state, and the next load is quiet. A missing sheet is a warning on every load (nothing to fix).
- **A second writer.** An append holds `chronicle.lock` (created exclusively; older than `LOCK_STALE` seconds: a dead
  writer's, broken) and checks under it that the log's last `seq` is the writer's own: else `Race`, and `do()` refreshes
  and checks its command again. The world screen calls `refresh()` on a timer and before every command. Undo rewrites
  the log under the same lock, refused when someone appended meanwhile.
- **Control is not a fact.** Who the AI plays is kept in the state file (`control`) but never in the log: replaying
  doesn't touch it, and a deleted state file starts everyone on the player.
- **`StepFight`'s run protocol** (`StepRun` in `present/campaign.py`): `names`, `side`, `title`, `recorded_text`,
  `name_of()`, `recorded()`, `record_outcome()`, `set_control()`. A campaign's `Step` and a world's `PlaceStep` are
  the two runs; `fight_setup()` and `resumed_setup()` build either. A place's picks are part of its `enter` entry
  (`fighters`), so the log alone says who went in.
- **Commands are open-ended**: `why_not()` and `apply()` dispatch on `op`; add a branch, and to `UNDOABLE` if it can
  be taken back.
- **A rolled command carries its facts, never a reroll.** `Chronicle.do()` plans a `wait`, `sleep`, `use` or a
  long-turn `move` first (`Chronicle.plan()`, with the sheets and the dice: `RecordingDice` over `next_dice()`, the
  seed's `Dice` for that entry's number, or `chron.dice` in a test), and the entry it writes holds what came of it:
  the statuses after a rest or a use, the encounter met (its scenario, area, time, side and each fighter's cell), and
  the dice in `rolls`. `apply()` only copies those facts, so a replay against an edited world (a table changed, a
  scenario gone) gives the same story, and `apply()` stays pure without sheets. The dice of entry n are the seed's
  for n: undoing a move and making it again meets the same roll.
- **The pending rest's invariant**: a sleep or a long turn that meets an encounter writes `current` (a place in
  progress of kind `encounter`, with no place id) and `pending` (`{kind: sleep | turn, encounter}`). The rest is owed
  until the encounter's `place_result`: a win applies `rest.slept()` (and, for a sleep, the clock to the next day
  half), anything else is a rough night. Nothing else may clear `pending`: the load check leaves an encounter alone
  (it has no place to lose), undo refuses an entry with an encounter, and the world screen's loop opens (or resumes)
  the encounter's fight before anything else.
- **Why the average of the road**: a long turn is a fixed span of time, so the cells stood on are shares of it; the
  highest risk would let one bad cell decide a week, and one roll per cell would make a faster party meet more
  trouble. The cell a move starts from is the previous turn's.
- **Why the encounter roll is drawn even when the table filters to nothing**: the seeded dice of an entry don't shift
  with the table (a night with only day entries still draws `encounter`), and `entries_for()` is the one place the
  time filter lives; the lint warns about a short-turn map's table with nothing for the night.
- **No healing between fights**: `settle()` gives no HP back (a world's places and encounters), unlike a campaign's
  `carry()`; resting (`rest.slept()`, `rest.short_rest()`) is the world's only healing, and wounds heal only by a
  `mend` (patch_up, a kit). `slept()` lives beside `tournament.recover()` and shares its key lists, which live in
  `rest.py` so that `balance` can import it (`tournament` imports `balance`).
- **Encounters in playouts**: `playout.setup()` honours a scenario's `party_zone` (the party placed by `camp_cell`
  with the run's dice), so a scenario's difficulty is what a world's encounter with it is. The fight screen's
  scenario play ignores it; the world opens an encounter with one slot per fighter at its rolled cell.

## Roads

Code: the `road` op in `src/fights/engine/world.py` (`road_at()`, `road_end()`, `plan_road()`), the checks in
`balance._world_roads()`, the map picker in `src/fights/present/editor/mappick.py`; behaviour in the `world-roads` spec.

- **Why roads aren't entries.** The tree (every map but the start reached by exactly one entry) is what `leave`, the
  load check's fallback and the DM view stand on. An entry has one owner and one target; a road has two equal ends,
  and making it an entry (or a "named exit" pointing at another map's entry) would give a map a second way in and
  blur `leave`'s way up. So a road is a world-level list that adds no parent: a map reached by a road still leaves to
  its tree parent.
- **The seam default.** `turn` defaults to 0: neighbour maps of the same scale meet at a seam, and the walk is already
  paid on the maps. Taking the turn of the map left instead would cost a city's half-day for crossing a street, and a
  week for one step between two region maps.
- **A long crossing is a long turn** (`turn` above 1): the encounter is rolled against the road's own `risk`, picked
  from the road's table else the destination map's default (`roll_encounter(table=...)`, so no area), and the
  nights' sleep follows unless the encounter was lost; the entry carries it as a long-turn move does, so
  `_after_turn()` and `told()` handle both. The party is moved before the encounter begins: it is at the far end
  whatever the result.
- **The entry logs the end it left by** (`from`, and the road's `name` for `told()`): replay doesn't depend on the
  zone the party stood in, and a road removed from the world is skipped (the load check has nothing to fix: no state
  field names a road).
- **`e` is never ambiguous**: the lint refuses a road end over an entry's zone or another road end on the same map,
  so the world screen tries the entry first and the road second.
- **Dragging is two picks.** `MapState` turns a mouse drag into `pick(first)` then `pick(second)` while `drags`
  says so (the placer while it marks a zone, the picker in zone mode), so a drag goes through exactly the code Enter
  on each corner does. A click arrives after any release on the map pressed: the click after a drag is swallowed
  (`dragged`). On the harness a test drags with its mouse (`map_mouse()`).

## Roaming groups

Code: `src/fights/engine/roam.py` (pure: the tokens' moves, the touch, the respawn), the chronicle's side in
`src/fights/engine/world.py` (`Chronicle.plan_groups()`, `_begin_met()`, `_group_result()`, `_reconcile_groups()`),
the checks in `balance._world_groups()`, the form in `src/fights/present/editor/groups.py`; behaviour in the
`roaming-encounters` spec.

- **Tokens are facts, made without dice.** The state keeps `groups` (map id to tokens), made on the party's first
  arrival on a map by `apply()` itself (`_arrive()`: `at`, else the home's first free cells), so a replay makes them
  again from the world as it is; once made, only the entries' `groups` facts and the results change them. A map
  visited before its groups existed gets them from the load check.
- **The order of a command** on a map with groups (`roam.turn()`): the party's path stops at the first cell (its start
  included) next to a token that can touch; else the beaten tokens due come back, every awake active token moves once
  in file order, and the first next to the party is met; only then, nobody met, the rest-and-risk plan
  (`Chronicle.plan_rest()`): one encounter per command. The time of day is the command's start (a sleep's is the
  night); the respawn reads the clock after it. Sated tokens sit the command out and are active again after it.
- **A group met is an encounter**, not a new kind of place: `current` gets `group` (the token), `map` and `back` (the
  cell the command began on) beside the encounter's fields, so the fight screen, resume and undo need nothing new. The
  entry carries `met` (with the encounter) instead of `encounter`, because a short-turn move or wait owes no rest:
  `met.rest` is `sleep`, `turn` or None, and `_owed_rest()` heals only when something was owed.
- **Why a home is a hard leash**: a chase is cut where the cheapest path leaves the home, so the author knows where
  trouble can be and the player can always escape by leaving it. A leash radius would let a token follow the party to
  a door; a zone is what the world format already had.
- **A road moves no token** (decided in practice): like entering or leaving, it changes the party's map, and the
  tokens of the map it arrives on are only made (first arrival). A party landing next to a token meets it on its next
  move, wait or sleep there.
- **Seed stability**: `roam` is rolled only when a wandering token has a choice, `roam_spawn` only with more than one
  free cell; a chase rolls nothing. A map without groups plans and logs exactly as before (no `groups` key).

## Night

Code: the clock's helpers in `src/fights/engine/world.py` (`sight_now()`, `half_crossed()`, `Chronicle.plan_half()`),
`peace.at_night()` / `peace.woken()`, `npcs.shop_closed()`, `PeaceApp.wake()` / `wake_all()`; behaviour in the
`night` spec.

- **Which half counts.** A move is made in the half it starts in (`_apply_move()` reads the sight before it moves the
  clock); an arrival (enter, a road) reads the clock as the party lands. A place's night is the clock at its `enter`
  (`current.night`), and the clock never moves inside a place, so a visit is all night or all day. An encounter is
  night when its `when` is (a sleep's always is) and it isn't a long turn's: a long-turn map has no night of its own.
- **Why long-turn maps have no night.** A turn of fourteen half-days keeps the clock's parity, so a "night" there would
  last the party's whole stay. That is also why the lint warns about a group's `when` on a long-turn map (Harbor
  County's night wolves only ever showed up when the party came onto the county at night: the data dropped `when`).
- **The crossing is a fact of the entry** (`half` on a short-turn `move` or `wait`), not worked out from the clock in
  `told()`: the words read entries only, and an entry doesn't know the map's turn. A map without crossings logs as
  before.
- **A sleeper is a status key, `asleep`** (optional, absent reads as awake, like `provoked_by`), set by
  `R.preset_status()` from the in-memory `asleep` that `peace.at_night()` puts on a preset's entry. Being in the fight
  state, it is saved, resumed and replayed with the place's fight and needs no place fact (the next night they sleep
  again whatever happened). A wake is the fight's `trade` op (the statuses replaced at once) plus the chronicle's
  `wake` entry, so peace's undo takes a wake by a word back like a trade.
- **An absent preset is simply not placed**: it is not in `refs`, so neither `peace.facts()` nor `npcs.facts()` ever
  sees it, and nothing is remembered against it.
- **Why no darkness rule.** A to-hit or sight rule for the dark would move the frozen AI snapshots and every rating;
  the scene tag `dark` (`vocab.DARK`, added by `present/campaign.py`'s `fight_setup()` when the run opened a fight at
  night) lets content opt in through `requires.env_tag` now and a rule come later with its refreeze. The tag is set
  when the place opens, peace state included: nothing in peace reads it, and the visit is all night anyway.
- **A shop's hours** refuse only the trade panel and a dialogue's `trade` effect (`Sides.closed`); the keeper talks,
  restocks and haggles' once-a-visit rule are unchanged.
- **Groups at night** notice the party within half their sight (`roam.notice()`) on half-day maps; the player sees a
  token within the party's own night sight (`visible_tokens()`).

## Peaceful places

Code: `src/fights/engine/peace.py` (the rules, no screen), `src/fights/present/world/peace.py` (`PeaceFight`, `Talk`),
the chronicle's ops in `src/fights/engine/world.py`; behaviour in the `peace-mode` spec.

- **The peace state is the scenario record's `peace`** (`ScenarioState.peace`), so it is saved, resumed and replayed
  with the fight. In peace there is no turn order: `PeaceFight` keeps `order` as the present fighters (the party
  first) only so the roster, the map and the turn panel have an actor (the highlighted party fighter), and
  `turn_no` at least 1 for the panels; neither is written to the state (`save_settings()` writes only the scenario
  record in peace). A resume in peace never reads the turns; a resume mid-fight reads them as any fight.
- **The fight screen's hooks** a peaceful place overrides: `listed_actions()` (the action list), `actions_hint()`,
  `move_reach()` (the shaded cells) and `map_picked()` (Enter on the map). They default to the ordinary fight's.
- **A peace action is a whole `Session.act()`**: `R.step()` has no "no end of turn" switch, so the actor's end of
  turn runs (nothing ticks in peace in practice); nobody else gets an upkeep. A walk is the Session's `place`.
- **The opening blow** is played with the rolled order already in place and `turn` pointing at the attacker; after
  it `turn` goes back to the top of the order. It comes before any `begin` turn entry, so the fight's undo can never
  take it back.
- **Undo across the fight.** The last `turn` entry whose scenario says `peace` marks where the peace state began
  (`peace_mark()`). In peace, undo takes back to the last `place` or `act` after it, or the `say` a talk wrote (its
  chronicle entry's `fight_seq` names it); a `take` or `talk` whose `fight_seq` is at or after the cut is taken off
  the chronicle too. In the fight, undo is refused when the last turn's `begin` is before the mark (an earlier
  fight's turn).
- **The endings replace the objectives** (`PeaceApp.scenario_tick()`): lost (`peace.lost()`, a `place_result`), or
  calm (`peace.calm()`, a `calm` entry and the peace state again). Waves don't come in a peaceful place.
- **What a place remembers** is written from the fight state at every calm, leave and lost result
  (`peace.facts()`): presets by id, so an edited scenario keeps working. Cells and HP are not kept on purpose: a DM's
  world must stay editable, and a moved table or a new preset shows up on the next visit. The saved ground replaces
  the scenario's objects (`peace.setup()`, `ground_objects()`), and the load check drops it when the scenario moved to
  another map.
- **A grudge** writes its `brawl` at the start of the app (`PeaceFight.grudge`, set by `place_fight()`), not before it:
  a quit before the fight's settings exist then leaves only the `enter`, which the loop takes back as any place's.
- **The chronicle's words** for a visit read the entries only (`told()`): the entries carry the place's name and
  the fighter's name (`who`) for that; a preset is said by its id ("the barman").

## Trade

Code: `src/fights/engine/trade.py` (no screen), `src/fights/present/world/trade.py` (`Trade`, `Count`,
`PartnerPick`), `PeaceFight.action_trade()` and `WorldScreen.action_trade()`; behaviour in the `trade` spec.

- **Trade is not a rules action.** It has no roll, no range check, no step and no turn; it moves records between two
  statuses, so it lives beside the rules, not in `engine/steps/`. An action in the pool would also show in fights and
  to the AI, which must never trade.
- **The panel works on copies** (`trade.Deal`): every move plays on the deal's own statuses, and nothing touches the
  fight or the chronicle until Enter settles it. Escape is the undo while the panel is open, which is why the log gets
  **one entry per closed panel** (the net `exchange()`), never one per move: a shopping trip would otherwise fill the
  log and the narration with "buys, puts back, buys again". "Changed" means something went either way by name and
  count (`Deal.changed()`): a thing taken and put back changes a pack's order but writes nothing.
- **In peace a trade is two entries**: the fight log's `trade` op (both statuses after it, replayed by setting them)
  and the chronicle's `trade` entry with `fight_seq`; peace's undo takes the op back with its chronicle entry, as for
  a pick-up. On the world map it is the chronicle entry alone, carrying both statuses like a `use`.
- **The place remembers its people's packs** (`facts()`'s `packs`, `setup()` handing them back as the preset's `pack`
  and `holding`, `R.preset_status()` starting them with those). The `holding` key on a preset is in memory only: the
  scenario file never has it, and `setup()`'s output is never validated again. The load check drops the packs of
  presets the scenario no longer has.
- **Peace adds letters, it never changes one**: `P` picks a fight and `B` trades because the fight's `F` and `T` mean
  the same in peace (the openspec capability `keyboard`); the peace ones are off outside it (`binding_live()`).

## People, dialogue and shops

Code: `src/fights/engine/npcs.py`, `src/fights/engine/dialogue.py` (no screen), the dialogue in `PeaceFight`
(`start_dialogue()`, `dialogue_chosen()`, the `Talk` screen grown greyed choices), `h` in `Trade`, the editor's
`present/editor/npcs.py`; behaviour in the `npcs`, `dialogue` and `shops` specs.

- **NPCs vs presets.** A scenario never names a world's NPC: `npcs.setup()` rewrites the visit's scenario in memory,
  replacing the preset an NPC's home names by an entry with `npc: true` and `name` (never validated again, like
  `holding`). The fight loads it through `npcs.sheet_file()`: its own sheet when the names agree, else a sheet written
  under `<place folder>/<slug of the name>.json`, so the fighter's id is what `tournament.fighter_id()` gives the NPC
  once it joins. Its id in `sc.refs` is the NPC's id; `NP.without()` takes the NPCs out of what the place's own facts
  are written from, and `Chronicle.npc_facts()` writes theirs (`npcs` on `calm`, `leave_place`, `place_result`).
- **The provider interface** (`dialogue.Provider`, `Ctx`) is what an LLM fills later: it answers a node, and
  `checked_reply()` validates it before it is shown (a `give` only of what the NPC carries or stocks, so the
  authored "he has none left" greys out instead of failing validation). Effects are applied on copies all or none
  (`play()`); their results are the `talk` entry's, and `apply()` replays only the chronicle's part (flags, cells
  seen, a join); what changed hands is the fight log's `trade` op, written before the talk entry so peace's undo
  takes both back.
- **`fight_seq` of a talk or a haggle** names its first fight entry: the `trade` op when objects moved, else the
  narrator's `say` written right after the chronicle entry (`fight_seq = session.seq + 1`). Peace's undo looks those
  up (`SAID`).
- **Restock is lazy**: `_restock()` in `apply()` of an `enter` refills a shop whose `shop.day` is older than today,
  the same result as a nightly refill with no event on the clock and no work for places nobody visits.
- **Net settlement**: a shop's `Deal` (`prices`) moves records without paying; `payment()` is the net exchange at the
  shop's prices, `problem()` checks the running net, `statuses()` pays it. A haggle swaps `deal.prices` for the
  visit's (`Prices.haggled()`), which is why the payment is never kept per move.
- **A haggle's `met_dc`** (not `met`: a roaming group's `met` on an entry makes it an encounter that can't be undone).

## Arcs

Code: `src/fights/engine/arcs.py` (no screen), `Chronicle.arc_facts()` and `_apply_arcs()` in
`src/fights/engine/world.py`, the journal (`Journal`, `journal_text()`) in `src/fights/present/world/`, the
editor's `present/editor/arcs.py`; behaviour in the `arcs` spec.

- **One flag list, prefixed.** An arc's flags live in the chronicle's `flags` beside the world flags, as
  `<arc>.<flag>`: a dialogue's `needs` tests either kind with one lookup, and a `{"flag": ...}` hook can wait on an
  arc's flag. The campaign file never sees a prefix: `arcs.view()` turns the chronicle's list into the arc's own
  names (its flags plain, world flags `world.x`, other arcs' as they are) and the campaign's `next_go()` /
  `join_holds()` run unchanged on it; `full_name()` goes the other way for `sets`. World flags never have a dot, which
  is what tells the two apart (the lint warns about a dotted world flag).
- **Facts are decided once, in `write()`.** `Chronicle.arc_facts()` runs on every new entry: before it applies (an
  `enter`'s hooks and the step it plays, a `place_result`'s flags, joins and `go`), then after (flag hooks, and when
  the clock moved, `late`). The entry carries all of it, `apply()` only copies, so a replay never decides again and
  undo of an entry takes back what it did to the arcs. That is why `late` sits on the command that moved the clock
  rather than in an entry of its own: there is nothing to pair for undo.
- **Where the late check sits.** After the whole entry applies, so it sees the clock the command left (a sleep's
  encounter moves the clock only at its `place_result`, which is checked too) and never a step whose fight is the
  place in progress. A late step's next step is pending from that clock.
- **A step is a place in progress with `arc`, `step` and `scenario`**: `open_place()` loads the step's scenario
  (no NPCs: the place's people stand in the place's own scenario), `_apply_result()` takes the step's texts and
  never marks the place done, and the world screen asks `Chronicle.fight_at()` before choosing the slot screen or
  peace.
- **A stall restarts the deadline**: the load that finds a stalled arc whole again sets `since` to its clock, so a
  story that waited out an edit isn't late the moment it comes back. `begin` arcs added to the world after the
  chronicle started begin at the next load (a `reconcile` change), the closest thing to "the arc simply appears".

## The DM

Code: `src/fights/engine/dm.py` (no screen: the `dm_*` commands, undo by author, the heartbeat, the danger jobs),
the dispatch in `src/fights/engine/world.py` (`why_not()`, `apply()`, `told()`, `Chronicle.plan()`,
`Chronicle.undo()`), `src/fights/present/world/dm.py` (the menu and its forms), `WorldScreen`, `DMWorld` and `DMProgram` in
`src/fights/present/world/screen.py`, `src/fights/dmcli.py` (`fights-world`); behaviour in the `dm-tools` spec.

- **A DM command is an ordinary entry**, by `dm`, so one fold replays everything and the load check, refresh and the
  race rule need nothing new. Commands that need sheets (a gift, an HP change, a spawn's placement) are planned like a
  `use` (`dm.plan()` from `Chronicle.plan()`): the entry carries the statuses or the encounter, `apply()` only copies.
  A spawn's encounter is the entry's `spawn`, never `encounter`: an `encounter` key means "a rest is owed" to undo,
  `told()` and `_after_turn()`, and the DM's encounter owes none (`pending` is cleared, `current.spawned` is set).
- **Two writers on one chronicle.** The DM app and the players' world screen are two processes appending through
  `chronicle.lock`; each `poll()` picks up the other's entries (`Chronicle.refresh()`) and a lost race is checked
  again. The DM app never opens a fight: a fight in progress is a separate `Session` with its own log, and a second
  writer there would need a second lock design. That is why the party commands (`dm.PARTY_OPS`) are refused while
  `current` is set: the fight screen holds the party's statuses until its `place_result`, which would overwrite them.
- **The heartbeat is advisory.** `chronicle.dm` is rewritten every `dm.BEAT` seconds and stale after `dm.STALE`, like
  the lock; a players' screen that ignores it (an old version) breaks nothing: only the fog lock (`D`) is lost.
- **Undo by author** (`dm.undo_refusal()` before the common refusals): the player's undo stops at any DM entry, so a
  player can never take back the DM's gift by undoing their own move behind it; the DM's undo stops at the player's.
  Undo is still "drop the last entry and replay".
- **Hidden entries** are left out by the readers, never by the fold: `told()` returns nothing for them (so
  `narration()` and the fight screen's words skip them) and the world screen's `log_text()` lists them only in the
  DM view. A DM entry's own `arc`/`go` would read as an arc step's result to `arcs.told()`: `dm.arc_view()` hides them.
- **A DM's stall is `held`, not `stalled`**: the load check resumes a `stalled` arc as soon as it is whole again, and
  must never resume the DM's (`arcs.pending()` reads both).
- **An NPC's home and attitude** are world facts, so the DM's change lives in the chronicle's `npcs` and is laid over
  the world where a visit is set up (`npcs.overlaid()`: `open_place()`, `npcs_here()`, the restock).
- **The danger overlay's worker** gets the jobs, the sheets and the statuses up front (`dm.danger_jobs()`,
  `dm.party_of()`), never the chronicle, which the app's thread keeps changing; its results are keyed by the
  chronicle's `seq`, the world file's time and the party's map, and a newer worker's generation drops an older one's
  posts. Tests inject a rater (`WorldScreen(rater=...)`) and an editor launcher (`WorldScreen(launcher=...)`).
- **Editing during play** reads the world again on the world file's time (`Chronicle.world_stamp()`,
  `Chronicle.reload_world()`), whether the editor was opened from the DM view (a tab of its own) or by hand: the same
  check covers an edit made anywhere.

## Save games

Code: `src/fights/engine/saves.py` (no screen), `Chronicle.autosave_after()` and `Chronicle.from_disk()` in
`src/fights/engine/world.py`, the keys and the Load screen in `src/fights/present/saves.py` (`SaveKeys`,
`NameSave`, `LoadSaves`), `WorldFlow` / `load_save()` in `src/fights/present/world/loop.py`; behaviour in the
`save-games` spec.

- **Whole copies, not log offsets.** A place's fight folder changes in place (its log grows, its state is rewritten),
  so an offset into `chronicle.commands` can't bring a fight back at its turn; and a copy carries whatever a later
  change adds to the folder without this module knowing. `skipped()` is the one list of what a save leaves out:
  `saves/` itself, the lock, the DM's heartbeat (`chronicle.dm`: who is at the table, not the story) and temporary
  files.
- **The load's order of operations**, all under the chronicle's lock: stage the save (`saves/load.tmp`), write the
  current chronicle as the backup, clear the chronicle's own files, copy the staged ones in, drop the stage. Staging
  first is what makes loading the backup a swap (the backup slot is overwritten before it is read). The caller then
  reopens the chronicle with `Chronicle.load()`, which trusts the copied state file; a fight screen never loads
  itself: it ends with `(LOAD, id)` and `play()` loads once no app holds the fight folder.
- **The autosave sits in `write()`**, after the state is saved: every new entry passes there and nothing else does
  (undo, replay and refresh don't), which is the "never on load, undo or replay" rule for free. `reconcile` entries
  are left out (the load check, and the tests' and the DM's fixes, aren't commands). A command whose encounter is
  still to be fought waits: its `current` keeps `clock_before` (set by `_apply_turn()`), and the `place_result` that
  settles it compares the clock with that, so a sleep's ambush autosaves the morning after the fight.
- **A rewound log** (shorter, other entries, another header) is reopened from the files (`from_disk()`), not replayed:
  after a load the state file is the save's. `rewound` tells the world screen; a backup newer than the screen's last
  poll (`backup_after()`) tells it the rewind was a load, not an undo.
- **The DM rule**: one writer decides the timeline. The players' screens refuse to load while the heartbeat is fresh
  (`load_refusal()`), and the DM app refuses while the party is in a place (its fight folder is in use by the players'
  fight screen, which doesn't poll the chronicle).

## Tests

`tests/test_peace.py` (no screen), `tests/test_peace_screens.py`, `tests/test_editor_peace.py`, the shared tavern in
`tests/tavern.py` (its people: `npc_world()`); `tests/test_npcs.py` (no screen), `tests/test_npcs_screens.py`,
`tests/test_editor_npcs.py`; `tests/test_trade.py` (no screen), `tests/test_trade_screens.py`, `tests/test_editor_trade.py`; `tests/test_campaigns.py` (no screen), `tests/test_campaign_screens.py`, `tests/test_editor_campaigns.py`;
`tests/test_worlds.py` (no screen), `tests/test_world_screens.py`, `tests/test_editor_worlds.py`;
`tests/test_roads.py` (no screen, a coast world written into tmp_path), `tests/test_road_screens.py`,
`tests/test_editor_roads.py` (the road form, the map picker, the drags);
`tests/test_roam.py` (no screen, a county written into tmp_path), `tests/test_roam_screens.py`,
`tests/test_editor_roam.py`;
`tests/test_arcs.py` (no screen, the town of `tests/arcs_world.py`), `tests/test_arcs_screens.py`,
`tests/test_editor_arcs.py`;
`tests/test_dm.py` (no screen, `fights-world` too), `tests/test_dm_screens.py` (a second Chronicle on the same folder
is the other terminal: never a second app), `tests/test_editor_dm.py`;
`tests/test_night.py` (no screen), `tests/test_night_screens.py`, `tests/test_editor_night.py`;
`tests/test_saves.py` (no screen, test_rest's Ashford), `tests/test_saves_screens.py`;
`tests/test_objectives.py`, `tests/test_scenarios.py` (the lint, and every shipped scenario legal), `tests/test_tournaments.py`
(no screen), `tests/test_points_tournaments.py`, `tests/test_tournament_screens.py`, `tests/test_points_screens.py`, `tests/test_editor_tournaments.py`, `tests/test_moved_links.py`.
