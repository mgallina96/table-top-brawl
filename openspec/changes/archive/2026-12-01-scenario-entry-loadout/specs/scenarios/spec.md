## ADDED Requirements

### Requirement: A scenario fighter's loadout

A scenario preset and a wave fighter SHALL accept `holding` (one object record with no `at`), `pack` (a list of object
records) and `worn` (a list of object records tagged equipment), each replacing that part of what its sheet or creature
starts with in that scenario, and an entry without one of them SHALL keep that part as it is. A `holding` of `null`
SHALL be refused.

- **Clones:** every fighter a `count` makes SHALL get its own copy of the entry's loadout.
- **Waves:** a wave fighter SHALL arrive with its loadout, in a fight and in a simulated fight (`playout`), and a wave
  that comes again SHALL bring it each time.
- **The lint:** the scenario lint SHALL check a loadout as a sheet's starting one, counting the entry's `pack` and `worn`
  or, where it has none, its sheet's or creature's: a bulky object in the pack, a load over 2 × STR + 2, a pack on a
  non-humanoid, a worn object that isn't equipment, two pieces in one slot. A wave fighter's pack SHALL get no warning
  about an object with no `value`. A message that would repeat for each clone SHALL be reported once.

#### Scenario: Armed clones

- **WHEN** a preset has `"creature": "woman"`, `"count": 3`, a `zone` and `"holding"` a kitchen knife record
- **THEN** three women start the fight, each holding her own knife

#### Scenario: Only what's named changes

- **WHEN** a creature whose template has a bandage in its pack has a preset with `"holding"` a kitchen knife and no `pack`
- **THEN** it starts holding the knife with the bandage still in its pack

#### Scenario: Worn from the start

- **WHEN** a preset has `"worn"` a leather jacket record
- **THEN** it starts wearing the jacket, and the jacket counts toward its load

#### Scenario: A wave comes armed

- **WHEN** a wave fighter has `"creature": "woman"`, `"count": 2` and `"holding"` a kitchen knife record, and the wave
  comes in
- **THEN** both women who arrive hold a knife

#### Scenario: A repeating wave comes armed each time

- **WHEN** that wave has `"times": 2` and `"every": 8` and comes in the second time
- **THEN** both women of the second arrival hold a knife

#### Scenario: A simulated wave

- **WHEN** a `playout` of that scenario brings the wave in
- **THEN** the arrivals' status holds the knife

#### Scenario: A sheet in a wave

- **WHEN** a wave fighter has a `sheet` and a `pack`
- **THEN** that fighter arrives with that pack and not their sheet's own

#### Scenario: A bad holding

- **WHEN** a preset's `holding` is `null`, or an object with an `at`
- **THEN** the scenario is refused, naming `holding`

#### Scenario: Too much to carry

- **WHEN** a wave fighter's `pack` and `worn` weigh more than its creature's 2 × STR + 2
- **THEN** the scenario lint reports the load, naming the fighter

#### Scenario: Armour that isn't

- **WHEN** a preset's `worn` holds a kitchen knife
- **THEN** the scenario lint reports that it isn't equipment

#### Scenario: Said once

- **WHEN** a preset with `"count": 6` has a `worn` holding two pieces for the head
- **THEN** the scenario lint reports that problem once
