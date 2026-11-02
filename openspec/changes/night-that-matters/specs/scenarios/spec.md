## ADDED Requirements

### Requirement: A preset at night

A scenario preset SHALL accept `night`: `present` (the default), `absent` or `asleep`; the scenario lint SHALL refuse
any other value. Outside a peaceful place opened at night, `night` SHALL change nothing: a campaign step, an encounter,
a straight place and `--scenario` place the preset as before.

#### Scenario: A bad value

- **WHEN** a preset has `"night": "drunk"`
- **THEN** the scenario lint fails with "presets: barman: night must be present, absent or asleep"

#### Scenario: Ignored in a straight fight

- **WHEN** a scenario whose `regular` has `"night": "absent"` is played with `--scenario`
- **THEN** the regular is placed
