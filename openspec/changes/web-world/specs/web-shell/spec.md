## MODIFIED Requirements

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
