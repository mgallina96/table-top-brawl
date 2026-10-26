## MODIFIED Requirements

### Requirement: The manual covers tournaments

The user manual SHALL have a tournaments page: playing one (`--tournament`, the bracket screen for a knockout and for
a round robin, a match, a team match, resume, all-AI tournaments, recovery with and without `full_recovery`, dead
fighters forfeiting, the table and playoffs) and writing one (the file's fields, formats, teams, which scenarios can be
rounds and why, team-sized scenarios, the editor's Tournaments section), linked from the manual's index. The generated
references SHALL include the tournament fields and the bracket screen's keys, and the page SHALL carry screenshots of
the bracket screen of a knockout and of a round robin, and of the editor's tournament form.

#### Scenario: The fields reference

- **WHEN** `docs/manual/generate.py` runs
- **THEN** the tournaments page's generated fields block lists `name`, `seed`, `round_limit`, `format`,
  `full_recovery`, `participants` (`sheet`, `creature`, `auto`), `teams` (`name`, `members`), `rounds`, `playoff` and
  `playoff_rounds`, and `tests/test_manual.py` passes
