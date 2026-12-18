## MODIFIED Requirements

### Requirement: The editor in the browser

`uv run editor` SHALL serve the editor to a browser tab through the web host, with every flag of `editor` (the
folders, `--mirror`, `--no-mirror`, `--tiles`, `--open`, `--setting`) and `--port`, `--lan` and `--no-browser` (the
`web-app` capability), on a free port unless `--port` is given, and open the browser unless `--no-browser`. Its first
screen SHALL be: the header "Brawl editor" with the active setting, the tree focused with Common actions expanded and
the first action by category and id open in the form, the right column, the footer. `--open world:NAME[/ID]` SHALL
open that world's form, at its place, entry or NPC when an id is given, with a warning for a world or an id it
doesn't have. ctrl+q SHALL end the program (asking first when something is unsaved), the tab SHALL show that it
ended, and the process SHALL exit.

#### Scenario: The first action in a tab

- **WHEN** `editor --no-browser --port 8767` runs on the fixture data and a client connects at 200×50
- **THEN** the first screen shows the tree focused with "Records (t)" on its border, the action `brace` (the first of
  the common file by category and id) open in the Form tab, and the tabs reading "Form (F)" and "JSON (n)"

#### Scenario: Quitting with nothing unsaved

- **WHEN** nothing has been edited and ctrl+q is pressed in the tab
- **THEN** the program ends with no question, the client shows that it ended and the process exits with status 0

#### Scenario: A world opened from the command line

- **WHEN** `editor --no-browser --open world:Ashford/anchor` runs on the fixture data and a client connects
- **THEN** the Form tab shows Ashford's world form with the place `anchor` (The Anchor) selected in its details, and
  the tree's cursor is on Ashford
