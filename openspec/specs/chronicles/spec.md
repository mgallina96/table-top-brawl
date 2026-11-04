# chronicles Specification

## Purpose
TBD - created by archiving change world-and-chronicle. Update Purpose after archive.
## Requirements
### Requirement: The chronicle folder

A chronicle SHALL be one playthrough of a world, played in a folder of the logs folder (`<date>_<time>_chronicle`)
holding `chronicle.commands` (a header with the format, the world's file stem and name, the setting's name, the seed
and the party picked, then one JSON line per entry), `chronicle.state` (the state after the last entry, with its
version and `seq`, written atomically) and one fight folder per place played (`place<N>_<place id>`). The state SHALL
hold only facts by id: the fighters (`{id, name, sheet, creature}`), the party in order, each fighter's status, who
controls them, the dead, where the party stands (`{map, cell}`), the clock, the cells seen per map, the places done,
the history, the place in progress and whether the chronicle is over. It SHALL hold nothing copied from the world file.

#### Scenario: A fresh chronicle

- **WHEN** the Ashford world is started with Aida Grassi and a thug
- **THEN** the folder has `chronicle.commands` with a header naming Ashford and no entries, and `chronicle.state` with
  `seq` 0, the party at `region` 4,6, clock 0, and no key holding a map, an entry or a place's fields

#### Scenario: The world is read fresh

- **WHEN** a chronicle is saved, a new place `cellar` is added to the world file with an entry on `town`, and the
  chronicle is resumed
- **THEN** the town map offers the `cellar` entry

### Requirement: Commands and the log

Every change to a chronicle SHALL be one command, checked by `why_not()` and applied by `apply()` (one walk of the same
checks), and appended as one entry `{seq, op, by, ...args, rolls}`: `seq` the next number, `by` `player` or `dm`,
`rolls` the dice drawn (as in a fight log). The commands SHALL be `move {to}`, `wait`, `sleep`, `use {actor, action,
target, item}`, `enter {entry}`, `leave`, `place_result {outcome, statuses, fates}` and `reconcile {changes}`. A
command that rests or rolls (a wait, a sleep, a use, a move on a long-turn map) SHALL carry what came of it as facts
(the statuses after it, the encounter it met) beside its rolls, and replaying it SHALL apply those facts without
rolling again. A refused command SHALL append nothing and say why.

#### Scenario: A move is logged

- **WHEN** the party moves from 4,6 to 6,6 on `region` (a long-turn map)
- **THEN** `chronicle.commands` gets a line with `seq` 1, `op` `move`, `by` `player`, `to` [6, 6], its `encounter`
  roll in `rolls` and the encounter it met (none), and `chronicle.state` has `seq` 1; a move on `town` (a short-turn
  map) is the line `{"seq": 5, "op": "move", "by": "player", "to": [2, 7], "rolls": []}`

#### Scenario: Too far

- **WHEN** the party's pace is 3 and the player asks to move 5 floor cells away
- **THEN** nothing is appended and the reason is "too far: 5 steps, the party covers 3"

### Requirement: Replay and undo

Folding the log's entries over the opening state SHALL give the saved state. Undo SHALL take back the last entry when
it is a `move`, a `wait`, a `sleep`, a `use`, a `leave` or an `enter` into a map, by dropping it from the log and
replaying; it SHALL refuse a `place_result`, a `reconcile`, an `enter` into a place whose fight folder holds a fight,
and an entry that met an encounter ("an encounter came of it: it can't be taken back"). The dice of an entry SHALL be
the seed's for its number, so a command taken back and given again draws the same rolls.

#### Scenario: Replaying a day

- **WHEN** a chronicle has three moves and an enter, and its state file is deleted
- **THEN** loading it rebuilds the same state from the log

#### Scenario: Undo a step

- **WHEN** the last entry is a move from 4,6 to 6,6 that took the clock from 0 to 14, and the player undoes
- **THEN** the party is at 4,6, the clock is 0, and the log has no such entry

