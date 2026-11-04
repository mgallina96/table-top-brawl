# web-shell Specification

## Purpose
TBD - created by archiving change web-shell. Update Purpose after archive.
## Requirements
### Requirement: The start menu in the browser

`uv run fight --web` SHALL serve the start menu to a browser tab through the web host, with `fight`'s folder and
setting flags and `--port`, `--lan` and `--no-browser` as `fights-web` has them, and open the browser unless
`--no-browser`. Every key, message and result of the start menu SHALL be as in the terminal. New fight, New scenario
and Resume of a fight's folder SHALL open their screens in the tab (the `web-fight` capability), New tournament, New
campaign and Resume of a tournament's or a campaign's folder theirs (the `web-campaign-tournament` capability), and
New world, Resume of a chronicle and `l` on a chronicle theirs (the `web-world` capability). No choice of the start
menu SHALL say that it isn't in the web version yet.

#### Scenario: The home in a tab

- **WHEN** `fight --web --no-browser --port 8766` runs and a client connects at 160×45
- **THEN** the first screen is the start menu's home, with the title, New focused and Resume beside it

#### Scenario: A fight is here

- **WHEN** in the web start menu New is opened and New fight is chosen
- **THEN** the fighter picker is shown and no not-here-yet notification is given

#### Scenario: A campaign is here

- **WHEN** in the web start menu New is opened and New campaign is chosen
- **THEN** the campaign list is shown and no not-here-yet notification is given

#### Scenario: A world is here

- **WHEN** in the web start menu New is opened and New world is chosen
- **THEN** the world picker is shown with Ashford in its list and no not-here-yet notification is given

#### Scenario: A chronicle's saves from the menu

- **WHEN** in the web start menu Resume is opened, a chronicle with a quick-save is highlighted and `l` is pressed
- **THEN** its Load screen is shown with the quick-save listed, and Enter then `y` resume the chronicle at the
  quick-save on its world screen

#### Scenario: Nothing not here yet

- **WHEN** in the web start menu every choice of the New list is chosen in turn, and Resume of a fight's, a
  tournament's, a campaign's and a chronicle's folder, each followed by Esc or ctrl+q back to the menu
- **THEN** no not-here-yet notification is given, and each opened its screen in the tab

### Requirement: The web host runs a program

The web host SHALL run one `Program` per session and give its presenters the whole context: push and pop with
results, exit (the tab shows that the program ended), notify, the message line, timers on the server's event loop,
workers on threads whose results come back as events on the session, and the keys screen. Keys SHALL go through
`fights.present`'s router, focus and behaviours, the same code the harness runs. A frame due on its own (a timer, a
worker, a toast) within `WORKER_GRACE` of a worker's start SHALL wait for that worker while it runs, so a quick result
goes out with it as one update. A session SHALL be kept by its id
while the server runs, and a tab reconnecting with that id SHALL get the session as it was.

#### Scenario: A worker's result

- **WHEN** a presenter on the web host runs a worker that returns 7
- **THEN** a `WorkerDone` event with 7 reaches that presenter on the session, and the screen is drawn again

#### Scenario: A quick worker is one update

- **WHEN** a timer starts a worker and changes the screen, and the worker returns at once (or after 0.4 s)
- **THEN** the tab gets one update with the worker's result (or the timer's change after the grace, then the result)

#### Scenario: Back where it was

- **WHEN** a tab opens Resume, moves to the second run and reloads the page
- **THEN** the Resume list is shown again with the second run highlighted

### Requirement: The layout engine

`fights.present.layout` SHALL give every component of a view its rectangle in cells for a screen size, from the kit's
style subset: sizes in cells, `fr`, `%` and `auto`, minimum and maximum sizes, margins, padding, a pane's border,
`align`, `text-align`, `dock`, `display` and scrolling. For every start-menu screen at 160×45, 120×40 and 100×30, each
component's rectangle SHALL equal the region Textual gives its widget under the adapter.

#### Scenario: The home at three sizes

- **WHEN** the home's view is laid out at 160×45, 120×40 and 100×30
- **THEN** the title, the two buttons, the setting line and the message line have, at each size, the regions the
  Textual home gives them

### Requirement: The renderer draws as Textual draws

`fights.present.render` SHALL draw a laid-out view into cells (a character, a foreground and background colour, and
bold, italic, underline and strike) as Textual's widgets draw them under `textual-dark`: panes with their round
border and title (and the focus colour), buttons (their variant, focus and hover), option lists and selection lists
(the highlight with and without focus, a hovered option, a disabled one, the ticks, the scrollbar when the options
overflow), the header, the footer's keys, static text, a text field with its cursor, a toast, and a modal's backdrop
blended over the screen beneath. For the home, the New and Resume lists, the setting picker, the fighter picker, the
tournament picker, the Load box, the question box, a warning toast and the keys screen, the renderer's cells SHALL
equal Textual's screen cell for cell.

#### Scenario: The Resume list, focused and overflowing

