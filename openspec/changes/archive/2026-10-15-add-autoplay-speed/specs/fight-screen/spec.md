## ADDED Requirements

### Requirement: Auto-play delay

The fight screen SHALL play each auto turn after a per-fight delay in seconds (`FightApp.delay`), set at the start
with `--delay SECONDS` (a finite number >= 0; the default is `fight.DELAY`, 0.8; a negative or non-numeric value is a
usage error) and changed while the fight runs with `+` (faster) and `-` (slower), which step through the ladder
0, 0.2, 0.4, 0.8, 1.5, 3, 6. From a value off the ladder a key SHALL go to the nearest ladder value in its direction,
and at the end of the ladder it SHALL leave the delay as it is and say so. Every change SHALL be logged, notified and
saved to `fight.settings`. A change SHALL apply from the next auto turn scheduled; one already scheduled plays at the
old delay. A delay of 0 SHALL play the next auto turn as soon as the screen can.

#### Scenario: Faster and slower

- **WHEN** the delay is 0.8 and the user presses `+` and then `-` twice
- **THEN** the delay is 0.4, then 0.8, then 1.5, each change logged

#### Scenario: End of the ladder

- **WHEN** the delay is 0 and the user presses `+`
- **THEN** the delay stays 0 and a notification says it is already as fast as it goes

#### Scenario: Option off the ladder

- **WHEN** the fight starts with `--delay 1` and the user presses `+`
- **THEN** the delay is 0.8

#### Scenario: Invalid option

- **WHEN** `fight.py` is started with `--delay -1`
- **THEN** it exits with a usage error and no fight starts

#### Scenario: Already scheduled turn

- **WHEN** an auto turn is scheduled with a 3 s delay and the user presses `+`
- **THEN** that turn still plays after its 3 s, and the next auto turn is scheduled with 1.5 s

### Requirement: Auto-play delay is visible

The sub-title SHALL show the current delay (for example `AI delay 0.8 s`) while at least one fighter is AI-played, and
SHALL show it updated after each change.

#### Scenario: Shown with an auto fighter

- **WHEN** Wolf is an auto fighter and the delay is 0.8
- **THEN** the sub-title contains `AI delay 0.8 s`

#### Scenario: No auto fighters

- **WHEN** nobody is AI-played
- **THEN** the sub-title does not mention the delay

### Requirement: Auto-play delay is saved with the fight settings

The saved fight settings (`fight.settings`) SHALL include `delay`, and `--resume` SHALL restore it; `--delay` given
with `--resume` SHALL win over the saved value. A settings file without the entry SHALL load with the default delay.

#### Scenario: Resume keeps it

- **WHEN** a fight whose delay was set to 0.2 is resumed with `--resume DIR`
- **THEN** the delay is 0.2 again

#### Scenario: Option wins

- **WHEN** a fight saved with delay 0.2 is resumed with `--resume DIR --delay 3`
- **THEN** the delay is 3

#### Scenario: Older settings

- **WHEN** a `fight.settings` written before this change is resumed
- **THEN** the delay is 0.8
