## REMOVED Requirements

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
