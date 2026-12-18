# web-shell Specification

## Purpose
TBD - created by archiving change web-shell. Update Purpose after archive.
## Requirements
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

### Requirement: The start menu served by `fight`

`uv run fight` with no target SHALL serve the start menu to a browser tab through the web host, with `fight`'s folder
and setting flags and `--port`, `--lan` and `--no-browser` (the `web-app` capability), and open the browser unless
`--no-browser`. Every key, message and result of the start menu SHALL be those of the `fight-screen` start-menu
requirements. Every choice SHALL open its screen in the tab: New fight, New scenario and Resume of a fight's folder
(the `web-fight` capability), New tournament, New campaign and Resume of their folders (the `web-campaign-tournament`
capability), New world, Resume of a chronicle and `l` on a chronicle (the `web-world` capability); no choice SHALL
notify that it isn't in the web version.

#### Scenario: The home in a tab

- **WHEN** `fight --no-browser --port 8766` runs and a client connects at 160×45
- **THEN** the first screen is the start menu's home, with the title, New focused and Resume beside it

#### Scenario: Every choice is here

- **WHEN** in the start menu New is opened and New fight, New scenario, New tournament, New campaign and New world are
  chosen in turn, Esc coming back after each
- **THEN** the fighter picker, the scenario picker, the tournament list, the campaign list and the world picker are
  shown in turn, and no notification says "isn't in the web version yet"

#### Scenario: A chronicle's saves from the menu

- **WHEN** in the start menu Resume is opened, a chronicle with a quick-save is highlighted and `l` is pressed
- **THEN** its Load screen is shown with the quick-save listed, and Enter then `y` resume the chronicle at the
  quick-save on its world screen

