# web-replay Specification

## Purpose
The browser replay viewer (`fights-web --replay DIR`), wave 0 of the web roadmap: a fight folder drawn as the fight
screen draws it, stepped through entry by entry, never written to; the server, protocol v0 and the client that draw it.

## Requirements

### Requirement: Starting the replay viewer

`uv run fights-web --replay DIR` SHALL start a local web server for the fight in `DIR`, bound to 127.0.0.1 on `--port`
(default: a free port), print the address it serves, and open it in the default browser unless `--no-browser` is
given. A `DIR` without a command log SHALL stop with the engine's message ("<DIR>: no fight.commands") and a non-zero
exit. `GET /` SHALL serve the client page from the committed bundle (`src/fights/web/static/`), with no Node needed.

#### Scenario: Serving a fight

- **WHEN** the viewer is started with `--replay <a fight folder> --port 8765 --no-browser`
- **THEN** it prints `http://127.0.0.1:8765/` and `GET /` answers 200 with the client page

#### Scenario: No fight there

- **WHEN** the viewer is started with `--replay` on an empty folder
- **THEN** it exits non-zero with "<folder>: no fight.commands"

### Requirement: Opening it on the network

`--lan` SHALL bind the server to every interface and print an address carrying a random token (`?token=...`); a
connection without that token SHALL be refused. Without `--lan` the server SHALL listen on 127.0.0.1 only and ask for
no token.

#### Scenario: The wrong token

- **WHEN** the viewer runs with `--lan` and a client opens the websocket with another token
- **THEN** the connection is closed before any view is sent

### Requirement: The fight screen as the viewer draws it

For a size in cells the client sends, the viewer's view SHALL lay the fight screen out with the fight screen's own
arithmetic (`screen_layout()`) and hold: the header (the title "Brawl" and, as the sub-title, the folder's name and
"entry N of M"), the roster sidebar (the lines `roster_text()` gives for the fight at that entry, the Textual roster's
own function), the map pane (the cells `map_text()` draws for that entry's state in the window the layout gives, with
the fight's tileset and side colours), the turn panel and the details as their titled, bordered panes, the log (the
narrator's lines of the entries up to that one, styled as the fight screen's log styles them) and the footer (the
viewer's keys). A fight opens at its last entry.

#### Scenario: The same roster as the fight screen

- **WHEN** a fight folder of Dogs in the Alley played four entries is opened in the viewer and, on a copy, in the
  Textual fight screen with `--resume`
- **THEN** the viewer's roster spans and the Textual roster's text are the same `roster_text()` output, character for
  character and style for style

#### Scenario: The map cell by cell

- **WHEN** the viewer is resized to 160×45 cells at that fight's last entry
- **THEN** the map pane's cells are exactly what `map_text()` draws for that state in the window `screen_layout(160,
  45, ...)` gives

### Requirement: Stepping through a fight

`→` SHALL show the next entry of the command log and `←` the previous one, `home` the opening state and `end` the last
entry; `→` at the last entry and `←` at the opening SHALL change nothing. A step SHALL send a patch holding only the
panes that changed and, for the map, only the cells that changed.

#### Scenario: Back and forth

- **WHEN** a fight with four entries is opened, and `←`, `home`, `→` are pressed
- **THEN** the sub-title reads "entry 3 of 4", then "entry 0 of 4", then "entry 1 of 4", and each view equals the one
  built fresh for that entry

#### Scenario: Only what changed

- **WHEN** `←` is pressed and the entry taken back moved one fighter one cell
- **THEN** the patch's map part holds the cells that changed (the two cells and any mark on them), not the whole map

### Requirement: The viewer never writes

The viewer SHALL never write to the fight folder: stepping, resizing, reconnecting and quitting leave every file in it
byte for byte as it was.

#### Scenario: Read only

- **WHEN** a fight is opened and stepped to the opening and back to the end, then the server stops
- **THEN** every file of the folder has the same bytes as before

### Requirement: Reconnecting

Each tab SHALL keep a session id (in the tab's session storage) and send it on connect; a connection with the id of
a session the server still holds SHALL resume it at its entry, and one with an unknown id SHALL start a new session at
the last entry.

#### Scenario: Reloading the page

- **WHEN** a tab steps to entry 2 and the page is reloaded
- **THEN** the view after the reload shows entry 2

### Requirement: The client draws it in the browser

The client SHALL draw the panes in HTML in the bundled Fira Code, sized and placed in cells (one cell: one
character wide, one line high), with the one theme's tokens (Textual's `textual-dark`) as CSS variables and borders and border titles as the
fight screen draws them; the map SHALL be drawn on a canvas, cell by cell. It SHALL send the window's size in cells
on load and on every resize, and every key press that isn't the browser's own.

#### Scenario: A key in the browser

- **WHEN** the viewer is open in Chromium (Playwright) on a fight with four entries and `ArrowLeft` is pressed
- **THEN** the next paint's header reads "entry 3 of 4"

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

### Requirement: The viewer's map takes the keys

`m` or a click on the map pane SHALL focus the viewer's map; while it has the focus the map's keys SHALL work as on a
focused map (the cursor over the actor's free move, which the viewer shades; the pans, pages, `c`, `[` / `]`, `<` /
`>`, `z` and the overview), the pane's subtitle SHALL show the cursor's cell and what is there as the fight screen's
does ("go to " and the cell as `R.fmt_cell()` writes it, then `describe_cell(short=True)`'s text), and hovering a cell SHALL show what it is as a tooltip
(`describe_cell()`, the fight screen's text). Enter SHALL change nothing (the viewer never writes). Esc SHALL leave
the overview if it is open, else give the keys back to the viewer, so `←` and `→` step again; `home` and `end` SHALL
step whether the map has the focus or not.

#### Scenario: Into the map and out

- **WHEN** the viewer is at entry 3 of 4, `m` is pressed, then `right`, then `escape`, then `left`
- **THEN** after `right` the map's cursor has moved one shaded cell east and the header still reads "entry 3 of 4";
  after `left` it reads "entry 2 of 4"

#### Scenario: Hovering a fighter

- **WHEN** the mouse moves onto Aida Grassi's cell on the viewer's map
- **THEN** a tooltip is drawn whose text is `describe_cell()`'s for that cell, naming Aida Grassi

### Requirement: A step forward is animated

`→` onto an entry that played a turn SHALL play that turn's animation on the map (`build_animation()` from the state
before the entry to the state after, with the outcome re-resolved from the entry's recorded dice) and then hold its
callouts as the fight screen does with callouts on. `←`, `home` and `end` SHALL never animate, and a key during a
motion SHALL finish it before it is answered.

#### Scenario: Aida's step

- **WHEN** the viewer is at entry 3 of 4 and `right` is pressed
- **THEN** the client gets a `play` for the map whose frames walk Aida Grassi one cell east, and the header reads
  "entry 4 of 4"

#### Scenario: Back is not animated

- **WHEN** the viewer is at entry 4 of 4 and `left` is pressed
- **THEN** no `play` is sent and the patch moves Aida Grassi back one cell
