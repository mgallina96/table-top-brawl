## REMOVED Requirements

### Requirement: The client draws it in the browser

**Reason**: It described the panes as server-drawn lines placed in cells.

**Migration**: "The viewer in the DOM client" (below) and the `web-client` capability.

### Requirement: The roster's bars as the terminal draws them

**Reason**: It placed each character of a bar's text on its own cell of the grid.

**Migration**: "The roster's bars in their characters" (below).

## ADDED Requirements

### Requirement: The viewer in the DOM client

The replay viewer SHALL be drawn by the DOM client (`web-client`) in the bundled Fira Code and the one theme, its map
on a canvas; the client SHALL send the window's size in cells on load and on every resize, and every key press that
isn't the browser's own.

#### Scenario: A key in the browser

- **WHEN** the viewer is open in Chromium (Playwright) on a fight with four entries and `ArrowLeft` is pressed
- **THEN** the header's element reads "entry 3 of 4"

### Requirement: The roster's bars in their characters

The text written over a roster's HP and stamina bars SHALL be drawn in the characters `meter()` makes, in Fira Code
with ligatures and contextual alternates off, bold on the filled part and regular on the rest, as on the Textual
roster.

#### Scenario: Twelve of twenty

- **WHEN** a fighter at 12 of 20 HP is in the viewer's roster
- **THEN** the bar's element reads "12/20" centred as `meter()` makes it, the filled part's span bold, with
  `font-variant-ligatures: none`
