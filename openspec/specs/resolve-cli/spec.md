# resolve-cli Specification

## Purpose

`resolve.py` is a command-line tool that resolves one action at a time between characters stored as JSON
sheets, keeps their status in a fight's state (`--fight`, default `<saves>/cli/`, in the saves root) and prints the outcome as JSON. It also lists what a character
can do, sets distances, rolls initiative, skips turns, resets sheets and manages the objects on the ground and
spawned creatures. It never decides when a fight ends.
## Requirements
### Requirement: Act

The `act ATTACKER ACTION [DEFENDER]` command SHALL resolve one action of the attacker (their own or a common
one) as their whole turn, run the cleanup (bury the dead, release holds of those who can't act), apply the result to
the fight (`--fight`): one `act` entry in its `fight.commands` and its `fight.state` rewritten (every sheet given and
the ground), and print the outcome record. It SHALL never write
a sheet file. `--env` SHALL give comma-separated scene tags, `--with FILE` (repeatable) SHALL add more characters to
the scene, `--seed N` SHALL make the rolls repeatable and `--dry-run` SHALL print the outcome without saving or logging
anything.

#### Scenario: A dry run changes nothing

- **WHEN** `act a.json jab b.json --seed 3 --dry-run` is run
- **THEN** the outcome is printed and neither the sheets nor the fight's `fight.state` and `fight.commands` change

#### Scenario: Unknown action

- **WHEN** the action id is not in the attacker's pool
- **THEN** it exits with a message listing the known ids

#### Scenario: The sheets stay as committed

- **WHEN** `act a.json jab b.json --seed 3` is run and the jab hits
- **THEN** `a.json` and `b.json` are unchanged, `<saves>/cli/fight.state` records B's lower hp and
  `<saves>/cli/fight.commands` ends with the jab's entry

### Requirement: Blocked actions write nothing

The system SHALL refuse an action that isn't legal now (range, stamina, conditions, requirements, scene tags,
compulsions), print `{"error": "action not allowed", "reason": ..., "action": ...}`, exit with 1 and leave every
file untouched. `--force` SHALL skip the legality check and add a `forced: <reason>` flag to the outcome.

#### Scenario: Out of range

- **WHEN** A tries `jab` on B while they are apart
- **THEN** the command exits 1 with the reason and no sheet changes

### Requirement: More sheets needed

The system SHALL refuse with `{"error": "more sheets needed", ...}` and exit 1, writing nothing, when the action
would touch someone whose sheet wasn't passed: getting up against clinchers not given, an interrupt or
`target_pins_someone` action on a target whose grapples join someone not given, an actor compelled to go after
someone not given, or a `--compel-target` not in the scene. Grapples SHALL live in the fight's state, so a cleanup
SHALL end them for a fighter who can't act whether or not the other sheets were passed, with no warning.

#### Scenario: Pulling a holder off

- **WHEN** `act a.json pull_off c.json` is run while C pins B and B's sheet isn't passed
- **THEN** the command exits 1 asking for B's sheet with `--with`

#### Scenario: A holder knocked out alone

- **WHEN** `act a.json haymaker c.json` puts C down while C pins B, and B's sheet isn't passed
- **THEN** the fight's state no longer has C's pin on B, and the flags carry no "pass their sheet" warning

### Requirement: Compulsion target

The system SHALL require `--compel-target NAME` (a name or an id) for a compulsion that lets the compeller choose the
target, and that character's sheet in the scene; without it the action is refused.

#### Scenario: Missing compel target

- **WHEN** an action with compel target "choose" is run without `--compel-target`
- **THEN** the command exits 1 with the reason that it needs `--compel-target NAME`

### Requirement: Objects for pick-ups

`--object` SHALL take either a name, which picks the first object of that name (any case) from the ground pool,
or JSON for a new scene object, which is validated first.

#### Scenario: Not on the ground

- **WHEN** `--object stone` is given and no stone is in the pool
- **THEN** it exits with a message listing what is on the ground

#### Scenario: Bad object JSON

- **WHEN** `--object '{"name": "rock", "damage": "1d7"}'` is given
- **THEN** it exits with `--object: damage must look like 1d8 ...`

### Requirement: Options

The `options ATTACKER [DEFENDER]` command SHALL print the actor's state, every action they can use now (id, name,
category, cost, source, description) and, for every other action, why not, using `--env` and `--with` like `act`.

#### Scenario: Reasons listed

- **WHEN** options are listed for a fighter apart from their opponent
- **THEN** `jab` is under `blocked` with a range reason

### Requirement: Distance, initiative and status