#### Scenario: A fight can't be undone

- **WHEN** the last entry is the `place_result` of the anchor
- **THEN** undo is refused with "the place is recorded: it can't be taken back"

### Requirement: Another writer

Appending an entry SHALL hold an exclusive lock file (`chronicle.lock`) for one write of one line; a lock older than a
minute SHALL be broken. A chronicle open in one process SHALL pick up entries another process appended
(`refresh()`) before it checks a command and, on the world screen, when its host sees the chronicle's log change (at
once for a session of the same web server, within a second otherwise). Two sessions of one web server SHALL each hold
their own chronicle on the folder and be writers to each other as two processes are. An entry whose `seq` isn't the
next SHALL be refused, and the writer SHALL refresh and check its command again.

#### Scenario: The DM moved the party

- **WHEN** two chronicle objects are open on the same folder, the second appends a move, and the first refreshes
- **THEN** the first one's party stands where the move put it and its `seq` matches the log

#### Scenario: A lost race

- **WHEN** both objects are at `seq` 3 and the second appends entry 4 first
- **THEN** the first one's append of entry 4 is refused, and after its refresh its move is checked against the new state

#### Scenario: Two tabs race

- **WHEN** two sessions of one web server are at `seq` 3 on one chronicle and both press Enter to move the party
- **THEN** one move is entry 4, the other is checked again against the state after it, and both screens end at the same
  `seq`

### Requirement: The load check

Loading a chronicle SHALL replay it, then check it against the world as it is now: the party's map gone puts the
party on the start map's start cell; the party's cell no longer standable moves it to the nearest standable cell; the
place in progress gone drops it (the party as before it); a fighter's sheet missing (after a moved-file search) keeps
the fighter out of slot picks; seen cells outside a map's size are dropped. Each fix SHALL be appended as one
`reconcile` entry by `dm`, and each SHALL give a warning the world screen shows. A world that fails its lint SHALL
refuse the load with its first error and leave the chronicle untouched.

#### Scenario: The docks were deleted

- **WHEN** the party stands on the map `docks` and the author removes `docks` and its entry from the world
- **THEN** loading puts the party at `region` 4,6, appends a `reconcile` entry, and warns "the party's map 'docks' is
  gone: back at the start"

#### Scenario: A wall where they stood

- **WHEN** the party stands at 7,3 on `town` and the author paints a wall there
- **THEN** loading moves the party to the nearest standable cell and warns "the party's cell 7,3 on 'town' is blocked:
  moved to 7,4"

#### Scenario: Nothing to fix

- **WHEN** a chronicle is resumed with the world unchanged
- **THEN** no `reconcile` entry is appended and no warning is shown

### Requirement: Pace and moving

The party SHALL move as one token on its current map. Its pace SHALL be the average of the living party's base
speeds (the sheet's `speed`, else 2 + AGI // 3, without conditions), rounded half up, at least 1. A `move` SHALL be
legal when no place is in progress, the chronicle isn't over, and the cheapest path to `to` on the map (each step
costing the entered cell's `cost`, blocking cells refused) costs at most the pace. A move SHALL add the map's `turn` to
the clock whatever its length.

#### Scenario: The fast help the slow

- **WHEN** the living party is Aida Grassi (speed 5) and a thug (AGI 3, no speed: 3)
- **THEN** the pace is 4

#### Scenario: A week on the road

- **WHEN** the party moves 3 cells on `region` (turn 14) at clock 1
- **THEN** the clock is 15

### Requirement: The clock

The clock SHALL be a whole number of half-days from 0, the morning of day 1. The day SHALL be `clock // 2 + 1`, and
it SHALL be night when the clock is odd. `move` and `wait` SHALL advance it by the map's turn and `sleep` to the next
day's day half (`world-rest`); entering, leaving, tending and a place's fight SHALL NOT.

#### Scenario: Day and night

- **WHEN** the clock is 5
- **THEN** the world screen says "Day 3, night"

### Requirement: Seen cells

A chronicle SHALL record, per map, the cells seen: every cell within the map's `sight` (the grid's distance, walls
ignored) of the party's cell when it arrives on a map and of every cell of a move's path. Seen cells SHALL be facts in the
state and SHALL NOT limit any command.

