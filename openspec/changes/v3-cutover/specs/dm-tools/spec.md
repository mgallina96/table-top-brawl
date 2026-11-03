## MODIFIED Requirements

### Requirement: The DM app

`uv run fight --dm <chronicle folder>` SHALL serve the chronicle in DM mode to every tab of a server of its own: the
world screen in the DM view, which can't be turned off, with `M`, `R` and `E`, and no player commands bound. While a
tab is connected it SHALL keep a heartbeat file `chronicle.dm` (rewritten every 10 seconds, removed on exit, stale
after a minute), so a closed tab goes stale as a closed terminal did. A player's world screen on the same chronicle,
in a tab of the same server or of another, that sees a fresh heartbeat SHALL refuse `D` ("the DM is at the table") and
show "DM present" in its title. Each side SHALL pick up the other's entries through the chronicle's refresh. While the
party is in a fight, the DM app SHALL show "the party is in <place>" and keep the commands that don't touch the party.

#### Scenario: Two terminals

- **WHEN** a DM app (`fight --dm`, started in one terminal) and a player's world screen (`fight --resume`, in another)
  are open on one chronicle and the DM gives Aida Grassi painkillers
- **THEN** after the player's next refresh, the party panel shows them, and the player's log tells it

#### Scenario: No peeking

- **WHEN** the DM app's heartbeat is fresh and the player presses `D`
- **THEN** the DM view stays off and the screen says "the DM is at the table"

#### Scenario: The DM left

- **WHEN** the heartbeat file is older than a minute
- **THEN** the player's `D` works again

#### Scenario: A player move under the DM's eyes

- **WHEN** the player moves the party while the DM app is open
- **THEN** after the DM app's next refresh, its map shows the party where it moved

#### Scenario: The DM in a browser

- **WHEN** the DM app runs in a browser tab and a player's world screen is open on the same chronicle in another tab
- **THEN** the player's title says "Brawl · DM present" and `D` says "the DM is at the table"
