# area-precision Specification

## Purpose
TBD - created by archiving change area-precision. Update Purpose after archive.
## Requirements
### Requirement: The distance rule

The system SHALL compute a precision DC and a spread radius from a distance `d` in cells: the DC is
2 + 2 × min(d, 4) + ⌊max(0, d − 4) ÷ 6⌋ and the spread is 1 + ⌊max(0, d − 8) ÷ 8⌋. A jump's precision check SHALL
use this DC with its length as `d`, and its one-cell error SHALL stay as it is, so a jump of up to 4 cells plays exactly as before (a longer one, which no sheet can
make today, gets the gentler DC of the rule).

#### Scenario: Near and far

- **WHEN** the rule is asked for 2, 12, 24 and 40 cells
- **THEN** the DCs are 6, 11, 13 and 16 and the spreads 1, 1, 3 and 5

#### Scenario: Jumps unchanged

- **WHEN** a jump of 3 cells draws its precision check
- **THEN** its DC is 8, as before this change

### Requirement: An aimed area's precision check

An area action aimed at a cell (a `burst`) SHALL draw `area_precision` before its contest: a d10 plus the action's
attack stat (none when the action has no roll), the action's `precision` and the held weapon's `precision`, against
the DC of the distance from the actor's nearest cell to the aimed cell. Met, the area SHALL land on the aimed cell.
Failed, `area_scatter` SHALL pick uniformly among the cells within the spread of the aimed cell (Chebyshev, the
aimed cell excluded) that are on the map, on its level and not blocking, drawn only when there are two or more; with
none the aimed cell SHALL stand. The area's cells SHALL then be those of the landing cell, and the area SHALL be
resolved from there as before. The landing need not be seen by the actor nor within `aim_range`. A `line`, a `cone`
and an `around` SHALL draw no precision check.

#### Scenario: On the mark

- **WHEN** an actor (TEC 9) aims a burst 12 cells away and `area_precision` rolls 3 (12 against 11)
- **THEN** the area lands on the aimed cell

#### Scenario: Wide of the mark

- **WHEN** an actor (TEC 5) aims a burst 24 cells away at 30,10 and `area_precision` rolls 2 (7 against 13)
- **THEN** `area_scatter` picks among the free cells within 3 of 30,10, and the area's cells are those around the
  cell it picks

#### Scenario: The dice order

- **WHEN** an aimed burst fails its precision check with a scripted RNG
- **THEN** the dice are drawn as `area_precision`, `area_scatter`, then the area's attack and defense dice

#### Scenario: A cone doesn't drift

- **WHEN** an actor uses a cone area
- **THEN** no `area_precision` is drawn

### Requirement: Precision modifiers

An action and an object SHALL accept an optional integer `precision` (−5 to 5, default 0). An aimed area's
precision check SHALL add the action's and the held weapon's; a value outside the range SHALL be a schema error.

#### Scenario: A scoped weapon

- **WHEN** an actor holding an object with `"precision": 2` aims a burst action with `"precision": -1`
- **THEN** the check's terms include +2 and −1

#### Scenario: Out of range

- **WHEN** an action says `"precision": 9`
- **THEN** the action is refused by the schema check

### Requirement: Every shell rolls

Each shell of a `spread` area with `hits` SHALL draw its own precision check before its own contest, aimed at its
own aim.

#### Scenario: Two shells, one wide

- **WHEN** a 2-shell spread area is aimed at two cells and the first shell's check is met and the second's fails
- **THEN** the first lands on its aim and the second on a cell `area_scatter` picks around its own aim

### Requirement: Precision in the record and in words

The area's event SHALL carry the aimed cell (`aim`), where the area landed (`landed`) and the check (`precision`:
roll, need, ok, parts). The narrator SHALL say when an area lands off the mark, with no digits. The map SHALL draw
the area where it landed.

#### Scenario: Off the mark in words

- **WHEN** a mortar shell lands two cells from where it was aimed
- **THEN** the event's `landed` differs from its `aim` and the summary says the shell lands wide

