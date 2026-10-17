## ADDED Requirements

### Requirement: Saving a sheet writes the sheet only

The system SHALL save a sheet as the editor holds it, without re-reading it for its status and without a "Reset
current status" control, and SHALL never open a fight or write a fight's state. A `current_status` left in the file
from before fight states SHALL be written back exactly as it was loaded.

#### Scenario: Changing STR

- **WHEN** a sheet's STR is changed and saved
- **THEN** the file has the new STR and still no `current_status`

#### Scenario: A leftover survives

- **WHEN** a sheet with a leftover `current_status` has its STR changed and is saved
- **THEN** the leftover is in the file as it was, and the lint panel shows the leftover warning

## MODIFIED Requirements

### Requirement: JSON tab

The system SHALL show the open action as JSON and replace it in place when applied; for a character it SHALL show
everything but `actions` and a leftover `current_status`, and keep those two when applied.

#### Scenario: A sheet in JSON

- **WHEN** a sheet is opened in the JSON tab
- **THEN** the JSON has its stats and starting status, and no actions and no current status

### Requirement: Map files are saved in their own layout

The editor SHALL save a map atomically with its own indent, newline style and final newline, and in its own layout:
rows one per line and each legend entry on one line when the file was written that way (`arena.json`), else as
indented JSON (`warehouse.json`); new maps SHALL use the one-line-entry layout. After a save the engine SHALL load the
new file: the editor SHALL drop the map from the engine's map cache, from the map pane's layout cache and reset the
shipped feature tags. The editor SHALL NOT change any `fight.state` or `fight.settings` because a map changed.

#### Scenario: Round trip

- **WHEN** `arena.json` and `warehouse.json` are opened and saved without changes
- **THEN** both files are byte-for-byte what they were

#### Scenario: The engine sees the save

- **WHEN** `R.load_map()` has loaded a map, a cell of it is painted `#` in the editor and saved
- **THEN** the next `R.load_map()` of that path reports the cell as blocking

## REMOVED Requirements

### Requirement: Sheets keep the fight state on save

**Reason**: Sheets no longer carry the fight state. It lives in each fight's `fight.state`, so there is nothing to
keep or reset when a sheet is saved.

**Migration**: Saving writes the sheet as held (see "Saving a sheet writes the sheet only"). To restart a fighter,
use `resolve.py reset` (CLI fight) or `fight.py --resume DIR --reset`.
