## ADDED Requirements

### Requirement: Arc state and entries

The chronicle state SHALL keep `arcs`: per started arc `{step, since, history, ending, stalled}` (a chronicle without
it loads with none). Starting an arc SHALL be recorded in the entry that caused it (a `talk`'s effects, the `enter`
that met its hook, the entry that set its flag, or the chronicle's start); a `place_result` for an arc step SHALL name
`arc` and `step` and the `go` taken; a command that made steps late SHALL record `late: [{arc, step, go}]`. Replay SHALL
apply those records without re-deciding; undoing an entry SHALL take back what it recorded for arcs.

#### Scenario: Undoing a start

- **WHEN** the talk that started `night_shift` is undone
- **THEN** the arc is not started and nothing of it is pending

#### Scenario: Replayed as recorded

- **WHEN** a chronicle whose wait made `park` late is replayed from its log
- **THEN** `park` is late at the same entry, with the same `go`
