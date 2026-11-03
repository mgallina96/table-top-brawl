## MODIFIED Requirements

### Requirement: The start menu in the browser

`uv run fight --web` SHALL serve the start menu to a browser tab through the web host, with `fight`'s folder and
setting flags and `--port`, `--lan` and `--no-browser` as `fights-web` has them, and open the browser unless
`--no-browser`. Every key, message and result of the start menu SHALL be as in the terminal. New fight, New scenario
and Resume of a fight's folder SHALL open their screens in the tab (the `web-fight` capability). Choosing something
whose screen isn't in the web version yet (New tournament, New campaign, New world, Resume of a tournament, a campaign
or a chronicle) SHALL notify "<what> isn't in the web version yet: run `uv run fight` for it" and leave the menu as it
was.

#### Scenario: The home in a tab

- **WHEN** `fight --web --no-browser --port 8766` runs and a client connects at 160×45
- **THEN** the first screen is the start menu's home, with the title, New focused and Resume beside it

#### Scenario: Not here yet

- **WHEN** in the web start menu New is opened and New campaign is chosen
- **THEN** a notification says "New campaign isn't in the web version yet: run `uv run fight` for it" and the New list
  is still shown

#### Scenario: A fight is here

- **WHEN** in the web start menu New is opened and New fight is chosen
- **THEN** the fighter picker is shown and no not-here-yet notification is given

### Requirement: Protocol v1

The server and the client SHALL talk JSON over one websocket per tab, at version "1.2". The server SHALL send the
screen as regions (an id, a rectangle in cells, and lines of spans, or a map's cells with their width of one or two
characters) in a `view` on connect, on a new screen and after a resize, `patch`es holding the regions, rows or map
cells that changed after any other event, `play` (a map region, its animation's frames as the cells each changes
and its duration in milliseconds, and the cells to show after the last) when a map's motion starts, `copy` (a text
for the browser's clipboard) when a presenter copies, and `exit` when the program ends. The client SHALL send `hello`
(session id, token, size), `key` (Textual's key name), `text` (a typed character for a focused text field), `mouse`
(`down`, `up`, `move` or `wheel`, the cell, the button, the wheel's direction, and whether `shift`, `ctrl` and `alt`
are held) and `resize`. A message the server doesn't know SHALL get an `error` back and the connection stays open.

#### Scenario: Only the rows that changed

- **WHEN** the New list is focused and `down` is pressed
- **THEN** the patch carries the list's rows that changed (the old and the new highlight) and the details pane's
  rows, nothing else

#### Scenario: A click on an option

- **WHEN** the client sends a mouse `down` and `up` on the cell of New tournament's option in the New list
- **THEN** New tournament is highlighted and opened as Enter on it opens it

#### Scenario: The modifiers reach the server

- **WHEN** the client sends a mouse `wheel` down over a map region with `shift` held
- **THEN** the host's mouse event for the map has `shift` set

#### Scenario: A copy reaches the client

- **WHEN** a presenter on the web host copies "Aida jabs Zoie."
- **THEN** the client receives `{"type": "copy", "text": "Aida jabs Zoie."}` and writes it to the clipboard
