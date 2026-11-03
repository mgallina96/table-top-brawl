## ADDED Requirements

### Requirement: Trading in peace

In peace a party fighter who is up SHALL be able to trade (`T`) with one of their trade partners (`trade`), the panel
listing them when there are several. A settled trade SHALL be one entry of the place's fight log and one `trade`
chronicle entry; it SHALL not end a turn, roll anything or start a fight.

#### Scenario: A round at the bar

- **WHEN** in peace Aida buys a hip flask from the barman and closes the panel
- **THEN** she has the hip flask, no initiative is rolled, and the chronicle has a `trade` entry

### Requirement: The place remembers what its people carry

The place's facts SHALL keep `packs`: for each preset present and alive at `calm`, `leave_place` or a lost
`place_result`, its held object and its pack. On a later visit each remembered preset SHALL start with that held
object and pack instead of its starting ones. The load check SHALL drop the packs of presets the scenario no longer
has.

#### Scenario: Sold out

- **WHEN** Aida bought the barman's only painkillers, the party left and comes back
- **THEN** the barman has no painkillers and has the money Aida paid
