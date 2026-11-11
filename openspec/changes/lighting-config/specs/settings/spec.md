## ADDED Requirements

### Requirement: A setting's lighting

A setting folder MAY hold a `lighting.json` next to its `setting.json`, and the system SHALL merge the lighting of a
setting key by key (nested keys too) along its chain: the setting's own value first, then its parent's, up to the
root, then the built-in defaults. The keys and their defaults are:

- `eye`: `key` 0.4, `min` 0.05, `max` 16, `open_s` 0.8, `close_s` 0.15;
- `ambient`: 0.12;
- `glow`: 0.35;
- `tint`: 0.5;
- `effects`: `brightness` 1, `color` `#ff8a30`, `radius` 2.5.

The shipped `base` setting SHALL hold a `lighting.json` with exactly these values. A setting with an invalid
`lighting.json` SHALL fail its lint as an invalid `setting.json` does, naming the file and the key.

#### Scenario: Inherited from base

- **WHEN** `base` has a `lighting.json` with `"glow": 0.35` and `modern-city` has none
- **THEN** modern-city's lighting has `glow` 0.35 and every other key at base's value

#### Scenario: One key overridden

- **WHEN** a setting extending `base` has a `lighting.json` of `{"eye": {"key": 0.6}}`
- **THEN** its lighting has `eye.key` 0.6, and `eye.max` (16), `glow` and the rest from base

#### Scenario: No file anywhere

- **WHEN** a data root with no `settings/` folder (the `default` setting) has no `lighting.json`
- **THEN** its lighting is the built-in defaults

#### Scenario: A bad value

- **WHEN** a setting's `lighting.json` has `"ambient": 2`
- **THEN** the setting's lint reports an error naming `lighting.json` and `ambient`
