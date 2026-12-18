## MODIFIED Requirements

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

