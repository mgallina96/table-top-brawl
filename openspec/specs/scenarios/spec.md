# scenarios Specification

## Purpose

Scenarios: a fight's setup in a file (a map, preset fighters and creatures on their cells, objects on the
ground, slots for the player's fighters), its checks, and how the fight screen starts one.
## Requirements
### Requirement: Scenario files

The system SHALL read scenarios from JSON files (`schema.Scenario`) with a required `name` and `map`, an optional
`briefing` and scene `tags`, and lists of `fighters` (each exactly one of `sheet` or `creature`, exactly one of an `at`
cell or a `zone`, optional `side`, `auto` (default true), `lethality` and `count`), `objects` (a common object `name`
and an `at` cell) and `slots` (a required `label`, optional `side`, `auto` (default false), `lethality`, and at most one
of `at` or `zone`). A scenario's `map` SHALL be found relative to `data/maps/`, then `data/`, then the project folder
(never the scenario's folder: maps live in the maps folder), and a preset's `sheet` relative to the scenario's folder,
then `data/`, then the project folder.

#### Scenario: A map by its file name

- **WHEN** `data/scenarios/dogs_in_the_alley.json` says `"map": "alley.json"`
- **THEN** `R.load_scenario()` resolves it to the absolute path of `data/maps/alley.json`

#### Scenario: A scenario named like its map

- **WHEN** `data/scenarios/alley.json` says `"map": "alley.json"`
- **THEN** the map resolves to `data/maps/alley.json`, never to the scenario file

#### Scenario: A preset with both a sheet and a creature

- **WHEN** a fighter entry has `"sheet": "fighters/aida_grassi.json"` and `"creature": "wolf"`
- **THEN** the schema rejects it with a message naming the entry

#### Scenario: A slot with a cell and a zone

- **WHEN** a slot has both `"at": [2, 4]` and `"zone": [1, 3, 4, 6]`
- **THEN** the schema rejects it

#### Scenario: A preset sheet under data

- **WHEN** a scenario in `data/scenarios/` says `"sheet": "fighters/aida_grassi.json"`
- **THEN** it resolves to `data/fighters/aida_grassi.json`

#### Scenario: A preset with a cell and a zone

- **WHEN** a preset has both `"at": [2, 4]` and `"zone": [1, 3, 4, 6]`
- **THEN** the schema rejects it

#### Scenario: A preset with neither a cell nor a zone

- **WHEN** a preset has `"creature": "wolf"` and no `at` or `zone`
- **THEN** the schema rejects it

### Requirement: Scenario checks

`balance.lint_scenario()` SHALL return `(errors, warnings)`: errors for every schema message, a map that doesn't load
or has lint errors, a sheet that doesn't load, an unknown creature id or object name, a cell off the map or on a
blocking cell, two fighters or slots on one cell, a zone off the map or with fewer free standable cells than its slots,
slots of one side with two zones, a zone on a slot with no side, two presets with one name, a `finish` objective
without a zone or whose zone has no standable cell, and fewer than two fighters who aren't fixed unless the scenario
has a `finish` objective (then one is enough); warnings for no slots and the map's own warnings. It SHALL take hooks
for maps, sheets, creatures and objects so a caller can lint records held in memory.

#### Scenario: A preset on the wall

- **WHEN** a guard dog's `at` is `[0, 0]` on the alley, a wall cell
- **THEN** the lint has an error naming the cell and the wall

#### Scenario: Two zones for one side

- **WHEN** two `players` slots use `[1, 3, 4, 6]` and `[27, 3, 30, 6]`
- **THEN** the lint has the error "slots of players use two zones"

#### Scenario: Only traps and one slot

- **WHEN** a scenario has two blade traps and one slot, and no `finish` objective
- **THEN** the lint has the error "a scenario needs at least two fighters who aren't fixed"

#### Scenario: Traps, one slot and a finish line

- **WHEN** a scenario has two blade traps, one `players` slot and a `finish` objective for `players`
- **THEN** the lint has no error about the number of fighters

#### Scenario: Shipped scenarios are clean

- **WHEN** the lint runs on every file in `data/scenarios/`
- **THEN** it reports no errors and no warnings

### Requirement: Starting a scenario

`fight.py --scenario PATH|NAME` SHALL start the fight with every preset on its cell (creatures spawned into the fight's
folder in file order), every object on its cell, the slot sheets given on the command line filling the slots in order
(placed on their cell, in their zone, or by the placement screen), the presets' and slots' sides, AI and lethality set,
`--side`, `--auto`, `--lethality` and `--env` applied on top, and the log opening with "Scenario: <name>" and the
briefing. It SHALL refuse `--resume`, `--map`, `--place`, `--zone` and `--creature` with a scenario, more sheets than
slots, and a scenario with lint errors. The scenario's path SHALL be saved as `scenario` in `fight.settings`, and
`--resume` SHALL restore the fight without reading the scenario again.

#### Scenario: Dogs in the alley

- **WHEN** `fight.py --scenario dogs_in_the_alley data/fighters/a.json data/fighters/b.json` starts
- **THEN** Guard dog, Guard dog 2 and Guard dog 3 stand on their cells on side `dogs`, played by the AI, an iron pipe
  and a brick lie on their cells, A and B are on side `players` in the zone by the street, and the log's first line
  is "Scenario: Dogs in the Alley"

#### Scenario: Too many sheets

- **WHEN** three sheets are given for a scenario with two slots
- **THEN** it exits with "the scenario has 2 slots" and writes nothing

#### Scenario: A map with it

- **WHEN** `--scenario death_match --map data/maps/bar.json` is given
- **THEN** it exits with "--scenario sets the map, the cells and the creatures"

#### Scenario: Resume

- **WHEN** a scenario fight is resumed with `--resume DIR`
- **THEN** everyone, the creatures and the ground come back as they were, and the scenario file isn't read

### Requirement: The scenario picker and the slot screen

The start menu's "New scenario" SHALL open a scenario picker when the scenarios folder has a usable scenario (else the
menu SHALL say there is none, with the real loading error: what stopped the folder loading, or the first broken
scenario and its error, and stay). After a pick, or with `--scenario` and fewer sheets
than slots, a slot screen SHALL ask for a sheet per slot from the fighters folder, refuse a name already in the scene,
start the fight once every slot is filled, and write nothing when quit. Both screens SHALL share the fight screen's
frame: a header (`Brawl` and the screen's purpose), rounded titled panes whose border lights when focused, and a footer
with the screen's keys.

The picker SHALL show a `Scenarios` pane filling the height of the screen, two lines per scenario (the name, then the
presets' sides and the slot count), in alphabetical order by name (any case; a file that doesn't load by its file
name), broken files dimmed and refused; a map pane titled with the map's name and size,
drawing the map with the fight screen's tiles when it fits (else its overview), the presets as fight markers and the
slots' cells and zones lit in their side's colour; and a `Briefing` pane with the briefing, the objectives by side, the
waves (when, and what arrives), who is in the scene (name, side, AI or player) and the slots.

The slot screen SHALL show a `Slots` pane with, for each slot, its label, side and place above its sheet select; the
map pane with the focused slot's cell or zone lit and the presets and chosen sheets shown; and a `Fighter` pane with
the sheet chosen in the focused slot (name, tier, style, stats, HP and stamina, initiative, speed, the number of own
actions), or "(choose a sheet)". Enter SHALL start the fight once every slot is filled, and otherwise say "fill every
slot first".

#### Scenario: Picking and filling

- **WHEN** `fight.py` runs with no arguments, the user picks "New scenario", then "Wolves in the Park", and fills its
  three slots
- **THEN** the fight starts on the park with the pack and the three chosen fighters

#### Scenario: A name already there

- **WHEN** a slot is filled with the sheet of a fighter a preset already brings
- **THEN** the slot screen says "<name> is already in the scene" and keeps the slot empty

#### Scenario: Quitting

- **WHEN** the user presses ctrl+q on the slot screen
- **THEN** no fight folder, log or state file is written

#### Scenario: What the picker shows

- **WHEN** "Wolves in the Park" is highlighted in the picker
- **THEN** the map pane is titled "City Park  40×24" and lights the slots' zone (16,1 to 21,3), and the Briefing pane
  shows the briefing, the scenario's objectives with their sides, the wave that brings two more wolves when the players
  enter 2,14 to 15,22, the four wolves of side pack (AI), and the slots Lead, Second and Third

#### Scenario: The list is alphabetical

- **WHEN** the scenarios folder holds "zoo run", "Alley" and "Market" in files whose order on disk is different
- **THEN** the picker lists Alley, Market and zoo run, in that order

#### Scenario: The list fills its pane

- **WHEN** the picker opens with three scenarios in a 45-row terminal
- **THEN** the `Scenarios` pane's border runs the full height of the screen above the footer

#### Scenario: Who was picked

- **WHEN** the Lead slot is focused and holds Aida Grassi
- **THEN** the `Fighter` pane shows her name, tier, style and her six stats (STR 4, AGI 5, END 6, TEC 3, WIT 7, NRV 5)

#### Scenario: Start too soon

- **WHEN** Enter is pressed on the slot screen with a slot still empty
- **THEN** the fight doesn't start and the screen says "fill every slot first"

#### Scenario: A small terminal

- **WHEN** the picker opens at 80×24
- **THEN** the list, the map (in its overview drawing if needed) and the Briefing pane all show, the Briefing pane
  scrolling if it is longer than its space

### Requirement: Objectives

A scenario SHALL accept `objectives`, each with a `type` (`last_side`, `defeat`, `survive`, `escape`, `reach`, `take`,
`protect`, `finish`), a `side` (optional for `finish` only), an optional `text` and the fields its type needs (`who`,
`rounds`, `count`, `zone`, `object`); without objectives a scenario SHALL behave as `last_side` for every side of its
presets and slots. The fight screen SHALL check the objectives after every played or skipped turn (after finishing
the runner whose turn it was, obstacle-courses) and at the start of every round, and the first met, in list order,
SHALL end the fight with its outcome: logged, notified, saved, Act and Dry run disabled. `protect` SHALL be a loss for
its side; `finish` a win or a loss as obstacle-courses says; every other type a win.

#### Scenario: The team wins

- **WHEN** in Dogs in the Alley the last guard dog able to act goes down and both players can still act
- **THEN** the fight stops with "Players win" and the outcome is saved in `fight.settings`

#### Scenario: Escape

- **WHEN** one player flees by the avenue in Dogs in the Alley (`escape`, `count` 1)
- **THEN** the fight stops with the players' win, even with the dogs still standing

#### Scenario: Survive

- **WHEN** round 9 begins in Wolves in the Park with one player able to act (`survive`, `rounds` 8)
- **THEN** the fight stops with the players' win

#### Scenario: Protect

- **WHEN** the preset with id `witness` goes down and an objective `protect` for `players` names it
- **THEN** the fight stops with "Players lose: <name> is down"

#### Scenario: Finish

- **WHEN** in Rooftop Run the only runner ends a turn in the finish zone in round 7
- **THEN** the fight stops with the players' win, its text listing the runner in round 7

#### Scenario: Keep going

- **WHEN** `K` is pressed after an outcome
- **THEN** the fight goes on and no objective is checked again

### Requirement: Rounds

The fight screen SHALL count rounds in a scenario fight, starting at 1 and adding one each time the turn order wraps,
show the round and the first objective with a count or a round in the sub-title (for a `finish`, the runners finished
out of all runners: "Finished 1/3"), and keep the round in the fight state's `scenario` (fight-state), so that taking a
turn back restores the round it was played in.

#### Scenario: The second round

- **WHEN** the last fighter in the order ends their turn
- **THEN** the sub-title says "Round 2"

#### Scenario: Back into the previous round

- **WHEN** round 2 has just begun with Zoya Mitchell up and the turn before it, Aida Grassi's last turn of round 1, is
  taken back
- **THEN** the sub-title says "Round 1" and Aida Grassi is up

#### Scenario: Runners home

- **WHEN** in a course with three runners the first has finished
- **THEN** the sub-title says "Finished 1/3"

### Requirement: Reinforcements

A scenario SHALL accept `waves`, each with a trigger (`round`; `entered` with a zone and a side; `down` with a side and a
count), a `message` with no digits and fighter entries (a sheet or a creature, with an optional `at` or `zone`). Each
wave SHALL arrive once when its trigger holds: its fighters join the turn order with rolled initiative, are placed on
their cell (a taken one: the nearest free cell), in their zone, or by an exit, take their side, AI and lethality, and the
message is logged as a narrator line and notified. A wave with `times` (more than 1) and `every` SHALL come again at the
start of the round `every` rounds after each arrival, until it has come `times` times in all, each arrival spawning
its fighters anew; `times` above 1 SHALL need `every`, and `every` a `times` above 1.

#### Scenario: A fourth dog

- **WHEN** round 4 begins in Dogs in the Alley
- **THEN** Guard dog 4 joins on side `dogs` by the back door and the log has "A fourth dog slips out of the back door."

#### Scenario: Only once

- **WHEN** the `entered` zone of a wave is entered a second time
- **THEN** no second wave arrives

#### Scenario: A thug every two rounds

- **WHEN** a wave has `"when": {"round": 2}`, `"times": 3` and `"every": 2`
- **THEN** a thug arrives at the start of rounds 2, 4 and 6, and none at round 8

#### Scenario: A repeat after a trigger

- **WHEN** a wave with `"times": 2, "every": 3` arrives when the players enter its zone in round 2
- **THEN** it arrives again at the start of round 5, and entering the zone again in round 3 brings nobody

### Requirement: Scenario state survives a resume

`fight.state` SHALL keep a scenario fight's progress as its `scenario` object (round, preset refs, fled fighters, waves
arrived, a repeating wave's arrivals so far and the round it comes next, the outcome, whether play went on after it, a tournament match's extra round), and `fight.settings` SHALL keep
its objectives and waves; `--resume` SHALL restore them without reading the scenario file. Every fighter in the state
SHALL be an id (fight-state, Fighter ids): `refs` maps each preset id to a fighter id, and `fled`, `started`, `seen`,
`aftermath` and `aftermath_cycle` hold fighter ids; `names` SHALL map each fighter id the state has seen to their name,
so an objective's text can name a fighter no longer in the scene. A scenario state still in `fight.settings`
(`scenario_state`, with `round`) SHALL be read into the state's `scenario` on load, one saved with names (a
`fight.settings` without `version`) translated to ids first.

