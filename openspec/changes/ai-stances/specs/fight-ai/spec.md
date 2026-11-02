## ADDED Requirements

### Requirement: Harmless foes come last

The AI SHALL leave out of its live foes every enemy whose attitude is `passive`, `avoiding` or `follow` while any
other live foe is on the map. Once none is left, those enemies SHALL count as live foes again, within the actor's
lethality.

#### Scenario: The thug ignores the bystander

- **WHEN** an aggressive thug has a passive woman two cells away and an aggressive brawler six cells away
- **THEN** the thug's live foes are only the brawler, and its move ends nearer the brawler

#### Scenario: Nobody else left

- **WHEN** the brawler is down and the thug's lethality is down
- **THEN** the passive woman is among the thug's live foes

### Requirement: Playouts respect attitudes

The AI's playouts SHALL play every fighter at their own attitude, read from the same overrides as the actor's.

#### Scenario: No fear of a bystander

- **WHEN** the AI plays out a move of a thug next to a passive man
- **THEN** in every rollout the man makes only harmless moves
