## ADDED Requirements

### Requirement: Property-based fight tests are deterministic in CI

The property-based fight tests (hypothesis) SHALL run in the core tier with a small number of examples per test (their
heavier variants carrying `slow`), with no time deadline, and SHALL be deterministic in CI: a `ci` profile
(derandomized, no example database, the reproduction blob printed on failure) selected by `HYPOTHESIS_PROFILE=ci` in
the CI workflow, while local runs use a `dev` profile that explores new examples and remembers failing ones. They
SHALL build their fighters in memory (never writing a sheet or a fight folder) and reset the module state they touch
(`R.POOL`, `R.TRAPS`) for every example.

#### Scenario: The same run twice in CI

- **WHEN** CI runs the property tests twice on the same commit
- **THEN** both runs play the same examples and give the same result

#### Scenario: A failure is reproducible

- **WHEN** a property test fails in CI
- **THEN** its output carries the shrunk fight and a blob that replays it locally with `@reproduce_failure`
