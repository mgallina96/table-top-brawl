# side-overlay Specification

## Purpose
TBD - created by archiving change side-overlay. Update Purpose after archive.
## Requirements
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

In the fight and in the replay viewer, ctrl+i SHALL turn the side overlay on and off in the browser, with no message, and the map's border SHALL say when
it is on by the key ("sides"). The state SHALL not be saved with the fight.

#### Scenario: Toggled

- **WHEN** the player presses ctrl+i in a fight, and again
- **THEN** the overlay shows, then doesn't, and the map's border says so in between

#### Scenario: In the replay

- **WHEN** the replay viewer's user presses ctrl+i
- **THEN** the overlay shows on its map

### Requirement: On while the player picks a target

The overlay SHALL show, whatever the key says, while the fighter whose turn it is is not played by the AI and a pick
is under way: an aimed area action is highlighted (`aiming()`), the target list is open, or the highlighted action
takes an opponent. Once no pick is under way it SHALL show only if the key says so. During a turn the AI plays it
SHALL show only if the key says so.

#### Scenario: Aiming

- **WHEN** the player's fighter highlights acid splash (an aimed cone), the overlay being off
- **THEN** the overlay shows; and when they highlight a self action instead, it doesn't

#### Scenario: Not for the AI

- **WHEN** an AI-played fighter's turn picks an area action, the overlay being off
- **THEN** the overlay doesn't show

#### Scenario: The key wins after the pick

- **WHEN** the overlay is on by the key and the player picks a target and acts
- **THEN** the overlay is still on afterwards

### Requirement: Controls stay on top

Whether the overlay shows or not, the client SHALL draw the cursor's, the destination's and the aim's cells and the
move, path and target previews on the overlay canvas too, so fog, flames and stains never cover them. The acting
fighter's highlighted cells SHALL be drawn there only while the overlay shows; with it off the actor SHALL be the
world's, shaded and fogged as everyone (only an AI-played turn, since the overlay shows while the player picks).

#### Scenario: The actor in the fog

- **WHEN** the acting fighter stands under fog with the overlay off
- **THEN** the overlay canvas holds nothing on their cells; and with the overlay on, it holds their highlighted cell
  as the map draws it

### Requirement: The actor's look

The server SHALL flag the acting fighter's cells ACTOR (4096) for a client with ground layers. The client SHALL paint
an ACTOR cell's background (the highlight) again after the floor's layers (the marks, the films and spills, the
bodies, their glow), so the highlight is over them; draw its label or its figure without the fighter's soil (clean
while they act, the soil back once their turn is over); and leave it on the map's canvas, under the light and the
fog, so it is shaded as everything is.

#### Scenario: Over the blood

- **WHEN** the acting fighter stands on a blood pool
- **THEN** their cell is painted with the marks, then the marks' light, then their highlight, then their label

#### Scenario: Clean while acting

- **WHEN** a fighter soiled with blood, drawn as a label or as a figure, is the acting fighter
- **THEN** their label or figure is drawn without the stain

#### Scenario: Only the actor

- **WHEN** another fighter stands on a blood pool
- **THEN** their cell gets no second background

#### Scenario: On the wire

- **WHEN** a layers session draws the fight
- **THEN** the actor's cells, and no other, carry ACTOR; a session without ground layers sends no cell with it

#### Scenario: An aim through flames

- **WHEN** an aim preview's cells are under a fire effect
- **THEN** the aim's cells are drawn on the overlay canvas

