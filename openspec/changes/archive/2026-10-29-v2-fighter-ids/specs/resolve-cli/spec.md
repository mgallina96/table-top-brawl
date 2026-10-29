## ADDED Requirements

### Requirement: Printed fighters by id

Every JSON the command line prints SHALL refer to fighters by id (fight-state, Fighter ids) and SHALL carry a
top-level `names` object mapping each of those ids to the fighter's name: the outcome of `act` and `skip`, `options`'
`actor` and `defender`, `range`'s `between` and `positions`, `initiative`'s `order`, `status`'s entries (keyed by id,
with ids inside each status) and `spawn-creature`'s list (each entry with `id`, `name` and `path`). Command-line
arguments SHALL still name sheets by path, stem or name, and `--compel-target` and `status --actor` SHALL match a
fighter of the scene by name or id, ignoring case.

#### Scenario: Range by id

- **WHEN** `range "Aida Grassi" "Zoie Ross" clinch` is run with the fixtures' sheets
- **THEN** the output's `positions` has the keys `aida_grassi` and `zoie_ross`, and `names` maps them to "Aida Grassi"
  and "Zoie Ross"

#### Scenario: A compel target by name

- **WHEN** an action with compel target "choose" is run with `--compel-target "zoie ross"`
- **THEN** the compulsion's `target` is `zoie_ross`

## MODIFIED Requirements

### Requirement: Compulsion target

The system SHALL require `--compel-target NAME` (a name or an id) for a compulsion that lets the compeller choose the
target, and that character's sheet in the scene; without it the action is refused.

#### Scenario: Missing compel target

- **WHEN** an action with compel target "choose" is run without `--compel-target`
- **THEN** the command exits 1 with the reason that it needs `--compel-target NAME`
