## ADDED Requirements

### Requirement: Command-line items by name
`uv run fight` SHALL accept a fighter's display name wherever it accepts a sheet file (positional sheets, `--resume`'s extra sheets), a map's name for `--map`, and a tileset's `name` for `--tiles`, as in "Finding an item by name" (data-file-names). `--tiles dark`, `light` and `ascii` SHALL keep working when those tilesets' files have uuid names.

#### Scenario: A fight by names
- **WHEN** `uv run fight "Aida Grassi" "Zoya Mitchell" --map Arena --tiles light` runs
- **THEN** the fight screen opens with those two sheets on the arena, drawn with the tileset named "light"
