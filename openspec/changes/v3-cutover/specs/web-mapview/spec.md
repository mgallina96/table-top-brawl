## MODIFIED Requirements

### Requirement: The map drawn in the browser as Textual draws it

The web host SHALL send a `Map` component as a map region: its cells (two characters a cell in the detail view, one
in the overview) for the client's canvas, inside its pane's border, title and subtitle, and after any event a patch
holding only the map cells that changed. The renderer's cells for a pane holding a map SHALL equal, cell for cell
(character, colours, bold, italic, underline, strike), those Textual's `MapView` drew for the same map, as frozen in
`tests/__snapshots__/` before Textual was removed: the detail view with shading and the cursor, the overview, the
upper level of a map with two, a held callout, and a hovered cell's tooltip.

#### Scenario: Shading and the cursor

- **WHEN** a pane holding the map of `alley.json` with two fighters, the actor's free move shaded and the cursor on a
  shaded cell, is drawn at 160×45 by the renderer
- **THEN** every cell of the pane equals the frozen one

#### Scenario: The overview, a level, a callout, a tooltip

- **WHEN** the same comparison is made for the overview of `alley.json`, the mezzanine of `two_level_loft.json`, a
  held "hit" callout over a fighter, and the tooltip of a hovered fighter's cell
- **THEN** every cell equals the frozen one in each

#### Scenario: One cell moved

- **WHEN** the cursor moves one cell on a focused map in the browser
- **THEN** the patch's map part holds the two cells whose look changed, and the subtitle's row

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
