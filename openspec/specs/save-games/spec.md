# save-games Specification

## Purpose
TBD - created by archiving change save-games. Update Purpose after archive.
## Requirements
### Requirement: A save is a copy of the chronicle

A save SHALL be a copy of everything in the chronicle's folder except its `saves/` folder and its lock file (the
log, the state and every place fight folder, a fight in progress included), kept in `saves/<kind>-<id>/` beside a
`meta.json` with the save's kind (`auto`, `quick`, `backup` or `named`), its name, the log's `seq`, the clock, the day
and half, the map and the place in progress (if any), each party fighter's name, HP, max HP and whether dead, and the
real time it was made. Writing a save SHALL hold the chronicle's lock, copy into a temporary folder, write `meta.json`
last and then replace the slot, so an interrupted save never leaves a half slot that the Load screen lists. Saving
SHALL append nothing to the chronicle's log.

#### Scenario: Saved mid-fight

- **WHEN** the party is in round 3 of the anchor's fight and the player quick-saves
- **THEN** `saves/quick-quick/` holds `chronicle.commands`, `chronicle.state` and the anchor's fight folder with its
  round-3 state, `meta.json` names the anchor as the place, and the chronicle's log is unchanged

#### Scenario: An interrupted save

- **WHEN** a `saves/named-docks-1.tmp/` folder is left by a crash
- **THEN** the Load screen doesn't list it, and the next save of that slot removes it

### Requirement: Autosaves

The chronicle SHALL be saved as a day's autosave (`auto-day<day>`) after a command that brings the clock to a day
half of a later day than before it (day `clock // 2 + 1`, a day half when the clock is even), once per command
whatever number of days it crossed. A command whose encounter fight is still to be
played SHALL autosave when its outcome is settled. Loading, undo and replay SHALL never autosave. After an autosave,
only the 10 autosaves of the highest days SHALL be kept.

#### Scenario: A night's sleep

- **WHEN** the clock is at 5 (day 3, night) and the party sleeps undisturbed
- **THEN** the clock is at 6 and `saves/auto-day4/` exists with `day` 4 and `half` `day`

#### Scenario: A week on the road

- **WHEN** the clock is at 4 and the party moves one turn on a region map with a turn of fourteen, meeting nothing
- **THEN** one autosave is written, `auto-day10`, and none for the days between

#### Scenario: Ten kept

- **WHEN** autosaves exist for days 2 to 11 and the party reaches day 12
- **THEN** `auto-day12` is written and `auto-day2` is deleted

#### Scenario: Not by night

- **WHEN** the clock goes from 4 to 5 (day 3, night) by a wait
- **THEN** no autosave is written

### Requirement: Quick-save and named saves

The quick-save SHALL be one slot (`quick-quick`), each quick-save overwriting it. A named save SHALL take a name the
player types and be kept until deleted; any number of named saves SHALL exist, and two of them may share a name.
Saving SHALL work on the world screen, in a peaceful place and in a place's fight.

#### Scenario: Quick-save twice

- **WHEN** the player quick-saves on day 3 and again on day 5
- **THEN** there is one quick-save, with `day` 5

#### Scenario: Two saves called docks

- **WHEN** the player makes two named saves both called "docks"
- **THEN** both are listed, each with its own time

### Requirement: Loading rewinds after a backup

Loading a save SHALL, holding the chronicle's lock, first save the chronicle as it stands into the `backup` slot
(overwriting it), then replace the chronicle's files and place folders with the save's, and then reopen the chronicle
from disk: the world screen, the peaceful place or the fight at the turn the save holds. Loading the backup SHALL
first save the current chronicle as the backup, so the two swap. After a load, undo SHALL take back the entries of the
loaded log as it would have when the save was made. A load SHALL write nothing to the chronicle's log.

#### Scenario: A bad trade undone

- **WHEN** the party is on day 6 after a bad trade, and the player loads the day-5 autosave
- **THEN** the chronicle is at day 5 as autosaved, and the backup holds day 6 with the trade

#### Scenario: Back again

- **WHEN** the player then loads the backup
- **THEN** the chronicle is at day 6 with the trade, and the backup now holds day 5

#### Scenario: Into a fight

- **WHEN** the quick-save was made in round 3 of the anchor's fight and the player loads it from the world map
- **THEN** the anchor's fight screen opens at round 3

#### Scenario: Undo after a load

- **WHEN** a save was made right after a move from 4,6 to 6,6, it is loaded, and the player undoes
- **THEN** the party is at 4,6

### Requirement: The Load screen

`ctrl+l` (on the world screen, in a peaceful place or in a place's fight) SHALL open the chronicle's Load screen: the
backup, the quick-save, the autosaves newest first and the named saves newest first, each with its kind or name, its
day and half in words ("day 7, by night"), the place or map, the party (each name with HP of max, or "dead") and when
it was made. Enter SHALL ask to confirm and load; `d` SHALL ask to confirm and delete a named save (the others can't be
deleted); Esc SHALL go back. With no save, it SHALL say "no saves yet". `F5` SHALL quick-save, `F9` quick-load
(refused with "no quick-save yet" when there is none) and `ctrl+s` ask for a name and save. Saving and loading SHALL
write one line in the screen's log ("Quick-saved.", "Saved: docks.", "Loaded: day 5, by day.") and the narrator SHALL
tell nothing of them.

#### Scenario: The list

- **WHEN** a chronicle has a backup, a quick-save, autosaves for days 3 and 4 and a named save "docks"
- **THEN** the Load screen lists backup, quick-save, day 4, day 3, docks, in that order

#### Scenario: Deleting

- **WHEN** the player presses `d` on "docks" and confirms
- **THEN** its folder is gone; `d` on an autosave does nothing

#### Scenario: No quick-save yet

- **WHEN** a chronicle has never been quick-saved and the player presses `F9`
- **THEN** nothing is loaded and the screen says "no quick-save yet"

### Requirement: Loading with a DM at the table

While a DM app is attached to the chronicle (its heartbeat is fresh), the players' screen SHALL refuse to load ("the
DM is at the table: ask them to load") but still save; the DM app SHALL load as above. A screen that refreshes and
finds the chronicle's log rewound (a lower `seq`, or entries that differ from its own) SHALL reopen the chronicle from
disk and say "The DM loaded a save." in its log.

#### Scenario: Players can't load

- **WHEN** a DM app is attached and a player presses `F9`
- **THEN** nothing is loaded and the screen says "the DM is at the table: ask them to load"

#### Scenario: The DM loads

- **WHEN** the DM app loads the day-2 autosave while the players' screen is open at day 4
- **THEN** after its next refresh the players' screen shows day 2 and the line "The DM loaded a save."

