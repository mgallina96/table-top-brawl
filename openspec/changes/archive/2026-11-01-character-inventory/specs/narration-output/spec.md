## ADDED Requirements

### Requirement: The pack in words

The system SHALL tell `ItemDrawn` in the beat as "<actor> draws the <item>", adding ", putting the <other> away" when
something was stowed in the same step; `ItemStowed` as "<actor> puts the <item> away" from the hand and "<actor> grabs
the <item> and stashes it" from the ground; and `PackDropped` as "<actor>'s things spill on the floor". None of them
SHALL add a summary notice, and the words SHALL contain no digits.

#### Scenario: A swap in words

- **WHEN** Aida draws the kitchen knife while holding a baseball bat
- **THEN** the beat says "Aida draws the kitchen knife, putting the baseball bat away"

#### Scenario: Loot in words

- **WHEN** Aida stashes a bandage from the floor
- **THEN** the beat says "Aida grabs the bandage and stashes it" and the summary says nothing of it
