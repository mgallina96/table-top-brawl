## ADDED Requirements

### Requirement: The editor starts on every platform

The editor SHALL start, and rate characters in worker processes, on Linux, macOS and Windows: multiprocessing's
resource tracker SHALL be started before the app takes over stderr only where multiprocessing uses one (POSIX), and
SHALL NOT be started on Windows.

#### Scenario: Windows with several cores

- **WHEN** `uv run python editor.py` starts on Windows with `RATING_JOBS` 2 or more
- **THEN** the editor opens, and selecting the Wolf shows its strength rating, played in worker processes

#### Scenario: Linux

- **WHEN** the editor starts on Linux with `RATING_JOBS` 2 or more
- **THEN** the resource tracker is started once, before the app runs
