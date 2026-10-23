## MODIFIED Requirements

### Requirement: Tilesets and the ASCII fallback

The fight screen and the editor SHALL take the tileset from `--tiles NAME|PATH` (`dark`, `light`, `ascii` shipped in
`data/tiles/`), defaulting to `light` on a light Textual theme and `dark` otherwise; the `ascii` tileset SHALL reproduce
the drawing before tiles exactly (floor `· `, glyphs doubled, objects `∘`).

#### Scenario: The frozen drawing

- **WHEN** the frozen arena scene is drawn with the ascii tileset
- **THEN** it equals the frozen arena snapshot of `tests/test_viewport.py` (syrupy, under `tests/__snapshots__/`)
