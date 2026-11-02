## ADDED Requirements

### Requirement: Scenario difficulty panel

The system SHALL show, in the right panel of an open scenario without errors, its level ("level L for N", its range,
the rungs) rated in a background worker 0.6 s after the last edit, with progress per rung, cached by scenario content
and pool, aborting stale runs, as the strength panel does; a scenario with no party side SHALL show "no party side".
The scenario form SHALL have a "Rate for" field (fighters' names, comma separated, not saved in the scenario): when it
names fighters, the panel SHALL also show the scenario's difficulty for them (score, band and range, deaths, down share,
knockdowns, HP left, rounds, and a line per fighter), updated after every batch of runs, a name that matches no sheet
shown as an error in the panel.

#### Scenario: The level appears

- **WHEN** Wolves in the Park is opened and left alone
- **THEN** the panel shows its level for 3 with a range, filling in rung by rung

#### Scenario: Rated for a party

- **WHEN** "Aida Grassi, Zoie Ross" is typed in Dogs in the Alley's "Rate for" field
- **THEN** the panel shows a band and a line for Aida, Zoie and each guard dog, a first answer after the first batch

#### Scenario: Nobody by that name

- **WHEN** "Nobody Atall" is typed in the "Rate for" field
- **THEN** the panel shows "Rate for: no fighter named Nobody Atall" and no difficulty

### Requirement: More in the strength panel

The strength panel SHALL show, after the level: the own actions the reference opponent can never be the target of and
their share (at once, no duels); for a sheet, its roster line ("beats 7 of 12, 61% of duels") against the fighters
folder's sheets as loaded (unsaved edits count); for a creature, its pack figure. The roster line and the pack figure
SHALL be computed after the level in the same worker, with progress, cancelled by a new edit.

#### Scenario: A creature's pack

- **WHEN** the rat is opened and left alone
- **THEN** after its level the panel shows its pack figure

#### Scenario: A sheet's roster line

- **WHEN** Aida Grassi is opened and left alone
- **THEN** after her level the panel shows how many of the other fixture fighters she beats, out of their number
