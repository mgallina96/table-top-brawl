## ADDED Requirements

### Requirement: Fog in the map and scenario forms

The map form SHALL offer a "fog" field:
- its density, from 0 (no fog) to 1, in steps of 0.05;
- its colour (`#rrggbb`, empty for the default).

A density of 0 SHALL remove the map's `fog` key, and an empty colour SHALL leave `color` out.

The scenario form SHALL offer the same field, plus a choice between "as the map", "fog" and "no fog". "As the map"
leaves the key out, and "no fog" writes `"fog": false`.

Each field SHALL have its help as a tooltip.

#### Scenario: A foggy alley

- **WHEN** the author sets the alley map's fog density to 0.4 and saves
- **THEN** the map file has `"fog": {"density": 0.4}`, and setting it back to 0 and saving removes the key

#### Scenario: A clear night

- **WHEN** the author picks "no fog" on a scenario whose map has fog, and saves
- **THEN** the scenario file has `"fog": false`
