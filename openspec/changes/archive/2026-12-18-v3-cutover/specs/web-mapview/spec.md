## REMOVED Requirements

### Requirement: The map's drawing and state free of Textual

**Reason**: It required `src/fights/ui/mapview.py` to re-export the moved names and `MapView` to keep working over a `MapState`; `MapView` and `src/fights/ui/` are deleted.

**Migration**: "The map's drawing and state in `fights.present.map`" (below); importers use `fights.present.map`.

## ADDED Requirements

### Requirement: The map's drawing and state in `fights.present.map`

The map's drawing (`map_text()`, `draw_cell()`, `Viewport`, `overview_text()`, `legend_text()`, `offscreen()`,
`ruled()`, `build_animation()`, `Frame`, `Animation`, the callouts) and the map's state and actions (`MapState`)
SHALL live in the package `fights.present.map`, which loads no `textual` module, and every module that draws or
moves a map SHALL import them from there.

#### Scenario: A fresh interpreter draws a map

- **WHEN** a fresh Python imports `fights.present.map` and draws `map_text()` for the fixture map `alley.json` with two
  fighters on it
- **THEN** the drawing has a line per row of the map and no module whose name starts with `textual` is in
  `sys.modules`

#### Scenario: One home for the map's names

- **WHEN** the modules under `src/`, `tests/` and `docs/` are searched for an import of `map_text`, `Viewport` or
  `build_animation`
- **THEN** every one imports it from `fights.present.map`
