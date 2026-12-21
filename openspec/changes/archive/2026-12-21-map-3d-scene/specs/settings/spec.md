## ADDED Requirements

### Requirement: The 3D map flag

The data root's `settings.json` SHALL accept `"map_3d"`, a boolean, and `settings.map_3d()` SHALL return it: true only
when the key is `true`; a missing file, a missing key or any other value SHALL read as false. `settings.set_flag(key,
value)` SHALL write a boolean key into that file, keeping its other keys and creating the file when it is missing. The
flag SHALL change only which view of the map the fight screen opens with.

#### Scenario: Left out

- **WHEN** the data root's `settings.json` is `{"default": "modern-city"}`
- **THEN** `settings.map_3d()` is false

#### Scenario: Written, the rest kept

- **WHEN** `settings.set_flag("map_3d", True)` is called on `{"default": "modern-city", "gore": true}`
- **THEN** the file is `{"default": "modern-city", "gore": true, "map_3d": true}` and `settings.map_3d()` is true
