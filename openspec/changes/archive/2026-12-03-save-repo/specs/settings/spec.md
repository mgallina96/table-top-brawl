## MODIFIED Requirements

### Requirement: The shipped settings

The shipped data SHALL be `data/settings/base/` (`name` "Base": the common actions, objects and creatures and the
tilesets) and `data/settings/modern-city/` (`name` "Modern City", extending base: the fighters, maps, scenarios,
tournaments and campaigns), with `data/settings.json` `{"default": "modern-city"}`; every file SHALL keep its name.
The logs SHALL live in the saves root (`paths.SAVES`, the `save-repo` capability) and the exports (`data/exports/`)
SHALL stay at the data root, both shared by every setting.

#### Scenario: Playing as before

- **WHEN** `uv run fight --scenario <a shipped scenario's name>` runs with no `--setting`
- **THEN** it opens in modern-city with the same map, fighters and common actions as before the split

#### Scenario: Every setting's fights in one saves root

- **WHEN** a fight is played with `--setting base` and another with no `--setting`, with `FIGHTS_SAVES` set
- **THEN** both fight folders are under `FIGHTS_SAVES`
