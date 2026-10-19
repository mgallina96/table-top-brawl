## ADDED Requirements

### Requirement: Running the command lines as modules

The engine's command lines SHALL run as modules of the `engine` package from the project folder: `uv run python -m
engine.resolve`, `uv run python -m engine.rating` and `uv run python -m engine.balance`, with the same subcommands and
options as before. The apps SHALL stay at the project folder's root (`uv run python fight.py`, `uv run python
editor.py`).

#### Scenario: Status from the module

- **WHEN** `uv run python -m engine.resolve status data/fighters/aida_grassi.json data/fighters/zoie_ross.json` runs
- **THEN** it prints both fighters' statuses from the fight in `data/logs/cli/`

#### Scenario: The old script path is gone

- **WHEN** `uv run python resolve.py status ...` runs after the move
- **THEN** it fails because there is no `resolve.py` at the root

### Requirement: Code and data layout

The engine modules (`resolve`, `ai`, `rating`, `balance`, `schema`, `vocab`, `tilesets`, `objectives`) SHALL live in
the package `engine/`, which SHALL import no Textual code; the fight screen's map (`mapview`) SHALL live in the
package `ui/`. Every default data location SHALL be under `data/`: `data/common/actions/`, `data/common/objects/`,
`data/common/creatures/`, `data/fighters/`, `data/maps/`, `data/scenarios/`, `data/tiles/`, and fight folders and logs
in `data/logs/`, all derived from one module (`engine/paths.py`).

#### Scenario: The engine without Textual

- **WHEN** every `engine` module is imported in a fresh interpreter
- **THEN** `textual` is not among the loaded modules

#### Scenario: Defaults under data

- **WHEN** no location option is given
- **THEN** `R.COMMON_PATH` is `data/common/actions`, `R.MAPS_PATH` is `data/maps`, `R.SCENARIOS_PATH` is
  `data/scenarios` and `R.CLI_FIGHT` is `data/logs/cli`, all under the project folder

## MODIFIED Requirements

### Requirement: Act

The `act ATTACKER ACTION [DEFENDER]` command SHALL resolve one action of the attacker (their own or a common
one) as their whole turn, run the cleanup (bury the dead, release holds of those who can't act), save the status of
every sheet given and the ground in the fight's state (`--fight`), and print the outcome record. It SHALL never write
a sheet file. `--env` SHALL give comma-separated scene tags, `--with FILE` (repeatable) SHALL add more characters to
the scene, `--seed N` SHALL make the rolls repeatable and `--dry-run` SHALL print the outcome without saving anything.

#### Scenario: A dry run changes nothing

- **WHEN** `act a.json jab b.json --seed 3 --dry-run` is run
- **THEN** the outcome is printed and neither the sheets nor the fight's state change

#### Scenario: Unknown action

- **WHEN** the action id is not in the attacker's pool
- **THEN** it exits with a message listing the known ids

#### Scenario: The sheets stay as committed

- **WHEN** `act a.json jab b.json --seed 3` is run and the jab hits
- **THEN** `a.json` and `b.json` are unchanged and `data/logs/cli/fight.state` records B's lower hp

### Requirement: Data locations

The system SHALL take the data locations from the global options given before the subcommand, instead of the
defaults under `data/`: `--common`, `--common-objects`, `--common-creatures` (a folder or a single file)
and `--fight` (the folder of the fight whose state is read and written, default `data/logs/cli/`, created on the first
save).

#### Scenario: Another action pool

- **WHEN** `--common mypool.json act ...` is run
- **THEN** the common actions come from `mypool.json`

#### Scenario: Another fight

- **WHEN** `--fight data/logs/bar act a.json jab b.json` is run
- **THEN** the statuses are read from and saved in `data/logs/bar/fight.state`, and `data/logs/cli/` is untouched

### Requirement: Maps and moves on the command line

The global `--map PATH` SHALL choose the map (default `data/maps/arena.json`). `act` SHALL take `--to X,Y` (the move before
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