- **WHEN** Resume lists more runs than fit, the third highlighted, at 120×40
- **THEN** every cell the renderer draws (the list's border and title in the focus colour, the highlighted option, the
  scrollbar, the details pane, header and footer) equals the cell of Textual's screen

#### Scenario: A modal over the list

- **WHEN** the Load box is open over the Resume list at 160×45
- **THEN** the renderer's cells equal Textual's, the backdrop's blended colours included

#### Scenario: A toast

- **WHEN** a warning notification "nothing to resume yet" is shown on the home at 160×45
- **THEN** the toast's cells equal those Textual draws for it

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

### Requirement: The mouse as Textual answers it

A press and release on the same component SHALL be a click (an option chosen, a button pressed, a pane focused),
a move SHALL set the hover the renderer draws, and a wheel turn over a list or a scrolling pane SHALL scroll it as
Textual does (three lines a turn), without moving its highlight.

#### Scenario: Hovering an option

- **WHEN** the mouse moves onto New campaign's option in the New list
- **THEN** the next patch draws that option in the hover style and no event reaches the presenter

### Requirement: The key audit

Every binding of every app SHALL be checked (the fight screen, the editor, the start menu and the other programs, as
the manual's key reference lists them) against the keys a browser tab never receives (`ctrl+n`, `ctrl+t`, `ctrl+w`,
`ctrl+shift+n`, `ctrl+shift+t`, `ctrl+shift+w`, `ctrl+tab`) and those the client must stop from reaching the browser
(`f5`, `ctrl+r`, `ctrl+l`, `ctrl+s`, `ctrl+p`, `ctrl+f`, `ctrl+z` and `ctrl+y` outside a text field). A binding on a
key the browser keeps SHALL have a second key, shown in the manual's key reference; a test SHALL fail on such a
binding without one. The client SHALL stop the browser's own action for every bound key it can.

#### Scenario: The editor's New

- **WHEN** the audit reads the editor's bindings
- **THEN** `ctrl+n` (New) has a second key that a browser delivers, and the key reference lists both

#### Scenario: Quick-save stays in the page

- **WHEN** the client is open and `f5` is pressed
- **THEN** the page doesn't reload and the key reaches the server as `f5`

### Requirement: No Textual in the web host's start menu

Importing the web host and the start menu's presenters, and running a start-menu session, SHALL load no `textual`
module.

#### Scenario: A fresh interpreter

- **WHEN** a fresh Python imports `fights.web.host` and `fights.present.start.screens` and runs the home in a session
- **THEN** no module whose name starts with `textual` is in `sys.modules`

### Requirement: The start menu at parity

The start menu SHALL be at parity in the browser: its cells equal Textual's (the renderer's test), its behaviour that
of its harness tests run through the web host, a browser smoke test driving it with keys and the mouse, a side-by-side
page of its screens signed off by the user, and its speed within the roadmap's budget against Textual's start menu
(start-up no slower; key to paint within one frame at p95).

#### Scenario: Keys and a click in Chromium

- **WHEN** the web start menu is open in Chromium (Playwright), `n` is pressed and New world's option is clicked
- **THEN** the next paints show the New list and then New world highlighted with the not-here-yet notification

### Requirement: Code regions

The protocol SHALL carry a `CodeEditor` component as a code region, the one region the client edits itself, and its
version SHALL go up one minor step with each change that adds to a code region (wave 6's `edit`, this change's
`wrap`). The server SHALL send a code region's rectangle, its text, the text's version, whether it has the focus,
whether its lines wrap at the region's width, and the keys the client must send on as `key` messages instead of
editing with them (Esc and the program's priority bindings); a new text SHALL come with a higher version. The client
SHALL send `edit` (the region, the version it edited, and its changes as from, to and inserted text) after each
change to the text; the host SHALL apply an `edit` of the current version to the component's text and give the
presenter `Changed` with the whole text, and SHALL drop an `edit` of an older version. A wrapping region SHALL break
its lines where Textual's soft-wrapped `TextArea` of the same width breaks them. The cells inside a code region SHALL
be left out of the region's patches; its border and title SHALL be cells like any region's.

#### Scenario: An edit reaches the presenter

- **WHEN** a code region holds `{"cost": 1}` at version 3 and the client sends `edit` at version 3 replacing the `1`
  with `2`
- **THEN** the presenter receives `Changed` with `{"cost": 2}` and the component's text is that

#### Scenario: A stale edit dropped

- **WHEN** the presenter sets a new text (version 4) while the client sends an `edit` at version 3
- **THEN** the edit is dropped, the text is the presenter's, and the client gets version 4's text

#### Scenario: Esc from the text

- **WHEN** the code region has the focus in the client and Esc is pressed
- **THEN** the client sends `key` `escape` and the text is unchanged

#### Scenario: A wrapping region

- **WHEN** a `CodeEditor` with `soft_wrap` 40 cells wide holds a 100-character sentence of words and is shown in
  Chromium
- **THEN** the server sent the region with `wrap` set, and the client's visual lines start at the same characters as
  those of Textual's `TextArea(soft_wrap=True)` 40 cells wide holding the same text

