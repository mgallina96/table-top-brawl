## REMOVED Requirements

### Requirement: The fight drawn as Textual draws it

**Reason**: It held the renderer's cells of the fight's screens to Textual's; the renderer is deleted.

**Migration**: `web-client`: Every screen in the DOM (a turn in the browser, and the fight's pickers, placement,
sides, roster, keys screen and dialogs in Chromium) and The look reviewed side by side.

### Requirement: The fight at parity

**Reason**: Its parity was cell for cell against Textual's.

**Migration**: `web-client`: Every screen in the DOM and The look reviewed side by side; the fight's presenter tests
unchanged.