#### Scenario: Resuming mid-scenario

- **WHEN** a scenario fight in round 5 with the round-4 wave arrived is resumed
- **THEN** the round is 5, the wave doesn't arrive again, and the objectives are checked as before

#### Scenario: Protecting someone who goes down

- **WHEN** a scenario's preset `aida` (sheet `fighters/aida_grassi.json`) must be protected and Aida goes down
- **THEN** `refs` has `"aida": "aida_grassi"` and the outcome's text says "Aida Grassi is down"

#### Scenario: An old scenario state

- **WHEN** a `fight.settings` without `version` has `"scenario_state": {"refs": {"aida": "Aida Grassi"}, "fled":
  ["Aida Grassi"], ...}` and the fight is resumed
- **THEN** `refs` is `{"aida": "aida_grassi"}` and `fled` is `["aida_grassi"]`

#### Scenario: Taking back an arrival

- **WHEN** Guard dog 4 arrives at the start of round 4 of Dogs in the Alley, Zoya Mitchell plays the first turn of the
  round, and two turns are taken back
- **THEN** Guard dog 4 is not in the fight, the wave is not among those arrived, the round is 3, and the wave arrives
  again when round 4 begins

### Requirement: Objective and wave checks

`balance.lint_scenario()` SHALL report errors for an unknown `who` id, a `rounds` or `count` below 1, a zone or wave cell
off the map or blocking, an unknown object in `take`, a wave fighter that doesn't resolve, a sheet in a wave with `times`
above 1, a digit in a wave's message,
duplicate preset ids, and a side no preset, slot or wave has; and a warning for an objective whose side has no slot and
no preset able to act.

