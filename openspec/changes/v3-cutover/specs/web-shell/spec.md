## MODIFIED Requirements

### Requirement: The layout engine

`fights.present.layout` SHALL give every component of a view its rectangle in cells for a screen size, from the kit's
style subset: sizes in cells, `fr`, `%` and `auto`, minimum and maximum sizes, margins, padding, a pane's border,
`align`, `text-align`, `dock`, `display` and scrolling. For every start-menu screen at 160×45, 120×40 and 100×30, each
component's rectangle SHALL equal the region Textual gave its widget, as frozen in `tests/__snapshots__/` before
Textual was removed (the `web-app` capability's frozen references).

#### Scenario: The home at three sizes

- **WHEN** the home's view is laid out at 160×45, 120×40 and 100×30
- **THEN** the title, the two buttons, the setting line and the message line have, at each size, the regions frozen
  from the Textual home

### Requirement: The renderer draws as Textual draws

`fights.present.render` SHALL draw a laid-out view into cells (a character, a foreground and background colour, and
bold, italic, underline and strike) as Textual's widgets drew them under `textual-dark`: panes with their round
border and title (and the focus colour), buttons (their variant, focus and hover), option lists and selection lists
(the highlight with and without focus, a hovered option, a disabled one, the ticks, the scrollbar when the options
overflow), the header, the footer's keys, static text, a text field with its cursor, a toast, and a modal's backdrop
blended over the screen beneath. For the home, the New and Resume lists, the setting picker, the fighter picker, the
tournament picker, the Load box, the question box, a warning toast and the keys screen, the renderer's cells SHALL
equal, cell for cell, Textual's screen as frozen in `tests/__snapshots__/` before Textual was removed.

#### Scenario: The Resume list, focused and overflowing

- **WHEN** Resume lists more runs than fit, the third highlighted, at 120×40
- **THEN** every cell the renderer draws (the list's border and title in the focus colour, the highlighted option, the
  scrollbar, the details pane, header and footer) equals the frozen cell of Textual's screen

#### Scenario: A modal over the list

- **WHEN** the Load box is open over the Resume list at 160×45
- **THEN** the renderer's cells equal the frozen ones, the backdrop's blended colours included

#### Scenario: A toast

- **WHEN** a warning notification "nothing to resume yet" is shown on the home at 160×45
- **THEN** the toast's cells equal the frozen ones Textual drew for it

## REMOVED Requirements

### Requirement: The start menu at parity

**Reason**: Parity was the gate for leaving Textual; the cut-over closes it, and Textual's start menu, the side-by-side
page and the Textual half of `tests/bench_ui.py` are gone.

**Migration**: The cells and rectangles are held by the frozen references (`The renderer draws as Textual draws`,
`The layout engine`), the behaviour by the start menu's harness tests, the browser by the start menu's smoke test
(`web-app`: A browser smoke test per screen), and the speed by `tests/bench_ui.py`'s web rows against the Textual
figures kept in `docs/dev/web.md`.

### Requirement: The start menu in the browser

**Reason**: Its text and scenarios were about `fight --web` and the screens not yet in the web version; with the web the only front end and every screen in it, the requirement is restated without them.

**Migration**: "The start menu served by `fight`" (below) holds the same start menu, served by `uv run fight` with every choice opening its screen.

## ADDED Requirements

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
