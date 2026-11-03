## ADDED Requirements

### Requirement: Night sight on a map

An overworld map entry of a world SHALL accept `night_sight`, a whole number from 1 to the map's `sight`. The world lint
SHALL refuse a `night_sight` below 1 or above `sight`, and SHALL warn about a `night_sight` on a long-turn map ("maps:
county: night_sight is unused on a long-turn map").

#### Scenario: Brighter than day

- **WHEN** a map has `sight` 2 and `night_sight` 3
- **THEN** the world lint fails with "maps: city: night_sight 3 is above sight 2"

#### Scenario: Unused on the region

- **WHEN** a map whose turn is fourteen has `night_sight` 1
- **THEN** the world lint warns "maps: county: night_sight is unused on a long-turn map"

### Requirement: A group's time on a long-turn map

The world lint SHALL warn about a roaming group's `when` on a long-turn map ("maps: county: group wolves: when on a
long-turn map: the half of the day never changes while the party is there").

#### Scenario: Night wolves on the region

- **WHEN** a map whose turn is fourteen has a group `wolves` with `"when": "night"`
- **THEN** the world lint warns "maps: county: group wolves: when on a long-turn map: the half of the day never
  changes while the party is there"
