## ADDED Requirements

### Requirement: Tileset records

A tileset SHALL have a non-empty `name`, `tiles` (name → `{glyph, fg?, bg?, variants?, checker?, join?}`, `glyph` and
each variant exactly two single-width characters, colours `#rrggbb` or `default`), `defaults` (ordered rules `{tags?,
blocks?, tile}`, the last without conditions), a `floor` tile name, `objects` (ordered rules `{tags?, glyph, fg?}`,
the last without tags) and an optional `sides` palette; every tile a rule names SHALL exist. A legend entry MAY name a
`tile`; a name the active tileset lacks SHALL be a map lint warning, not an error. The shipped tilesets SHALL validate
and every shipped map's features SHALL resolve to a tile (`tests/test_data.py`).

#### Scenario: A double-width glyph

- **WHEN** a tile's glyph is "🧱 "
- **THEN** the tileset is rejected with "glyph '🧱' is not single-width"

#### Scenario: No catch-all

- **WHEN** a tileset's last default rule has tags
- **THEN** it is rejected because some feature might get no tile
