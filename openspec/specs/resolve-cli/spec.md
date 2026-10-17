# resolve-cli Specification

## Purpose

`resolve.py` is a command-line tool that resolves one action at a time between characters stored as JSON
sheets, updates their `current_status` in place and prints the outcome as JSON. It also lists what a character
can do, sets distances, rolls initiative, skips turns, resets sheets and manages the objects on the ground and
spawned creatures. It never decides when a fight ends.
## Requirements
### Requirement: Act

The `act ATTACKER ACTION [DEFENDER]` command SHALL resolve one action of the attacker (their own or a common
one) as their whole turn, run the cleanup (bury the dead, release holds of those who can't act), save every
sheet given and the ground pool, and print the outcome record. `--env` SHALL give comma-separated scene tags,
`--with FILE` (repeatable) SHALL add more characters to the scene, `--seed N` SHALL make the rolls repeatable and
`--dry-run` SHALL print the outcome without saving anything.

#### Scenario: A dry run changes nothing

- **WHEN** `act a.json jab b.json --seed 3 --dry-run` is run
- **THEN** the outcome is printed and neither sheet nor the pool file changes

#### Scenario: Unknown action

- **WHEN** the action id is not in the attacker's pool
- **THEN** it exits with a message listing the known ids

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
`target_pins_someone` action on a target in reach of someone not given, an actor compelled to go after someone
not given, or a `--compel-target` not in the scene. After an action it SHALL warn in the flags when someone who
can't act is still in reach of characters whose sheets weren't passed.

#### Scenario: Pulling a holder off

- **WHEN** `act a.json pull_off c.json` is run while C pins B and B's sheet isn't passed
- **THEN** the command exits 1 asking for B's sheet with `--with`

### Requirement: Compulsion target

The system SHALL require `--compel-target NAME` for a compulsion that lets the compeller choose the target, and
that character's sheet in the scene; without it the action is refused.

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
nearest free cell at distance 1 for striking and clinch or 3 for apart) and save them. `place FILE X,Y [--with
FILES]` SHALL put a fighter on a free cell, update the distances with the other sheets passed and save them all.
`initiative FILES... [--seed N]` SHALL roll d10 + initiative for each (initiative falls back to (2×AGI + WIT) / 3,
rounded down) and print the order, highest first, ties broken by initiative then at random. `status FILES...` SHALL
print each character's state, position and `died_at` (where a dead character fell, `null` otherwise) included.

#### Scenario: Range is symmetric

- **WHEN** `range a.json b.json clinch` is run
- **THEN** both sheets record clinch with the other and stand on adjacent cells

#### Scenario: Placing on a wall

- **WHEN** `place a.json 0,0` is run on the default arena
- **THEN** it exits 1 with "cell 0,0 blocks (the wall)" and writes nothing

#### Scenario: Status of the dead

- **WHEN** `status b.json` is run for B, who died at 4,4
- **THEN** B's entry has `"dead": true`, `"position": null` and `"died_at": [4, 4]`

### Requirement: Skipping a turn

The `upkeep FILE` command SHALL play the turn of a character who can't act (down, unconscious, or compelled with
nothing they can comply with): no action, but bleeding, condition timers, a hold's effects and a compulsion's
resist check still run; it saves the sheet and prints the outcome.

#### Scenario: Bleeding while down

- **WHEN** upkeep runs for a downed fighter who is bleeding
- **THEN** they lose HP and the timer ticks

### Requirement: Reset

`reset FILES...` SHALL copy each sheet's `starting_status` into its `current_status` (so `position` and `died_at` are
gone), save it and empty the ground pool.

#### Scenario: Fresh again

- **WHEN** a downed sheet is reset
- **THEN** its current status equals its starting status and the pool is empty

#### Scenario: The dead are reset

- **WHEN** `reset b.json` is run for B, who died at 4,4
- **THEN** B's current status has no `died_at` and no `position`

### Requirement: Ground pool and common objects

`pool` SHALL list the objects on the ground, `objects` the common object templates, and `spawn NAME [-n N]` SHALL
add N independent copies of a common object to the pool and save it.

#### Scenario: Two bats

- **WHEN** `spawn "baseball bat" -n 2` is run
- **THEN** two baseball bats are on the ground

### Requirement: Creatures

`creatures` SHALL list the common creature templates (id, name, type, description, stats, action ids), and
`spawn-creature ID --out DIR [-n N] [--with FILE ...]` SHALL write N new instance sheets with names unique
against the sheets given and those already in DIR.

#### Scenario: Two wolves

- **WHEN** `spawn-creature wolf --out den -n 2` is run in an empty folder
- **THEN** sheets for "Wolf" and "Wolf 2" are written

### Requirement: Data locations

The system SHALL take the data locations from the global options given before the subcommand, instead of the
defaults next to `resolve.py`: `--common`, `--common-objects`, `--common-creatures` (a folder or a single file)
and `--pool` (the ground pool file).

#### Scenario: Another action pool

- **WHEN** `--common mypool.json act ...` is run
- **THEN** the common actions come from `mypool.json`

### Requirement: Safe saves

The system SHALL save sheets atomically (write a temporary file, then replace) and SHALL save every sheet passed
to `act`, including the `--with` ones.

#### Scenario: Interrupted save

- **WHEN** writing a sheet fails midway
- **THEN** the previous file is left intact

### Requirement: Fleeing is only reported

A successful `flee` SHALL be reported (`fled` true, the `<name>:fled` flag, the character apart from everyone),
but the CLI SHALL NOT remove anyone from a fight: that is up to the caller.

#### Scenario: Fled

- **WHEN** B flees successfully
- **THEN** the outcome has `fled` true and B's sheet is saved apart from everyone

### Requirement: Maps and moves on the command line

The global `--map PATH` SHALL choose the map (default `maps/arena.json`). `act` SHALL take `--to X,Y` (the move before
the action, or the destination of a dash or disengage) and `--away X,Y` (where a slipping-away action ends). When
any sheet in the scene isn't placed, `act` and `options` SHALL exit 1 with `{"error": "not placed", "names": [...]}`
and write nothing. `options` SHALL list the cells the actor can reach and judge actions from the actor's current
cell.

#### Scenario: Move and act

- **WHEN** `act a.json jab b.json --to 4,5` is run and 4,5 is reachable and next to B
- **THEN** A's position is saved as 4,5 and the jab is resolved

#### Scenario: Unplaced

- **WHEN** `act a.json jab b.json` is run and B has no position
- **THEN** it exits 1 with "not placed" naming B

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

- **WHEN** `--map maps/warehouse.json status marco.json dario.json lucia.json --prose` is run with Marco on 24,1,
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
