## ADDED Requirements

### Requirement: Terrain on the map pane

The map pane's legend SHALL mark a slow feature with its cost ("a crowd (slow 2)") and a crossable one with its cost
("the bar (climb 3)"). When a destination is set, the details SHALL say, after "Moves to X,Y", the features with
effects the move enters or ends on and what they may do ("through the chairs: AGI 6 or prone"; "on broken glass:
bleeding"). Shading SHALL show only the cells within the actor's budget with costs counted.

#### Scenario: The legend

- **WHEN** the fight is on `maps/bar.json`
- **THEN** the legend lists "a crowd (slow 2)" and "the bar (climb 3)"

#### Scenario: A risky path

- **WHEN** the user picks a destination past the chairs
- **THEN** the details say "through the chairs: AGI 6 or prone"
