## MODIFIED Requirements

### Requirement: Setting folders

The system SHALL read settings from `data/settings/<id>/`, one folder each, the folder name being the setting's id.
A setting folder SHALL hold a `setting.json` with a `name`, an optional `extends` (another setting's id), an optional
`hide` (a list of strings) and an optional `currency` (`{one, many}`, two non-empty words: the money's name for one
and for many, see `money`), plus only `_`-prefixed notes, and MAY hold any of `common/actions`, `common/objects`,
`common/creatures`, `fighters`, `maps`, `tiles`, `scenarios`, `tournaments` and `campaigns`, each read as that kind's
folder is today. A data root with no `settings/` folder SHALL be one setting with the id `default`, its own folders
the root's, with no parent.

#### Scenario: Two shipped settings

- **WHEN** `data/settings/base/setting.json` is `{"name": "Base"}` and `data/settings/modern-city/setting.json` is
  `{"name": "Modern City", "extends": "base"}`
- **THEN** both settings load, and Modern City's chain is modern-city then base

#### Scenario: A flat data root

- **WHEN** `FIGHTS_DATA` names `tests/fixtures/data/`, which has no `settings/` folder
- **THEN** the active setting is `default`, and its fighters folder is `tests/fixtures/data/fighters/`

#### Scenario: An unknown key

- **WHEN** a `setting.json` has `"parent": "base"`
- **THEN** loading the settings fails, naming the file and the key `parent`

#### Scenario: A half currency

- **WHEN** a `setting.json` has `"currency": {"one": "crown"}`
- **THEN** loading the settings fails, naming the file and `currency`
