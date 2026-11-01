# area-actions Specification

## Purpose
TBD - created by archiving change area-actions. Update Purpose after archive.
## Requirements
### Requirement: Area actions and their shapes

An action SHALL accept `target: "area"` with an `area` of `shape` (`burst`, `around`, `line` or `cone`), `size` (at
least 1) and, for a burst only and required there, `aim_range` (at least 1). Its cells SHALL be, by Chebyshev
distance on the origin's level:
- burst: the cells within `size` of the aimed cell, which SHALL be within `aim_range` of the actor and seen by them;
- around: the cells within `size` of any cell of the actor, the actor's own cells excluded, with no aim;
- line: the first `size` cells of the straight walk from the actor toward the aimed cell, stopping before the first
  blocking cell;
- cone: the cells within `size` of the actor whose direction from the actor is at most 45° from the aimed cell's.
A cell SHALL be in the area only when the area's origin (the aimed cell for a burst, else the actor) sees it.
Nothing SHALL remain on the cells afterwards.

#### Scenario: A burst of one

- **WHEN** a burst of size 1 is aimed at 5,5 on open floor
- **THEN** its cells are the nine cells from 4,4 to 6,6

#### Scenario: Out of throwing range

- **WHEN** a burst with `aim_range` 6 is aimed at a cell 7 cells from the actor
- **THEN** it is refused ("too far to aim")

#### Scenario: The wall shields

- **WHEN** a burst of size 3 is aimed at 5,5 and a wall runs from 7,3 to 7,7
- **THEN** 8,5 is not in the area, and 6,5 is

#### Scenario: Down the corridor

- **WHEN** a line of size 4 from an actor at 2,2 is aimed at 9,2 and 5,2 is a wall
- **THEN** its cells are 3,2 and 4,2

#### Scenario: The breath's wedge

- **WHEN** a cone of size 2 from an actor at 5,5 is aimed at 8,5
- **THEN** 6,5, 7,5, 6,4, 6,6, 7,4, 7,6, 7,3 and 7,7 are in it, and 5,3, 5,6, 6,3 and 4,5 are not

#### Scenario: Around a big actor

- **WHEN** a large actor at 5,5 makes an around of size 1
- **THEN** the area is the twelve cells around 5,5 to 6,6, and none of the actor's own cells

### Requirement: Who an area catches

An area SHALL catch, once each, every fighter but the actor who is alive, placed and not fled, fixtures and the
actor's allies included, whose footprint meets the area's cells, in the order nearest the area's origin first, then by top-left cell (row,
then column). An area action catching nobody SHALL be refused ("nobody in the area").

#### Scenario: Friends in the blast

- **WHEN** A lobs a burst of 1 at 5,5 with its foe B at 5,5 and its ally C at 6,6
- **THEN** B and C are caught, B first

#### Scenario: A big fighter caught once

- **WHEN** a burst of 1 at 3,3 covers two cells of a large cyclops at 4,4
- **THEN** the cyclops is caught once

#### Scenario: Nobody there

- **WHEN** A makes a sweep around 1 with nobody next to them
- **THEN** it is refused ("nobody in the area")

### Requirement: One attack, a defense each

An area action SHALL roll one `attack` die for the actor, with the actor's own attack modifiers and no flanking or
charge, and then for each caught fighter in order a `defense` die on that fighter, with their own defense modifiers,
stance, and the cover, darkness and high ground judged from the area's origin; each SHALL be reported as its own
`Attacked`. Each caught fighter's margin SHALL decide for them whether they are hit or crit and which `min_margin`
tiers apply. The damage SHALL be rolled once, the roll `damage` on the first fighter hit, and dealt to each fighter hit
with their own soft ground and held-object extras.

#### Scenario: Some hit, some clear

- **WHEN** A sweeps (STR 6 against AGI) around 1 with B (AGI 4) and C (AGI 8) next to them, with `{"attack": 6,
  "defense:B": 3, "defense:C": 7, "damage": 4}`
- **THEN** B is hit and loses the damage, C is not hit, and the outcome has two `Attacked` with the same attack total

#### Scenario: A crit for one

- **WHEN** a sweep whose `on_crit` makes the defender prone beats B by 6 and C by 2
- **THEN** B is prone and C is not, and both are hit

#### Scenario: Cover from the burst

- **WHEN** a burst aimed at 5,5 catches B at 6,5 behind a low wall between 5,5 and 6,5, and C at 4,5 in the open
- **THEN** B's defense has the cover part and C's has none

### Requirement: Steps in an area action

An area action SHALL apply the steps on the defender (`damage`, `condition` and `remove` on the target, `push`,
`heal`) to each fighter hit in the catch order, a `push` moving them away from the area's origin; the steps on the
actor SHALL apply once after them; `on_miss` SHALL apply once when nobody was hit. `throw_held` SHALL leave the held
object on the aimed cell, hit or miss, and `break_held` SHALL break it when anyone was hit. An area action SHALL be
invalid with any of the steps `clinch`, `unclinch`, `slip_away`, `throw`, `drag`, `submission`, `break_holds`,
`compel`, `disarm`, `flee`, `close_in`, `dash`, `disengage`, `pick_up`, `use_held` or `catch_breath`, with a `range`,
or with a requirement on the target (`target_*`, `not_in_reach`, `clinched`, `target_pinned_by_self`).

#### Scenario: A shove for everyone

- **WHEN** an around of 1 with a `push` of 1 hits B east of the actor and C north of them
- **THEN** B moves 1 cell east and C 1 cell north

#### Scenario: A firebomb lobbed

- **WHEN** A lobs a molotov (burst 1, `throw_held`, damage held, `break_held`) at 5,5, hitting B and missing C
- **THEN** B takes the damage and is burning, C is not, the molotov is gone, and A holds nothing

#### Scenario: The same as one target

- **WHEN** an area action catches only B, and the same steps as an opponent action are used on B with the same dice
- **THEN** the two outcomes' events after the attack and the states after are the same

#### Scenario: No clinching a crowd

- **WHEN** an action with `target: "area"` has a `clinch` step
- **THEN** it is rejected, naming the step

### Requirement: Common area actions

The common actions SHALL include `sweep` ("sweep the crowd": strike, area around 1, cost 3, STR against AGI with −1
to hit, humanoids, 1d6 STR damage on a hit, prone on a crit) and `lob_firebomb` ("lob a firebomb": improvised, area
burst 1 with `aim_range` 6, cost 2, AGI against AGI, humanoids holding a `molotov`, thrown hit or miss, held damage and
the bottle broken on a hit). `throw_firebomb` SHALL be unchanged.

#### Scenario: Sweep needs company

- **WHEN** A, humanoid, has two foes next to them
- **THEN** `sweep` is legal and catches both

#### Scenario: Lobbed, not thrown

- **WHEN** A holds a molotov with foes B and C next to each other 4 cells away
- **THEN** `lob_firebomb` aimed between them catches both, and `throw_firebomb` at B still catches only B

