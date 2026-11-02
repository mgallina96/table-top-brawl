## ADDED Requirements

### Requirement: NPC checks

The world lint SHALL refuse: an NPC whose `sheet` or `creature` doesn't resolve; a `home` naming a place the world
doesn't have, a preset its scenario doesn't have, or two NPCs on the same preset; an `at` cell that isn't standable
on the place's map; a dialogue whose `start` or a `go` names no node, with a duplicate node id, or with an effect of
an unknown kind or with an argument that doesn't resolve (an object, a place); a shop as the shop requirements say.
It SHALL warn about a flag tested but never set and a flag set but never tested.

#### Scenario: A home that isn't there

- **WHEN** an NPC's home is `{"place": "cellar", "preset": "barman"}` and the world has no place `cellar`
- **THEN** the lint fails with "npcs: vince: home: unknown place 'cellar'"

#### Scenario: A flag nobody sets

- **WHEN** a choice needs the flag `knows_the_password` and no effect sets it
- **THEN** the lint warns "flag 'knows_the_password' is tested but never set"
