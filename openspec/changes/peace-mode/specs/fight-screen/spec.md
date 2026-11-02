## ADDED Requirements

### Requirement: The peace state

The fight screen SHALL have a peace state, saved with the fight and restored by a resume: the turn panel shows the
highlighted party fighter's peace options (move, talk, pick up, tend), the roster has no initiative order, and the keys
`F` (pick a fight, on a party fighter) and `L` (leave, when a party fighter stands on an exit cell) are shown in the
footer. Starting a fight SHALL leave the peace state on the same screen, everyone where they stood; the calm SHALL
return to it.

#### Scenario: Quit in peace

- **WHEN** the player quits the tavern in peace with Aida moved to the bar and resumes the chronicle
- **THEN** the tavern reopens in peace with Aida at the bar

#### Scenario: Quit mid-brawl

- **WHEN** the player quits during the tavern's fight in round 2 and resumes
- **THEN** the tavern's fight reopens in round 2, not in peace
