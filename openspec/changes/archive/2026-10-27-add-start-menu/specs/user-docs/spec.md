## MODIFIED Requirements

### Requirement: README front page
`README.md` SHALL be the project's front page for users. It says what the project is (a dice-based brawl resolver for fiction with a grid fight screen and an editor), how to install it (`uv sync`), how to play a shipped scenario in at most two commands, and where to go next: the manual for players, the manual for creators, and a short "for developers" section of three lines linking to the tests, `docs/dev/`, `openspec/` and `CLAUDE.md`. It SHALL NOT state behaviour the apps no longer have.

#### Scenario: A new user plays a scenario from the README
- **WHEN** a reader follows the README's commands on a fresh clone
- **THEN** `uv sync` installs the dependencies and `uv run fight --scenario dogs_in_the_alley` (or `uv run fight` and the start menu's "New scenario") opens a playable fight

#### Scenario: No stale claims
- **WHEN** the README is read after this change
- **THEN** it doesn't say "there is no distance tracking", and it mentions the grid, maps and scenarios

#### Scenario: Onward links
- **WHEN** a reader reaches the end of the README
- **THEN** it links to `docs/manual/README.md` and to the manual's players and creators paths, and its developer section links to `docs/dev/`, `openspec/` and `CLAUDE.md`

## ADDED Requirements

### Requirement: The manual covers the start menu

The players' pages SHALL start from the start menu (`uv run fight`): resuming a saved fight, scenario or tournament,
and starting a new fight, scenario or tournament from it, with the command-line options as the shortcut they remain.
The page SHALL carry a screenshot of the start menu, and the generated keys reference SHALL list the start menu's keys.

#### Scenario: The start menu's keys

- **WHEN** `docs/manual/generate.py` runs
- **THEN** the keys reference has a "Start" group with Enter, `q` and `?`, and `tests/test_manual.py` passes
