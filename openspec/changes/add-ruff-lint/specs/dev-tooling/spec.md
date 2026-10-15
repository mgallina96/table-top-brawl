## ADDED Requirements

### Requirement: Lint rules live in the repository

The project's lint configuration (rule selection, line length, target Python version and per-file ignores) SHALL be
defined in `pyproject.toml`, so the lint result doesn't depend on configuration outside the repository.

#### Scenario: Same result everywhere

- **WHEN** `uv run ruff check .` runs on two machines with the same checkout
- **THEN** both report the same findings

### Requirement: The code passes the linter

`uv run ruff check .` SHALL report no findings on the main branch; a deliberate exception SHALL carry an inline
`noqa` with the rule code and a reason.

#### Scenario: Clean check

- **WHEN** `uv run ruff check .` runs on the main branch
- **THEN** it exits with status 0

#### Scenario: A deliberate open file

- **WHEN** code keeps a file open beyond a `with` block on purpose (the fight log)
- **THEN** the line carries `# noqa: SIM115` and a short reason

### Requirement: Lint fixes don't change behaviour

Changes made to satisfy the linter SHALL leave the test suite passing.

#### Scenario: Suite after the fixes

- **WHEN** the lint fixes are applied
- **THEN** `uv run pytest -n auto` passes as before

### Requirement: Formatting keeps line endings

If the project adopts `ruff format`, the formatter SHALL keep each file's line endings, and the formatting commit
SHALL be listed in `.git-blame-ignore-revs`.

#### Scenario: CRLF file formatted

- **WHEN** `ruff format` runs on a file with CRLF line endings
- **THEN** the file keeps CRLF line endings
