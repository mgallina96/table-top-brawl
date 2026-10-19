## MODIFIED Requirements

### Requirement: Command line table

`python -m engine.balance` SHALL print a table of every common action (plus `--sheet` files' own actions) with category, id,
source, cost, hit, crit, average damage, damage per stamina, chance to down, and the conditions and flags it
causes, sorted by category and then damage per stamina, for `--attacker` / `--defender` given as a level or a
sheet (default 5), filtered by `--category`, with `-n` simulations per action and `--common` for another pool.
Blocked actions SHALL show their reason.

#### Scenario: One category

- **WHEN** `python -m engine.balance --category grapple` is run
- **THEN** only grapple actions are listed

### Requirement: Map lint

`balance.lint_map(data, others=(), asked=None, tileset=None)` SHALL return `(errors, warnings)` for a map record
without any UI code. Errors SHALL be every message `schema.Map` gives (what `R.load_map()` refuses). Warnings SHALL be:
no cell tagged `exit`; standable cells that can't be reached by walking (`R.path_steps()`) from the largest group of
standable cells, with their count and the first such cell; a legend glyph no row uses (`.` excepted); a legend entry
for `.` that blocks; terrain that can't work (a crossable cell with no way across, a `stay` effect on a blocking cell,
an `enter` effect on a cell nobody can enter, a `once` effect on `stay`); a legend `tile` the given `tileset` lacks
("legend 'D': tile 'x' isn't in the dark tileset: drawn as its default", only when `tileset` is given); a feature tag
that no `requires.self_near` / `target_near` in `asked` names and a scene tag that no `requires.env_tag` names (only
when `asked` is given); a `name` one of `others` also has. Untouched shipped maps SHALL have no errors.

#### Scenario: Sealed room

- **WHEN** a 10x10 map has a wall across row 5 from edge to edge
- **THEN** a warning says the cells beyond it can't be reached from the rest, first at the first such cell

#### Scenario: No exit

- **WHEN** the arena's `D` is painted `#`
- **THEN** a warning says the map has no exit and the errors are empty

#### Scenario: A tile the tileset lacks

- **WHEN** the arena's `D` entry names `tile: "x"` and it is linted with `tileset="dark"`
- **THEN** a warning says "legend 'D': tile 'x' isn't in the dark tileset: drawn as its default"

#### Scenario: Shipped maps

- **WHEN** `data/maps/arena.json` and `data/maps/warehouse.json` are linted
- **THEN** neither has errors

### Requirement: Feature names carry no digits

`balance.map_name_errors(data)` SHALL return one error per legend entry whose `name` contains a digit ("legend
'<glyph>': name '<name>' has a digit (the narrator gets no numbers)"), without UI code; the map's own `name` SHALL not
be checked. The map lint (`lint_map()`, from `add-map-editor`) SHALL count these messages among its errors, so the
editor refuses to save such a map. The shipped maps SHALL have none (`tests/test_data.py`).

#### Scenario: A numbered table

- **WHEN** a map's legend names `T` "table 2"
- **THEN** `map_name_errors()` returns "legend 'T': name 'table 2' has a digit (the narrator gets no numbers)"

#### Scenario: Shipped maps

- **WHEN** `data/maps/arena.json` and `data/maps/warehouse.json` are checked
- **THEN** `map_name_errors()` returns nothing for either
