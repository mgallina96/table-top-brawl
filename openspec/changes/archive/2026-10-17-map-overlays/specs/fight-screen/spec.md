## ADDED Requirements

### Requirement: Move, throw and push previews

The map SHALL mark, while a destination is set, the cells of the cheapest path from the actor to it (`∙`, on cells
with no content); while a throw or a ranged action at distance 2 or more is highlighted, the line from the actor's
cell after the move to the target (stopping at the first opaque cell); while a push is highlighted, an arrow in the
push's direction on the cell beyond the defender. A drag SHALL mark its path the same way. Paths SHALL come from the
engine's cheapest-first search without changing which cells are reachable.

#### Scenario: A path round the crowd

- **WHEN** the destination is past a crowd on the bar map
- **THEN** the marked path goes the way the engine's cheapest path goes

#### Scenario: A shove's arrow

- **WHEN** A is west of B and shove is highlighted
- **THEN** the cell east of B shows `→`

### Requirement: Threat and sight overlays

The fight screen SHALL offer, cycled by `O` (off, threat, sight, threat and sight; not in the footer; shown in the
sub-title and the legend; not saved), a threat tint on every cell some enemy of the actor who can act could attack next
turn (their reachable cells and the ring around them, and the cells they can see within reach of a ranged action;
stronger for two or more enemies), computed with the same reach the AI's exposure uses, and a sight dimming of every
cell the actor can't see, fighters and objects on them dimmed but drawn.

#### Scenario: Danger

- **WHEN** threat is on and an enemy with speed 4 stands 6 cells from the actor
- **THEN** the cells within that enemy's reach and its ring are tinted and the actor's far side is not

#### Scenario: Behind the wall

- **WHEN** sight is on and the actor stands in a store room of the warehouse
- **THEN** the hall beyond the room's wall is dimmed, and a fighter there is still drawn

### Requirement: Light sources

A tile or legend entry with `light: R` SHALL brighten the background of the cells it sees within R, fading with
distance, the brightest light winning; light SHALL be drawn only and SHALL change no rule.

#### Scenario: The fireplace

- **WHEN** the bar map (fireplace with light 4) is drawn
- **THEN** the cells it sees within 4 are lighter the closer they are

### Requirement: Fighters' state on the map

A fighter's label colour SHALL fade toward grey as their HP share falls (never more than 70% grey), and a cell with a
bleeding or pinned fighter SHALL carry a background marker (pinned winning) when no selection background is on it.

#### Scenario: Badly hurt

- **WHEN** a fighter is at a quarter of their HP
- **THEN** their label is drawn in a colour between their side's and grey

### Requirement: Rulers

`R` SHALL toggle coordinate rulers on the map pane's top and left edges (x and y of the window's cells), shown only
when the pane has room for them; a click SHALL still pick the cell under it.

#### Scenario: Reading a cell

- **WHEN** rulers are on and the window starts at 10,20
- **THEN** the top ruler starts at 0 for x 10 and the left ruler starts at 20, and clicking the cell under x 12, y 21
  picks 12,21
