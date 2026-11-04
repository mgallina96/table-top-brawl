## MODIFIED Requirements

### Requirement: Editing the world from the browser

In the DM view in the browser, `E` SHALL start the web editor on the world (`editor --web` with the arguments `fight`
gives the editor: `--open world:<world>/<place or entry>`, the setting) as a child process, which opens the world's
form in a new browser tab; where it can't be started, the message line SHALL say "run `uv run editor --open
world:<world>/<id>` in a terminal: the world is read again once saved" and the command SHALL be copied to the
clipboard. The world screen SHALL read the world again once its file changes, whichever way the editor ran.

#### Scenario: The web editor in a new tab

- **WHEN** the DM view in a web session has the cursor in the Ashford `to_town` entry and `E` is pressed
- **THEN** `editor --web --open world:Ashford/to_town` is started as a child process, the message line says "editing
  the world... (it is read again once saved)" and nothing is copied

#### Scenario: No console to open

- **WHEN** the DM view in a web session can't start the editor, the cursor in the Ashford `to_town` entry, and `E`
  is pressed
- **THEN** the message line says "run `uv run editor --open world:Ashford/to_town` in a terminal: the world is read
  again once saved" and the client receives a `copy` of that command

#### Scenario: A place added from the browser

- **WHEN** the DM presses `E` in the browser and the (fake) launcher adds a place `cellar` with an entry on `town`
- **THEN** the town map offers the `cellar` entry without the tab being reloaded
