## MODIFIED Requirements

### Requirement: Running the command lines as modules

The engine's command lines SHALL be installed as the project's entry points `fights-resolve`, `fights-rating` and
`fights-balance` (`uv run fights-resolve ...`), with the same subcommands and options as before, and SHALL also run as
modules of the package (`uv run python -m fights.engine.resolve`, `fights.engine.rating`, `fights.engine.balance`).
The apps SHALL be the entry points `fight` and `editor` (`uv run fight`, `uv run editor`), and SHALL also run as
`uv run python -m fights.fight` and `uv run python -m fights.editor`.

#### Scenario: Status from the entry point

- **WHEN** `uv run fights-resolve status data/fighters/aida_grassi.json data/fighters/zoie_ross.json` runs from the
  project folder
- **THEN** it prints both fighters' statuses from the fight in `data/logs/cli/`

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
- the shared Textual code (the map widget `mapview`, the editor's form modules) in `fights.ui`;
- the two apps as `fights.fight` and `fights.editor`.

No Python module of the program SHALL remain at the project folder's root. The data SHALL stay at the project folder's
root, and every default data location SHALL be under `data/`:
- `data/common/actions/`, `data/common/objects/`, `data/common/creatures/`;
- `data/fighters/`, `data/maps/`, `data/scenarios/`, `data/tiles/`;
- fight folders and logs in `data/logs/`.

All of them SHALL be derived from one module (`src/fights/engine/paths.py`), whose project root is the folder holding
`pyproject.toml` and `data/`, found from the package's location in the editable install that `uv sync` makes.

#### Scenario: The engine without Textual

- **WHEN** every `fights.engine` module is imported in a fresh interpreter
- **THEN** `textual` is not among the loaded modules

#### Scenario: Defaults under data

- **WHEN** no location option is given
- **THEN** `R.COMMON_PATH` is `data/common/actions`, `R.MAPS_PATH` is `data/maps`, `R.SCENARIOS_PATH` is
  `data/scenarios` and `R.CLI_FIGHT` is `data/logs/cli`, all under the project folder (not under `src/`)

#### Scenario: Nothing left at the root

- **WHEN** the project folder's root is listed
- **THEN** it holds no `.py` file, and `src/fights/` holds `fight.py`, `editor.py`, `engine/` and `ui/`
