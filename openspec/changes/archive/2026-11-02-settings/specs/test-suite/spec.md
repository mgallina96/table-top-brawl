## MODIFIED Requirements

### Requirement: Tests don't depend on the shipped content

The test suite SHALL read its data from `tests/fixtures/data/`, a test-owned copy laid out like one setting's folder
(common actions, objects and creatures, fighters, maps, scenarios, tiles) with no `settings/` folder, so it is the
single implicit setting `default`. Tests of inheritance SHALL use `tests/fixtures/settings/`, a test-owned data root
with a `settings/` folder (`base`, a `child` extending it) and a `settings.json`. `src/fights/engine/paths.py` SHALL
take the data folder from the environment variable `FIGHTS_DATA` when it is set, and `tests/conftest.py` SHALL set it
to the fixtures before `fights` is imported, so every default location and every subprocess the tests start use the
fixtures. No test outside `tests/test_shipped_data.py` SHALL read `data/`, and no test SHALL assert what the shipped
content contains. Changing, adding, renaming or removing files in `data/` SHALL never make a test fail, as long as
they are valid.

#### Scenario: Renaming a scenario

- **WHEN** a scenario is added to or renamed in `data/settings/modern-city/scenarios/`
- **THEN** `uv run pytest` passes

#### Scenario: Changing what a fighter holds

- **WHEN** a sheet in `data/settings/modern-city/fighters/` sets `holding` to null
- **THEN** `uv run pytest` passes, and `tests/test_frozen_ai.py` still matches its snapshots

#### Scenario: The entry points in tests

- **WHEN** a test runs `fights-resolve status fighters/a.json fighters/b.json` as a subprocess
- **THEN** the sheets resolve against `tests/fixtures/data/`

#### Scenario: Without the variable

- **WHEN** `fight` runs outside the tests, with `FIGHTS_DATA` unset
- **THEN** every default location is in the default setting's chain under the project's `data/settings/`, and the
  logs are in `data/logs/`

### Requirement: The shipped data is checked for validity only

`tests/test_shipped_data.py` SHALL check the real `data/` for validity, and nothing about its content:
- the settings tree loads and the setting lint reports no error;
- for every shipped setting, every common action, object and creature, sheet, map, scenario and tileset of its merged
  library loads through the schema, and the lint reports no error for it (warnings allowed);
- the `brawl-character` skill's `references/common_actions/` and `references/common_objects/` match
  `data/settings/base/common/`;
- `balance.scenario()` makes every shipped action legal in some scene;
- for each shipped setting and each of its maps, a few seeded random legal fights between its fighters run until one
  side is left or a round cap, without an exception. Nothing is asserted about the outcome.

#### Scenario: A broken file

- **WHEN** a sheet in `data/settings/modern-city/fighters/` has a stat of 25
- **THEN** `tests/test_shipped_data.py` fails, naming the file and the lint error

#### Scenario: A lint warning

- **WHEN** a shipped action's description is 164 characters long
- **THEN** the shipped-data check passes

#### Scenario: Smoke fights

- **WHEN** a new map is added to `data/settings/modern-city/maps/`
- **THEN** the smoke fights run on it too, and pass if nothing crashes

#### Scenario: A broken setting

- **WHEN** `data/settings/modern-city/setting.json` says `"extends": "bsae"`
- **THEN** `tests/test_shipped_data.py` fails, naming the unknown setting
