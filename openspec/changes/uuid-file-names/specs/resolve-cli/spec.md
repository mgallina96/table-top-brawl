## ADDED Requirements

### Requirement: Sheets and maps by name
`fights-resolve`, `fights-rating` and `fights-balance` SHALL accept a fighter's display name wherever they accept a sheet file, and `--map` SHALL accept a map's display name, as in "Finding an item by name" (data-file-names). With no map given, the default map SHALL be the map of the maps folder named "Arena", or `arena.json` there when no map has that name.

#### Scenario: Default map by name
- **WHEN** the arena's file is `data/maps/<uuid4>.json` and `fights-resolve range "Aida Grassi" "Zoya Mitchell" striking` runs without `--map`
- **THEN** the fighters are placed on the arena

#### Scenario: Map by name
- **WHEN** `fights-resolve place "Aida Grassi" 3,4 --map "the bar"` runs
- **THEN** it uses the map whose `name` is "The Bar"
