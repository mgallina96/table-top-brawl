## MODIFIED Requirements

### Requirement: What peace offers

In peace a party fighter who is up SHALL be offered: moving; talking to a preset with a `greeting` who is up and at
striking or clinch distance; picking up an object as the rules allow it outside a turn; trying the lock of, looting
and putting into a container within reach (`unlock`, `loot`, `put_in`); and the limited recovery actions the world
map's `use` offers, played through the rules on the place's state, charges spent, with no turn ended. No opponent
action SHALL be offered except through picking a fight.

#### Scenario: A kit at the bar

- **WHEN** in peace Zoie Ross holds a first aid kit and Aida Grassi, next to her, has a knockdown
- **THEN** Zoie can use the kit on Aida, Aida has no knockdown, and no initiative is rolled

#### Scenario: No jab in peace

- **WHEN** in peace the player opens a party fighter's actions
- **THEN** no opponent action is listed

#### Scenario: The till behind the bar

- **WHEN** in peace Aida Grassi stands next to the tavern's till, which is locked, and opens her actions
- **THEN** `unlock` is offered, and after it succeeds `loot` is offered on the till's money

## ADDED Requirements

### Requirement: The place remembers its containers

A container in a peaceful place SHALL be remembered as part of the place's `ground`: its contents, its `lock` or its
absence and its `tried`, as they were at the last `calm`, `leave_place` or lost `place_result`.

#### Scenario: The till stays empty

- **WHEN** the party emptied the tavern's till and left, and comes back
- **THEN** the till is behind the bar with no contents and no lock
