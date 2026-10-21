## MODIFIED Requirements

### Requirement: Examples use shipped data and work
Every example in the manual SHALL use data that ships with the project (the scenarios `death_match`, `dogs_in_the_alley`, `wolves_in_the_park`; the sheets in `data/fighters/`; the maps in `data/maps/`; the common actions, objects and creatures) or say plainly that a path is a placeholder (`data/fighters/a.json`). Every procedure SHALL have been tried in the app, or in a headless session, when it is written. The check that a named file exists SHALL report a missing one as a pytest warning, not a failure, so that renaming content never breaks the build.

#### Scenario: A named scenario exists
- **WHEN** a page names a scenario, map or fighter file as something to run
- **THEN** that file exists in `data/scenarios/`, `data/maps/` or `data/fighters/`

#### Scenario: A renamed scenario
- **WHEN** `data/scenarios/dogs_in_the_alley.json` is renamed and a manual page still names it
- **THEN** `tests/test_manual.py` passes with a warning naming the page and the missing file
