# dm-tools Specification

## Purpose
TBD - created by archiving change dm-tools. Update Purpose after archive.
## Requirements
### Requirement: DM commands

The chronicle SHALL accept these commands, appended with `by: "dm"`, each checked by `why_not()` and applied by
`apply()` like the player's: `dm_flag {flag, set}`, `dm_give {fighter, item, count}`, `dm_take {fighter, item, count}`,
`dm_hp {fighter, delta}`, `dm_wounds {fighter, delta}`, `dm_put {map, cell}`, `dm_npc {npc, attitude?, fate?, home?}`,
`dm_reveal {map, zone | entry}`, `dm_hide {map, zone | entry}`, `dm_spawn {scenario}`, `dm_result {history, result}`,
`dm_forget {place}`, `dm_say {text}` and `dm_arc {arc, go | stall}`. Every DM command MAY carry `note` and `hidden`.
`dm_hp` SHALL keep HP between 1 and the max and refuse a dead fighter; `dm_wounds` SHALL keep knockdowns at 0 or more
and set or remove `wounded` as `mend` does; `dm_give` SHALL ignore pack capacity; `dm_take` SHALL refuse what the
fighter doesn't carry; `dm_put` SHALL refuse a cell that isn't standable and mark the cells around it seen; `dm_flag`
with `set: false` SHALL be the only way a world flag is cleared; `dm_spawn` SHALL start the scenario as an encounter
where the party stands, played and recorded as an encounter is (with no rest owed); `dm_result` SHALL change a history
row's result and whether its place is done; `dm_forget` SHALL clear a place's remembered facts. While the party is in a
fight, `dm_hp`, `dm_wounds`, `dm_give`, `dm_take`, `dm_put` and `dm_spawn` SHALL be refused ("the party is in a fight").

#### Scenario: A gift

- **WHEN** the DM gives Aida Grassi 2 painkillers in the Ashford chronicle
- **THEN** her pack has painkillers with a count of 2, the log's last entry is `dm_give` with `by` `dm`, and the player
  view's log tells it in words with no digits

#### Scenario: Never a kill

- **WHEN** Aida Grassi is at 5 HP and the DM changes her HP by -20
- **THEN** she is at 1 HP

#### Scenario: Somewhere else

- **WHEN** the DM puts the party at `town` 2,7
- **THEN** the party stands on `town` at 2,7 and the cells around it are seen

#### Scenario: A wall is no place

- **WHEN** the DM puts the party on a wall cell
- **THEN** the command is refused with the cell named and nothing is appended

#### Scenario: Not during a fight

- **WHEN** the party is in the anchor's fight and the DM changes Aida Grassi's HP
- **THEN** it is refused with "the party is in a fight"; a `dm_flag` at the same moment is appended

#### Scenario: An ambush out of nowhere

- **WHEN** the DM spawns the scenario Dogs in the Alley while the party is on `region`
- **THEN** the chronicle's place in progress is that encounter, played on its map with the party in its party zone,
  and its result is recorded as an encounter's

#### Scenario: A place forgotten

- **WHEN** a peaceful place remembers a dead preset and a hostile one, and the DM forgets it
- **THEN** the next visit opens with every preset as the scenario places them, in peace

#### Scenario: A flag cleared

- **WHEN** the world flag `pete_dead` is set and the DM clears it
- **THEN** the flag is no longer set, and a dialogue choice needing `pete_dead` is hidden again

### Requirement: Hidden notes

A DM entry with `hidden: true` SHALL never be told by the narrator nor shown in the player view's log; the DM view's
log SHALL list it greyed, with its `note`. `dm_say` SHALL be told as written. Every other DM command SHALL have its own
words in the narrator's voice, with no digits and never "turn".

#### Scenario: A secret

- **WHEN** the DM gives Aida Grassi a key with `hidden` and the note "for the cellar"
- **THEN** the player view's log has no line for it and the DM view's log shows it greyed with "for the cellar"

#### Scenario: The DM speaks

- **WHEN** the DM says "The rain stops."
- **THEN** the log has the line "The rain stops."

### Requirement: The DM's undo

The DM's undo SHALL take back the last entry only when it is the DM's, and refuse a `dm_spawn` whose fight has begun
("the fight has begun: it can't be taken back"). The player's undo SHALL refuse a DM entry ("the DM did that").

#### Scenario: Taken back

- **WHEN** the last entry is a `dm_give` and the DM undoes
- **THEN** the painkillers are gone from Aida Grassi's pack and the log has no such entry

#### Scenario: Not yours

- **WHEN** the last entry is a `dm_give` and the player presses `u`
- **THEN** undo is refused with "the DM did that"

#### Scenario: Not the player's either

- **WHEN** the last entry is the player's move and the DM undoes
- **THEN** it is refused with "the last entry is the player's"

### Requirement: The fights-world command

