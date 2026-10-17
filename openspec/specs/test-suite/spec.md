# test-suite Specification

## Purpose

How the test suite stays reliable: the Textual tests wait for conditions (`tests/tui.py`), the apps signal when
they are ready, and an offline stress run finds intermittent failures.

## Requirements

### Requirement: TUI tests wait for what they assert

The TUI tests SHALL, after any input that changes an app's state, wait for the asserted condition through
`tests/tui.py`'s `until(pilot, cond, timeout=5.0)` (pausing until `cond()` holds, bounded by time) or `settled(pilot)`
(pausing until nothing is pending), and SHALL NOT assert right after a bare `pilot.pause()` or a fixed-delay pause. A
wait that times out SHALL fail naming what it waited for.

#### Scenario: A slow refresh

- **WHEN** a test sets the speed input to 6 and the editor's `Changed` handler runs 300 ms later because the machine
  is loaded
- **THEN** the test waits and passes

#### Scenario: A real bug still fails

- **WHEN** the record's speed never becomes 6
- **THEN** the test fails after 5 s with a message naming the awaited condition

### Requirement: The apps say when they are ready

`EditorApp` and `FightApp` SHALL have a `ready` attribute, false until their start-up work (the editor's start-up tree
cursor, the fight screen's first `start()` with its map and log fit) has run, and true after; the apps SHALL NOT read
it. Test drivers SHALL wait for it instead of a fixed pause.

#### Scenario: The editor's cursor

- **WHEN** an editor test begins
- **THEN** the start-up tree cursor has landed, whatever the machine's load

### Requirement: A stress run finds intermittent failures

The repository SHALL provide `tests/stress.sh [N]` (offline, not in CI), running the TUI test files N times (default
10) with 16 workers and printing each test that failed with its failure count, or "no failures".

#### Scenario: A clean suite

- **WHEN** `tests/stress.sh` is run on the 8-core development machine after this change
- **THEN** it prints "no failures"
