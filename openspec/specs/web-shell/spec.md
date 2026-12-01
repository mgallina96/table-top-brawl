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

