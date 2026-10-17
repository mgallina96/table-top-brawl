## MODIFIED Requirements

### Requirement: Glyph palette and legend editing

The map form SHALL list the floor `.` and every legend glyph with its name as a palette to pick the painting glyph
from, and SHALL edit each legend entry's glyph, name, tags, blocks, cost (empty = 1, removed) and opaque (unset = as
blocks, true, false), add entries and remove them; effects SHALL be edited in the JSON tab and listed in the summary,
one line per entry. A glyph SHALL be one printable non-space character no other entry uses. Changing an entry's glyph
SHALL rewrite its cells; removing an entry whose glyph appears in the rows SHALL ask first and turn those cells into
`.`. Untouched legend fields SHALL be written back as they were loaded; unchecking blocks SHALL remove the key.

#### Scenario: Renaming a glyph

- **WHEN** the arena's door glyph `D` is changed to `E`
- **THEN** the cell 4,9 reads `E` and the legend has `E` with the name "the door" and no `D`

#### Scenario: Taken glyph refused

- **WHEN** a new legend entry is given the glyph `#` on the arena
- **THEN** the form refuses it and says `#` is already "the wall"

#### Scenario: Removing a used entry

- **WHEN** the warehouse's `C` entry is removed and the confirmation accepted
- **THEN** every former `C` cell is `.` and the legend has no `C`

#### Scenario: A slow crowd

- **WHEN** a new entry "a crowd" is given cost 2 and opaque true
- **THEN** the legend entry is `{"name": "a crowd", "tags": [], "cost": 2, "opaque": true}` and the summary counts its
  cells as walkable
