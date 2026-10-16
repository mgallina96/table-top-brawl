## ADDED Requirements

### Requirement: Scenarios place features and objects

The scenario for an action SHALL put the defender next to a cell with every `target_near` tag and the attacker next
to one with every `self_near` tag (the arena's walls and door, or a feature cell added to a copy of the map when the
arena lacks the tag), an object to pick up next to the attacker, a straight run-up of 2 cells for `charge` actions,
and SHALL note each assumption. The exact odds SHALL take a `flanked` option adding the flanking bonus.

#### Scenario: Wall slam

- **WHEN** wall_slam is analysed
- **THEN** the defender stands next to the arena's wall and the notes say "defender next to the wall"

#### Scenario: Bark rub

- **WHEN** bark_rub is analysed on the arena, which has no tree
- **THEN** a tree cell is added next to the attacker and the action isn't blocked
