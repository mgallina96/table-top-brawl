## ADDED Requirements

### Requirement: The gore flag

The data root's `settings.json` SHALL accept `"gore"`, a boolean, and `settings.gore()` SHALL return it: true only
when the key is `true`. A missing file, a missing key or any other value SHALL read as false. The shipped
`data/settings.json` SHALL set `"gore": true`. The flag SHALL change only what the web client draws. No rule, AI
decision, mark or saved state SHALL depend on it.

#### Scenario: Turned on

- **WHEN** the data root's `settings.json` is `{"default": "modern-city", "gore": true}`
- **THEN** `settings.gore()` is true

#### Scenario: Left out

- **WHEN** the data root's `settings.json` is `{"default": "modern-city"}`
- **THEN** `settings.gore()` is false

#### Scenario: Not a boolean

- **WHEN** the data root's `settings.json` has `"gore": "yes"`
- **THEN** `settings.gore()` is false

#### Scenario: The same fight either way

- **WHEN** the same fight folder is replayed once with `"gore": true` and once with `"gore": false`
- **THEN** the two replayed states, marks included, are equal
