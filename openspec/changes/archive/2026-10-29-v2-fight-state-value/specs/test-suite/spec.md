## MODIFIED Requirements

### Requirement: Property-based fight tests are deterministic in CI

The property-based fight tests (hypothesis) SHALL run in the core tier with a small number of examples per test (their
heavier variants carrying `slow`), with no time deadline, and SHALL be deterministic in CI: a `ci` profile
(derandomized, no example database, the reproduction blob printed on failure) selected by `HYPOTHESIS_PROFILE=ci` in
the CI workflow, while local runs use a `dev` profile that explores new examples and remembers failing ones. They
SHALL build their fighters and states in memory (never writing a sheet or a fight folder), a new state for every
example, and SHALL check that no turn changes the state it was played on.

#### Scenario: The same run twice in CI

- **WHEN** CI runs the property tests twice on the same commit
- **THEN** both runs play the same examples and give the same result

#### Scenario: A failure is reproducible

- **WHEN** a property test fails in CI
- **THEN** its output carries the shrunk fight and a blob that replays it locally with `@reproduce_failure`

## ADDED Requirements

### Requirement: Every test plays in its own session

`conftest.py` SHALL open, for every test, a `Session` on `tmp_path / "fight"` (the CLI's default fight points there
too) and yield it; `make_char` SHALL write the sheet to `tmp_path`, join it to that session (its `current` laid over
the fresh status as a `status` change) and return a live view whose status is always the session's current one. No
test SHALL need to reset module state between tests.

#### Scenario: The status follows the session

- **WHEN** a test makes A and B with `make_char`, and the session acts a jab of A on B that deals 3
- **THEN** `R.st(b)["hp"]` reads 17 without reloading anything

#### Scenario: Two tests, two fights

- **WHEN** one test drops a bottle on its session's ground and another test runs after it in the same worker
- **THEN** the second test's ground is empty