#### Scenario: A digit in a message

- **WHEN** a wave's message is "2 more dogs arrive"
- **THEN** the lint has an error for that wave's message

### Requirement: The keys screen underlines only its headings

The keys screen (`?`) SHALL show each group's heading bold and underlined, and the key rows under it SHALL carry no
underline.

#### Scenario: Keys on the fight screen

- **WHEN** `?` is pressed on the fight screen
- **THEN** "General", "Turn" and the other headings are underlined, and rows such as "x  Act" are not

### Requirement: Links follow a moved file

The system SHALL follow a moved file: when a scenario's `map`, a scenario preset's or wave's `sheet`, or a tournament
participant's or team member's `sheet` names a file that is not there, and that file's name is a uuid name
(`<uuid4>.json`), it SHALL find the file of that name anywhere under the kind's folder (`data/maps/` for a map, `data/fighters/` for a sheet,
subfolders included, hidden ones skipped) and use it. The same SHALL hold for the absolute sheet and map paths a saved
fight (`fight.settings`) or a saved tournament (`tournament.json`) keeps, so they resume after the file moved. A file
whose name is not a uuid name SHALL not be searched for (two such files may share a name).

#### Scenario: A map moved by hand

- **WHEN** a scenario says `"map": "<uuid>.json"` and that file was moved by hand into `data/maps/city/`
- **THEN** the scenario loads with the map at `data/maps/city/<uuid>.json`, and its lint is clean