`range A B apart|striking|clinch` SHALL place the two fighters to match (unplaced ones on the map, the second at the
nearest free cell at distance 1 for striking and clinch or 3 for apart, avoiding every placed fighter of the fight),
add the clinch relation for clinch or end every grapple between the two otherwise, and save the fight's state. `place
FILE X,Y [--with FILES]` SHALL put a fighter on a free cell and save the fight's state (grapples the move breaks end).
`initiative FILES... [--seed N]` SHALL roll d10 + initiative for each (initiative falls back to (2×AGI + WIT) / 3,
rounded down) and print the order, highest first, ties broken by initiative then at random. `status FILES...` SHALL
print each character's state as the fight's state has it (fresh for a fighter it doesn't record), position and
`died_at` (where a dead character fell, `null` otherwise) included, with `range` (the fighters within reach, derived),
`pinned_by` and `hold` (`{by, progress, locked}` or null) read from the grapples, and the fight's folder as `fight`.

#### Scenario: Range is one relation

- **WHEN** `range a.json b.json clinch` is run
- **THEN** the fight's state holds one clinch between A and B, and they stand on adjacent cells

#### Scenario: Placing on a wall

- **WHEN** `place a.json 0,0` is run on the default arena
- **THEN** it exits 1 with "cell 0,0 blocks (the wall)" and writes nothing

#### Scenario: Status of the dead

- **WHEN** `status b.json` is run for B, who died at 4,4
- **THEN** B's entry has `"dead": true`, `"position": null` and `"died_at": [4, 4]`

#### Scenario: Status of a newcomer

- **WHEN** `status c.json` is run for C, whom the fight's state doesn't record
- **THEN** C's entry is their starting status with `"position": null`

#### Scenario: Status of the pinned

- **WHEN** A pins B and `status b.json` is run
- **THEN** B's entry has `"pinned_by"` naming A, `"range"` with A as clinch, and `pinned` among its conditions

### Requirement: Skipping a turn

The `upkeep FILE` command SHALL play the turn of a character who can't act (down, unconscious, or compelled with
nothing they can comply with): no action, but bleeding, condition timers, a hold's effects and a compulsion's
resist check still run; it saves their status in the fight's state (`fight.state`, no sheet written) and prints the
outcome.

#### Scenario: Bleeding while down

- **WHEN** upkeep runs for a downed fighter who is bleeding
- **THEN** they lose HP and the timer ticks

### Requirement: Reset

`reset FILES...` SHALL make each named fighter fresh again in the fight's state (their starting status, with no
`position` and no `died_at`) and empty the ground, as one `reset` entry in the fight's log, writing no sheet.

#### Scenario: Fresh again

- **WHEN** a downed fighter is reset
- **THEN** their status equals their starting status and the ground is empty

#### Scenario: The dead are reset

- **WHEN** `reset b.json` is run for B, who died at 4,4
- **THEN** B's status has no `died_at` and no `position`

### Requirement: Ground pool and common objects

`pool` SHALL list the objects on the ground of the fight (`--fight`), `objects` the common object templates, and
`spawn NAME [-n N]` SHALL add N independent copies of a common object to the ground and save the fight's state.

#### Scenario: Two bats

- **WHEN** `spawn "baseball bat" -n 2` is run
- **THEN** two baseball bats are on the ground

### Requirement: Creatures

`creatures` SHALL list the common creature templates (id, name, type, description, stats, action ids), and
`spawn-creature ID --out DIR [-n N] [--with FILE ...]` SHALL write N new instance sheets with names unique
against the sheets given and those already in DIR.

#### Scenario: Two wolves

- **WHEN** `spawn-creature wolf --out den -n 2` is run in an empty folder
- **THEN** sheets for "Wolf 1" and "Wolf 2" are written

### Requirement: Data locations

The system SHALL take the data locations from the global options given before the subcommand, instead of the
defaults under `data/`: `--common`, `--common-objects`, `--common-creatures` (a folder or a single file)
and `--fight` (the folder of the fight whose state is read and written, default `<saves>/cli/`, in the saves root, created on the first
save).

#### Scenario: Another action pool

- **WHEN** `--common mypool.json act ...` is run
- **THEN** the common actions come from `mypool.json`

#### Scenario: Another fight

- **WHEN** `--fight <saves>/bar act a.json jab b.json` is run
- **THEN** the statuses are read from and saved in `<saves>/bar/fight.state`, and `<saves>/cli/` is untouched

### Requirement: Safe saves

The system SHALL save the fight's state atomically (write a temporary file, then replace), with the status of every
sheet passed to `act`, including the `--with` ones, after appending the change's entry to `fight.commands`; a fight
whose state is behind its log SHALL catch up when it is next opened.

#### Scenario: Interrupted save

- **WHEN** writing the fight's state fails midway
- **THEN** the previous file is left intact

### Requirement: Fleeing is only reported

A successful `flee` SHALL be reported (`fled` true, the `<name>:fled` flag, the character apart from everyone),
but the CLI SHALL NOT remove anyone from a fight: that is up to the caller.

#### Scenario: Fled

- **WHEN** B flees successfully
- **THEN** the outcome has `fled` true and B's sheet is saved apart from everyone

### Requirement: Maps and moves on the command line

The global `--map PATH` SHALL choose the map (default `data/maps/arena.json`). `act` SHALL take `--to X,Y` (the move before
the action, or the destination of a dash or disengage), `--then X,Y` (the move after the action) and `--away X,Y`
(where a slipping-away action ends). A `--then` the action refuses SHALL be a blocked action (exit 1, nothing
written); one dropped after the roll SHALL leave the actor where the action left them, saved there, the outcome
reporting `then_blocked`. When any sheet in the scene isn't placed, `act` and `options` SHALL exit 1 with
`{"error": "not placed", "names": [...]}` and write nothing. `options` SHALL list the cells the actor can reach and
judge actions from the actor's current cell.

#### Scenario: Move and act

- **WHEN** `act a.json jab b.json --to 4,5` is run and 4,5 is reachable and next to B
- **THEN** A's position is saved as 4,5 and the jab is resolved

#### Scenario: Unplaced

- **WHEN** `act a.json jab b.json` is run and B has no position
- **THEN** it exits 1 with "not placed" naming B

#### Scenario: Act, then move

- **WHEN** `act aida_grassi.json jab zoie_ross.json --then 4,1` is run with Aida Grassi on 3,2 and Zoie Ross on 4,2
- **THEN** the jab is resolved, Aida Grassi's position is saved as 4,1 and the outcome has `moved_after` from 3,2 to
  4,1

#### Scenario: A dash refuses a second move

- **WHEN** `act aida_grassi.json close_in zoie_ross.json --then 3,5` is run
- **THEN** it exits 1 with `{"error": "action not allowed", "reason": "close_in carries the whole move: no move after
  it", ...}` and the fight's state is unchanged

#### Scenario: Dropped after the roll

- **WHEN** `act aida_grassi.json shove zoie_ross.json --then 4,4 --seed N` is run with Aida Grassi on 3,4, Zoie Ross on
  4,4, and the shove misses
- **THEN** Aida Grassi's position is saved as 3,4 and the outcome's `then_blocked` is "can't reach 4,4 after the
  action: taken by Zoie Ross"

### Requirement: Cells for objects and landings

`spawn NAME [-n N] --at X,Y` SHALL put the new objects on that cell (default: the free cell nearest the map's centre),
`objects` and `status` SHALL list ground objects with their cells, `act ... --object JSON` SHALL accept `at` (default:
the actor's cell after the move), and `act ... --land X,Y` SHALL choose where a thrown defender lands.

#### Scenario: Spawn by the bar

- **WHEN** `spawn "beer bottle" --at 2,1` is run
- **THEN** the pool has a beer bottle at 2,1

### Requirement: Positions in prose

`status FILES... --prose` SHALL print the positions line (`positions_prose()`: where everyone is, in words, grouped
by place beyond 6 fighters) of every living placed fighter instead of the JSON state; with `--actor NAME` it SHALL
list only the fighters within `R.THROW_RANGE` cells of that fighter. A name not among the files SHALL exit 1 with
`{"error": "unknown actor", "name": NAME}`. It SHALL write nothing.

#### Scenario: Prose status

- **WHEN** `--map data/maps/warehouse.json status marco.json dario.json lucia.json --prose` is run with Marco on 24,1,
  Dario on 25,1 and Lucia on 17,12
- **THEN** it prints "Marco is by the loading door, close to Dario; Dario is by the loading door, close to Marco;
  Lucia is near a pillar." and nothing with a digit

#### Scenario: Around one fighter

- **WHEN** the same command is run with `--actor Marco`
- **THEN** Lucia is left out

#### Scenario: Unknown actor

- **WHEN** `status a.json b.json --prose --actor Nobody` is run
- **THEN** it exits 1 with `{"error": "unknown actor", "name": "Nobody"}`

### Requirement: Commands leave the dead off the map

`act` and `options` SHALL NOT count a dead sheet in the scene as unplaced, and `place` and `range` SHALL refuse a dead
fighter: exit 1 with `{"error": "can't place", "reason": "<name> is dead"}` (`range`: its own error with the same
reason) and write nothing.

#### Scenario: Acting next to a body

- **WHEN** `act a.json jab b.json --with dario.json` is run, A and B are placed and Dario is dead with no position
- **THEN** it is not refused as "not placed" and the jab is resolved

#### Scenario: Placing a corpse from the command line

- **WHEN** `place dario.json 3,4` is run and Dario is dead
- **THEN** it exits 1 with reason "Dario is dead" and dario.json is unchanged

### Requirement: Running the command lines as modules

The engine's command lines SHALL be installed as the project's entry points `fights-resolve`, `fights-rating` and
`fights-balance` (`uv run fights-resolve ...`), with the same subcommands and options as before, and SHALL also run as
modules of the package (`uv run python -m fights.engine.resolve`, `fights.engine.rating`, `fights.engine.balance`).
The apps SHALL be the entry points `fight` and `editor` (`uv run fight`, `uv run editor`), and SHALL also run as
`uv run python -m fights.fight` and `uv run python -m fights.editor`.

#### Scenario: Status from the entry point

- **WHEN** `uv run fights-resolve status data/fighters/aida_grassi.json data/fighters/zoie_ross.json` runs from the
  project folder
- **THEN** it prints both fighters' statuses from the fight in `<saves>/cli/`

#### Scenario: The same as a module

- **WHEN** `uv run python -m fights.engine.resolve status data/fighters/aida_grassi.json data/fighters/zoie_ross.json`
  runs
- **THEN** it prints the same as the entry point

#### Scenario: The old paths are gone

- **WHEN** `uv run python -m engine.resolve status ...` or `uv run python fight.py` runs after the move
- **THEN** it fails, because there is no `engine` package and no `fight.py` at the project folder's root

### Requirement: Code and data layout

All Python source code SHALL live in the package `fights` under `src/` (`src/fights/`), and the tests in `tests/`:
- the engine modules (`resolve`, `ai`, `rating`, `balance`, `schema`, `vocab`, `tilesets`, `objectives`, `paths`) in
  `fights.engine`, which SHALL import no Textual code;
- the screens' presenters, the map's drawing and state and the editor's model in `fights.present`;
- the web host, the server, the replay viewer and the committed client bundle in `fights.web`;
- the two programs' entry points as `fights.fight` and `fights.editor`;
- no `fights.ui` package.

No Python module of the program SHALL remain at the project folder's root. The data SHALL stay at the project folder's
root, and every default data location SHALL be under `data/`:
- `data/common/actions/`, `data/common/objects/`, `data/common/creatures/`;
- `data/fighters/`, `data/maps/`, `data/scenarios/`, `data/tiles/`;
- fight folders and logs in `data/logs/`.

All of them SHALL be derived from one module (`src/fights/engine/paths.py`), whose project root is the folder holding
`pyproject.toml` and `data/`, found from the package's location in the editable install that `uv sync` makes.

#### Scenario: The engine without Textual

- **WHEN** every `fights.engine` module is imported in a fresh interpreter
- **THEN** `textual` is not among the loaded modules, and isn't installed

#### Scenario: Defaults under data

- **WHEN** no location option is given
- **THEN** `R.COMMON_PATH` is `data/common/actions`, `R.MAPS_PATH` is `data/maps`, `R.SCENARIOS_PATH` is
  `data/scenarios` and `R.CLI_FIGHT` is `data/logs/cli`, all under the project folder (not under `src/`)

#### Scenario: Nothing left at the root

- **WHEN** the project folder's root is listed
- **THEN** it holds no `.py` file, and `src/fights/` holds `fight.py`, `editor.py`, `engine/`, `present/` and `web/`
  and no `ui/`

### Requirement: Sheets and maps by name
`fights-resolve`, `fights-rating` and `fights-balance` SHALL accept a fighter's display name wherever they accept a sheet file, and `--map` SHALL accept a map's display name, as in "Finding an item by name" (data-file-names). With no map given, the default map SHALL be the map of the maps folder named "Arena", or `arena.json` there when no map has that name.

#### Scenario: Default map by name
- **WHEN** the arena's file is `data/maps/<uuid4>.json` and `fights-resolve range "Aida Grassi" "Zoya Mitchell" striking` runs without `--map`
- **THEN** the fighters are placed on the arena

#### Scenario: Map by name
- **WHEN** `fights-resolve place "Aida Grassi" 3,4 --map "the bar"` runs
- **THEN** it uses the map whose `name` is "The Bar"

### Requirement: Printed fighters by id

Every JSON the command line prints SHALL refer to fighters by id (fight-state, Fighter ids) and SHALL carry a
top-level `names` object mapping each of those ids to the fighter's name: the outcome of `act` and `skip`, `options`'
`actor` and `defender`, `range`'s `between` and `positions`, `initiative`'s `order`, `status`'s entries (keyed by id,
with ids inside each status) and `spawn-creature`'s list (each entry with `id`, `name` and `path`). Command-line
arguments SHALL still name sheets by path, stem or name, and `--compel-target` and `status --actor` SHALL match a
fighter of the scene by name or id, ignoring case.

#### Scenario: Range by id

- **WHEN** `range "Aida Grassi" "Zoie Ross" clinch` is run with the fixtures' sheets
- **THEN** the output's `positions` has the keys `aida_grassi` and `zoie_ross`, and `names` maps them to "Aida Grassi"
  and "Zoie Ross"

#### Scenario: A compel target by name

- **WHEN** an action with compel target "choose" is run with `--compel-target "zoie ross"`
- **THEN** the compulsion's `target` is `zoie_ross`

### Requirement: Undo

The `undo` command SHALL take the last change of the fight (`--fight`) back through its session (the last entry of
`fight.commands` removed, `fight.state` rewritten as it was before it) and print `{"undone": <the entry>}`; with
nothing to undo it SHALL print `{"error": "nothing to undo"}`, exit 1 and write nothing. It SHALL write no sheet.

#### Scenario: A jab taken back

- **WHEN** `act a.json jab b.json --seed 3` hits B for 3 and `undo` is run
- **THEN** `status b.json` shows B's hp as before the jab and the printed entry is the jab's `act`

#### Scenario: A fresh fight

- **WHEN** `undo` is run with `--fight <saves>/new` on a folder with no log
- **THEN** it prints `{"error": "nothing to undo"}`, exits 1 and creates no file

### Requirement: The outcome JSON carries the events

`act` and `upkeep` SHALL print the outcome as `narration.record()` builds it: every key printed before typed events
(`summary`, `beat`, `flags`, `result`, the rolls and their parts, `damage`, the conditions, the states, `moved`,
`moved_after`, `fell`, the checks, ...) with the same names, shapes and values, plus `events` (the turn's events in
order, each a JSON object with its `type`, fighters by id) and `names` (each id in the record to its display name).
`--force`'s `forced: <reason>` and the warning about holders whose sheets weren't passed SHALL be `Note` events,
shown in `flags` as before.

#### Scenario: A seeded jab

- **WHEN** `act "Aida Grassi" jab "Zoie Ross" --seed 3` is run and the jab hits
- **THEN** the JSON has the same `summary`, `beat`, `flags`, `damage` and `target_state` as before this change, and
  `events` with an `{"type": "Attacked", ...}` object whose `result` is "hit"

#### Scenario: Forced

- **WHEN** `act a.json jab b.json --force` is run while they are apart
- **THEN** `flags` ends with "forced: wrong range (apart; needs striking/clinch)" and `events` ends with
  `{"type": "Note", "kind": "forced", "text": "forced: wrong range (apart; needs striking/clinch)"}`

#### Scenario: A skipped turn

- **WHEN** `upkeep` runs for a downed fighter who is bleeding
- **THEN** the JSON has `skipped` true, the bleeding flag as before, and `events` starting with
  `{"type": "Skipped", "why": "is down", ...}`

### Requirement: Pack items

`act` SHALL take `--item N` (an index into the actor's pack) or `--item NAME` (the first pack item of that name, any
case) for an action that takes a pack item, and `status` SHALL list each fighter's pack with its load against
capacity.

#### Scenario: Drawing by name

- **WHEN** `uv run fights-resolve act A draw --item "kitchen knife"` is run and A's pack is a bandage and a kitchen knife
- **THEN** the outcome's JSON has A holding the kitchen knife, and `status` lists A's pack

#### Scenario: Not in the pack

- **WHEN** `--item rope` is given and A's pack has no rope
- **THEN** it exits with a message listing what is in A's pack

### Requirement: Aiming from the command line

`act` SHALL take `--aim X,Y` (`X,Y,LEVEL` above the ground level) for an area action that is aimed, refuse it for an
`around` and for an action that isn't an area action, and print each caught fighter's result in the outcome's JSON.

#### Scenario: A lob from the command line

- **WHEN** `uv run fights-resolve act A lob_firebomb --aim 5,5` is run with B on 5,5 and A holding a molotov
- **THEN** the outcome's JSON lists B among the caught with its result

#### Scenario: Aim without an area

- **WHEN** `--aim 5,5` is given with `jab`
- **THEN** it exits with a message that `jab` takes no aim

