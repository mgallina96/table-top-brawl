## ADDED Requirements

### Requirement: A hung test fails in bounded time

Every test SHALL run under a per-test timeout configured in `pyproject.toml` (pytest-timeout, the thread method),
set from measured durations with a wide margin; a test that legitimately runs longer SHALL carry its own timeout
marker with the reason. A test that exceeds its timeout SHALL fail, reporting the stacks of all threads; it SHALL NOT
be retried. Every CI job SHALL have a time limit as a backstop for hangs outside a test.

#### Scenario: A TUI wait that never ends

- **WHEN** a TUI test waits with `until()` for a condition that never becomes true
- **THEN** it fails after the timeout with the stacks of every thread, and the rest of the run goes on

#### Scenario: A long statistical test

- **WHEN** a `slow` test needs longer than the default timeout
- **THEN** it carries `@pytest.mark.timeout(N)` with a comment saying why, and passes
