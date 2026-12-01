## REMOVED Requirements

### Requirement: The world drawn as Textual draws it

**Reason**: It held the renderer's cells of the world screen, its dialogs, a peaceful place and the DM app to
Textual's; the renderer is deleted.

**Migration**: `web-client`: Every screen in the DOM (a walk in the world, the DM app in Chromium) and The look
reviewed side by side.

### Requirement: The world at parity

**Reason**: Its parity was cell for cell against Textual's.

**Migration**: `web-client`: Every screen in the DOM and The look reviewed side by side; the world's presenter tests
unchanged.
