## ADDED Requirements

### Requirement: Served by the web host

The replay viewer SHALL be a presenter program served by the web host over protocol v1, its panes regions and its map
a region of cells; what it shows and how it steps SHALL be as before.

#### Scenario: The same steps on the host

- **WHEN** a fight with four entries is opened with `fights-web --replay` and `left`, `home`, `right` are pressed
- **THEN** the header reads "entry 3 of 4", "entry 0 of 4", then "entry 1 of 4", as on the spike's viewer

### Requirement: The roster's bars as the terminal draws them

The text written over a roster's HP and stamina bars SHALL be drawn in the bars' cells exactly as Textual draws it:
the same characters at the same cells, the same weight and colours, the same vertical place in the cell as the text
around it, with no ligature or kerning joining two of its cells.

#### Scenario: Twelve of twenty

- **WHEN** a fighter at 12 of 20 HP is in the viewer's roster
- **THEN** the bar's cells hold "12/20" centred as `meter()` makes it, each character in its own cell, bold on the
  filled part and regular on the rest, as on the Textual roster

## REMOVED Requirements

### Requirement: Protocol v0

**Reason**: Replaced by protocol v1, the web host's (the `web-shell` capability): regions and row patches, mouse and
text input, exit.
**Migration**: The client and the server change together; the committed bundle speaks v1 only.