#### Scenario: Seen on the way

- **WHEN** the party with sight 2 moves from 4,6 to 6,6
- **THEN** 8,6 is seen and 9,6 is not

### Requirement: Entering and leaving maps

`enter {entry}` SHALL be legal when the party stands in the entry's zone. Into a map, it SHALL put the party at the
entry's `arrive`, else on the child map's first exit-tagged cell (row by row), else on its first standable cell, and
mark the cells around it seen. `leave` SHALL be legal on an exit-tagged cell of any map but the start map, and SHALL
put the party on the first standable cell of the parent's entry zone. Neither SHALL advance the clock.

#### Scenario: Into the town

- **WHEN** the party stands at 11,4 on `region` and enters `to_town` (arrive 1,8)
- **THEN** the party is at `town` 1,8 and the clock hasn't moved

#### Scenario: Back out

- **WHEN** the party stands on an exit cell of `town` and leaves
- **THEN** the party is at `region` 10,3, the first standable cell of the `to_town` zone

#### Scenario: Not at the door

- **WHEN** the party stands outside every entry zone and asks to enter `to_town`
- **THEN** it is refused with "not at To town: stand in its zone"

### Requirement: Places are fights

`enter` on an entry to a place SHALL be refused when the place is done ("The bar is quiet now.", its `done_text`, or
"nothing more happens here"). Otherwise the player SHALL fill the scenario's slots on the place's side from the living
party, nobody twice, and the place SHALL be played as a scenario fight in its own folder of the chronicle that ends at
its outcome (no `K`); the place in progress SHALL survive a quit and a resume. Its outcome SHALL be recorded as a
`place_result`: the result for the party as a campaign step's (`win` or `lose`), the history line (the place's name,
the result, `win_text` or `lose_text` else the outcome's text, the clock, the fighters), the place done after a win
when `once` holds. The party SHALL stand where it entered from.

#### Scenario: Winning the anchor

- **WHEN** the party enters `bar_door` and wins Bar Brawl
- **THEN** the history has the anchor won with its `win_text`, the anchor is done, and the party is back at its cell
  on `town`

#### Scenario: Done is done

- **WHEN** the party enters `bar_door` again after winning it
- **THEN** it is refused with "The bar is quiet now."

#### Scenario: Quit mid-fight

- **WHEN** the player quits in round 3 of the anchor's fight and resumes the chronicle
- **THEN** the anchor's fight reopens at round 3

### Requirement: What the party keeps from a place

After a place every party fighter in it SHALL keep their HP, knockdowns and `wounded` as the fight ended, with full
stamina, no conditions and no position, the object they hold and their pack as the fight ended. A fighter dead at the
end SHALL be out of the chronicle for good; a fighter who fled SHALL go on. With no party fighter left alive the
chronicle SHALL be over ("No one is left to go on."), and no command SHALL be legal.

#### Scenario: No free healing

- **WHEN** Aida Grassi (max HP 28) ends the anchor's fight at 6 HP with one knockdown and a bandage with 1 use in her
  pack
- **THEN** back on the map she has 6 HP, one knockdown, full stamina and the bandage with 1 use

#### Scenario: Nobody left

- **WHEN** the last living party fighter dies at the anchor
- **THEN** the chronicle is over and the world screen says "No one is left to go on."

### Requirement: The world screen

