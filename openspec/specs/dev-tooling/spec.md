# dev-tooling Specification

## Purpose
TBD - created by archiving change src-layout-and-lint. Update Purpose after archive.
## Requirements
### Requirement: The package is installed by uv

`pyproject.toml` SHALL declare a build backend for the package `fights` under `src/` and the entry points
(`[project.scripts]`) `fight`, `editor`, `fights-resolve`, `fights-rating` and `fights-balance`, so that `uv sync`
installs the project in editable mode and every entry point runs without setting a path. pytest SHALL import the
package from that install; `pythonpath = ["."]` SHALL be gone.

#### Scenario: A fresh checkout

- **WHEN** `uv sync --locked` runs in a fresh clone and then `uv run fights-rating --level 5 -n 2`
- **THEN** it prints a line for "baseline 5" and exits 0

#### Scenario: Worker processes find the package

- **WHEN** the editor or `fights-rating -j 2` rates a character in worker processes
- **THEN** the workers import `fights.engine.rating` and the rating is the one `-j 1` gives

### Requirement: Ruff passes on the whole code base

`ruff.toml` SHALL pin the project's rules:
- `line-length = 120`, `target-version = "py314"` and `src = ["src", "tests"]`;
- the selected rule set;
- an ignore only for a rule that contradicts a house convention, each with a comment saying which convention.

`uv run ruff format --check .` and `uv run ruff check .` SHALL report nothing. The CI workflow SHALL run both on every
pull request, in a job beside the tests. The commit that reformats the code base SHALL be listed in
`.git-blame-ignore-revs`.

#### Scenario: Clean check

- **WHEN** `uv run ruff check .` runs on main after the change
- **THEN** it prints "All checks passed!" and exits 0

#### Scenario: Clean format

- **WHEN** `uv run ruff format --check .` runs on main after the change
- **THEN** every file is already formatted and it exits 0

#### Scenario: CI refuses a finding

- **WHEN** a pull request adds a function with an unused argument
- **THEN** the lint job fails on `ARG001`

### Requirement: No function above the complexity bound

pyscn's complexity analysis of `src/` SHALL report no function or method with cyclomatic complexity above 19 (pyscn's
high-risk threshold), and no clone group or dead code that pyscn rates with effort easy. Class coupling is bounded
separately (see "Class coupling stays bounded").

#### Scenario: The AI's move generator

- **WHEN** `uv run pyscn analyze --json --select complexity src/` runs after the change
- **THEN** `fights.engine.ai.moves` and `fights.engine.resolve._resolve` (101 and 82 before) and every
  other function report complexity 19 or less

### Requirement: The refactoring changes no behaviour

Moving the code, the ruff fixes and the complexity refactors SHALL change no behaviour:
- the full test suite SHALL pass unchanged, apart from import paths, the layout tests and the commands;
- the AI reference snapshots (`tests/__snapshots__/test_frozen_ai/`) SHALL match without being refrozen;
- the rolls a seeded `Dice` draws SHALL be unchanged, and every scripted test SHALL keep its named rolls;
- ratings for a given seed SHALL be identical;
- shipped data files SHALL be byte for byte what they were.

#### Scenario: The frozen AI

- **WHEN** `uv run pytest tests/test_frozen_ai.py` runs after the change, with its snapshots as they were before
- **THEN** it passes

#### Scenario: Same rating

- **WHEN** `uv run fights-rating data/fighters/zoie_ross.json -n 10` runs before and after the change (ratings are
  deterministic)
- **THEN** it prints the same level and range

### Requirement: Class coupling stays bounded

pyscn's coupling analysis (CBO) of `src/`, with the project's `.pyscn.toml`, SHALL report no class that depends on more
than 20 other classes, and the two app classes `EditorApp` and `FightApp` SHALL depend on at most 15 each. Every class
above 7 (pyscn's default threshold; `.pyscn.toml` sets the bands at 7 and 15) SHALL be listed in `docs/dev/` with the reason it stays there, for example the Textual
widgets it composes. `tests/test_layout.py` SHALL check the bound, and skip when pyscn isn't installed.

#### Scenario: The editor app

- **WHEN** `uv run pyscn analyze --json --select cbo src/` runs after the change
- **THEN** `EditorApp` reports a CBO of 15 or less (37 before), and `FightApp` 15 or less (22 before)

#### Scenario: Every class

- **WHEN** the same analysis runs
- **THEN** no class in `src/` reports a CBO above 20

### Requirement: The split changes no behaviour

Splitting the app classes SHALL change nothing a player, a creator or a test observes:
- the widget ids, CSS, key bindings and layout SHALL stay the same;
- the full test suite SHALL pass with changes only at call sites (where a method now lives), never in what a test
  asserts;
- `docs/manual/screenshots.py` SHALL render every screenshot identical to the committed one.

#### Scenario: Screenshots

- **WHEN** `uv run python docs/manual/screenshots.py` runs after the change
- **THEN** `git diff --exit-code docs/manual/images/` reports no change

#### Scenario: A test's call site

- **WHEN** a test called `app.painter()` before the change
- **THEN** it calls the map area's method (for example `app.maps.painter()`) and asserts the same thing

