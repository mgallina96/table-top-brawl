## ADDED Requirements

### Requirement: The manual covers tournaments

The user manual SHALL have a tournaments page: playing one (`--tournament`, the bracket screen, a match, resume,
all-AI tournaments) and writing one (the file's fields, which scenarios can be rounds and why, the editor's
Tournaments section), linked from the manual's index. The generated references SHALL include the tournament fields
and the bracket screen's keys, and the page SHALL carry screenshots of the bracket screen and the editor's tournament
form.

#### Scenario: The fields reference

- **WHEN** `docs/manual/generate.py` runs
- **THEN** the tournaments page's generated fields block lists `name`, `seed`, `round_limit`, `participants` (`sheet`,
  `creature`, `auto`) and `rounds`, and `tests/test_manual.py` passes
