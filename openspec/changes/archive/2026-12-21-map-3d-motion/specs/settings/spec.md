## MODIFIED Requirements

### Requirement: The 3D map flag

The data root's `settings.json` SHALL accept `"map_3d"`, a boolean, and `settings.map_3d()` SHALL return it: false
only when the key is `false`; a missing file, a missing key or any other value SHALL read as true. `settings.set_flag(key,
value)` SHALL write a boolean key into that file, keeping its other keys and creating the file when it is missing. The
flag SHALL change only which view of the map the fight screen opens with.

#### Scenario: Left out

- **WHEN** the data root's `settings.json` is `{"default": "modern-city"}`
- **THEN** `settings.map_3d()` is true

#### Scenario: Switched off

- **WHEN** the data root's `settings.json` has `"map_3d": false`
- **THEN** `settings.map_3d()` is false

#### Scenario: Written, the rest kept

- **WHEN** `settings.set_flag("map_3d", False)` is called on `{"default": "modern-city", "gore": true}`
- **THEN** the file is `{"default": "modern-city", "gore": true, "map_3d": false}` and `settings.map_3d()` is false
