## ADDED Requirements

### Requirement: Groups in the world form

The editor's world form SHALL list each map's groups and edit a group's `id`, `name`, `scenario` (chosen among the
setting's scenarios), `home` (typed `x1,y1,x2,y2`), `at` (typed `x,y`, empty removes it), `count`, `pace`, `sight`,
`chase`, `when` and `respawn`, with the world lint live; New adds a group to the map in view, Delete removes it.

#### Scenario: A pack for the woods

- **WHEN** the user adds a group to `county` named "the wolves" with scenario Wolves in the Park and home `10,2,14,5`,
  and saves
- **THEN** the world file's `county` map has that group, and the world lint has no error about it
