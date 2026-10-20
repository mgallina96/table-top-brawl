## MODIFIED Requirements

### Requirement: No function above the complexity bound

pyscn's complexity analysis of `src/` SHALL report no function or method with cyclomatic complexity above 19 (pyscn's
high-risk threshold), and no clone group or dead code that pyscn rates with effort easy. Class coupling is bounded
separately (see "Class coupling stays bounded").

#### Scenario: The AI's move generator

- **WHEN** `uv run pyscn analyze --json --select complexity src/` runs after the change
- **THEN** `fights.engine.ai.moves` and `fights.engine.resolve._resolve` (101 and 82 before) and every
  other function report complexity 19 or less

## ADDED Requirements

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