`uv run fight --world NAME|PATH` (`--worlds DIR`) SHALL start a chronicle: the party screen (as a campaign's), then
the world screen. The world screen SHALL show the current map with the party as one token, the map's name, the clock,
the pace, the party (HP of max, wounds, held object, pack; the dead struck through; who the AI plays), the entries
seen on this map and the log (moves, arrivals, places and their results, the load check's warnings). In the player
view unseen cells SHALL be drawn blank and an entry SHALL show only when a cell of its zone is seen. The cursor SHALL
pick a destination (the reachable cells shaded) and Enter move there; `e` SHALL enter the entry the party stands in,
`x` leave by the exit it stands on, `u` undo, `a` toggle the highlighted fighter's AI, and ctrl+q quit with the state
saved. `D` SHALL toggle the DM view: every cell drawn, every entry shown with its id and its place's id and whether it
is done, and "DM view" in the title. `uv run fight --resume <chronicle folder>` SHALL go back to the world screen, or
reopen the place in progress.

#### Scenario: The first look

- **WHEN** a chronicle of Ashford is started and its party picked
- **THEN** the world screen shows `region`, the party at 4,6, "Day 1, day", the pace, and only the cells within 2 of
  4,6 drawn

#### Scenario: The DM looks

- **WHEN** the player presses `D` on the world screen
- **THEN** every cell of the map is drawn, the `to_town` entry is labelled with its id, and the title says "DM view"

#### Scenario: Resuming on the town

- **WHEN** a chronicle saved with the party on `town` is resumed
- **THEN** the world screen opens on `town` with the party where it was

### Requirement: Worlds live in a setting

A chronicle SHALL record the setting it was started in. `--resume` on a chronicle SHALL play it with that setting's
library, and SHALL refuse with "this chronicle belongs to the setting '<name>', which doesn't exist" when it is gone.

#### Scenario: Resumed in its setting

- **WHEN** a chronicle started in the setting `modern-city` is resumed while another setting is the default
- **THEN** it loads the world and the sheets from `modern-city`

### Requirement: A peaceful visit's entries

A peaceful place's visit SHALL write these chronicle entries, and only these: `enter` (as today, the whole living
party), `talk` (fighter, preset, choice), `take` (fighter, object, how many of a stack, and `from`: the container's
name when it was looted from one), `unlock` (fighter, container, whether the lock gave), `brawl` (who started it and
how: `attack`, `greeting`, `trigger` or `grudge`), `calm` (the place's facts), `leave_place` (the party's statuses,
settled, and the place's facts) and, for a lost fight, `place_result` (as today, with the place's facts).
`leave_place` SHALL clear the place in progress and put the party where it entered from, without marking the place
done. Undo in peace SHALL take back an `unlock` with its fight-log entry, as it takes back a `take`.

#### Scenario: A quiet visit

- **WHEN** the party enters the tavern, walks around, talks to nobody and leaves
- **THEN** the chronicle has exactly two new entries, `enter` and `leave_place`

#### Scenario: Robbing the till

- **WHEN** in peace Aida Grassi forces the till and takes its money
- **THEN** the chronicle has an `unlock` entry (the lock gave) and a `take` entry with `from` "till", and the narration
  says "Aida Grassi gets the till open." and "Aida Grassi takes some dollars from the till."

### Requirement: Place facts

The chronicle state SHALL keep `places`: for each peaceful place visited, its `dead`, `gone` and `hostile` preset ids
and its `ground` (or none), as written by its last `calm`, `leave_place` or lost `place_result`. A chronicle with no
`places` SHALL load with none. The load check SHALL drop the facts of a place the world no longer has, ignore preset
ids its scenario no longer has, and drop a `ground` saved on another map than the scenario's, each with a warning.

#### Scenario: The tavern was deleted

- **WHEN** a chronicle has facts for `tavern` and the world no longer has that place
- **THEN** the load check drops them and warns, and the chronicle loads

### Requirement: Undo in a peaceful visit

In peace, the fight screen's undo SHALL take back the last entry of the place's fight log (a move, a pick-up, a tend)
and, when that entry wrote a `take` or `talk` to the chronicle, that chronicle entry too. Undo SHALL refuse to take back
a `brawl` from peace ("the fight has begun"); inside the fight it SHALL work as the fight screen's undo does. On the
world screen, undo SHALL refuse `calm`, `leave_place` and a lost `place_result` ("the place is recorded: it can't be
taken back").

#### Scenario: Put it back

- **WHEN** in peace Aida picks up a bottle and the player undoes
- **THEN** the bottle is on the floor again and the chronicle has no `take` entry

#### Scenario: The door is shut behind them

- **WHEN** the chronicle's last entry is a `leave_place` and the player undoes on the world screen
- **THEN** it is refused with "the place is recorded: it can't be taken back"

### Requirement: Trade entries

A settled trade SHALL write one chronicle entry `trade`: the fighter, the partner (a party fighter's id or a preset's
id) and their names, the items that went each way (name and count), the money that went each way, and in peace the
place's name and the fight log's entry it goes with. Its words SHALL say who bought, sold or gave what to whom, a line
per direction, counts in words, with no digits and never "turn", and SHALL not tell the amount paid. Undo SHALL take a
`trade` back whole: in peace with its fight-log entry, on the world screen like a `use`.

#### Scenario: The narrator at the bar

- **WHEN** Aida buys painkillers from the barman and sells him her kitchen knife in one panel
- **THEN** the narration is "Aida Grassi buys painkillers from the barman." and "Aida Grassi sells a kitchen knife to
  the barman." and has no digit

#### Scenario: Between companions

- **WHEN** Aida gives two bandages to Zoie Ross on the world map
- **THEN** the chronicle has one `trade` entry, the narration says "Aida Grassi gives two bandages to Zoie Ross.", and
  the clock hasn't moved

#### Scenario: Taken back

- **WHEN** in peace Aida buys painkillers and the player undoes
- **THEN** the painkillers and the money are back where they were and the chronicle has no `trade` entry

### Requirement: Trading on the world map

On the world map a living party fighter SHALL be able to trade (`r`) with another living party fighter. It SHALL not
move the clock or roll for an encounter.

#### Scenario: Sharing the money

- **WHEN** on the world map Aida, with 30 dollars, gives Zoie 10 dollars
- **THEN** Aida has 20 dollars, Zoie 10 more, and the clock hasn't moved

### Requirement: Flags and NPC facts

The chronicle state SHALL keep `flags` (world flags, in the order set, only accumulating) and `npcs` (per NPC id: its
`fate`, its `carry` and, for a shopkeeper, the day of its last restock). A chronicle without them SHALL load with
none. The load check SHALL drop, with a warning, the facts of an NPC the world no longer has, and the place facts that
name a preset now replaced by an NPC.

#### Scenario: Vince was deleted

- **WHEN** a chronicle has facts for `vince` and the world no longer has that NPC
- **THEN** the load check drops them and warns, and the chronicle loads

### Requirement: Talk and haggle entries

A `talk` entry SHALL name the fighter, the NPC (or preset), the node, the line shown, the choice's text and the
effects applied with their results (objects and counts moved, money moved, flags set, cells revealed, who joined).
Replaying SHALL apply the recorded results and never ask a provider. A `haggle` entry SHALL name the fighter, the NPC,
the roll and whether it met the dc. Undo SHALL take a talk back with its effects, but refuse a talk that joined someone
or started a fight ("words can't be taken back now"); undo SHALL take a haggle back, and haggling again in the same
place in the chronicle draws the same roll.

#### Scenario: Taking back a rumour

- **WHEN** Aida's talk set `heard_about_alley` and revealed the back alley, and the player undoes it
- **THEN** the flag is not set and the cells it revealed are unseen again

#### Scenario: Same roll

- **WHEN** a haggle drew 3, the player undoes it and haggles again
- **THEN** the roll is 3 again

### Requirement: Arc state and entries

The chronicle state SHALL keep `arcs`: per started arc `{step, since, history, ending, stalled}` (a chronicle without
it loads with none). Starting an arc SHALL be recorded in the entry that caused it (a `talk`'s effects, the `enter`
that met its hook, the entry that set its flag, or the chronicle's start); a `place_result` for an arc step SHALL name
`arc` and `step` and the `go` taken; a command that made steps late SHALL record `late: [{arc, step, go}]`. Replay SHALL
apply those records without re-deciding; undoing an entry SHALL take back what it recorded for arcs.

#### Scenario: Undoing a start

- **WHEN** the talk that started `night_shift` is undone
- **THEN** the arc is not started and nothing of it is pending

#### Scenario: Replayed as recorded

- **WHEN** a chronicle whose wait made `park` late is replayed from its log
- **THEN** `park` is late at the same entry, with the same `go`

### Requirement: DM entries in the log

A DM command SHALL be one entry with `by: "dm"`, replayed by the same fold as every entry, so a chronicle with DM
entries replays to the same state. An entry MAY carry `note` (text) and `hidden` (true); neither SHALL change what the
entry does. The player view's log and the narration SHALL leave out hidden entries.

#### Scenario: Replaying the DM

- **WHEN** a chronicle has a move, a `dm_give` and a `dm_put`, and its state file is deleted
- **THEN** loading it rebuilds the same state, the gift and the new position included

#### Scenario: A hidden entry replays too

- **WHEN** a hidden `dm_flag` set `cellar_key` and the state file is deleted
- **THEN** loading it has `cellar_key` set

### Requirement: Undo by author

Undo SHALL be split by who wrote the last entry: the player's undo SHALL refuse an entry by `dm` ("the DM did that"),
and the DM's undo SHALL refuse an entry by `player` ("the last entry is the player's"). `reconcile` entries SHALL stay
impossible to undo.

#### Scenario: A reconcile stays

- **WHEN** the last entry is a `reconcile` and the DM undoes
- **THEN** undo is refused and the log is unchanged

### Requirement: The world's screens run on presenters, as before

These screens SHALL run on presenters through the Textual adapter: the world screen, the DM app, the journal, the
tend screen, the trade panel with its count and partner screens, the talk screen, the DM menu and form, the save keys,
the save-as name, the Load screen and its question, a place's fight and a peaceful place, with every key, message, log line, file
written and result of the `chronicles`, `peace-mode`, `trade`, `dialogue`, `save-games`, `dm-tools`, `world-rest`,
`world-roads` and `world-encounters` requirements unchanged. `WorldApp`, `DMApp`, `PlaceApp` and `PeaceApp` SHALL keep
their constructors, `run()`, `ready` and the attributes other modules read, and `play()` its signature. The manual's
world screenshots (`world-screen`, `dm-menu`, `danger-overlay`, `journal`, `peace`, `trade`), shot again, SHALL be the
same as before the change, their generated ids aside.

#### Scenario: A move as before

- **WHEN** the world screen of a new chronicle of Ashford runs under the adapter, the cursor is moved to 7,6 and Enter
  is pressed
- **THEN** the party stands at 7,6, the log says the move as before, and the chronicle's log and state files are what
  `WorldApp` wrote before the change

#### Scenario: A word with the barman, as before

- **WHEN** in The Tavern in peace Aida Grassi, walked next to the barman, presses `y` and takes the first choice
- **THEN** the talk screen showed "What'll it be?", the place is still in peace, and the chronicle's last entry is a
  `talk` by Aida Grassi with the preset `barman` and the choice 0, as before the change

#### Scenario: The world's pictures

- **WHEN** `docs/manual/screenshots.py --only world-screen dm-menu danger-overlay journal peace trade` runs after the
  change
- **THEN** every SVG equals the committed one once their generated ids are normalised

