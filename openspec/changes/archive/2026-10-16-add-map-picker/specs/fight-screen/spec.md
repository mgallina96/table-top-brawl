## ADDED Requirements

### Requirement: Choosing the map at the start

The fight screen SHALL show a map picker before initiative and placement when `FightApp` is given a map catalog
(`maps`); without one (the default, library use and tests) it SHALL start on its `map_path` as before. `main()` SHALL
pass the catalog of `--maps DIR` (default `maps/` next to `resolve.py`) only for a fight started without `--map`,
`--resume`, `--place` and `--zone` and only when the folder has two or more usable maps; with exactly one usable map it
SHALL use that map without the picker, and with none it SHALL exit with an error listing each file's reason. The
picker SHALL list every map file of the folder (subfolders included, hidden files skipped) with its name, size and
file, preselect the default arena (else the first usable map), and preview the highlighted map: the whole map drawn to
fit the pane, its size, the cells one can stand on, its exits, its scene tags, its features legend and the fighters who
have a recorded cell. Picking a map in the picker (Enter or Esc) SHALL clear every fighter's recorded cell, so everyone
is placed fresh on it. Enter SHALL start the fight on the highlighted map, Esc on the preselected default;
the log file SHALL be opened only once a map is picked. The picked map SHALL be saved in `fight.settings` as `map`,
the default arena as `null`.

#### Scenario: Picking the warehouse

- **WHEN** `fight.py a.json b.json` starts with `maps/` holding `arena.json` and `warehouse.json`
- **THEN** the picker lists Arena (10x10) and Warehouse (50x50) with Arena highlighted, and moving down and pressing
  Enter starts the fight on Warehouse, placement following on its cells

#### Scenario: A 50x50 map fits the preview

- **WHEN** Warehouse is highlighted in a preview pane 40 columns by 20 rows
- **THEN** the whole map is drawn within 40 columns and 20 rows

#### Scenario: Esc takes the arena

- **WHEN** the user presses Esc on the picker
- **THEN** the fight starts on the default arena and `fight.settings` records `map` as `null`

#### Scenario: A pick clears every recorded cell

- **WHEN** A records 3,4 and B 6,4 from an earlier fight, and Arena is picked
- **THEN** both are taken off the map, apart from each other, the log says everyone is placed fresh, and both go
  through placement before the first turn

#### Scenario: --map skips the picker

- **WHEN** `fight.py a.json b.json --map maps/warehouse.json` starts
- **THEN** no picker is shown and the fight is on Warehouse

#### Scenario: Resume keeps its map

- **WHEN** `fight.py --resume logs/2026-10-16_201500` starts a fight saved on Warehouse
- **THEN** no picker is shown and the fight goes on on Warehouse

#### Scenario: Cells on the command line mean the arena

- **WHEN** `fight.py a.json b.json --place A=2,2` starts without `--map`
- **THEN** no picker is shown and A stands at 2,2 on the arena

#### Scenario: One map in the folder

- **WHEN** `--maps DIR` names a folder whose only usable map is `bar.json`
- **THEN** no picker is shown and the fight is on that map

#### Scenario: Tests and library use

- **WHEN** a `FightApp` is built without `maps`
- **THEN** the first screen after mount is the fight (or the placement screen), never the picker

### Requirement: Broken map files are listed, not fatal

A map file in the picker's folder that can't be read or fails the map schema SHALL be listed as unusable with the
reason `load_map()` gives, shown in the preview when highlighted; Enter on it SHALL say it can't be used and keep the
picker open. A broken file SHALL never stop the fight screen from starting while another map is usable.

#### Scenario: Invalid JSON

- **WHEN** `maps/` holds `arena.json`, `warehouse.json` and `broken.json` containing `{"name": "Bar"`
- **THEN** the picker lists `broken.json` as unusable, its preview says it can't read the map, and Enter on it leaves
  the picker open

#### Scenario: Only broken files

- **WHEN** `--maps DIR` holds only `broken.json`
- **THEN** `fight.py` exits with "no usable map" and the reason for `broken.json`, and no app runs

### Requirement: Recorded cells that don't fit the map

The system SHALL, at the start of every fight not started through the picker (`--map`, a resume, a folder with one
usable map or library use) and before the placement screen, take off the map every fighter whose recorded cell is off the map, on a blocking cell, or on a cell a
fighter earlier in the list already stands on: their position is removed and they are apart from everyone (a clinch or
pin recorded with them ends), the log says whose cell didn't fit and why, and they are placed like any unplaced fighter
(the placement screen, else auto-placement). Recorded cells that fit SHALL be kept. (A picked map clears every
recorded cell instead.)

#### Scenario: A cell off a smaller map

- **WHEN** Marco's sheet records 30,40 from a fight on Warehouse and the fight starts with `--map maps/arena.json`
- **THEN** the log says Marco's cell 30,40 doesn't fit Arena (off the map), and Marco is placed again on a free arena
  cell before the first turn

#### Scenario: A wall where they stood

- **WHEN** Dario's sheet records 0,0 and the fight starts on the arena, where 0,0 is the wall
- **THEN** Dario is placed again and the log names the wall as the reason

#### Scenario: Two on one cell

- **WHEN** A and B both record 3,4
- **THEN** A keeps 3,4 and B is placed again

#### Scenario: Cells that fit stay

- **WHEN** both fighters record free arena cells and the fight starts with `--map maps/arena.json`
- **THEN** nobody is placed again and no misfit is logged

## MODIFIED Requirements

### Requirement: Saved settings and resuming

The system SHALL keep `fight.settings` in the fight's folder (sheets in the fight as absolute paths, sides,
lethality, scene tags, the map as an absolute path, the deploy zones by side), written atomically and only when
something changed: at every turn start, at the end, after the sides screen and when the scene tags change. `--resume
DIR` SHALL bring back the listed sheets (one moved is looked for next to the settings, one gone is skipped with a
message), the settings, the map (a missing map file falls back to the default arena with a message), the zones and
the same log file, with `--side`, `--lethality`, `--env`, `--map` and `--zone` given too winning and extra sheet files
joining; initiative is rolled again. A resumed fight SHALL never show the map picker. A settings file without zones
SHALL load with none. Positions SHALL come from the sheets, except recorded cells that don't fit the map, which are
dropped and placed again.

#### Scenario: Resume a fight

- **WHEN** `--resume` points at a fight folder with two sheets, a wolf, sides, scene tags and a map saved
- **THEN** the app starts with those three fighters, sides, lethality, scene tags and map, everyone where they stood,
  logging to the same file

#### Scenario: Not rewritten without a change

- **WHEN** a turn changes none of the settings
- **THEN** `fight.settings` is not rewritten

#### Scenario: Zones come back

- **WHEN** a fight started with `--zone red=2,20,11,29` is resumed
- **THEN** a red joiner is placed inside that rectangle

#### Scenario: Older settings

- **WHEN** a `fight.settings` without zones is resumed
- **THEN** the fight starts with no zones

#### Scenario: Resume with another map

- **WHEN** a fight saved on Warehouse with A at 30,40 is resumed with `--map maps/arena.json`
- **THEN** no picker is shown, the fight is on the arena, and A is placed again
