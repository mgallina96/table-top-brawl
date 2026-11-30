## MODIFIED Requirements

### Requirement: Objectives in the scenario form

The scenario form SHALL edit the scenario's `objectives` as an ordered list of rows. Each row SHALL have:
- `type` (last_side, defeat, survive, escape, reach, take, protect, finish);
- `side`, chosen from the sides of the scenario's presets, slots and waves, or typed (a `finish` row MAY leave it
  empty: every fighter who isn't fixed races);
- `text`;
- only the fields the type takes:
  - `who`: a choice among the presets' ids;
  - `rounds` and `count`: integers of at least 1;
  - `zone`: marked on the placer with `z`;
  - `object`: a choice among the common objects.

Changing a row's type SHALL drop the fields the new type doesn't take. Rows SHALL be added, removed and moved up and
down; each edit is one undo step. With no rows the form SHALL say that every side wins by being the last one standing.
The scenario lint SHALL show the objective errors `lint_scenario()` gives.

#### Scenario: Survive eight rounds

- **WHEN** on Wolves in the Park the first objective's rounds is set from 8 to 10 and saved
- **THEN** the file's objective is `{"type": "survive", "side": "players", "rounds": 10, "text": "they held out until the
  wardens came"}`, on one line as before

#### Scenario: Type change drops a field

- **WHEN** a `survive` objective's type is changed to `defeat`
- **THEN** it has no `rounds`, and ctrl+z brings back the survive objective with its rounds

#### Scenario: Protect needs an id

- **WHEN** a `protect` objective is added for `players` and no preset has an id
- **THEN** the lint shows "objectives: protect needs 'who'" and ctrl+s refuses

#### Scenario: A finish line

- **WHEN** a `finish` objective is added for `players`, its zone marked with `z` from 30,2 to 31,4 on level 1, and
  saved
- **THEN** the file's objective is `{"type": "finish", "side": "players", "zone": [30, 2, 31, 4, 1]}`

#### Scenario: A race for everyone

- **WHEN** a `finish` row's side is emptied and `count` set to 1
- **THEN** the saved objective has no `side` and `"count": 1`, and the lint shows no error for it
