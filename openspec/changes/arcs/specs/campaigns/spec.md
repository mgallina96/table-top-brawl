## ADDED Requirements

### Requirement: Deadlines in a campaign file

A campaign step SHALL accept an optional `deadline` (whole days, at least 1), and a `next` option SHALL accept
`"result": "late"`. Played standalone, a campaign SHALL ignore both: a `late` option never matches. The campaign lint
SHALL warn about a step with a `deadline` and no `late` option ("steps: park: late goes to the built-in too_late") and
about a `late` option on a step with no `deadline` ("steps: park: a late option without a deadline is never taken").

#### Scenario: Standalone as before

- **WHEN** the Night Shift campaign, whose `park` step has `"deadline": 2` and a `late` option, is played with
  `--campaign`
- **THEN** it plays as before, and the `late` option is never taken

#### Scenario: A deadline with nowhere to go

- **WHEN** a step has `"deadline": 1` and no `late` option
- **THEN** the campaign lint warns "steps: park: late goes to the built-in too_late"
