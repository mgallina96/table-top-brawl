## MODIFIED Requirements

### Requirement: Picking a fight

`P` on a party fighter who is up SHALL open the actions a turn would offer them. Playing an opponent action from it
SHALL start the fight: a `brawl` entry (`how: attack`), initiative rolled for everyone present, then the action played
first as the opening blow, outside the initiative order, with its usual effects (`provoked_by` included); turns then
follow the initiative order from its top.

#### Scenario: A punch at the bar

- **WHEN** in peace Aida Grassi, next to the bouncer, picks a fight and jabs him with `{"attack": 9}`
- **THEN** the jab resolves first, the bouncer's `provoked_by` holds Aida, initiative is rolled, and the chronicle's
  last entry is a `brawl` by Aida

### Requirement: Trading in peace

In peace a party fighter who is up SHALL be able to trade (`B`) with one of their trade partners (`trade`), the panel
listing them when there are several. A settled trade SHALL be one entry of the place's fight log and one `trade`
chronicle entry; it SHALL not end a turn, roll anything or start a fight.

#### Scenario: A round at the bar

- **WHEN** in peace Aida buys a hip flask from the barman and closes the panel
- **THEN** she has the hip flask, no initiative is rolled, and the chronicle has a `trade` entry
