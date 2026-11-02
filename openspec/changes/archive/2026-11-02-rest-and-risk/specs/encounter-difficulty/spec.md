## ADDED Requirements

### Requirement: The party zone in a playout

A playout of a scenario with a `party_zone` SHALL place the party as a world's random encounter does: every member (up
to the zone's free cells, the slots only naming the party's side) on a free standable cell of the zone, picked in
party order by the roll `camp_cell` with the run's dice (without dice, the first free cells in row order), so a
scenario's difficulty is the difficulty of meeting it as an encounter. A scenario without one SHALL place the party in
its slots as before.

#### Scenario: Rated as it is met

- **WHEN** Road Ambush (`party_zone` 2,2 to 4,3) is set up for Aida Grassi and Zoie Ross with `camp_cell` rolling 6
  then 1
- **THEN** Aida stands at 4,3 and Zoie at 2,2; without dice, at 2,2 and 3,2
