## MODIFIED Requirements

### Requirement: The mouse on the map

The client SHALL send a press, a release, a move and a wheel turn over a map as the place on the map's text (the
column and row in characters from the text's corner) with the modifiers, and the web host SHALL turn it into a map
cell as `MapView.cell_at()` makes it: the map's offset (padding and rulers) taken off, two characters a cell in the
detail view, `overview_cell()` in the overview (below the level names' line on a map with levels), nothing outside
the map's cells. A click on a shaded cell SHALL move the cursor there and pick it (`MapPicked`); a click on another
cell SHALL give the presenter `FighterClicked` with it; a click in the overview SHALL centre the detail view there. A
wheel turn SHALL pan the window `WHEEL` rows (with shift, columns), following off, and SHALL NOT scroll the page. A
move onto a new cell SHALL give the presenter `CellHovered` with it once, and the text the presenter sets as the map's
tooltip SHALL be drawn as Textual's tooltip; leaving the map SHALL clear the hovered cell and the tooltip.

#### Scenario: A click two characters a cell

- **WHEN** the map's offset is (4, 1), its window's corner is (10, 0), and a click lands at column 9, row 3 of the
  map's text
- **THEN** the cell clicked is (12, 2)

#### Scenario: The wheel with shift

- **WHEN** the wheel turns down once over the map with shift held
- **THEN** the window moves 3 columns right and following is off

#### Scenario: Hovering a cell

- **WHEN** the mouse moves twice within the cell (7, 3), then onto (8, 3)
- **THEN** the presenter receives `CellHovered` for (7, 3) once and then for (8, 3)

## REMOVED Requirements

### Requirement: The map drawn in the browser as Textual draws it

**Reason**: It held the map's region to the renderer's cells and those to Textual's.

**Migration**: "The map on a canvas in its pane" (below).

### Requirement: The map's speed measured

**Reason**: No benchmarks while the client is rebuilt (the user, 2026-11-04); `tests/bench_ui.py` stays an on-demand
tool.

**Migration**: None; measure again on demand after the DOM client is in.

## ADDED Requirements

### Requirement: The map on a canvas in its pane

The client SHALL draw a `Map` component as a canvas placed by the DOM inside its pane, its cells cut from the map's
text by the host (two characters a cell in the detail view, one in the overview) with their characters and colours as
`map_text()` draws them, and after an event the host SHALL send only the map cells that changed. The pane's border,
title and subtitle SHALL be the pane component's.

#### Scenario: One cell moved

- **WHEN** the cursor moves one cell on a focused map in the browser
- **THEN** the patch holds the map's two cells whose look changed and the pane's subtitle, and nothing else of the map

#### Scenario: The canvas in the pane

- **WHEN** the fight screen is open in Chromium at 160×45
- **THEN** the map's canvas is inside the map pane's element, and its size is the map window's cells times the cell's
  size