`fights-world <folder> status` SHALL print the party's map and cell, the clock, the party, the world flags and the
places with remembered facts; `fights-world <folder> list` SHALL print the log's entries told in words (`--hidden` to
include hidden ones, `--last N`); `fights-world <folder> <command> ...` SHALL append one DM command (`--hidden`,
`--note TEXT`) and print the narrator's line, "hidden", or the refusal with exit code 1; `fights-world <folder> undo`
SHALL take back the DM's last entry. `--json` SHALL print the appended entry. The chronicle SHALL be loaded with the
load check first, as the world screen loads it.

#### Scenario: From the command line

- **WHEN** `fights-world <the Ashford chronicle> give "Aida Grassi" painkillers --count 2` runs
- **THEN** it prints the narrator's line, exits 0, and the chronicle's log ends with that `dm_give`

#### Scenario: Refused on the command line

- **WHEN** `fights-world <the Ashford chronicle> take "Aida Grassi" crowbar` runs and she carries no crowbar
- **THEN** it prints the reason, exits 1, and nothing is appended

### Requirement: The DM menu

In the world screen's DM view, `M` SHALL open the DM menu: every DM command with a small form (fighters, objects,
scenarios, places, NPCs and arcs picked from lists, a cell from the map cursor, a count, a text), "Hidden" and "Note"
on every form, and "Undo DM entry". Confirming a form SHALL append the command or show its refusal. `M` SHALL do
nothing outside the DM view.

#### Scenario: Through the menu

- **WHEN** the DM view is on, the DM presses `M`, picks "Give", Aida Grassi, painkillers and a count of 1, and confirms
- **THEN** Aida Grassi carries one more painkillers and the menu closes

### Requirement: The danger overlay

In the DM view, `R` SHALL cycle the overlay: none, risk, danger. The danger overlay SHALL tint every entry to a place
by the difficulty band of its scenario for the living party with their current statuses, and every painted encounter
area (and the map's default table) by its table's band, computed in a background worker, nearest to the cursor first,
drawn after the first batch and refined as batches finish; the cursor SHALL show the band and its range ("the docks:
hard (deadly to easy)"). A new entry in the chronicle or a change to the world file SHALL discard the results and
start again. The player view SHALL never show it.

#### Scenario: How bad is the alley

- **WHEN** the DM view is on `town` with the danger overlay and the worker's rating of the anchor's scenario for the
  party is `deadly`
- **THEN** the anchor's entry is tinted as deadly and the cursor on it shows "deadly" with its range

#### Scenario: Ratings follow the party

- **WHEN** the danger overlay is drawn and the party waits
- **THEN** the results are discarded and rated again for the party's new statuses

### Requirement: Editing the world during play

In the DM view, `E` SHALL open the editor on the chronicle's world (`--open world:<world>/<id>`, the place or NPC under
the cursor, else the world), as a child process. When the world file changes, the world screen SHALL read the world
again and run the load check, appending its fixes as `reconcile` entries by `dm` and showing its warnings in the log.

#### Scenario: A place added mid-play

- **WHEN** the DM presses `E`, the (fake) editor adds a place `cellar` with an entry on `town` and exits
- **THEN** the town map offers the `cellar` entry without restarting the game

#### Scenario: A map pulled from under the party

- **WHEN** the DM presses `E` and the (fake) editor removes the map the party stands on
- **THEN** the world screen puts the party on the start map, appends a `reconcile` entry and warns in the log

### Requirement: The DM app

`uv run fight --dm <chronicle folder>` SHALL open the chronicle in DM mode: the world screen in the DM view, which
can't be turned off, with `M`, `R` and `E`, and no player commands bound; `uv run fight --web --dm <chronicle folder>`
SHALL serve the same DM app to every tab of a server of its own. While open it SHALL keep a heartbeat file
`chronicle.dm` (rewritten every 10 seconds, removed on exit, stale after a minute); in the browser it SHALL be
rewritten only while a tab is connected, so a closed tab goes stale as a closed terminal does. A player's world screen
on the same chronicle, in a terminal or a browser, that sees a fresh heartbeat SHALL refuse `D` ("the DM is at the
table") and show "DM present" in its title. Each side SHALL pick up the other's entries through the chronicle's
refresh, whichever front end each runs in. While the party is in a fight, the DM app SHALL show "the party is in
<place>" and keep the commands that don't touch the party.

#### Scenario: Two terminals

- **WHEN** a DM app and a player's world screen are open on one chronicle and the DM gives Aida Grassi painkillers
- **THEN** after the player's next refresh, the party panel shows them, and the player's log tells it

#### Scenario: No peeking

- **WHEN** the DM app's heartbeat is fresh and the player presses `D`
- **THEN** the DM view stays off and the screen says "the DM is at the table"

#### Scenario: The DM left

- **WHEN** the heartbeat file is older than a minute
- **THEN** the player's `D` works again

#### Scenario: A player move under the DM's eyes

- **WHEN** the player moves the party while the DM app is open
- **THEN** after the DM app's next refresh, its map shows the party where it moved

#### Scenario: The DM in a browser

- **WHEN** the DM app runs in a browser tab and a player's Textual world screen is open on the same chronicle
- **THEN** the player's title says "Brawl · DM present" and `D` says "the DM is at the table"

