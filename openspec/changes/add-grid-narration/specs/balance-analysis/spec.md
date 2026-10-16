## ADDED Requirements

### Requirement: Feature names carry no digits

`balance.map_name_errors(data)` SHALL return one error per legend entry whose `name` contains a digit ("legend
'<glyph>': name '<name>' has a digit (the narrator gets no numbers)"), without UI code; the map's own `name` SHALL not
be checked. The map lint (`lint_map()`, from `add-map-editor`) SHALL count these messages among its errors, so the
editor refuses to save such a map. The shipped maps SHALL have none (`tests/test_data.py`).

#### Scenario: A numbered table

- **WHEN** a map's legend names `T` "table 2"
- **THEN** `map_name_errors()` returns "legend 'T': name 'table 2' has a digit (the narrator gets no numbers)"

#### Scenario: Shipped maps

- **WHEN** `maps/arena.json` and `maps/warehouse.json` are checked
- **THEN** `map_name_errors()` returns nothing for either
