## MODIFIED Requirements

### Requirement: The side overlay on the wire

For a client with ground layers, each `living` entry of the map node SHALL carry the fighter's side colour (as the
label is coloured) and their label's text, and the node SHALL carry `picking`, true while the player picks a target (On while the player picks a target). A
node for a client without ground layers SHALL carry neither.

#### Scenario: On the wire

- **WHEN** the player aims in a layers session's fight, with a fighter of the first side labelled "Ai"
- **THEN** the map node has `picking` true and that fighter's `living` entry carries the first side's colour and
  "Ai"

#### Scenario: Not for an old client

- **WHEN** a player aims in a session without ground layers
- **THEN** its map node has no `picking`

### Requirement: The side overlay drawn above everything

While the overlay shows (by the key or by `picking`), the client SHALL draw every `living` fighter's label again on a canvas above every other of
the map (the fog's included): its text in the side colour, bold, with a dark keyline and a glow of that colour; a
fighter drawn as a figure SHALL get its figure's shape filled faintly in the side colour, with the keyline and the
glow along its outline. The overlay SHALL draw no soil, no shade and no fog, and nothing for bodies lying on the
floor. While it doesn't show the overlay SHALL draw no label and no figure.

#### Scenario: Through the dirt

- **WHEN** a fighter whose label is fully coated in blood stands on a blood pool and the overlay is on
- **THEN** the overlay canvas holds their label's characters in their side colour, with a keyline, over the stains

#### Scenario: Through fog and shade

- **WHEN** a fighter stands in shade under fog and the overlay is on
- **THEN** their label on the overlay canvas is in their full side colour

#### Scenario: A figure

- **WHEN** the cyclops, drawn as an icon, is in a fight with the overlay on
- **THEN** the overlay canvas holds its figure's outline in its side colour, and nothing in the cells around it

#### Scenario: The dead get none

- **WHEN** a fighter lies dead on the map and the overlay is on
- **THEN** the overlay draws nothing on their body's cells

#### Scenario: Off

- **WHEN** the overlay is off
- **THEN** the overlay canvas holds no label and no figure

### Requirement: The key

In the fight and in the replay viewer, `S` SHALL turn the side overlay on and off in the browser, with no message, and the map's border SHALL say when
it is on by the key ("sides"). The state SHALL not be saved with the fight.

#### Scenario: Toggled

- **WHEN** the player presses `S` in a fight, and again
- **THEN** the overlay shows, then doesn't, and the map's border says so in between

#### Scenario: In the replay

- **WHEN** the replay viewer's user presses `S`
- **THEN** the overlay shows on its map
