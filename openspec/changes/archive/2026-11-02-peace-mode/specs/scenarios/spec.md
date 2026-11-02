## ADDED Requirements

### Requirement: Greetings and triggers

A scenario preset SHALL accept `greeting`: `{text, choices?}`, each choice `{text, then}` with `then` one of `end`,
`leave` or `fight`. A scenario SHALL accept `triggers`: a list of zones `[x1, y1, x2, y2(, z)]` or `{zone, text?}`.
Both SHALL be ignored outside a peaceful place. The scenario lint SHALL refuse a greeting with no text, a choice with
another `then`, and a trigger zone off the map or on a party slot's zone.

#### Scenario: A greeting with a bad choice

- **WHEN** a preset's greeting has a choice with `"then": "dance"`
- **THEN** the lint has an error naming the preset and the choice

#### Scenario: Played as a straight fight

- **WHEN** a scenario with a greeting and a trigger zone is started with `--scenario`
- **THEN** it plays as before: initiative at once, no talk, nothing triggered
