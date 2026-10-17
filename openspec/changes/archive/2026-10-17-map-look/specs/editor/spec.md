## ADDED Requirements

### Requirement: The painter draws tiles

The map editor's painter SHALL draw with the app's tileset (`--tiles`), and each legend row SHALL offer a tile picker
listing "(default: <tile>)" and every tile of the tileset; choosing a tile SHALL write the entry's `tile`, choosing
the default SHALL remove it, and the map summary SHALL say which tile each entry resolves to.

#### Scenario: A wooden table

- **WHEN** the warehouse's crate entry is given the tile `wood_table` and saved
- **THEN** the legend entry has `"tile": "wood_table"` and the painter draws its cells with that tile

#### Scenario: Back to the default

- **WHEN** the picker is set back to "(default: crate)"
- **THEN** the entry has no `tile` key
