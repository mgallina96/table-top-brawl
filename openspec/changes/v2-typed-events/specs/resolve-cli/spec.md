## ADDED Requirements

### Requirement: The outcome JSON carries the events

`act` and `upkeep` SHALL print the outcome as `narration.record()` builds it: every key printed before typed events
(`summary`, `beat`, `flags`, `result`, the rolls and their parts, `damage`, the conditions, the states, `moved`,
`moved_after`, `fell`, the checks, ...) with the same names, shapes and values, plus `events` (the turn's events in
order, each a JSON object with its `type`, fighters by id) and `names` (each id in the record to its display name).
`--force`'s `forced: <reason>` and the warning about holders whose sheets weren't passed SHALL be `Note` events,
shown in `flags` as before.

#### Scenario: A seeded jab

- **WHEN** `act "Aida Grassi" jab "Zoie Ross" --seed 3` is run and the jab hits
- **THEN** the JSON has the same `summary`, `beat`, `flags`, `damage` and `target_state` as before this change, and
  `events` with an `{"type": "Attacked", ...}` object whose `result` is "hit"

#### Scenario: Forced

- **WHEN** `act a.json jab b.json --force` is run while they are apart
- **THEN** `flags` ends with "forced: wrong range (apart; needs striking/clinch)" and `events` ends with
  `{"type": "Note", "kind": "forced", "text": "forced: wrong range (apart; needs striking/clinch)"}`

#### Scenario: A skipped turn

- **WHEN** `upkeep` runs for a downed fighter who is bleeding
- **THEN** the JSON has `skipped` true, the bleeding flag as before, and `events` starting with
  `{"type": "Skipped", "why": "is down", ...}`
