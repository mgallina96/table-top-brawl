# obstacle-courses Specification

## Purpose
TBD - created by archiving change obstacle-courses. Update Purpose after archive.
## Requirements
### Requirement: The finish objective

A scenario objective SHALL accept `type` `finish` with a `zone` (required, written like any zone, an optional level),
an optional `side`, an optional `count` (at least 1) and an optional `text`. Its runners SHALL be the fighters of
`side` who aren't fixed (presets, slots and wave arrivals alike), or, with no `side`, every fighter in the fight who
isn't fixed. The scenario lint SHALL report a `finish` without a zone, or whose zone has no cell a fighter can stand
on, as an error.

#### Scenario: A course objective

- **WHEN** a scenario has `{"type": "finish", "side": "players", "zone": [30, 2, 31, 4, 1]}`
- **THEN** it loads, and every `players` fighter who isn't fixed is a runner

#### Scenario: A free-for-all race

- **WHEN** a `finish` objective has no `side` and the fight has three slot fighters of three sides and a blade trap
- **THEN** the three fighters are runners and the blade trap is not

#### Scenario: No zone

- **WHEN** a `finish` objective has no `zone`
- **THEN** the lint reports an error for it

### Requirement: Runners finish and leave

The system SHALL finish a runner who ends their own turn in the zone (as `reach` judges a cell in a zone) able to
act: record them with the current round in the scenario state's `finished` (in finishing order), before the
objectives are checked, and take them off the map the way a fighter who flees leaves: kept in the
fight state, out of the turn order, never targeted again. They SHALL not count as fled. Taking the turn back SHALL
restore them on the map and unrecord them; `finished` SHALL be kept in `fight.state` and restored on resume, a state
without it reading as none finished.

#### Scenario: Over the line

- **WHEN** in round 4 Aida Grassi, a runner, ends her turn inside the finish zone
- **THEN** `finished` is `[{"id": <her id>, "round": 4}]`, she is no longer on the map, and the turn order skips her

#### Scenario: Pushed in doesn't count

- **WHEN** Zoie Ross shoves Aida Grassi, a runner, into the finish zone on Zoie Ross's turn
- **THEN** Aida Grassi has not finished; she finishes if she ends her own next turn there

#### Scenario: Taken back

- **WHEN** the turn on which Aida Grassi finished is taken back
- **THEN** she stands on her cell before that turn and `finished` is empty

#### Scenario: Resumed

- **WHEN** a course with one runner finished is saved and resumed
- **THEN** that runner is still finished, with the same round, and off the map

### Requirement: When the finish is met

A `finish` objective SHALL be met when `count` runners have finished (when it has a `count`), else when every runner
has finished or can't act, fled or died: a win when at least one finished, a loss with "nobody made it" (or its
`text`) when none did. Its outcome SHALL carry the finish order `finish`: `[{id, name, round}]`, and its text SHALL
list it ("they made it: Aida Grassi in round 4, Zoie Ross in round 6"). With no `side`, the outcome's side SHALL be the
first finisher's.

#### Scenario: Everyone home

- **WHEN** a course has two runners, Aida Grassi finishes in round 4 and Zoie Ross in round 6
- **THEN** the fight ends at Zoie Ross's finish with the players' win, listing Aida Grassi in round 4 then Zoie Ross in
  round 6

#### Scenario: One down, one home

- **WHEN** of two runners, one finishes in round 5 and the other is down from a fall
- **THEN** the objective is met with the win, listing only the finisher

#### Scenario: Nobody made it

- **WHEN** the only runner of a course goes down before finishing
- **THEN** the objective is met as a loss with "nobody made it"

#### Scenario: First across wins

- **WHEN** a sideless `finish` with `count` 1 and three runners, and Pete Rammer finishes first
- **THEN** the fight ends with Pete Rammer's side winning and the order listing only him

### Requirement: Finished runners are not beaten

For every other objective, a finished runner SHALL count as standing and safe: `last_side` and `survive` SHALL count
them as able for their side, `defeat` SHALL not count them as beaten, `protect` SHALL not count them as down, and
`escape` SHALL not count them as fled. Objectives SHALL still be checked in list order, the first met ending the
fight.

#### Scenario: The chase

- **WHEN** in a scenario with `finish` for `players` and `last_side` for `guards`, both players finish and both
  guards are still standing
- **THEN** the fight ends with the players' win from `finish`, not with the guards' `last_side`

#### Scenario: Caught on the roofs

- **WHEN** in the same scenario both players go down before either finishes
- **THEN** the first objective in list order that is met ends the fight (the players' `finish` as a loss when it is
  listed first)

#### Scenario: The protected runner

- **WHEN** a `protect` objective names a preset who finishes
- **THEN** the protect objective is not met

### Requirement: A course needs no opponent

The scenario lint SHALL accept a scenario with a single fighter who isn't fixed, and with no opposing side, when it
has a `finish` objective. A course fight SHALL play turn after turn with one fighter: every turn of a lone runner
SHALL begin a new round.

#### Scenario: A lone runner

- **WHEN** a scenario has one slot of side `players`, no other fighter and a `finish` objective for `players`
- **THEN** the lint has no error, and the fight starts with the runner up

#### Scenario: Rounds of one

- **WHEN** a lone runner ends their first and second turns
- **THEN** the sub-title says "Round 3"

### Requirement: Shipped courses

The modern-city setting SHALL ship a Rooftops map (the street on the ground level; roofs on level 1 with gaps of open
air from one to four cells wide, fire escapes up from the street, crossable obstacles and trap cells on the roofs) and
two scenarios on it: Rooftop Run (a `finish` for `players`, one to four slots, no opponents) and Rooftop Chase (the
players' `finish` and two security guards, side `guards`, with their own objective). Both SHALL pass the scenario lint
with no errors and no warnings.

#### Scenario: Shipped and clean

- **WHEN** the shipped-data tests lint Rooftop Run and Rooftop Chase
- **THEN** they report no errors and no warnings

#### Scenario: Somebody makes it

- **WHEN** Rooftop Run is auto-played with one AI runner from the shipped roster for at most 30 rounds with a fixed
  seed
- **THEN** the fight ends with the `finish` objective met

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

