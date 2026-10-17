## ADDED Requirements

### Requirement: Hidden entries in the map editor

The map form SHALL offer a "hidden" checkbox per legend entry, refusing it with the schema's message while the entry
blocks, has a cost above 1 or is opaque; the painter SHALL draw hidden cells with their glyph, dimmed; the summary
SHALL count hidden cells.

#### Scenario: Hiding a wall

- **WHEN** "hidden" is checked on the arena's wall entry
- **THEN** the form refuses it and says a hidden entry must look like floor

#### Scenario: The author sees it

- **WHEN** the bar map is opened in the editor
- **THEN** the pressure plate's cell shows its glyph, dimmed