#### Scenario: A saved fight after a move

- **WHEN** a fight saved with a sheet at `data/fighters/<uuid>.json` is resumed after the sheet moved into
  `data/fighters/act_one/`
- **THEN** the fight resumes with that fighter, read from its new place

#### Scenario: A readable name is not searched

- **WHEN** a scenario says `"map": "alley.json"` and no `data/maps/alley.json` exists, but `data/maps/old/alley.json` does
- **THEN** the map is not found, and the lint says so

### Requirement: Big fighters in scenarios

A preset's, a slot's and a wave fighter's `at` SHALL be the top-left cell of the fighter's footprint, and the
scenario lint SHALL check every cell of it (off the map, blocking, taken by another entry's footprint). A deploy zone
SHALL place a big fighter on a top-left cell whose whole footprint is in the zone and free. A wave fighter whose cell
is taken SHALL arrive on the nearest top-left cell with a free footprint. The lint SHALL warn when a large or huge
preset or wave fighter can't reach any other fighter's cells from where it starts.

#### Scenario: A cyclops in the alley

- **WHEN** a scenario on a 1-cell-wide alley has a cyclops preset at 3,4 whose cell 4,4 is a wall
- **THEN** the lint has the error "Cyclops: cell 4,4 blocks (the wall)"

#### Scenario: Stuck in the corner

- **WHEN** a cyclops preset starts in a room whose only door is 1 cell wide
- **THEN** the lint warns that the cyclops can't reach anyone from where it starts

#### Scenario: A devil arrives

- **WHEN** a wave brings a devil at 10,5 and 10,5 is taken by a fighter
- **THEN** the devil arrives on the nearest top-left cell whose 2×2 square is free

### Requirement: Attitude of presets and wave fighters

A scenario preset and a wave fighter SHALL accept an optional `attitude` (one of aggressive, defensive, passive,
avoiding, follow); scenario setup SHALL put it in the fight's attitude overrides for that fighter. An unknown value
SHALL be a lint error naming the five.

#### Scenario: A hostage to lead out

- **WHEN** a scenario's preset `hostage` is the `woman` creature with `attitude: follow` on the players' side
- **THEN** once the fight starts the hostage's attitude reads as `follow`

#### Scenario: A typo

- **WHEN** a preset says `attitude: scared`
- **THEN** the scenario lint reports an error for it

### Requirement: The party zone

A scenario SHALL accept an optional `party_zone`, a zone `[x1, y1, x2, y2]` or `[x1, y1, x2, y2, z]`: where a random
encounter places the party (`world-encounters`). The scenario lint SHALL refuse a `party_zone` outside the map and
one with no standable cell. A scenario played any other way SHALL ignore it.

#### Scenario: A camp in the clearing

- **WHEN** a scenario has `"party_zone": [2, 2, 4, 3]` on a 10x10 map
- **THEN** it loads, and its lint has no error

#### Scenario: Off the map

- **WHEN** a scenario on a 10x10 map has `"party_zone": [8, 8, 12, 9]`
- **THEN** the lint refuses it, naming `party_zone`

### Requirement: Greetings and triggers

A scenario preset SHALL accept `greeting`: `{text, choices?}`, each choice `{text, then}` with `then` one of `end`,
`leave` or `fight`. A scenario SHALL accept `triggers`: a list of zones `[x1, y1, x2, y2(, z)]` or `{zone, text?}`.
Both SHALL be ignored outside a peaceful place. The scenario lint SHALL refuse a greeting with no text, a choice with
another `then`, and a trigger zone off the map or on a party slot's zone.

#### Scenario: A greeting with a bad choice

- **WHEN** a preset's greeting has a choice with `"then": "dance"`
- **THEN** the lint has an error naming the preset and the choice

#### Scenario: Played as a straight fight

- **WHEN** a scenario with a greeting and a trigger zone is started with `--scenario`
- **THEN** it plays as before: initiative at once, no talk, nothing triggered

### Requirement: A preset's pack

A scenario preset SHALL accept a `pack` (a list of object records) that replaces its sheet's or creature's starting
pack in that scenario, its equal stacks merged at join. The scenario lint SHALL check it as a sheet's starting pack
(over capacity, a bulky object) and SHALL warn about an object without a `value` in it ("barman: hip flask has no
value: it is not for sale").

#### Scenario: Stock behind the bar

- **WHEN** the barman's preset has `"pack": [painkillers, hip flask, money with "count": 60]`
- **THEN** he joins with those three items and not his sheet's own pack

#### Scenario: Free stock

- **WHEN** a preset's pack holds a hip flask with no `value`
- **THEN** the scenario lint warns "barman: hip flask has no value: it is not for sale"

### Requirement: A preset at night

A scenario preset SHALL accept `night`: `present` (the default), `absent` or `asleep`; the scenario lint SHALL refuse
any other value. Outside a peaceful place opened at night, `night` SHALL change nothing: a campaign step, an encounter,
a straight place and `--scenario` place the preset as before.

#### Scenario: A bad value

- **WHEN** a preset has `"night": "drunk"`
- **THEN** the scenario lint fails with "presets: barman: night must be present, absent or asleep"

#### Scenario: Ignored in a straight fight

- **WHEN** a scenario whose `regular` has `"night": "absent"` is played with `--scenario`
- **THEN** the regular is placed

### Requirement: A count of creatures

A preset and a wave fighter SHALL accept an optional `count` of at least 1: that many clones of the entry's creature.
`R.load_scenario()` SHALL replace such an entry by that many entries without the `count`, in its place in the list, so
a fight, a playout and a saved fight see plain entries. A `count` above 1 SHALL be refused by the schema with a `sheet`,
on a preset with an `id`, and on a preset with an `at`. A wave with `times` SHALL bring the whole count at every arrival.

#### Scenario: Six women in one entry

- **WHEN** a scenario has the preset `{"creature": "woman", "count": 6, "zone": [9, 19, 10, 21], "side": "raiders"}`
- **THEN** `R.load_scenario()` gives six entries with that creature, zone and side and no `count`, and the fight has
  Woman 1 to Woman 6 on side `raiders`

#### Scenario: A wave of six, twice

- **WHEN** a wave has `"when": {"round": 2}`, `"times": 2`, `"every": 3` and the fighter `{"creature": "woman", "count":
  6, "zone": [9, 19, 10, 22]}`
- **THEN** six women arrive at the start of round 2 and six more at the start of round 5

#### Scenario: A count of a sheet

- **WHEN** a preset or a wave fighter has `"sheet": "fighters/aida_grassi.json"` and `"count": 2`
- **THEN** the schema rejects it

#### Scenario: A count with an id

- **WHEN** a preset has `"id": "alpha"`, `"creature": "wolf"`, `"zone": [1, 1, 3, 3]` and `"count": 2`
- **THEN** the schema rejects it

#### Scenario: A count on one cell

- **WHEN** a preset has `"creature": "wolf"`, `"at": [2, 4]` and `"count": 2`
- **THEN** the schema rejects it

#### Scenario: A count of one

- **WHEN** a preset has `"creature": "wolf"`, `"at": [2, 4]` and `"count": 1`
- **THEN** the scenario loads with one wolf on 2,4

### Requirement: Presets in a zone

A preset with a `zone` SHALL be placed when the scenario is set up, after every entry with an `at`: on the free cell of
the zone nearest its centre, a big fighter on a top-left cell whose whole footprint is in the zone and free. The zone
SHALL NOT become the deploy zone of the preset's side, and SHALL NOT need a side. The difficulty playout SHALL place
them by the same rule. `balance.lint_scenario()` SHALL report an error when a preset's zone is off the map or has no
room left for a preset placed in it.

#### Scenario: Filling a zone

- **WHEN** a scenario has six wolves in the zone 9,19 to 10,21, whose six cells are free
- **THEN** each of those cells holds one wolf when the fight starts

#### Scenario: Big fighters in a zone

- **WHEN** a scenario has two devils (2×2) in the zone 1,1 to 6,2
- **THEN** one stands on 3,1 and the other on 5,1, each footprint inside the zone

#### Scenario: Not a deploy zone

- **WHEN** a preset on side `raiders` starts in a zone and a `raiders` wave fighter has no `at` or `zone`
- **THEN** the wave fighter comes in by an exit, not in the preset's zone

#### Scenario: A slot's zone is kept

- **WHEN** a preset and a slot are both on side `players`, the preset in the zone 1,1 to 2,2 and the slot in the zone
  8,8 to 9,9
- **THEN** the deploy zone of `players` is 8,8 to 9,9

#### Scenario: The playout agrees

- **WHEN** a scenario with six wolves in a zone is played out by `playout.play()`
- **THEN** the opening cells of the wolves are the ones the fight's setup gives them

#### Scenario: A zone too small

- **WHEN** a preset has `"count": 7` in a zone of six free cells
- **THEN** the lint has an error for that zone, and six in the same zone have none

### Requirement: Goals of presets and wave fighters

A scenario preset and a wave fighter SHALL accept an optional `goal`: a zone written like `zone` (`[x1, y1, x2, y2]`,
an optional fifth number for the level). Scenario setup SHALL put each fighter's goal (its entry's, else the zone of
its side's first `reach` or `finish` objective, else for a fighter who isn't fixed the zone of the first `finish`
objective with no side) in the fight's goal overrides by fighter id; a wave fighter's SHALL be added when it arrives.
The scenario lint SHALL report as an error a goal off the map, of the wrong shape, or with no cell a fighter can stand
on.

#### Scenario: A platoon sent across

- **WHEN** a scenario's preset rifleman with `"count": 8` has `"goal": [43, 2, 47, 21]`
- **THEN** once the fight starts each of the eight riflemen has that goal

#### Scenario: Reinforcements keep the goal

- **WHEN** a wave fighter with `"goal": [43, 2, 47, 21]` arrives
- **THEN** from its arrival its goal is that zone

#### Scenario: A goal in the river

- **WHEN** a preset's `goal` covers only blocking cells
- **THEN** the scenario lint reports an error for it

#### Scenario: A goal off the map

- **WHEN** a preset's `goal` is `[60, 0, 62, 2]` on a 48-cell-wide map
- **THEN** the scenario lint reports an error for it

#### Scenario: Runners head for the finish

- **WHEN** a `players` slot has no `goal` and the scenario's only objective is `finish` for `players` with zone
  `[30, 2, 31, 4, 1]`
- **THEN** the slot's fighter has that goal

### Requirement: Goals survive a resume

`fight.settings` SHALL keep the fight's goal overrides as `goal` ({fighter id: zone}); `--resume` SHALL restore them
without reading the scenario file. A `fight.settings` without `goal` SHALL have none.

#### Scenario: Resuming the crossing

- **WHEN** a Battlefield fight is saved in round 3 and resumed
- **THEN** every west fighter has the same goal as before

#### Scenario: An old fight

- **WHEN** a fight folder whose `fight.settings` has no `goal` is resumed
- **THEN** it opens with no goals

### Requirement: A scenario fighter's loadout

A scenario preset and a wave fighter SHALL accept `holding` (one object record with no `at`), `pack` (a list of object
records) and `worn` (a list of object records tagged equipment), each replacing that part of what its sheet or creature
starts with in that scenario, and an entry without one of them SHALL keep that part as it is. A `holding` of `null`
SHALL be refused.

- **Clones:** every fighter a `count` makes SHALL get its own copy of the entry's loadout.
- **Waves:** a wave fighter SHALL arrive with its loadout, in a fight and in a simulated fight (`playout`), and a wave
  that comes again SHALL bring it each time.
- **The lint:** the scenario lint SHALL check a loadout as a sheet's starting one, counting the entry's `pack` and `worn`
  or, where it has none, its sheet's or creature's: a bulky object in the pack, a load over 2 × STR + 2, a pack on a
  non-humanoid, a worn object that isn't equipment, two pieces in one slot. A wave fighter's pack SHALL get no warning
  about an object with no `value`. A message that would repeat for each clone SHALL be reported once.

#### Scenario: Armed clones

- **WHEN** a preset has `"creature": "woman"`, `"count": 3`, a `zone` and `"holding"` a kitchen knife record
- **THEN** three women start the fight, each holding her own knife

#### Scenario: Only what's named changes

- **WHEN** a creature whose template has a bandage in its pack has a preset with `"holding"` a kitchen knife and no `pack`
- **THEN** it starts holding the knife with the bandage still in its pack

#### Scenario: Worn from the start

- **WHEN** a preset has `"worn"` a leather jacket record
- **THEN** it starts wearing the jacket, and the jacket counts toward its load

#### Scenario: A wave comes armed

- **WHEN** a wave fighter has `"creature": "woman"`, `"count": 2` and `"holding"` a kitchen knife record, and the wave
  comes in
- **THEN** both women who arrive hold a knife

#### Scenario: A repeating wave comes armed each time

- **WHEN** that wave has `"times": 2` and `"every": 8` and comes in the second time
- **THEN** both women of the second arrival hold a knife

#### Scenario: A simulated wave

- **WHEN** a `playout` of that scenario brings the wave in
- **THEN** the arrivals' status holds the knife

#### Scenario: A sheet in a wave

- **WHEN** a wave fighter has a `sheet` and a `pack`
- **THEN** that fighter arrives with that pack and not their sheet's own

#### Scenario: A bad holding

- **WHEN** a preset's `holding` is `null`, or an object with an `at`
- **THEN** the scenario is refused, naming `holding`

#### Scenario: Too much to carry

- **WHEN** a wave fighter's `pack` and `worn` weigh more than its creature's 2 × STR + 2
- **THEN** the scenario lint reports the load, naming the fighter

#### Scenario: Armour that isn't

- **WHEN** a preset's `worn` holds a kitchen knife
- **THEN** the scenario lint reports that it isn't equipment

#### Scenario: Said once

- **WHEN** a preset with `"count": 6` has a `worn` holding two pieces for the head
- **THEN** the scenario lint reports that problem once

