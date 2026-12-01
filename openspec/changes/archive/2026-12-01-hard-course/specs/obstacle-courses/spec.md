## ADDED Requirements

### Requirement: The Gauntlet

The modern-city setting SHALL ship a map, The Gauntlet, and a scenario of the same name on it. The map has the course
on level 1 and the pits on level 0.

The course SHALL run from a start platform through three sections and a finish stretch:
- **Push plates:** a walkway with open air on both sides and spring plates that push into the air, some of them
  hidden.
- **Spiked pits:** holes of open air one to three cells wide over spikes, a ground cell with a `shoved` damage effect
  and an `enter` effect.
- **Pillars:** one-cell pillars with open air all round, with gaps of one and two cells.
- **Finish stretch:** a jump onto a push plate, then the finish zone.

Under each section SHALL be its own pit room on level 0. It is walled off from the other pit rooms, and its only stair
up ends on the platform that ends that section. Every cell of the room where a fall can land SHALL be connected by
walking to that stair. The scenario SHALL have a `finish` objective for `players` with the finish zone, and one to four
runner slots on the start platform. Map and scenario SHALL pass their lints with no errors and no warnings.

#### Scenario: Shipped and clean

- **WHEN** the shipped-data tests lint The Gauntlet map and scenario
- **THEN** they report no errors and no warnings

#### Scenario: Every fall leads back

- **WHEN** a fighter is put on any landing cell of a pit room
- **THEN** the path steps reach the stair of that room, and no cell of another pit room is reachable without going up
  a stair

#### Scenario: A fall loses the section, not the course

- **WHEN** a fighter falls into the pit room under the pillars and walks to its stair
- **THEN** the stair comes up on the platform that ends the pillars, before the finish stretch

#### Scenario: Somebody gets through

- **WHEN** The Gauntlet is auto-played with one AI runner with AGI 7 or more from the shipped roster for at most 40
  rounds with a fixed seed
- **THEN** the fight ends with the `finish` objective met, as a win or a loss
