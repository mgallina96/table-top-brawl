## REMOVED Requirements

### Requirement: The layout engine

**Reason**: The browser lays the components out with CSS (`web-client`: The style subset as CSS); the server no
longer computes rectangles in cells, and `fights.present.layout` is deleted.

**Migration**: Sizes a presenter needs come from the browser (`web-client`: Sizes from the browser); the harness is
given them by the test (`ui-presenters`: The presenter harness).

### Requirement: The renderer draws as Textual draws

**Reason**: The server no longer draws screens into cells; that was a terminal emulator, which the roadmap ruled out.
`fights.present.render` is deleted.

**Migration**: Each kit kind is a web component (`web-client`: A web component per kit kind), its colours composed by
the client (`web-client`: Colours composed as Textual composes them), the look reviewed side by side (`web-client`:
The look reviewed side by side).

### Requirement: Protocol v1

**Reason**: Its views and patches were regions of rows of cells.

**Migration**: `web-client`: Protocol v2 sends the component tree; the key, text, resize, `play`, `copy`, `exit` and
`error` messages carry over.

### Requirement: The mouse as Textual answers it

**Reason**: Clicks were cells hit-tested against the server's layout, and hover and the wheel were drawn by the
server.

**Migration**: `web-client`: The mouse as the browser gives it (clicks by component, CSS hover, native scrolling,
the map's mouse in its text's characters).

### Requirement: Code regions

**Reason**: The code editor was mounted over a region of blanked cells.

**Migration**: `CodeEditor` is a component of the DOM client (`web-client`: A web component per kit kind), its text,
versions and edits as before.

### Requirement: The start menu at parity

**Reason**: Its parity was the renderer's cells against Textual's.

**Migration**: `web-client`: Every screen in the DOM (the start menu's Chromium test) and The look reviewed side by
side.
