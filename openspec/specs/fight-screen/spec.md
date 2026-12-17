# fight-screen Specification

## Purpose

The fight screen (`fight.py`, Textual) runs a fight turn by turn on top of the engine: it rolls initiative, lets the
user pick a target, action, object and compel target for whoever's turn it is, resolves or dry-runs it, saves the
sheets and logs everything. It manages who is in the fight (leaving, joining, spawning creatures, fleeing), per-fight
sides and lethality, the AI's suggestion, and saves its settings so a fight can be resumed.
## Requirements
### Requirement: Starting a fight

The system SHALL start from sheet files and common creatures (`--creature ID`, repeatable, spawned into the fight's
folder), with optional scene tags (`--env`), seed, and alternative common actions and creatures paths, and SHALL open
the fight's folder (`<saves>/<date>_<time>/`, or the `--resume` folder) as the fight whose state is read and saved, with
`--no-log` too. A new fight SHALL start every fighter on their starting status with an empty ground. It SHALL refuse
to start with fewer than two characters, with two characters of the same name, or when fewer than two are alive or
nobody is standing. A saved fight that is over SHALL resume at its end, as it was left (the outcome said again, no
new round counted, the narrator, undo, edits and joiners available), unless nobody at all is left in it. `--reset` with `--resume` SHALL first put every fighter back on their starting status and empty
the ground; without `--resume` it SHALL change nothing and say on stderr that a new fight always starts fresh.

#### Scenario: Needs two

- **WHEN** only one sheet is given
- **THEN** it exits with "need at least two characters" and no app runs

#### Scenario: A finished fight is resumed

- **WHEN** a fight in which one of two fighters died is resumed
- **THEN** it opens over, in the same round, the narrator can tell its turns, and undo takes the last one back

#### Scenario: Reset first

- **WHEN** `--resume DIR --reset` is given and a fighter is down in that fight
- **THEN** that fighter's status equals their starting status before the fight starts

#### Scenario: A new fight is fresh

- **WHEN** a fight is started with a sheet whose last fight left them down
- **THEN** they start with full HP and the sheet file is not written

### Requirement: Initiative and turn order

The system SHALL roll d10 plus initiative for every fighter at the start, log the rolls and order them highest
first, cycle through that order, and keep the order, whose turn it is, the turn number and whether the order wrapped
in the fight's state (fight-state, `turns`), written when they change. A fight that already has a saved order (a
resume) SHALL keep it and roll nothing.

#### Scenario: Higher initiative goes first

- **WHEN** A has initiative 5 and B 1, and both roll the same d10
- **THEN** A acts first

#### Scenario: The order is saved

- **WHEN** Zoya Mitchell (14) goes before Aida Grassi (9) and Zoya has played turn 1
- **THEN** `fight.state` has `turns.order` `["zoya_mitchell", "aida_grassi"]`, `turns.at` 1 and `turns.no` 2 once
  Aida's turn begins

### Requirement: Turns that can't be played are skipped

The system SHALL skip the turn of a fighter who is down, unconscious, or compelled with no way to comply, running
upkeep for them (timers and bleeding still tick), saving their sheet, logging why with the turn number and the
narrator line, and moving on; the dead are skipped without upkeep.

#### Scenario: A downed fighter skips

- **WHEN** it is the turn of a fighter at 0 HP
- **THEN** the log says they are down and skip the turn, and the next fighter is up

### Requirement: Acting and dry runs

The system SHALL check legality for the selected action, target, object and compel target and report why it is
blocked. Act SHALL apply it to the fight's session (resolve, clean up, one `act` entry in `fight.commands`, every
fighter's status and the ground in `fight.state`), log the beat, rolls, checks, flags and narrator line, and start the
next turn; it SHALL write no sheet file. Dry run SHALL resolve it on the current state and show the state it returns,
keeping nothing: the session's state, the ground and the fight's files stay as they were.

#### Scenario: Dry run changes nothing

- **WHEN** a dry run of a pick-up is made
- **THEN** the fight's state, its ground and `fight.commands` are unchanged and the log is tagged DRY RUN

#### Scenario: Blocked action

- **WHEN** the selected action is not legal
- **THEN** Act notifies the reason and nothing is resolved

#### Scenario: Act saves the fight, not the sheets

- **WHEN** a jab lands on Dario
- **THEN** the fight folder's `fight.state` records Dario's lower hp and his sheet file is unchanged

### Requirement: Per-fighter remembered selections

The system SHALL remember each fighter's highlighted action and the target they acted with ("self / no target"
included) and restore them on their next turn; a compulsion's forced target SHALL win over the memory, and a
remembered target who died or left SHALL fall back to the default pick (standing opponents first).

#### Scenario: Back to the same target

- **WHEN** A struck B last turn and it is A's turn again
- **THEN** B is selected and A's last action is highlighted if still legal

### Requirement: Action list and details

The system SHALL list the actor's actions with usable ones first, grouped by category, blocked ones marked, costs
shown and personal actions starred, and SHALL show details for the highlighted action: why it is blocked, its roll,
damage, conditions, submission, compulsion, and its requirements in words.

#### Scenario: Requirements in words

- **WHEN** `stomp` is highlighted
- **THEN** the details say "Needs: defender: prone; defender not: pinned"

### Requirement: Log, narrator lines and copying

The system SHALL append every log line to the fight folder's `log.txt` (`<saves>/<date>_<time>/log.txt`, or
`DIR/log.txt` with `--resume DIR`) unless `--no-log`, show the narrator line of every played or skipped turn in a
colour nothing else uses, copy the mouse selection with ctrl+c (which never quits; ctrl+q quits), and copy with `s`
the last played turn's narrator line plus those of the turns skipped after it. While the "with positions" toggle is
on, `s` SHALL copy the positions line (`R.positions_prose()` of the fighters in the fight, with the last played turn's
actor as the actor) first, then those narrator lines, one per line.

#### Scenario: The log is in the fight's folder

- **WHEN** a new fight starts at 2026-10-21 14:49:43 with logging on
- **THEN** its log is `<saves>/2026-10-21_144943/log.txt`, and no `<saves>/2026-10-21_144943.txt` is written

#### Scenario: ctrl+c without a selection

- **WHEN** ctrl+c is pressed with nothing selected
- **THEN** nothing is copied, the app keeps running and a hint is shown

#### Scenario: Copy with positions

- **WHEN** on the warehouse Marco (24,1) has just jabbed Dario (25,1), the toggle is on and `s` is pressed
- **THEN** the clipboard's first line is "Marco is by the loading door, close to Dario; Dario is by the loading door,
  close to Marco." and the next line is that turn's narrator line

#### Scenario: Copy without positions

- **WHEN** the toggle is off and `s` is pressed
- **THEN** the clipboard holds only the narrator lines, as before

### Requirement: Leaving the fight

The system SHALL let a fighter leave only while the fight isn't over, when they are standing, not clinched with
anyone alive, and at least two others stay alive. Leaving SHALL take them off the map and end every grapple they are
in, drop any compulsion aimed at them, and remove them from the scene and the order (the next fighter is up if it was
their turn).

#### Scenario: Clinched can't leave

- **WHEN** a fighter in a clinch with a living opponent tries to leave
- **THEN** it is refused with "can't leave: clinched with <name>"

#### Scenario: Leaving from arm's reach

- **WHEN** A stands next to B, not clinched, and leaves
- **THEN** A has no cell, B is apart from A, and the fight state's `grapples` hold no relation with A

### Requirement: Joining and spawning

The system SHALL offer as join candidates the sheets in every folder a fighter of this fight came from and in the
fight's folder, plus a typed path, and a spawn row per common creature. A joiner SHALL come in with this fight's state
for them when it has one (they fled or left earlier), else on their starting status; the optional reset SHALL put
them on their starting status either way. A joiner SHALL be standing and not already in the fight, roll initiative,
be inserted into the order without changing whose turn it is, and be placed on a free cell through the placement
screen (the cursor starting by an exit), arriving apart from everyone who isn't adjacent. Joining a finished fight
SHALL restart it with the fighter after the last actor.

#### Scenario: Spawning two wolves

- **WHEN** a wolf is spawned twice from the roster
- **THEN** "Wolf 1" and "Wolf 2" join, both in the wolf pack, with their sheets in the fight's folder, each on its own
  cell

#### Scenario: Rejoin after the end

- **WHEN** the fight is over and a sheet joins
- **THEN** the fight resumes and the buttons are enabled again

#### Scenario: Back as they left

- **WHEN** Lucia fled with hp 5 and joins again without reset
- **THEN** she comes back with hp 5

### Requirement: Fleeing removes the fighter

The system SHALL take a fighter who successfully flees out of the fight without the leave checks; when that leaves
fewer than two alive the fight SHALL end, and the one who fled SHALL remain a join candidate.

#### Scenario: Fleeing the last rival

- **WHEN** A flees from B, the only other fighter
- **THEN** the fight is over, B is the last one in it, and A can be joined back

### Requirement: The end of a fight

The system SHALL end the fight when one or no fighter is alive or nobody alive can act or will wake up, log and
notify who is left (pointing to `f` to bring someone in), and disable Act and Dry run.

#### Scenario: Last one standing

- **WHEN** the last opponent dies
- **THEN** the log says "Fight over: <name> is the last one in the fight" and the buttons are disabled

### Requirement: Sides and lethality per fight

The system SHALL let the user set, per fight, each fighter's side and lethality in a sides screen (`g`) and with
`--side NAME=SIDE` / `--lethality NAME=LEVEL` (names must be in the fight, lethality one of unconscious, down,
dead), log them when the screen closes, and show each side in the status table.

#### Scenario: Setting a side

- **WHEN** B's side is set to "cops" in the sides screen
- **THEN** the log line starting with "Sides:" mentions "B cops" and the status table shows "(cops)"

### Requirement: The AI suggestion never acts

The system SHALL, on `i`, select the AI's best destination, away or landing cell, target, action, object and compel
target for the actor, show the destination on the map, focus Act, and show the top four suggestions in the details,
each naming its move, without resolving anything.

#### Scenario: Suggest then act

- **WHEN** `i` is pressed
- **THEN** the selection and the destination change and no turn is played until Act or Dry run

#### Scenario: Auto turns move

- **WHEN** an AI-played fighter's best move is to walk next to the target and jab
- **THEN** the auto turn saves the new position and logs the jab

### Requirement: Saved settings and resuming

The system SHALL keep `fight.settings` in the fight's folder (sheets in the fight as absolute paths, lethality, the
map as an absolute path, the deploy zones by side, a scenario's objectives and waves), written atomically and only
when something changed: at every turn start, at the end and after the sides screen. The sides, the scene tags, the
turn order and a scenario's progress (the round included) SHALL be saved in `fight.state` (changed through `sides`,
`env` and `turn` entries of the fight's log); an older `fight.settings` that still has `sides`, `env`, `round` or
`scenario_state` SHALL give the fight's state their values once and lose them at its next write. `--resume DIR` SHALL
bring back the listed sheets (one moved is looked for next to the settings, then by its file name in the fighters
folder (`--fighters`, default `data/fighters/`), one gone is skipped with a message), their statuses, the ground, the
sides, the scene tags, the turn order, whose turn it is and the round from the folder's `fight.state`, the settings,
the map (a missing map file falls back to the default arena with a message), the zones and the same log file, with
`--side`, `--lethality`, `--env`, `--map` and `--zone` given too winning (as `sides` and `env` entries) and extra sheet
files joining; initiative is rolled again only for a fight whose state has no turn order (saved before the order was
kept, or reset), and a fighter who had already played the saved turn is followed by the next one; the fight's log
goes on in the same `fight.commands`. A state entry that matches no sheet, neither a loaded one nor one in the loaded
sheets' folders or the fight's folder, SHALL be kept and reported on stderr ("fight.state: no sheet named Marco
(renamed?), its entry is kept"). A resumed fight SHALL never show the map picker. A settings file without zones SHALL
load with none. Positions SHALL come from the fight's state, except recorded cells that don't fit the map, which are
dropped and placed again.

#### Scenario: Resume a fight

- **WHEN** `--resume` points at a fight folder with two sheets, a wolf, sides, scene tags and a map saved
- **THEN** the app starts with those three fighters, sides, lethality, scene tags and map, everyone where they stood
  and as hurt as they were, logging to the same file

#### Scenario: The same actor is up

- **WHEN** a fight is quit in round 3 at the start of Aida Grassi's turn 12 and resumed
- **THEN** the log says "Order: " with the saved order and no "Rolling initiative...", Aida Grassi is up, and the turn
  is numbered 12

#### Scenario: Quit after acting

- **WHEN** a fight is quit after Aida Grassi's act was saved and before the next turn began, and resumed
- **THEN** the fighter after Aida Grassi in the order is up

#### Scenario: A fight saved before the order was kept

- **WHEN** a fight whose `fight.state` has no `turns` is resumed
- **THEN** initiative is rolled and logged, as it always was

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

- **WHEN** a fight saved on Warehouse with A at 30,40 is resumed with `--map data/maps/arena.json`
- **THEN** no picker is shown, the fight is on the arena, and A is placed again

#### Scenario: Two fights, one fighter

- **WHEN** Marco is down in the fight in `<saves>/a/` and a new fight with Marco is started
- **THEN** Marco is fresh in the new fight, and resuming `<saves>/a/` still finds him down

#### Scenario: A fight recorded before the move

- **WHEN** a fight whose settings list `.../Fights/fighters/zoie_ross.json` (no longer there) is resumed
- **THEN** it goes on with `data/fighters/zoie_ross.json`, with no "is gone" message

### Requirement: Objects on the ground

The system SHALL show the ground pool when the highlighted action picks something up (objects the actor can't lift
dimmed) and pass the highlighted entry's index in the ground so the engine takes it off the ground, and SHALL let
the user add an instance of a common object to the ground with `n`.

#### Scenario: Adding an object

- **WHEN** a baseball bat is added with `n`
- **THEN** it appears on the ground, the fight's state is saved with it and the log has a `ground` entry

### Requirement: AI-played fighters

The fight screen SHALL keep a per-fight set of AI-played (auto) fighters, by fighter id. The user SHALL be able to
toggle the fighter whose turn it is with a key, set any fighter in the sides screen, and name fighters with `--auto
NAME` (repeatable; a name or an id) on the command line; an argument that matches no fighter in the fight SHALL be
rejected on the command line.

#### Scenario: Marked on the command line

- **WHEN** the fight starts with `--auto "Wolf 1"`
- **THEN** Wolf 1 is an auto fighter and the others are played by the user

#### Scenario: Unknown name refused

- **WHEN** `--auto Nobody` names no fighter in the fight
- **THEN** the program exits with an error naming the argument

#### Scenario: Toggled during the fight

- **WHEN** it is Luz's turn and the user presses the auto toggle key
- **THEN** Luz becomes an auto fighter, and pressing it again on a later turn of hers gives her back to the user

### Requirement: Auto turns play themselves

When an auto fighter's turn begins and auto-play isn't paused, the fight screen SHALL pick the AI's suggested move (the
same pick as the suggest key, including the object to pick up and the compel target) in a background worker so the
screen stays responsive (in a presenter host, the AI turn stream's pick for the turn when it matches, `ai-turn-stream`), log the AI's explanation, and act it as a real turn after a short delay. A scheduled or
computing auto turn SHALL do nothing if, by the time it lands, the fight is over, auto-play is paused, the turn has
changed or the app is closing. While the current turn's AI pick is missing Act and Dry run SHALL stay disabled (picks
computed ahead for later turns SHALL NOT disable them), and for an auto
fighter the panes SHALL show no selection (the selection is still the last turn's): the map shades no reach and
previews no path or line, the action list highlights no action and the details say the AI is choosing; the pick shows, all of it, once it lands, and
a pick that won't play (paused, failed) gives the panes their own selection back.

#### Scenario: The auto fighter answers

- **WHEN** A (user-played) acts and B (auto) is next
- **THEN** B's turn is played without input, its sheet is saved and the log shows the AI's reason before the outcome

#### Scenario: Stale timer

- **WHEN** an auto turn is scheduled and the user pauses auto-play before it fires
- **THEN** no action is played when the timer fires

#### Scenario: The screen stays responsive

- **WHEN** an AI pick takes a second to compute
- **THEN** keys (map toggle, pause, quit) are handled meanwhile, and the result is applied when it is ready

#### Scenario: A stale result is dropped

- **WHEN** the user pauses auto-play while a pick is being computed
- **THEN** no action is played when it lands

#### Scenario: No selection until the pick

- **WHEN** an auto fighter's turn begins and the AI is still picking
- **THEN** the map shades no cells, no action is highlighted and the details read "<name>: the AI is choosing a
  move..."; once the pick lands, its action is highlighted, its details shown and its reach shaded

#### Scenario: No path or line until the pick

- **WHEN** the AI is still picking an auto fighter's move and the panes' selection (the last turn's) holds a
  destination and a ranged action at a target 2+ cells away
- **THEN** the map previews no path and no line; once the pick lands, the previews are the pick's

#### Scenario: Work ahead leaves the controls alone

- **WHEN** the stream is computing picks for later turns and the current turn's pick has landed
- **THEN** Act and Dry run are enabled and `u` takes the last turn back

### Requirement: Pause and step

The fight screen SHALL let the user pause and resume auto-play with a key, and play exactly one auto turn with another
key, also while paused.

#### Scenario: Pause

- **WHEN** two auto fighters are fighting and the user pauses
- **THEN** no further turn plays until auto-play is resumed or stepped

#### Scenario: Step

- **WHEN** auto-play is paused and the user presses the step key on an auto fighter's turn
- **THEN** exactly one turn is played and auto-play stays paused

### Requirement: Auto-play stops instead of looping

Auto-play SHALL pause, with a log line saying why, when every fighter still able to act is an auto fighter and they are
all allies; when the suggested move is blocked or there is no legal move; and after a fixed cap of consecutive rounds
(30) of auto turns with no user turn in between, a round being one pass through the turn order. A fixed creature has no
`wait`: when the AI finds no move for an auto fixture, its turn SHALL pass (upkeep, a log line) and auto-play SHALL go
on. The fight's own end SHALL work as for user-played fights.

#### Scenario: A fixture with no move passes its turn

- **WHEN** the AI finds no move for an auto crossbow turret whose turn has begun
- **THEN** the log says it lets the turn pass, the next fighter's turn begins and auto-play is not paused

#### Scenario: Fight to the end

- **WHEN** two enemy auto fighters fight
- **THEN** the fight reaches its end (someone down, dead or out cold) within the cap of auto rounds

#### Scenario: Only allies left

- **WHEN** the only fighters left able to act are auto fighters on the same side
- **THEN** auto-play pauses and the log says there is nobody left to fight

#### Scenario: Nothing but waiting

- **WHEN** the auto fighters' best moves are only waiting
- **THEN** auto-play pauses at the cap instead of running forever

#### Scenario: A big fight is not cut short

- **WHEN** 30 fighters are all auto
- **THEN** auto-play runs 30 rounds (900 turns) before the cap pauses it, not 200 turns

### Requirement: Auto fighters are visible

The status table SHALL mark auto fighters with `[AI]` next to their name.

#### Scenario: Status table

- **WHEN** Wolf is an auto fighter
- **THEN** its row in the status table shows `[AI]` next to the name Wolf

### Requirement: Auto fighters are saved with the fight settings

The saved fight settings (`fight.settings`) SHALL include the auto fighters, and `--resume` SHALL restore them; `--auto`
given with `--resume` SHALL add to them. A settings file without the entry SHALL load with no auto fighters.

#### Scenario: Resume keeps them

- **WHEN** a fight with Wolf on auto is resumed with `--resume DIR`
- **THEN** Wolf is an auto fighter again

#### Scenario: Older settings

- **WHEN** a `fight.settings` written before this change is resumed
- **THEN** the fight starts with no auto fighters

### Requirement: Auto-play delay

The fight screen SHALL play each auto turn after a per-fight delay in seconds (`FightApp.delay`), set at the start
with `--delay SECONDS` (a finite number >= 0; the default is `fight.DELAY`, 0.8; a negative or non-numeric value is a
usage error) and changed while the fight runs with `+` (faster) and `-` (slower), which step through the ladder
0, 0.2, 0.4, 0.8, 1.5, 3, 6. From a value off the ladder a key SHALL go to the nearest ladder value in its direction,
and at the end of the ladder it SHALL leave the delay as it is and say so. Every change SHALL be logged, notified and
saved to `fight.settings`. A change SHALL apply from the next auto turn scheduled; one already scheduled plays at the
old delay. The delay SHALL be counted from the auto turn's start, not from its pick's arrival: the turn SHALL play once
its pick is in and the delay has passed since the turn began, so the pick's computation counts toward the delay. A
delay of 0 SHALL play the next auto turn as soon as the screen can.

#### Scenario: Faster and slower

- **WHEN** the delay is 0.8 and the user presses `+` and then `-` twice
- **THEN** the delay is 0.4, then 0.8, then 1.5, each change logged

#### Scenario: End of the ladder

- **WHEN** the delay is 0 and the user presses `+`
- **THEN** the delay stays 0 and a notification says it is already as fast as it goes

#### Scenario: Option off the ladder

- **WHEN** the fight starts with `--delay 1` and the user presses `+`
- **THEN** the delay is 0.8

#### Scenario: Invalid option

- **WHEN** `fight.py` is started with `--delay -1`
- **THEN** it exits with a usage error and no fight starts

#### Scenario: Already scheduled turn

- **WHEN** an auto turn is scheduled with a 3 s delay and the user presses `+`
- **THEN** that turn still plays after its 3 s, and the next auto turn is scheduled with 1.5 s

#### Scenario: The pick counts toward the delay

- **WHEN** the delay is 0.8 s and an auto turn's pick lands 0.5 s after the turn began
- **THEN** the turn plays 0.8 s after it began (0.3 s after the pick landed)

#### Scenario: A slow pick plays at once

- **WHEN** the delay is 0.8 s and an auto turn's pick lands 2 s after the turn began
- **THEN** the turn plays as soon as the pick has landed

### Requirement: Auto-play delay is visible

The sub-title SHALL show the current delay (for example `AI delay 0.8 s`) while at least one fighter is AI-played, and
SHALL show it updated after each change.

#### Scenario: Shown with an auto fighter

- **WHEN** Wolf is an auto fighter and the delay is 0.8
- **THEN** the sub-title contains `AI delay 0.8 s`

#### Scenario: No auto fighters

- **WHEN** nobody is AI-played
- **THEN** the sub-title does not mention the delay

### Requirement: Auto-play delay is saved with the fight settings

The saved fight settings (`fight.settings`) SHALL include `delay`, and `--resume` SHALL restore it; `--delay` given
with `--resume` SHALL win over the saved value. A settings file without the entry SHALL load with the default delay.

#### Scenario: Resume keeps it

- **WHEN** a fight whose delay was set to 0.2 is resumed with `--resume DIR`
- **THEN** the delay is 0.2 again

#### Scenario: Option wins

- **WHEN** a fight saved with delay 0.2 is resumed with `--resume DIR --delay 3`
- **THEN** the delay is 3

#### Scenario: Older settings

- **WHEN** a `fight.settings` written before this change is resumed
- **THEN** the delay is 0.8

### Requirement: Repeating a move in an unchanged situation costs score

The fight screen SHALL remember, for the fight, how often each fighter has played each action in each situation (a
situation is the names, HP, cells, condition names and grapples of the fighter and their neighbourhood, ignoring
condition timers, `guarding` and `bracing`; with at most 6 fighters within the horizon, everyone), counting every real
turn, the user's included. When suggesting a move (the suggest key and auto turns)
it SHALL subtract from each played-out move that was already played `n` times in the current situation by that
fighter a penalty of `0.5 * n * (n + 1) / 2` and re-rank the played-out moves by the result, keeping the moves
`tied` with the best at the best's score and leaving the moves that weren't played out after them. With no penalty
anywhere the order SHALL be the suggestion's own. The history SHALL NOT be saved: a resumed fight starts without
it. A penalized pick's log line SHALL say the penalty.

#### Scenario: A loop breaks

- **WHEN** an auto fighter has taunted and covered up in the same situation several times and closing in is only
  slightly lower in the played-out ranking
- **THEN** a later turn picks closing in

#### Scenario: A clearly best move is kept

- **WHEN** the best move leads the next by more than its penalty
- **THEN** it is picked again

#### Scenario: Alternation counts

- **WHEN** a fighter alternates two actions without anything changing
- **THEN** both accumulate repeats

#### Scenario: Stances are not progress

- **WHEN** cover up gives `guarding` and the next turn clears it
- **THEN** the situation is still the same one

#### Scenario: Fresh history after resume

- **WHEN** a fight is resumed
- **THEN** no move is penalized on the first turn

#### Scenario: A distant fight does not hide a loop

- **WHEN** a fighter repeats a move in a fixed situation while fighters beyond their horizon keep acting
- **THEN** the repeats accumulate as if nobody else were acting

### Requirement: The map pane

The fight screen SHALL show the map with 2 characters per cell: features with their glyph or tile, fighters as
2-letter labels colored by side, the actor highlighted, down and unconscious fighters dimmed, the dead on the cell
where they fell (see "The dead on the map"), as a window on the map, in the map pane at the top of the right column.
Under 100 columns or 30 rows the pane SHALL start hidden. `m` SHALL show and focus it; on the focused map it SHALL make
the map tall (the turn panel and the details hidden, the map pane taking their rows, the window fitted to it, the
focus kept); on the tall map it SHALL hide it, and shown again it SHALL be back over the turn panel. Under the window the pane SHALL keep exactly one line for the fighters off screen (blank when nobody is off
screen).

#### Scenario: Fighters on the map

- **WHEN** Marco (side bar) stands at 2,3 and Dario (side street) at 5,3
- **THEN** the pane shows "Ma" and "Da" at those cells in two different colors

#### Scenario: The tall map

- **WHEN** the map has the focus and the user presses `m`
- **THEN** the turn panel and the details are hidden, the map pane takes their rows and shows more rows of the map,
  and the next `m` hides the map

#### Scenario: No line left under the tall map

- **WHEN** the map is tall in a browser whose window is a fraction of a row taller than its rows
- **THEN** the map pane reaches down to the log pane, no line left between them

#### Scenario: A fighter outside the window

- **WHEN** a fighter stands outside the window
- **THEN** their label is not drawn and they are counted under the map

#### Scenario: Nobody off screen

- **WHEN** every fighter stands inside the window
- **THEN** the line under the map is blank

### Requirement: Choosing where to move

On each turn the destination SHALL start at the actor's cell. With the map focused, arrow keys and hjkl SHALL move a
cursor among the reachable cells (shaded), Enter SHALL set the destination and Esc reset it to the actor's cell; a
click on a reachable cell SHALL set it too, the click's cell being found through the window's offset. The action list
SHALL be rebuilt for the destination, every action judged as if the actor stood there. A dash or disengage action
SHALL shade its own reach. Act and Dry run SHALL pass the destination, and the away cell picked with `w` for a
slipping-away action.

#### Scenario: Move then jab

- **WHEN** the user sets the destination next to the target, selects jab and presses Act
- **THEN** the actor's sheet is saved at the destination and the jab is logged

#### Scenario: Unreachable cell

- **WHEN** the cursor is moved toward a cell outside the reachable area
- **THEN** it stays on the last reachable cell

#### Scenario: Actions follow the destination

- **WHEN** the destination is 3 cells from every opponent
- **THEN** jab is listed as blocked with "wrong range"

#### Scenario: A destination outside the window

- **WHEN** the destination is set from the expanded map to a cell the normal pane's window doesn't show
- **THEN** the window scrolls to show it

### Requirement: Placing fighters

When a fighter isn't placed at the start, the screen SHALL open a placement screen, with the same window as the map
pane, where each unplaced fighter is put on a free cell by cursor, `a` auto-places the rest (sides on opposite halves)
and `u` undoes the last one. `z` SHALL start a zone: Enter on one corner and Enter on the opposite one place every
unplaced fighter of the current fighter's side inside that rectangle, nearest its centre first, `u` undoing the whole
group and Esc cancelling the zone. `--zone SIDE=X1,Y1,X2,Y2` (repeatable) SHALL give a side a zone before the screen
opens and SHALL be refused when a corner lies outside the map or it holds fewer cells to stand on than the side has
living fighters.
Auto-placement SHALL put a side's fighters inside its zone while it has free cells, and otherwise as before.
`--place NAME=X,Y` SHALL place before it; anyone still unplaced after it SHALL be auto-placed.
`--auto-place` SHALL skip the screen and auto-place everyone unplaced, joiners included.
The placement screen SHALL be drawn as soon as it opens, and the status table and map behind it SHALL show every
fighter (nobody's turn yet before the first one) and follow each placement and undo.

#### Scenario: Drawn before any key

- **WHEN** the placement screen opens at the start
- **THEN** its map and cursor are drawn, and the status table lists every fighter with no actor marked

#### Scenario: Auto-placement

- **WHEN** two fighters on different sides are unplaced and `a` is pressed
- **THEN** they stand on opposite halves of the map, on free cells

#### Scenario: A side in a zone

- **WHEN** 20 fighters of side red are unplaced and `--zone red=2,20,11,29` is given
- **THEN** all 20 stand on free cells of that rectangle, filled outward from its centre

#### Scenario: A zone from the placement screen

- **WHEN** the user presses `z`, marks two corners and 12 fighters of the current side are unplaced
- **THEN** all 12 are placed inside the rectangle and the next unplaced fighter is up

#### Scenario: A zone that doesn't fit

- **WHEN** `--zone red=2,2,3,3` is given with 6 red fighters
- **THEN** the program exits with an error saying the zone holds 4 cells for 6 fighters

### Requirement: The map is a window

The fight screen SHALL show the part of the map that fits the map pane's window and draw only that part. A map that
fits the window SHALL be shown whole, centred in the window's frame. The window SHALL be recomputed when the pane's size
changes.

#### Scenario: A big map

- **WHEN** the 50×50 warehouse is shown at 120×35
- **THEN** only 39×11 cells are drawn

#### Scenario: A small map is shown whole

- **WHEN** the 10×10 arena is shown
- **THEN** every cell is drawn, centred in the window's frame

### Requirement: Moving around the map

The window SHALL scroll with the cursor so that it stays at least 2 cells from every edge while the map allows. With the
map focused, `H J K L` and shift+arrows SHALL pan the window by 4 cells, `PgUp` and `PgDn` by a window, the mouse wheel
by 3 rows (shift: columns), `c` SHALL recentre it on the actor and `[` and `]` SHALL centre the previous and the next
fighter in initiative order. The window SHALL stay inside the map. A click or Enter SHALL act on the cell under the
pointer or the cursor, offset by the window.

#### Scenario: The cursor scrolls the window

- **WHEN** the cursor moves to a cell 1 cell from the window's right edge and more map lies beyond
- **THEN** the window scrolls right so the cursor is 2 cells from the edge

#### Scenario: Click with an offset

- **WHEN** the window starts at 20,10 and the user clicks the third character column and fifth row of the content
- **THEN** the cell 21,15 is the one picked (if it is reachable)

#### Scenario: Panning stops at the map's edge

- **WHEN** the window is at the right edge of the map and the user pans right
- **THEN** it does not move

### Requirement: Following the action

The window SHALL centre on the fighter whose turn it is at the start of every turn played by the user. For a turn
played by the AI it SHALL do so only while following is on. Panning, jumping to a fighter or scrolling the overview SHALL
turn following off, `c` SHALL turn it on again and recentre, and while the actor is outside the window the pane's
subtitle SHALL say so.

#### Scenario: A user turn recentres

- **WHEN** the window was panned away and it becomes the user's fighter's turn
- **THEN** the window is centred on that fighter

#### Scenario: Looking elsewhere during AI turns

- **WHEN** following is off and an AI fighter outside the window takes its turn
- **THEN** the window stays where it is and the subtitle names the actor as off screen

#### Scenario: Following during AI turns

- **WHEN** following is on and an AI fighter takes its turn
- **THEN** the window is centred on it

### Requirement: The expanded map

`M` SHALL hide the left column and the details so the map fills the screen, with the window recomputed for the
larger pane, the legend shown in full, and the map focused. Enter on a reachable cell SHALL set the destination and
return to the normal layout, Esc SHALL reset the destination and return, `M` SHALL return without changing anything,
and a click on a reachable cell SHALL set the destination and return. Returning SHALL give the map pane back its fixed
size.

#### Scenario: Pick a destination from the expanded map

- **WHEN** the user presses `M`, moves the cursor to a reachable cell and presses Enter
- **THEN** the panes are back, the destination is that cell and the action list is judged from it

#### Scenario: Esc resets and returns

- **WHEN** the expanded map is shown and Esc is pressed
- **THEN** the destination is the actor's cell and the normal layout is back

#### Scenario: Back to the fixed size

- **WHEN** the user presses `M` at 200×55 on the warehouse and then `M` again
- **THEN** the map pane is 144×24 with a 50×21 window and the work row (turn panel and details) is under it

### Requirement: The overview

`z` on the focused map SHALL swap the pane to an overview of the whole map: one character per cell horizontally and two
cells per text row (half blocks), one character standing for a block of cells (the actor first, then a fighter, then a
feature, then floor) when even that doesn't fit the window's frame (in the map pane, 2 characters × the window's columns
by the window's rows; in the expanded map, the screen), fighters coloured by side, the window's rectangle outlined.
In the map pane the hint SHALL take the off-screen line, so the pane keeps its size.
In the overview the arrows SHALL move the window by a character, Enter or a click SHALL centre the detail view on that
cell and return to it, and `z` or Esc SHALL return without moving. A destination SHALL be picked in the detail view
only.

#### Scenario: The whole map in the pane

- **WHEN** the overview is shown for a 50×50 map in the map pane at 200×55 (a 50×21 window)
- **THEN** one character stands for 2×4 cells, it takes 25 columns and 13 rows, and the pane is still 144×24

#### Scenario: The whole map in the expanded map

- **WHEN** the overview is shown for a 50×50 map in the expanded map at 200×55
- **THEN** it takes 50 columns and 25 rows, one cell per column

#### Scenario: Jump from the overview

- **WHEN** the user moves the overview's cursor to a cell and presses Enter
- **THEN** the detail view is back, centred on that cell, with following off

### Requirement: Fighters off screen

The fight screen SHALL show under the map, on a line of its own, for the fighters outside the window, how many stand
in each of the 8 directions, by side colour, cut with `…` to the window's width, and SHALL leave that line blank when
everyone is inside it.

#### Scenario: Two enemies to the west

- **WHEN** two living fighters of side red stand left of the window, at its rows
- **THEN** the line under the map shows "←" with 2 and the red square

### Requirement: The status table with many fighters

The roster SHALL scroll when its fighters don't fit. With more than 12 fighters it SHALL list them in the order chosen
with `v`, named in its title: by initiative (the default) in the turn order the fight's start rolled, the living never
changing places as turns pass (the actor marked where they stand); by distance (the actor first, then the nearest
living) or by side and then distance. The fled have left the roster. With 12 or fewer it SHALL stay in initiative
order. In every order and at any size the dead SHALL come last, dimmed and struck through, in initiative order among
themselves. Each new turn SHALL scroll the roster the
least way that shows the actor's lines (nothing when they show already), once per turn, so a scroll of the user's
during the turn stays.

#### Scenario: The actor scrolled into view

- **WHEN** 40 fighters are in the fight, the roster is scrolled to its end and the next turn is of a fighter near its top
- **THEN** the roster scrolls back so that fighter's lines show

#### Scenario: Big fights keep the initiative order

- **WHEN** 40 fighters are in the fight and a turn passes
- **THEN** the roster is in the turn order before and after it, by initiative in its title

#### Scenario: Nearest first

- **WHEN** 40 fighters are in the fight, it is Marco's turn and `v` picked the order by distance
- **THEN** Marco is the first in the roster and the nearest living fighter the second

#### Scenario: The dead go to the bottom

- **WHEN** 6 fighters are in the fight and the second in the turn order dies
- **THEN** the roster lists the other five in initiative order and the dead one last

#### Scenario: Small fights are unchanged

- **WHEN** 6 fighters are in the fight, all alive
- **THEN** the roster is in initiative order with the actor marked, as before

### Requirement: The footer shows the keys of every turn

The fight screen's footer SHALL show only `x` Act, `d` Dry run, `i` AI suggest, `m` Map, `f` Fighters, `?` Keys and
`ctrl+q` Quit from the fight screen's own bindings (Textual's command palette entry stays). Every other binding SHALL
stay bound and do what it did before, without a footer entry. While the map is focused the footer SHALL also show
the map's Enter, Esc, `c` and `z`. Modal screens (placement, roster, sides, add object) SHALL keep their hint line and
SHALL NOT get a footer of their own.

#### Scenario: A short footer

- **WHEN** the fight screen is shown on a 120-column terminal with the actions list focused
- **THEN** the footer shows exactly x, d, i, m, f, ? and ^q from the fight screen's bindings

#### Scenario: Hidden keys still work

- **WHEN** the delay is 0.8 and the user presses `+`, which is not in the footer
- **THEN** the delay is 0.4 and the change is logged, as before

#### Scenario: Map keys while the map is focused

- **WHEN** the user presses `m` and the map gets the focus
- **THEN** the footer also shows Enter "Go there", Esc "Stay", `c` "Recentre" and `z` "Overview"

### Requirement: The keys screen

The fight screen SHALL open, on `?`, a keys screen listing every key of the fight screen in groups, in this order:
General (`?`, `ctrl+c`, `ctrl+q`, and `ctrl+p` for the command palette), Turn (`x`, `d`, `w`, `r`, `h`, `u` and
`ctrl+z`), Panes (`t`, `T`, `a`, `o`, `c`, `F`, `D`, `N`, `V`, `X` and `Esc`), AI (`i`, `A`, `p`, `.`, `+` and `=`, `-`), Map (`m`,
`M`, `v`, `O`, `R`, `b`, `B`, `Z`, then the keys of the focused map: arrows and `h j k l`, `H J K L` and shift+arrows,
PgUp and PgDn, Enter, Esc, `c`, `[` and `]`, `<` and `>`, `z`) and Fight (`f`, `g`, `e`, `n`, `s`, `P`, `K`), one row
per description with every key bound to it. Opened over a modal screen, it SHALL list that screen's keys first. Esc, `?`
or `q` SHALL close it, and opening or closing it SHALL change nothing in the fight (selection, destination, turn,
auto-play timers).

#### Scenario: Every key listed

- **WHEN** the user presses `?` on the fight screen
- **THEN** the keys screen shows the groups General, Turn, Panes, AI, Map and Fight in that order, with `w` under
  Turn, `u ctrl+z` on one row under Turn, `F` under Panes, `+ =` on one row under AI and `shift+←` under Map

#### Scenario: Closing changes nothing

- **WHEN** jab and target B are selected, the destination is 4,4, and the user presses `?` and then Esc
- **THEN** jab, B and 4,4 are still selected and no turn was played

#### Scenario: Over the roster

- **WHEN** the roster screen is open and the user presses `?`
- **THEN** the keys screen lists the roster's keys (Esc close, `r` and `ctrl+r` toggle reset) before the General group

### Requirement: Every key has a group

Every binding of the fight screen, of the map widget and of the fight screen's modal screens SHALL belong to exactly
one group of the keys screen and SHALL have a description, and the keys screen SHALL be built from those bindings,
not from a separate list. A binding without a group or a description SHALL be reported by the test suite.

#### Scenario: A new key without a group

- **WHEN** a binding is appended to `FightApp.BINDINGS` outside the grouped declaration
- **THEN** the grouping test fails naming that key

#### Scenario: A new widget with keys

- **WHEN** a widget or screen class in `fight.py` or `ui/mapview.py` declares bindings but no group
- **THEN** the grouping test fails naming that class

### Requirement: Choosing the map at the start

The fight screen SHALL show a map picker before initiative and placement when `FightApp` is given a map catalog
(`maps`); without one (the default, library use and tests) it SHALL start on its `map_path` as before. `main()` SHALL
pass the catalog of `--maps DIR` (default `data/maps/`) only for a fight started without `--map`,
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

- **WHEN** `fight.py a.json b.json` starts with `data/maps/` holding `arena.json` and `warehouse.json`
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

- **WHEN** `fight.py a.json b.json --map data/maps/warehouse.json` starts
- **THEN** no picker is shown and the fight is on Warehouse

#### Scenario: Resume keeps its map

- **WHEN** `fight.py --resume <saves>/2026-10-16_201500` starts a fight saved on Warehouse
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

- **WHEN** `data/maps/` holds `arena.json`, `warehouse.json` and `broken.json` containing `{"name": "Bar"`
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

- **WHEN** Marco's sheet records 30,40 from a fight on Warehouse and the fight starts with `--map data/maps/arena.json`
- **THEN** the log says Marco's cell 30,40 doesn't fit Arena (off the map), and Marco is placed again on a free arena
  cell before the first turn

#### Scenario: A wall where they stood

- **WHEN** Dario's sheet records 0,0 and the fight starts on the arena, where 0,0 is the wall
- **THEN** Dario is placed again and the log names the wall as the reason

#### Scenario: Two on one cell

- **WHEN** A and B both record 3,4
- **THEN** A keeps 3,4 and B is placed again

#### Scenario: Cells that fit stay

- **WHEN** both fighters record free arena cells and the fight starts with `--map data/maps/arena.json`
- **THEN** nobody is placed again and no misfit is logged

### Requirement: The dead on the map

The map (`map_text()`: the pane, the expanded map, the placement screen and a dry run's copies) SHALL draw every dead
fighter in the scene on their `current_status.died_at` cell with their `label_of()` label, struck through and dimmed in
grey whatever their side (Rich style `dim strike #9e9e9e`), never reversed or underlined. On a cell, a living fighter SHALL
win over a body, and so SHALL the placement ghost, the empty destination `[]` and the empty away cell `<>`; a body SHALL
win over a ground object (`∘`) and the floor or feature. When two bodies share a cell the later one in the scene order
SHALL be drawn. A `died_at` off the map or on a blocking cell SHALL not be drawn. The legend SHALL have a `dead` entry
(a sample label in the same style), after the sides, whenever at least one body is drawable on the map; the sides list
SHALL keep leaving the dead out. Labels SHALL be given out among every fighter in the scene, the dead included, so a dead fighter and a living
one never show the same label. The overview and the off-screen counts SHALL leave the dead out. Fled fighters SHALL not
be drawn. A map picked in the map picker SHALL clear every fighter's `died_at`; a resume SHALL draw the bodies its
sheets record.

#### Scenario: A body where it fell

- **WHEN** Dario (side street) died at 5,3 and nobody stands there
- **THEN** the map shows "Da" at 5,3 with style `dim strike #9e9e9e` (not the street color), and the legend ends with
  "dead"

#### Scenario: A body is not a downed fighter

- **WHEN** Dario (side street) died at 5,3 and Lucia (side street) is down at 6,3
- **THEN** 6,3 shows "Lu" dimmed in the street color and 5,3 shows "Da" in `dim strike #9e9e9e`

#### Scenario: The living win the cell

- **WHEN** Dario died at 5,3 and Marco now stands on 5,3
- **THEN** 5,3 shows "Ma" in Marco's style and no struck label is drawn

#### Scenario: A body over an object

- **WHEN** Dario died at 5,3, dropping a beer bottle that now lies on 5,3
- **THEN** 5,3 shows Dario's struck label, not `∘`

#### Scenario: No clashing labels

- **WHEN** Wolf 1 died and Wolf 2 is alive
- **THEN** the body is drawn "W1" and the living wolf "W2"

#### Scenario: Not in the overview

- **WHEN** the overview is shown and Dario's body lies at 5,3
- **THEN** that cell is painted as floor

#### Scenario: Back after a resume

- **WHEN** a fight in which Dario died at 5,3 is resumed with `--resume`
- **THEN** the map shows Dario's struck label at 5,3

#### Scenario: A new map clears the bodies

- **WHEN** the sheets come from a fight in which Dario died at 5,3 and a map is picked in the map picker
- **THEN** Dario's sheet has no `died_at` and no body is drawn

### Requirement: The positions toggle

`P` SHALL toggle "with positions" (off when the fight screen starts, not saved in `fight.settings`), say the new
state in the log and a notification, and show "with positions" in the sub-title while it is on. The binding SHALL be in
the "Fight" group of `KEY_GROUPS` next to `s`, with a description and `show=False` (not in the footer).

#### Scenario: Toggling

- **WHEN** `P` is pressed once and then again
- **THEN** the sub-title shows "with positions" after the first press and not after the second

#### Scenario: Listed with the keys

- **WHEN** the keys screen is opened
- **THEN** the Fight group lists `P` with its description, and the footer doesn't show it

### Requirement: The dead are not placed at the start

When a fight starts, the fighters to place (on the placement screen, by auto-placement and by `--place`) SHALL be the
ones with no cell who are not dead; a dead sheet SHALL keep no cell, SHALL not appear in the "On <map>:" log line, and
SHALL be drawn as a body on its `died_at` cell when that fits the map. `--place NAME=X,Y` naming a dead fighter SHALL
exit with "<name> is dead".

#### Scenario: A resumed fight with a dead fighter

- **WHEN** a fight is resumed with Marco and Lucia unplaced and Dario dead with `died_at` [5, 5] on the arena
- **THEN** the placement screen lists Marco and Lucia only, Dario has no cell after the start, the map draws Dario's
  body at 5,5 and the log line names only Marco and Lucia

#### Scenario: Auto-placement skips the dead

- **WHEN** the same fight starts with `--auto-place`
- **THEN** Marco and Lucia get cells and Dario does not

### Requirement: Terrain on the map pane

What a cell is SHALL be said with its cost: a slow feature "a crowd (slow 2)", a crossable one "the bar (climb 3)" (in
the hover tooltip, the cursor's line and the expanded map's legend). When a destination is set, the details SHALL say,
after "Moves to X,Y", the features with effects the move enters or ends on and what they may do ("through the chairs:
AGI 6 or prone"; "on broken glass: bleeding"). Shading SHALL show only the cells within the actor's budget with costs
counted.

#### Scenario: The costs

- **WHEN** the fight is on `data/maps/bar.json` and the pointer rests on a table
- **THEN** the tooltip says "a table (climb 2)"

#### Scenario: A risky path

- **WHEN** the user picks a destination past the chairs
- **THEN** the details say "through the chairs: AGI 6 or prone"

### Requirement: Fixed creatures don't keep a fight going

The fight screen SHALL count only non-fixed fighters when deciding that a fight is over (fewer than two alive, or
nobody standing) and when refusing to start; fixed fighters SHALL take their turns as usual, SHALL NOT be offered for
leaving in the roster, and SHALL be shown as "fixed" in the status table.

#### Scenario: The last one standing

- **WHEN** Marco, Dario and a blade trap fight and Dario dies
- **THEN** the fight is over, though the trap is still standing

#### Scenario: Not a second fighter

- **WHEN** a fight is started with one sheet and `--creature blade_trap`
- **THEN** it exits with "need at least two characters"

#### Scenario: Can't leave

- **WHEN** the roster is opened with a crossbow turret in the fight
- **THEN** the turret isn't offered for leaving

### Requirement: Traps on the fight screen

The fight screen SHALL draw an unrevealed hidden cell as floor everywhere (the pane, the expanded map, the overview,
the placement screen), leave it out of the legend and the details, and draw it with its glyph once revealed. A dry run
SHALL leave spent and revealed traps as they were, and choosing a map in the picker SHALL clear them.

#### Scenario: Nothing to see

- **WHEN** a fight on the bar map starts
- **THEN** no character of the pane, the legend or the details shows the pressure plate

#### Scenario: A dry run onto the plate

- **WHEN** a dry run moves A onto the plate
- **THEN** after it the plate is still unrevealed and unspent

### Requirement: Cells are drawn from tiles

The map SHALL draw each cell from a tile of the active tileset: the cell's own legend `tile` when the tileset has it,
else the first of the tileset's `defaults` whose `tags` the legend entry all has (and whose `blocks`, if given,
matches), the floor using the tileset's `floor` tile; a cell SHALL be composed as tile, then texture, then overlays,
then selection backgrounds, then content (object, body, fighter or marker), each later layer winning where it sets a
glyph, foreground or background. An unrevealed hidden cell SHALL be drawn exactly as a floor cell. Ground objects
SHALL be drawn by the tileset's `objects` rules (the first whose tags the object all has).

#### Scenario: Tags pick the tiles

- **WHEN** the arena is drawn with the dark tileset
- **THEN** its wall cells use the `stone_wall` tile and its door cell the `door` tile, with no change to the map file

#### Scenario: Selection wins

- **WHEN** the cursor is on a door cell
- **THEN** the cell shows the door glyph on the cursor background

#### Scenario: A knife on the floor

- **WHEN** a kitchen knife (tags sharp, light) lies on a free cell
- **THEN** it is drawn with the `sharp` object rule's glyph

### Requirement: Walls join up

A tile with `join` SHALL be drawn with box-drawing characters chosen from its four neighbours whose tiles share its
join group, the second character continuing the line only when the east neighbour joins.

#### Scenario: The arena's frame

- **WHEN** the arena is drawn with the dark tileset
- **THEN** its top-left corner is `╔═`, its top edge `══`, its left edge `║ ` and its top-right corner `╗ `

### Requirement: Floor texture is stable

A tile with `variants` SHALL pick a variant per cell from a hash of the map's name and the cell, the same on every draw
and every run, and a tile with `checker` SHALL use that background on cells where x + y is odd.

#### Scenario: Same floor every time

- **WHEN** the warehouse is drawn twice, in two runs
- **THEN** every floor cell shows the same variant both times

### Requirement: Tilesets and the ASCII fallback

The fight screen and the editor SHALL take the tileset from `--tiles NAME|PATH` (`dark`, `light`, `ascii` shipped in
`data/tiles/`), defaulting to `light` on a light Textual theme and `dark` otherwise; the `ascii` tileset SHALL reproduce
the drawing before tiles exactly (floor `· `, glyphs doubled, objects `∘`).

#### Scenario: The frozen drawing

- **WHEN** the frozen arena scene is drawn with the ascii tileset
- **THEN** it equals the frozen arena snapshot of `tests/test_viewport.py` (syrupy, under `tests/__snapshots__/`)

### Requirement: Sides readable without colour

Side colours SHALL come from a colour-blind-safe palette (overridable by the tileset), and the legend SHALL show each
side with a sample label.

#### Scenario: Two sides

- **WHEN** a fight has sides red and blue
- **THEN** their colours are the palette's first two and the legend shows a sample label in each

### Requirement: The overview uses tile colours and braille for big maps

The overview SHALL take its colours from the tiles, and SHALL use braille characters (2×4 cells per character) when
half blocks would need more than one map cell per half block.

#### Scenario: The warehouse overview

- **WHEN** the overview of the warehouse (50×50) is opened in the pane
- **THEN** it is drawn in braille and fits the pane

### Requirement: The map pane's title

The map pane SHALL show the map's name and its focus key, in parentheses, in its border title.

#### Scenario: Named

- **WHEN** a fight on the warehouse starts
- **THEN** the map pane's border title is "Warehouse (m)"

#### Scenario: On a level

- **WHEN** the fight is on a map with levels and the mezzanine is shown
- **THEN** the title is "Two Level Loft · the mezzanine (m)"

### Requirement: Move, throw and push previews

The map SHALL mark, while a destination is set, the cells of the cheapest path from the actor to it (`∙`, on cells
with no content); while an opponent action other than a move, a drag or a closing action is highlighted and the target
is 2 or more cells from the actor's cell after the move, the line from that cell to the target (stopping at the first
opaque cell); while a push is highlighted, an arrow in the push's direction on each cell the push would drive the
defender over, or on the cell beyond the defender when it can't move them. A drag SHALL mark its path the same way. Paths SHALL come from the
engine's cheapest-first search without changing which cells are reachable.

#### Scenario: A path round the crowd

- **WHEN** the destination is past a crowd on the bar map
- **THEN** the marked path goes the way the engine's cheapest path goes

#### Scenario: A shove's arrow

- **WHEN** A is west of B and shove is highlighted
- **THEN** the cell east of B shows `→`

### Requirement: Threat and sight overlays

The fight screen SHALL offer, cycled by `O` (off, threat, sight, threat and sight; not in the footer; shown in the
sub-title and the legend; not saved), a threat tint on every cell some enemy of the actor who can act could attack next
turn (their reachable cells and the ring around them, and the cells they can see within reach of a ranged action;
stronger for two or more enemies), computed with the same reach the AI's exposure uses, and a sight dimming of every
cell the actor can't see, fighters and objects on them dimmed but drawn.

#### Scenario: Danger

- **WHEN** threat is on and an enemy with speed 4 stands 6 cells from the actor
- **THEN** the cells within that enemy's reach and its ring are tinted and the actor's far side is not

#### Scenario: Behind the wall

- **WHEN** sight is on and the actor stands in a store room of the warehouse
- **THEN** the hall beyond the room's wall is dimmed, and a fighter there is still drawn

### Requirement: Light sources

A tile or legend entry with `light: R` SHALL brighten the background of the cells it sees within R, fading with
distance, the brightest light winning; light SHALL be drawn only and SHALL change no rule.

#### Scenario: The fireplace

- **WHEN** the bar map (fireplace with light 4) is drawn
- **THEN** the cells it sees within 4 are lighter the closer they are

### Requirement: Fighters' state on the map

A fighter's label colour SHALL fade toward grey as their HP share falls (never more than 70% grey), and a cell with a
bleeding fighter, or one pinned or in a submission hold, SHALL carry a background marker (held winning over bleeding)
when no selection background is on it.

#### Scenario: Badly hurt

- **WHEN** a fighter is at a quarter of their HP
- **THEN** their label is drawn in a colour between their side's and grey

### Requirement: Rulers

`R` SHALL toggle coordinate rulers on the map pane's top and left edges (x and y of the window's cells), shown only
when the pane has room for them; a click SHALL still pick the cell under it.

#### Scenario: Reading a cell

- **WHEN** rulers are on and the window starts at 10,20
- **THEN** the top ruler starts at 0 for x 10 and the left ruler starts at 20, and clicking the cell under x 12, y 21
  picks 12,21

### Requirement: Turns are animated on the map

The fight screen SHALL, with motion on and the map shown, animate a resolved turn on the map before going on: the
mover stepping along the recorded path at `MOVE_STEP` a cell whatever its length (a longer move takes longer), a
thrown object or shot flying along the recorded line at `FLY_STEP` a cell, a flash on the target's cell for a hit or a crit (none for a miss: red for a hit, brighter for a crit, shown at
full colour for `HIT_FLASH`, then fading back to the cell's own background over the `HIT_FADE` frames), a pushed or
thrown defender sliding to their
end cell, a move after the action, and a flash on each cell whose terrain effect applied; the final frame SHALL be the
real state. Before a move after the action the action's moment SHALL hold `ACT_BEAT` with the fighters in place, its
effects (the flight, the flash) over, so it reads before the actor moves on; a move before an action with no frame of
its own (a miss) SHALL get that beat too, a pure move never. A move before an action that has frames SHALL be
followed by an `ACT_BEAT` with the fighters where the move left them before the action plays, so a turn reads move,
beat, action, beat, move; a beat SHALL only separate two sections, so an action with no move before or after it takes
no longer than its own frames. Every duration of the animation SHALL be divided by the motion speed (`Motion
speed`). The fight SHALL go on only once the animation has finished (or a key or click finished it). Dry runs
SHALL NOT be animated.

#### Scenario: A beat between the sections

- **WHEN** a fighter walks up to a foe and hits them, and the same fighter hits a foe already beside them
- **THEN** the first turn holds `ACT_BEAT` between the last step and the hit's flash, and the second turn's frames
  are only the hit's own

#### Scenario: Watching an AI turn

- **WHEN** an AI-played fighter dashes 6 cells and the map is shown
- **THEN** the fighter is drawn on each cell of the path in turn before ending on the destination

#### Scenario: A bottle thrown

- **WHEN** a bottle is thrown at a target 4 cells away
- **THEN** the bottle's glyph is drawn on each cell of the line, then the target's cell flashes if it hit

#### Scenario: A hit flashes and fades

- **WHEN** a jab hits (or crits)
- **THEN** the target's cell is `HIT_BG` (`CRIT_BG`) for one frame, then each `HIT_FADE` frame lays that colour at a
  smaller share over the cell's own background, then the cell is drawn as it is

#### Scenario: The roster flashes with the map

- **WHEN** a jab hits (or crits) with motion on
- **THEN** the target's lines in the roster take the flash of the frame the map shows (the same colour, fading at the
  same share over the row's own background), drawn with that frame, and are plain again once the motion is over

#### Scenario: A long move at the same speed

- **WHEN** an AI-played fighter runs 24 cells with motion on and the motion speed is 1
- **THEN** the move's frames take 24 x `MOVE_STEP` (1.2 s), each step `MOVE_STEP`, and a 6-cell move's steps are
  `MOVE_STEP` too

#### Scenario: A long shot takes longer

- **WHEN** one shot flies 4 cells and another 12 cells, with motion on
- **THEN** the second flight takes `FLY_STEP` x 8 longer than the first

### Requirement: Motion never gets in the way

Any key or click during an animation SHALL finish it at once (the real state drawn) and SHALL then do what it does
normally; a new turn SHALL finish any running animation first; the auto-play delay SHALL start only once the turn's
animation has finished.

#### Scenario: Skipping

- **WHEN** the user presses `x` while the previous turn's animation is playing
- **THEN** the map shows the real state and the action is acted

#### Scenario: The AI waits for the motion

- **WHEN** an AI turn's animation takes 0.4 s and the delay is 0.8 s
- **THEN** the next AI turn is played no earlier than 1.2 s after the first was resolved

### Requirement: Motion can be turned off

Motion SHALL be on by default for `fight.py` (`--motion on|off`), off for `FightApp` built without it (library use and
tests), and toggled by `Z` (Map group, not in the footer, logged and shown in the sub-title, not saved).

#### Scenario: Off in tests

- **WHEN** a `FightApp` is built without `motion=`
- **THEN** turns are not animated

### Requirement: The fight keeps a stall clock

The fight screen SHALL keep one stall clock per fight, noted after every turn (the user's, the AI's and skipped ones),
not saved (a resumed fight starts it fresh), pass its quiet rounds to every AI suggestion (the `i` key and auto turns),
show the stalling part in the AI's explanation, and log once "The fight has stalled (N rounds): idle moves cost more"
when the pressure starts and whenever it grows by a step.

#### Scenario: The log says so

- **WHEN** every fighter covers up for two full rounds
- **THEN** the log has "The fight has stalled (2 rounds): idle moves cost more"

#### Scenario: A resume starts fresh

- **WHEN** a stalled fight is resumed
- **THEN** its clock starts at zero

### Requirement: Varied AI picks in the fight screen

The fight screen SHALL use the varied pick for the suggest key and auto turns, with its own AI random generator
(seeded from the fight's seed, separate from the dice, so the dice sequence never changes), drawing once per turn so
the suggestion shown and the move played agree; the explanation SHALL say "picked among N close calls" when N > 1 and
show the recency part.

#### Scenario: Same seed, same fight

- **WHEN** the same fight is played twice with `--seed 7` and every fighter AI-played
- **THEN** both logs are identical

#### Scenario: The dice don't move

- **WHEN** a seeded fight is played with variety on and off
- **THEN** the dice drawn for the first turn are the same in both

#### Scenario: Suggest then play

- **WHEN** `i` is pressed and then the auto turn plays
- **THEN** the move played is the one suggested

### Requirement: Callouts on the map

The fight screen SHALL, with callouts on (`--callouts on`, the default for `fight.py`; off for `FightApp` built without
it), show for each resolved turn a short label next to the actor naming the action (cut to 12 characters; none for a
pure move or a wait) and a label over the target with the first that applies of "dead", "down!", "out cold", the one
condition the turn gave them, "crit!", "hit", "miss", plus "trap!" on each cell whose trap sprang; labels SHALL never
cover the actor's or the target's own cell, SHALL show while the turn animates and `CALLOUT_HOLD` after (or until the
next turn or a key), and SHALL carry no numbers. While the turn animates, the actor's label SHALL show from the action
(not while they walk into position) and the target's from the hit (a miss or a condition from the action's moment,
once a thrown object has landed); both SHALL follow the fighters where each frame draws them. The labels are the
action's own animation: with a move after the action, the action's moment SHALL hold `CALLOUT_HOLD` with both labels
shown and the fighter in place, and the move after it SHALL show none (a trap's label at its end aside), nor SHALL
they be held after it. Dry runs SHALL show none.

#### Scenario: A jab that lands

- **WHEN** Aida lands a jab on Dario
- **THEN** "jab" appears next to Aida and "hit" over Dario, then both go after the hold

#### Scenario: The labels follow the fighters

- **WHEN** Aida steps three cells and then jabs
- **THEN** no label shows while she steps into position, then "jab" and "hit" from the hit, not at the cell she ends
  on from the start

#### Scenario: Act, then move

- **WHEN** Aida jabs (a hit or a miss) and then steps away
- **THEN** the hit's flash and fade (or the miss) and both labels show with her in place, held `CALLOUT_HOLD`, then
  both labels go and she steps with none, and none is held after her step

#### Scenario: A miss

- **WHEN** the jab misses
- **THEN** "miss" appears over Dario

#### Scenario: The plate stays hidden

- **WHEN** a turn ends next to an unrevealed pressure plate that didn't trigger
- **THEN** no callout is drawn on the plate's cell

### Requirement: A log strip under the expanded map

The expanded map SHALL show a strip of the latest log lines across its bottom, the narrator's lines by default and the
full log after `B`; `b` SHALL cycle its height through 4 lines, 8 lines and hidden; it SHALL follow the newest line
until scrolled up, then hold its place and show "↓ N new" until scrolled back to the bottom. It SHALL not be shown
outside the expanded map. It SHALL be boxed as the log pane is (a round border, its title "Log (N)" on top). `b` and
`B` SHALL be in the Map group, not in the footer.

#### Scenario: Following

- **WHEN** the map is expanded and three AI turns are played
- **THEN** the strip's last three lines are those turns' narrator lines

#### Scenario: Holding

- **WHEN** the user scrolls the strip up and two more turns are played
- **THEN** the strip keeps its place and shows "↓ 2 new"

### Requirement: Toasts for big events

The fight screen SHALL show a toast, and only for these, when the fight is over, a fighter flees or joins, auto-play
pauses (with its reason) and the fight stalls; ordinary turns SHALL NOT toast.

#### Scenario: The end

- **WHEN** the last enemy of Zoie goes down
- **THEN** a toast says the fight is over and names who is left standing

### Requirement: Map-first layout

The fight screen SHALL lay out, between the header and the footer: the roster on the left (32% of the width, at least 36
and at most 56 columns, the full height above the log); on the right the map pane and, under it, the work row with the
turn panel (half the right column's width, 36 to 60 columns) and the details side by side (the work row 42% of the height
above the log, at least 12 rows; a map shorter than its pane gives the pane only the rows it needs and the work row the
rest); and the log across the full width at the bottom (20% of the height between header and footer, 6 to 14 rows).
Shares SHALL be rounded to the nearest row or column, and no panel's size SHALL depend on how much it holds.

#### Scenario: The warehouse at 160×45

- **WHEN** the fight screen is shown at 160×45 on the warehouse
- **THEN** the roster is 51 columns wide, the map pane 109×20, the turn panel 55×14 beside the details 54×14, and
  the log 160×9

#### Scenario: The arena at 200×55

- **WHEN** the 10×10 arena is shown at 200×55
- **THEN** the map pane is 13 rows high (the arena, its border and the off-screen line) and the work row under it 29

### Requirement: The map pane fills its panel

The map pane's window SHALL be as many cells as its content region holds (half its width, its height less the
off-screen line, less the rulers when shown), refitted when the pane's size changes; a map smaller than the window
SHALL be drawn whole and centred; a click or Enter SHALL act on the cell drawn under the pointer or the cursor.

#### Scenario: The warehouse at 200×55

- **WHEN** the warehouse is shown at 200×55
- **THEN** the window is 50×21 cells: all 50 columns, centred in a 70-cell frame, and 21 of its rows

#### Scenario: The warehouse at 120×35

- **WHEN** the warehouse is shown at 120×35
- **THEN** the window is 39×11 cells and pans like any window

### Requirement: Narrow and short terminals

Under 100 columns or under 30 rows the map SHALL start hidden; `m` SHALL show it anyway, at a window of at least 8×6
cells. When the right column is too narrow for the details beside the turn panel (less than 34 columns left), the
details SHALL go under the turn panel instead (40% of the work row). The expanded map (`M`) SHALL hide the roster, the
work row and the log.

#### Scenario: 90×30

- **WHEN** the fight screen is shown at 90×30
- **THEN** there is no map pane, the roster is 36 columns wide, and the turn panel (54×14) has the details (54×8)
  under it

#### Scenario: The map on a short terminal

- **WHEN** the user presses `m` at 120×25 on the warehouse
- **THEN** the map pane shows with a 39×6 window

### Requirement: The roster

The roster SHALL draw, per fighter: the actor's `▶` or the target's `◎`, the map label in the side's colour, the name
(cut with "…"; "AI" after it for an AI-played fighter), HP and stamina as bars with "value/max" written over them, and
the distance to the actor in path steps ("—" for the actor, "off" without a cell); then, wrapped to the roster's width
on further lines, the creature type (not humanoid), the side, "fixed", and every condition in full (timers,
the instances of bleeding, burning and poison, wounds, a submission hold, a compulsion), and what they hold. Every other fighter SHALL be on a
stripe, the actor's lines on their own background and the target's on another. When the roster is too narrow for the
name, the bars SHALL go on a line of their own under it. A click on an opponent's lines SHALL make them the target.

#### Scenario: A hurt target

- **WHEN** Aria Calder, the target, has 9 of 28 HP and is prone for 1 turn and bleeding twice
- **THEN** her bar reads "9/28", a line under her name says "prone (1) · bleeding ×2 (2, 3)", and her lines are on the
  target's background

#### Scenario: A burning fighter

- **WHEN** Aria Calder, the target, burns twice with 2 and 3 turns left
- **THEN** her lines say "burning ×2 (2, 3)"

#### Scenario: A click on the roster

- **WHEN** the user clicks B's lines in the roster
- **THEN** B is the target

### Requirement: One-line choices in the turn panel

The turn panel SHALL show the target as one line ("Target ◂ C · 2 ▸  1/3 (t)"): the opponents nearest first (path
steps), those without a cell and the dead after them, then "self / no target". `t` SHALL step to the next, ← and → step
when the line is focused, a click on its left or right half steps back or forward, `T` SHALL open a list filtered by
what is typed (Enter picks, Esc cancels), and a click on an opponent on the map SHALL make them the target. The object
to pick up and the compel target SHALL be one-line choices of the same kind, shown under the actions only while the
highlighted action needs them, stepped with `o` and `c`. A new turn SHALL start on the remembered target, else the
nearest standing opponent (a compulsion's forced target first).

#### Scenario: Nearest first

- **WHEN** A's opponents are C, 2 steps away, and B, 5 steps away
- **THEN** the target line shows C first and `t` goes to B, then "self / no target", then C again

#### Scenario: A list for a big fight

- **WHEN** the user presses `T`, types "b" and Enter
- **THEN** B is the target

### Requirement: Blocked actions folded

The fight screen run from the command line SHALL list the usable actions and, in place of the blocked ones, one line
"+ N blocked (h)" (the selected action stays listed even when blocked); `h` SHALL show the blocked actions, marked and
grouped as before, and hide them again. The choice SHALL not be saved; `FightApp` used as a library lists every
action unless built with `fold_blocked=True`.

#### Scenario: Ten blocked

- **WHEN** the actor has 10 usable and 10 blocked actions
- **THEN** the list shows the 10 usable ones and "+ 10 blocked (h)", and after `h` all 20 with the blocked marked ✗

### Requirement: Scene tags in a dialog

The fight screen SHALL NOT show a scene tags box; `e` SHALL open a dialog with the fight's tags and the map's own
(Enter applies, logs "Scene tags: …" and saves them in `fight.settings`, Esc cancels).

#### Scenario: Editing the tags

- **WHEN** the user presses `e`, types "blinding" and Enter
- **THEN** the log says "Scene tags: blinding", `fight.settings` saves it and actions that need `blinding` become
  usable

### Requirement: Editing a fighter by hand

`E` SHALL open a dialog, on the selected target (else the actor), that sets any present fighter's HP, stamina,
knockdowns, cell, held object (a common object), grip with a fighter next to them (clinch, pinned by, pinning) and
conditions (all but `down`, `wounded`, `pinned` and `compelled`, which follow from the rest), with a button each for
Fresh, Hurt, Badly hurt, Barely standing, Down, One hit from death and Dead that applies at once (Fresh also
fills the stamina and clears the knockdowns and conditions). Apply, or Enter in a field, SHALL
change only what differs and keep the dialog open; what can't be SHALL be refused with its reason and change nothing.
The states the rules tie together SHALL follow: at 0 HP or less down, with a knockdown and `wounded`, holding nothing; below -(max/2)
dead and off the grid; raised from the dead, on the cell they died on or the nearest free one. The changes SHALL be
logged as ordinary entries followed by an `edited` entry that changes no state, so a replay gives the same fight. On closing after a
change the turn SHALL start over from the new state (who can't act is skipped, too few left ends the fight, a fight
that had ended with no scenario outcome resumes), and an undo of the next turn SHALL come back to just after the edit.
Auto-play SHALL be paused while editing. In a peaceful place, while the AI is thinking and on a recorded match or step
that is over, `E` SHALL be refused with a notice.

#### Scenario: One hit from death

- **WHEN** the user presses `E` on a target with 20 max HP and presses One hit from death
- **THEN** the target is at -10 HP, down and wounded, alive, and the dialog says so

#### Scenario: A pin

- **WHEN** the user sets a fighter's grip to pinned down by the one next to them and applies
- **THEN** the two are in a clinch and the fighter is pinned

#### Scenario: Refused

- **WHEN** the user types the cell of another fighter and applies
- **THEN** the dialog says the cell is taken and nothing changed

#### Scenario: The actor put down

- **WHEN** the actor is edited to Down among three fighters and the dialog closes
- **THEN** their turn is skipped and the next fighter's begins

#### Scenario: Back from the dead

- **WHEN** a fight ended with one fighter left, and the other is edited to Fresh
- **THEN** they stand on the cell they died on and the fight resumes

#### Scenario: Undo after an edit

- **WHEN** a fighter is edited, the actor plays a turn and the user presses `u`
- **THEN** the fighter is as edited, and the actor's turn starts again

#### Scenario: An edit replays

- **WHEN** a fight with edits is replayed from its `fight.commands`
- **THEN** it reaches the same state

### Requirement: What a cell is, on hover

The map pane SHALL draw no legend: hovering a cell SHALL show a tooltip with the feature as the fight sees it (its cost,
"blocks", what it does), who stands there, a body, and the objects on it, and the focused map's cursor SHALL name its
cell's feature in the pane's bottom border. An unrevealed hidden trap SHALL read as floor. The expanded map (`M`)
SHALL keep the full legend.

#### Scenario: The fireplace

- **WHEN** the pointer rests on the bar's fireplace
- **THEN** the tooltip says "the fireplace (blocks) — shoved: 1d6 damage"

#### Scenario: The plate

- **WHEN** the pointer rests on the bar's unrevealed pressure plate
- **THEN** the tooltip says "the floor"

### Requirement: Thin scrollbars

Every vertical scrollbar of the fight screen SHALL be 1 column wide.

#### Scenario: The roster scrolls

- **WHEN** forty fighters are in the fight
- **THEN** the roster scrolls with a 1-column scrollbar

### Requirement: The log shows how each roll was made

The fight screen's log SHALL show, for every roll it reports, the total followed by its die and terms in brackets. An action's contest SHALL read `attack 9 (d10 5 + AGI 5 - 1 rattled) vs defense 7 (d10 2 + AGI 5)`, followed by a line `margin 2 -> hit, damage 3` (`-> miss`, `-> crit, damage N`). A scramble contest SHALL read `vs NAME: attack 9 (...) vs defense 10 (...) -> keeps them down` (or `-> beaten`), a check `nerve check: 6 (d10 3 + NRV 5 - 2 rattled) vs 7 -> FAILED`, and an initiative line `Aida: 10 (d10 4 + 6)`. A dry run's lines SHALL show the same.

#### Scenario: A logged jab

- **WHEN** Aida (AGI 5, rattled) jabs Zoie (AGI 5), the dice come up 5 and 2, and the jab deals 3
- **THEN** the log shows `attack 9 (d10 5 + AGI 5 - 1 rattled) vs defense 7 (d10 2 + AGI 5)` and then `margin 2 -> hit, damage 3`

#### Scenario: A flanked miss

- **WHEN** an attack with a flanking ally misses
- **THEN** its attack brackets include `+ 1 flanked by NAME` and the next line ends in `-> miss`

#### Scenario: Initiative

- **WHEN** a fight starts and Aida (initiative 6) rolls a 4
- **THEN** the log shows `Aida: 10 (d10 4 + 6)`

### Requirement: Choosing where to move after the action

Each turn SHALL start with no second destination. `W` (Turn group, not in the footer) with an action that splits
highlighted SHALL focus the map with the cells the engine accepts as that action's second destination shaded
(`R.then_reach()`: within the speed left over the terrain, one cell for a fighter caught at the start) and the cursor
on the cell the action is made from; Enter or a click on a shaded cell SHALL set the second destination, Esc SHALL
clear it. `W` with an action that carries its own movement SHALL only warn ("W: close_in carries the whole move").
The details SHALL say "Then moves to X,Y", the terrain risks of the way there, and, when the move would not be open
if the action changed nothing, a yellow "only if the action clears the way (now: <reason>)". The map SHALL mark the
second way with `∙` from the action cell. A new destination or another action SHALL drop a second destination the
engine no longer accepts. Act and Dry run SHALL pass it (`then=`); the log SHALL add "   <actor> then moves X,Y ->
X,Y", or "   no move after: <reason>" when the engine dropped it. The AI's pick (`i`, auto turns) SHALL set the
second destination along with the first. The turn's animation SHALL walk the second way after the action's flash and
any push or landing, before the terrain flashes. A terrain risk line (for either move) whose failure would stop the
fighter SHALL end with ", ending the turn there" for the move before the action and ", ending the move there" for the
one after; a turn cut short SHALL be logged by its beat and animated up to the cell the fighter stopped on.

#### Scenario: Jab, then circle

- **WHEN** Aida Grassi on 3,2 highlights jab on Zoie Ross on 4,2, presses `W`, puts the cursor on 4,1, presses Enter
  and then Act, and Zoie Ross can still act
- **THEN** the details said "Then moves to 4,1", Aida Grassi's status is saved on 4,1 and the log has "   Aida Grassi
  then moves 3,2 -> 4,1"

#### Scenario: Not for a dash

- **WHEN** close_in is highlighted and `W` is pressed
- **THEN** a warning says "W: close_in carries the whole move" and no second destination is set

#### Scenario: Warned before the roll

- **WHEN** Aida Grassi on 3,4 next to Zoie Ross on 4,4 highlights shove and sets the second destination on 4,4
- **THEN** the details show "Then moves to 4,4" and "only if the action clears the way (now: can't reach 4,4 after
  the action: taken by Zoie Ross)" in yellow

#### Scenario: A new destination drops it

- **WHEN** a second destination is set and a destination is then picked from which it is more than the speed left
  away
- **THEN** the second destination is cleared

#### Scenario: The AI's pick

- **WHEN** `i` selects a pick with a `then`
- **THEN** the second destination is set to it and the details say "Then moves to" that cell

#### Scenario: Every turn starts fresh

- **WHEN** a turn is played with a second destination and the next fighter's turn begins
- **THEN** that fighter has no second destination

#### Scenario: Animated after the blow

- **WHEN** a turn with a jab that hits and a second move is animated
- **THEN** the frames show the hit's flash before the actor steps along `moved_after.path`

#### Scenario: Warned of the trip

- **WHEN** Pete Rammer on the bar map picks 5,9 (a chair) as his destination
- **THEN** the details say "on the chairs: AGI 6 or prone, ending the turn there"

### Requirement: An old log moves into its fight's folder on resume

The system SHALL move an old fight's log, `DIR.txt` beside the folder, to `DIR/log.txt` when `--resume DIR` finds it
there and no `DIR/log.txt`, before appending to it. When both exist, it SHALL leave `DIR.txt` where it is,
append to `DIR/log.txt`, and say so once in the log.

#### Scenario: Resuming an old fight

- **WHEN** `fight --resume <saves>/2026-10-15_140442` runs, and only `<saves>/2026-10-15_140442.txt` exists
- **THEN** that file is now `<saves>/2026-10-15_140442/log.txt`, with its old lines first, and the resumed fight's
  lines are appended to it

### Requirement: A narration-only log

Unless `--no-log`, the system SHALL keep `narration.txt` in the fight's folder. It SHALL hold only narrator lines,
grouped by round: a `Round N` line, then the round's narrator lines in turn order, joined with single spaces into one
paragraph, then a blank line. It SHALL leave out:
- a turn whose action is `wait` ("do nothing") and that moved no one;
- a skipped turn that has nothing else to tell ("Blade trap does nothing.").

From a turn that moved and then waited, it SHALL keep the movement sentence and drop the do-nothing sentence. Narrator
lines with other content (bleeding, a hold's effects, waking up, waves arriving) SHALL stay. A round SHALL be written
when it ends. The round in progress SHALL be written when the fight finishes or the app quits, and a later resume SHALL
go on with that round's number. A round with nothing kept SHALL write nothing, not even its heading. The narrator
lines of a turn that is taken back SHALL be removed (see "Taking a turn back"), and no other line SHALL change.

#### Scenario: Waiting turns are left out

- **WHEN** in round 1 Hatsumi closes in on Julia, Blade trap does nothing, and Aida waits without moving
- **THEN** `narration.txt` has "Round 1" and then a paragraph with Hatsumi's narrator line only

#### Scenario: Moving then waiting

- **WHEN** Lola moves over near a spiked pit and then does nothing
- **THEN** the round's paragraph has "Lola Corredor moves over near a spiked pit." and not "do nothing"

#### Scenario: A quiet round

- **WHEN** every turn of round 4 is a wait or a skip
- **THEN** `narration.txt` has no "Round 4" line

#### Scenario: Resumed

- **WHEN** a fight is quit in round 3 and resumed
- **THEN** the lines played after the resume are appended to the same `narration.txt`, and the next heading written
  continues the fight's round numbering

### Requirement: Playing a tournament

`fight.py --tournament NAME|PATH` SHALL open the tournament's bracket screen (a file, else a tournament under
`--tournaments DIR`, default `data/tournaments/`, by file stem or name, any case), with `--seed N` overriding the
file's seed and `--auto NAME` (repeatable, a participant's or a team member's name) starting fighters on the AI. For a
knockout, and for a round robin's playoff, the bracket screen SHALL show every round so far as a column of matches
(the two entrants, the winner marked, how the match was won, a walkover said as such), the next match highlighted,
and every round, matchday or playoff round that is high risk SHALL have " · high risk" after its title.
For a round robin's matchdays it SHALL show the table (rank, entrant, played, won, lost, points; with a playoff, a
line under the last entrant that goes through) beside one matchday: the current one's matches (the next one
highlighted) and its bye; left and right SHALL step to the matchdays before (their results) and after (their pairs
and bye as the schedule fixed them). Beside it SHALL be each fighter still in with their HP and who controls them (you or the AI), prefixed with
their team in a team tournament. Enter SHALL play the next match, `a` SHALL hand the selected fighter to the AI or take
them back, `A` SHALL do it for everyone (all to the AI, else all back to the player), `p` SHALL pause or resume
auto-play, and `ctrl+q` SHALL quit, the state saved. `--resume` with a tournament folder SHALL open its bracket, or its
unfinished match.

#### Scenario: Start

- **WHEN** the player runs `uv run fight --tournament back_alley_cup`
- **THEN** the bracket screen shows round 1's drawn matches with the first one highlighted

#### Scenario: After a match

- **WHEN** a match's outcome comes and the player presses Enter
- **THEN** the bracket screen is back, with that match's winner marked and the next match highlighted

#### Scenario: A round robin's table

- **WHEN** the player starts a round robin of four and plays matchday 1's first match
- **THEN** the bracket screen shows the table with the winner on one point at the top, and matchday 1's second match
  highlighted

#### Scenario: Teams in the list

- **WHEN** a team tournament's bracket screen opens
- **THEN** the fighters' list shows each fighter as "<team> · <fighter>" with their HP and who controls them

#### Scenario: A high-risk final on the bracket

- **WHEN** a knockout whose final is high risk reaches its final
- **THEN** the bracket's last column is titled "Final · high risk"

### Requirement: A tournament match in the fight screen

A tournament match SHALL play as a scenario fight of the round's scenario with the two entrants' fighters in its slots,
with the sub-title starting with the stage ("Round 1 of 3", "Semifinal", "Final", "Matchday 2 of 5") and the match
("Match 2 of 4"), and the intro naming the two entrants ("Night Shift vs The Pack"). A high-risk match's sub-title SHALL
add " · high risk" after the stage, and its intro SHALL say "High risk: everyone fights to the death, and each fighter
has <N> more turn(s) after the outcome." with N its extra turns in words ("one more turn", "two more turns"). At its
outcome the fight screen SHALL log it as for a scenario; in a high-risk match it SHALL then, at the start of each
extra round, log "High risk: <N> more turn(s) each before the match ends." with N the extra rounds left, this one
included, in words ("High risk: one more turn each before the match ends.", "High risk: two more turns each before
the match ends."), and play it (see the tournaments spec, "High-risk rounds"; Act and Dry run stay enabled, `K` stays
refused); when the last is over it SHALL log "The extra round is over." (one extra turn) or "The extra rounds are
over." (more) and end the match. At the end of a match the fight screen SHALL offer "Enter: back to the
bracket"; `K` (keep going) SHALL be refused with "A
tournament match ends at its outcome". A match decided by the tiebreak SHALL log the referee's call as its outcome. A
walkover SHALL never open the fight screen. Control SHALL stay free in a match: `A` and the sides screen hand any
fighter to the AI or take them back at any moment, as in any fight, and each change to a tournament fighter SHALL be
saved in the tournament at once; the sides screen SHALL refuse to change a tournament fighter's side ("sides are set
by the match").

#### Scenario: No keeping going

- **WHEN** a tournament match has its outcome and the player presses `K`
- **THEN** the fight doesn't go on, and the warning says a tournament match ends at its outcome

#### Scenario: A team match

- **WHEN** a match of two teams of two opens
- **THEN** the four fighters stand in the scenario's four slots, each team on its side, and the sub-title starts with
  the matchday and the match

#### Scenario: The extra round in the fight screen

- **WHEN** a high-risk duel with one extra turn has its outcome on red's turn, with blue down
- **THEN** the log says "High risk: one more turn each before the match ends.", blue's turn is skipped, red plays one
  more turn, then the log says "The extra round is over." and Enter goes back to the bracket

#### Scenario: Two extra rounds in the fight screen

- **WHEN** a high-risk duel with two extra turns has its outcome on red's turn, with blue down
- **THEN** the intro said "each fighter has two more turns after the outcome", the log says "High risk: two more turns
  each before the match ends.", blue is skipped and red plays, the log says "High risk: one more turn each before the
  match ends.", blue is skipped and red plays, then the log says "The extra rounds are over."

#### Scenario: Quit during the extra round

- **WHEN** the player quits a high-risk match with two extra turns during its first extra round and resumes the
  tournament
- **THEN** the match reopens in that extra round with the same fighters still to play, then plays the second, and its
  result is recorded only when the second is over

### Requirement: Unattended AI tournaments

A tournament SHALL start with auto-play paused, and whether auto-play is paused SHALL carry over from the bracket into
each match (`p` on the bracket, `p` in a match) and from the match back to the bracket, for the whole run. Unless
auto-play is paused, when both participants of the next match are played by the AI, the bracket screen SHALL start the
match by itself at the end of a countdown of five seconds shown under the bracket, and the match SHALL go back to the bracket by itself after its outcome (after its last extra round in a high-risk match) unless
the player took control of either participant during it, so a tournament of only AI participants runs to its winner
with one `p`; any key but Enter and `p` SHALL pause auto-play while the automatic start is armed. While auto-play is
paused, a match SHALL start paused, and SHALL wait for Enter after its outcome before going back to the bracket.

#### Scenario: All on auto

- **WHEN** a two-participant tournament has both participants on auto and the player presses `p` on the bracket
- **THEN** it plays its only match and shows the winner with no other key pressed, auto-play still running

#### Scenario: A countdown before the match

- **WHEN** auto-play runs and every fighter of the next match is on the AI
- **THEN** the bracket counts down "the next match starts in 5 s" before it starts it, and any key but Enter pauses it

#### Scenario: A tournament starts paused

- **WHEN** a tournament starts with every participant on the AI
- **THEN** the bracket says "Auto-play paused: Enter plays the next match, p resumes" and nothing starts by itself

#### Scenario: Paused carries into the match

- **WHEN** auto-play is paused on the bracket and the player presses Enter
- **THEN** the match starts with auto-play paused (the log says "Auto-play is paused: p resumes, . plays one turn"),
  and after its outcome it waits for Enter, even with both participants on the AI; the bracket is paused again

#### Scenario: Pausing in a match carries to the bracket

- **WHEN** auto-play runs and the player presses `p` during a match
- **THEN** after the match the bracket is paused and doesn't start the next match by itself

#### Scenario: Taking control stops the automatic start

- **WHEN** both participants of the next match are on the AI and the player presses `a` on one of them at the bracket
- **THEN** the match doesn't start by itself, and Enter starts it with that participant played by the player

#### Scenario: Side locked, AI free

- **WHEN** during a match the player opens the sides screen, toggles a participant's AI and tries to move them to the
  other side
- **THEN** the AI toggle is kept and saved in the tournament, and the side change is refused with "sides are set by the
  match"

#### Scenario: Unattended through the extra rounds

- **WHEN** auto-play runs and a high-risk match with two extra turns between two AI participants has its outcome
- **THEN** both extra rounds play by themselves and only then does the match go back to the bracket

### Requirement: The start menu

`fight.py` with no sheets, no `--creature`, no `--resume`, no `--scenario` and no `--tournament` SHALL open a start
menu in the fight screen's frame (the header `TTBrawl`, rounded titled panes lit when focused, the footer). It SHALL
open on its home: the title "TTBrawl" in ASCII art above two buttons, New and Resume (New focused; only the focused one
in the primary colour, the other plain; Enter or a click presses the focused one, left and right move between them,
`n` and `r` press them), and under them the active
setting's name. `s` SHALL open a list of the settings (each with its name and the chain it extends) with the active one
highlighted; Enter SHALL make the highlighted one active for the rest of the run, so New offers its library, and Esc
SHALL go back to the home unchanged. New SHALL open a list of "New fight", "New scenario", "New tournament" and "New campaign" (and "New world",
below); Resume a
list of every run that can be resumed, or, with none, say "nothing to resume yet" and stay on the home. Beside either
list a pane SHALL describe the highlighted entry; Enter SHALL open or start the highlighted entry and Esc go back to
the home. `ctrl+q` SHALL quit (a plain `q` does not), and `?` SHALL list the keys. Any of those command-line arguments
SHALL skip the menu and behave as before.

#### Scenario: Bare fight

- **WHEN** the player runs `uv run fight` with no arguments
- **THEN** the start menu opens on its home: the TTBrawl title over the New and Resume buttons, New focused, and the
  default setting's name under them

#### Scenario: One button lit

- **WHEN** the player presses right on the home
- **THEN** Resume is focused and in the primary colour, and New is plain

#### Scenario: New

- **WHEN** the player presses Enter on New
- **THEN** a list of "New fight", "New scenario" and "New tournament" opens, and Esc goes back to the home

#### Scenario: Another setting

- **WHEN** the player presses `s`, highlights Base and presses Enter, then opens New and "New fight"
- **THEN** the home shows Base, and the new fight's list holds base's sheets and creatures only

#### Scenario: Nothing to resume

- **WHEN** the logs folder holds no fight or tournament and the player presses `r`
- **THEN** the home says "nothing to resume yet" and stays

#### Scenario: The command line skips it

- **WHEN** the player runs `uv run fight --scenario dogs_in_the_alley`
- **THEN** the slot screen opens as before, with no start menu

### Requirement: Resuming from the start menu

The start menu's Resume list SHALL hold the runs of the logs folder (`--logs`, default the saves root, `<saves>/`) that can be
resumed, newest first, whatever their setting: each top-level folder holding a fight (`fight.settings`) or a
tournament (`tournament.json`), except the `fights-resolve` CLI's `cli` folder. Each entry SHALL show its kind (fight,
scenario or tournament), its name (the tournament's or scenario's name, else the fighters' names), its setting's name,
when it started, and how far it got (the round; for a tournament its next match, or its winner once it is over). Enter
SHALL go on with it exactly as `--resume <folder>` does, in the run's own setting. A folder that can't be read, or
whose setting doesn't exist, SHALL be listed as unusable, and Enter on it SHALL say why and stay on the menu.

#### Scenario: Newest first

- **WHEN** the logs folder holds a fight from 21 October and a tournament from 27 October
- **THEN** the tournament is listed above the fight, with its name, "tournament", its setting, its start, and its
  next match

#### Scenario: Going on with a fight

- **WHEN** the player highlights a saved scenario fight at round 4 and presses Enter
- **THEN** the fight screen opens on that fight at round 4, as `--resume` on its folder would

#### Scenario: A run of another setting

- **WHEN** modern-city is active and the player resumes a fight started in base
- **THEN** the fight opens in base

#### Scenario: A broken folder

- **WHEN** a folder's `fight.settings` is not valid JSON
- **THEN** it is listed as unusable, and Enter on it says it can't be read without leaving the menu

#### Scenario: A missing setting

- **WHEN** a folder's `fight.settings` says `"setting": "fantasy"` and there is no such setting
- **THEN** it is listed as unusable, and Enter on it says "unknown setting 'fantasy'"

### Requirement: A new fight from the start menu

"New fight" SHALL open a screen listing the fighters folder's sheets and the common creatures: sheets SHALL be ticked
at most once each, creatures added any number of times. Enter SHALL start the fight once at least two fighters are
chosen (otherwise say "pick at least two fighters"), with the map picker over the maps folder (`--maps`, default
`data/maps/`), then the sides, placement and the fight as for the same sheets and `--creature`s on the command line;
Esc SHALL go back to the menu.

#### Scenario: Two sheets and a wolf

- **WHEN** the player ticks Aida Grassi and Zoie Ross, adds one wolf and presses Enter
- **THEN** the map picker opens, and after a map is picked the fight has Aida Grassi, Zoie Ross and Wolf

#### Scenario: Not enough fighters

- **WHEN** the player ticks one sheet and presses Enter
- **THEN** nothing starts and the screen says "pick at least two fighters"

### Requirement: A new tournament from the start menu

"New tournament" SHALL open a list of the tournaments folder's tournaments (`--tournaments`, default
`data/tournaments/`), an unusable one dimmed with its first lint error and not startable, beside a summary of the
highlighted one: its format, entrants (and who the AI plays at the start), rounds with their scenarios, full recovery
and playoff. Enter SHALL start it as `--tournament` with its file does; Esc SHALL go back to the menu.

#### Scenario: Starting a cup

- **WHEN** the player picks "New tournament", highlights the Back Alley Cup and presses Enter
- **THEN** the bracket screen of a new Back Alley Cup opens, auto-play paused

### Requirement: Back to the start menu

The start menu SHALL come back, with its resume list read again, when something started from it ends or is quit (a
fight, a scenario fight, a tournament's bracket); only quitting the menu SHALL end the program. Started from
the command line, the program SHALL exit when it ends, as before.

#### Scenario: A fight then the menu

- **WHEN** the player starts a new fight from the menu and quits it with ctrl+q
- **THEN** the start menu is back, with that fight at the top of the resume list

### Requirement: Command-line items by name
`uv run fight` SHALL accept a fighter's display name wherever it accepts a sheet file (positional sheets, `--resume`'s extra sheets), a map's name for `--map`, and a tileset's `name` for `--tiles`, as in "Finding an item by name" (data-file-names). `--tiles dark`, `light` and `ascii` SHALL keep working when those tilesets' files have uuid names.

#### Scenario: A fight by names
- **WHEN** `uv run fight "Aida Grassi" "Zoya Mitchell" --map Arena --tiles light` runs
- **THEN** the fight screen opens with those two sheets on the arena, drawn with the tileset named "light"

### Requirement: One level on the map at a time

On a map with levels, the fight screen's map SHALL draw one level at a time: while it follows the turn, the level of
the fighter whose turn it is; `<` SHALL show the previous level and `>` the next one, in the order the levels are laid
out from left to right (the ground level first, as the overview and the editor's level bar draw them), so `<` goes to
the level on the left and `>` to the one on the right (on a map without levels they SHALL do nothing and say so), and
`[` / `]` (previous / next fighter) SHALL switch to that fighter's level. At the first or the last level the key SHALL
say which way has no level ("No level below the bar floor", "No level above the mezzanine"). The map's title SHALL name
the level shown; the ruler SHALL count rows within the level; the window, the cursor, the keyboard and mouse SHALL only
reach cells of the level shown; the legend SHALL list the features of that level only.

#### Scenario: Following the turn

- **WHEN** a fighter on the mezzanine starts their turn
- **THEN** the map shows the mezzanine and its title names it

#### Scenario: Looking left

- **WHEN** the mezzanine (the right-hand level) is shown and the player presses `<`
- **THEN** the map shows the ground level, and clicking a cell picks that ground-level cell

#### Scenario: Looking right

- **WHEN** the ground level is shown and the player presses `>`
- **THEN** the map shows the mezzanine

#### Scenario: The end of the levels

- **WHEN** the mezzanine, the last level, is shown and the player presses `>`
- **THEN** the map doesn't change and the screen says "No level above the mezzanine"

#### Scenario: A single-level map

- **WHEN** the player presses `<` on a map without levels
- **THEN** the map doesn't change and the screen says the map has one level

### Requirement: The levels around the one shown

Open-air cells of the level shown SHALL show, dimmed, the level below as seen through them (its tiles, fighters,
objects and known traps). Cells of the level shown with solid floor above them SHALL have a faint ceiling shade. A
stair's landing (the cell above a stair, drawn as plain floor) SHALL be drawn as the stair, so a stair shows on both
levels.
A fighter on the level above SHALL be marked (↑) over the cell they stand above when that cell is on screen; the
count of fighters on other levels SHALL be shown with the off-screen count ("2 above", "1 below").

#### Scenario: Seen through the gap

- **WHEN** the mezzanine is shown and B stands on the ground under its open air
- **THEN** B is drawn dimmed in that open-air cell

#### Scenario: Someone overhead

- **WHEN** the ground level is shown and A stands on the mezzanine above a ground cell on screen
- **THEN** that cell carries the ↑ mark, and the off-screen line counts 1 above

### Requirement: Levels in the roster and the turn panel

On a map with levels, each roster row SHALL name the fighter's level, and the turn panel SHALL name a target's level
when it differs from the actor's.

#### Scenario: The roster

- **WHEN** A is on the mezzanine and B on the ground floor
- **THEN** A's roster row says "mezzanine" and B's "ground floor"

### Requirement: A fall on screen

A fall SHALL be shown: on the level the faller left, they move onto the open-air cell and a "falls" callout marks it;
on the level they landed on, the landing cell flashes. The map SHALL then follow the turn as usual.

#### Scenario: Shoved off

- **WHEN** B is shoved off the mezzanine while the mezzanine is shown
- **THEN** B moves onto the open air, a "falls" callout shows there, and B is no longer drawn on the mezzanine

### Requirement: Placement on levels

The placement screen SHALL show one level at a time with `<` / `>` to change it (`<` the level on the left, `>` the one
on the right, as on the fight map); a zone's two corners SHALL be on the same level (a corner on another level SHALL
be refused, saying why). Auto-placement SHALL put a fighter in their slot's or zone's level, and on the ground level
when neither says. The overview SHALL show the levels side by side, each named, and picking a cell there SHALL show its
level.

#### Scenario: A zone across levels

- **WHEN** the player marks a zone corner on the ground level and the other on the mezzanine
- **THEN** the second corner is refused with "a zone stays on one level"

#### Scenario: A slot upstairs

- **WHEN** a scenario's slot zone is on the mezzanine and the fighter is auto-placed
- **THEN** they stand on the mezzanine

### Requirement: The fight screen keys fighters by id

The fight screen SHALL keep every per-fighter structure by fighter id (fight-state, Fighter ids): the turn order, the
initiative keys, the last action and target per fighter, the selected target and compel target, the sides, lethality
and auto sets, the placement screen's undo steps and the animation frames; and SHALL save `sides`, `lethal` and
`auto` in `fight.settings` by id with `"version": 2`. A `fight.settings` without `version` SHALL have those keys
translated from names to ids on load (fight-state, Name-keyed states migrate on read). Everything it shows (the log,
the roster, the map labels, the narration) SHALL still say names. On resume, a state entry whose id matches no sheet
SHALL be reported as "no sheet for <id> (deleted?)".

#### Scenario: A renamed sheet resumes

- **WHEN** a fight is quit, a fighter's sheet is renamed from "Luz" to "Luz Avalos" in the editor, and the fight is
  resumed
- **THEN** Luz Avalos keeps her HP, cell and side, and no warning is shown

#### Scenario: An old settings file

- **WHEN** a fight folder's `fight.settings` has no `version` and `"sides": {"Luz Avalos": "cops"}`, and it is resumed
- **THEN** Luz is on side cops, and the next save writes `sides` under her sheet's id

### Requirement: Taking a turn back

The fight screen SHALL take the last played turn back on `u` or `ctrl+z` ("Undo", in the Turn group, not in the
footer), as often as asked down to the fight's first turn: the fight SHALL be as it stood when that turn began, with the
same actor up, the same order and turn number, the same round, the same fighters present and where they stood, the
same ground, sides and scene tags, and a scenario's waves and objectives as they were. The turn panel, the roster, the
map, the sub-title and the details SHALL show that turn's start again, with the destination and the held callouts
cleared. A fight that had ended SHALL be open again, with Act and Dry run enabled. A dry run, which changes nothing,
SHALL never be what is taken back. The dice generator SHALL NOT be rewound: the turn played again rolls new dice. The
screen SHALL log `# Undone: back to the start of turn 12 (Aida Grassi's turn)` (turn number and actor of the turn
that is up again) and show it as a toast. Who is AI-played, the auto-play delay, lethality and zones SHALL be left as
they are. Undo SHALL do nothing but say why when there is no played turn to take back ("Nothing to undo"), while the AI
is thinking, and when the turn can't be rebuilt from the log.

#### Scenario: A jab taken back

- **WHEN** it is turn 12, Aida Grassi (hp 20) jabs Zoya Mitchell (hp 20 to 16), turn 13 begins with Zoya up, and the
  user presses `u`
- **THEN** Zoya has hp 20, Aida Grassi is up in turn 12 with the actions list and target as a turn start has them, the
  log ends with "# Undone: back to the start of turn 12 (Aida Grassi's turn)", and acting jab again rolls new dice

#### Scenario: Down to the first turn

- **WHEN** three turns were played and the user presses `u` three times and a fourth time
- **THEN** the fight is at the start of turn 1, the fourth press says "Nothing to undo" and changes nothing

#### Scenario: The round comes back

- **WHEN** round 2 has just begun in Dogs in the Alley and the user presses `u`
- **THEN** the sub-title says "Round 1" and the last fighter of round 1 is up

#### Scenario: A finished fight

- **WHEN** Zoya Mitchell's jab leaves Aida Grassi as the last one in the fight ("Fight over: Aida Grassi is the last
  one in the fight") and the user presses `u`
- **THEN** the fight is open again at the start of Zoya Mitchell's turn, and Act and Dry run are enabled

#### Scenario: Joiners and flights

- **WHEN** a wolf joined by the roster after the start of turn 12 and Lucia fled on turn 12, and turn 12 is taken back
- **THEN** the wolf is not in the fight and Lucia is, at her cell

#### Scenario: The AI is thinking

- **WHEN** `u` is pressed while the AI computes its pick
- **THEN** a warning says "The AI is still thinking" and nothing changes

#### Scenario: A quit after an undo

- **WHEN** the user takes turn 12 back, quits and resumes the fight
- **THEN** Aida Grassi is up in turn 12, in round 3, with `fight.commands` ending at the `begin` entry of turn 12

### Requirement: Undo and the logs

The fight screen SHALL keep `log.txt` append-only: an undo SHALL add its `# Undone` line and remove nothing, and the log
pane SHALL keep its lines. The big map's log strip SHALL drop the narrator lines of the turns taken back and keep the
detail lines, with the `# Undone` line. The `s` copy SHALL be empty ("No summary yet") until the next played turn.
`narration.txt` SHALL lose exactly the narrator lines of the turns taken back, taken from the end of the file (or from
the round still held), the words of every other line unchanged, a paragraph left empty going with its `Round N`
heading; lines played afterwards in a round already written SHALL be written as a new paragraph under `Round N` again.
A line that can't be found at the file's end (the file was edited) SHALL be left alone and reported in the log.

#### Scenario: The transcript keeps what happened

- **WHEN** turn 12 (Aida Grassi's jab) was logged with its beat and summary and then taken back
- **THEN** `log.txt` still has those lines, followed by "# Undone: back to the start of turn 12 (Aida Grassi's turn)"

#### Scenario: The held round

- **WHEN** round 2's held lines are "Zoya Mitchell jabs Aida Grassi." and "Aida Grassi steps back." and Aida's turn is
  taken back
- **THEN** the held lines are only "Zoya Mitchell jabs Aida Grassi.", and `narration.txt` is unchanged

#### Scenario: A round already written

- **WHEN** `narration.txt` ends with the paragraph "Zoya Mitchell jabs Aida Grassi. Aida Grassi steps back." under
  "Round 2", round 3 has begun with Zoya up, and the user presses `u` (Aida Grassi's step back is the last played turn)
- **THEN** the paragraph under "Round 2" is "Zoya Mitchell jabs Aida Grassi.", and the narrator line of Aida Grassi's
  next turn is written later under a new "Round 2" heading

#### Scenario: An emptied round

- **WHEN** round 3's only kept narrator line is Zoya Mitchell's, who is last in the order, round 3 was written, round 4
  has begun, and the user presses `u`
- **THEN** `narration.txt` has no "Round 3" heading

#### Scenario: The strip follows the narrator

- **WHEN** the big map's strip shows the narrator's lines and Aida Grassi's turn is taken back
- **THEN** her summary line is gone from the strip, and the strip scrolls to its new end

### Requirement: Undo and auto-play

The fight screen SHALL, when it takes a turn back while any fighter is AI-played, pause auto-play (log and toast
"Auto-play paused: undo: p resumes, . plays one turn"), cancel a scheduled auto turn, drop the AI turn stream
(`ai-turn-stream`) and reset the count of auto turns in a row; with nobody AI-played it SHALL change nothing about auto-play. It SHALL NOT change who is AI-played.

#### Scenario: The AI turn taken back

- **WHEN** Zoya Mitchell is AI-played, auto-play runs, her turn 12 is played, and the user presses `u`
- **THEN** Zoya Mitchell is up again in turn 12, auto-play is paused, no turn is played until `p` or `.` is pressed, and
  she is still AI-played

#### Scenario: No AI

- **WHEN** nobody is AI-played and the user presses `u`
- **THEN** the log has no "Auto-play paused" line

#### Scenario: The picks ahead are dropped

- **WHEN** Zoya Mitchell and Ilya are AI-played in the presenter harness, the stream holds Ilya's next pick, and the
  user presses `u`
- **THEN** the stream is empty, and after `p` Ilya's next turn takes a pick computed from the fight as it is after the
  undo

### Requirement: Undo in a tournament match

The fight screen SHALL allow undo inside a tournament match until the match's result is recorded in the tournament,
and SHALL then refuse it with "The match is recorded: it can't be taken back"; control marks (which fighters the AI
plays) SHALL not be undone. A high-risk match's extra round SHALL be restored with the turn taken back.

#### Scenario: Mid-match

- **WHEN** in the first match of "Back Alley Cup" Night Shift's fighter has jabbed and the user presses `u`
- **THEN** the match is at the start of that turn and the bracket's record is unchanged

#### Scenario: After the result

- **WHEN** a match has its outcome recorded and the user presses `u`
- **THEN** a warning says "The match is recorded: it can't be taken back" and nothing changes

#### Scenario: The extra round comes back

- **WHEN** a high-risk duel with two extra turns has played red's first extra turn and that turn is taken back
- **THEN** red is up in the first extra round with the same fighters still to play, and the match isn't recorded

### Requirement: Every panel of the fight screen has a focus key

The fight screen SHALL let the user focus every panel from the keyboard and SHALL write the key at the end of the
panel's border title in parentheses. A panel is a focusable widget that is more than one control. The keys SHALL be:
`a` the action list ("Action (a)"), `m` the map, `F` the fighters (`Fighters (F)`; in a big fight `Fighters (F) · by
distance (v)`), `D` the details (`Details (D)`) and `N` the log (`Log (N)`); with the map big (`M`) `N` SHALL focus the
log strip, which carries the same title on a top border. `N` on the focused log or strip SHALL show the log on the
whole screen, between the header and the footer, with the focus; there it SHALL hold its place while scrolled up, and
a turn that starts SHALL leave it up. `N` again or Esc SHALL give the panes back, at the log's newest line, the actions
focused (the big map, when it was opened from its strip); so SHALL any key that acts, or that focuses another pane. The one-line choices SHALL keep `t`, `o` and `c`, shown in the
line. A focused fighters, details or log pane SHALL have the same lit border as the focused map. The log SHALL stay
unfocused by a click, so selecting its text with the mouse does not take the focus from the turn panel. A key whose
pane is hidden (the big map hides the fighters, the details and the log; a narrow terminal hides some) SHALL not move
the focus and SHALL say so in a toast.

#### Scenario: Focus the fighters

- **WHEN** the action list has the focus and the user presses `F`
- **THEN** the pane titled "Fighters (F)" has the focus and its border is lit

#### Scenario: The log has a key

- **WHEN** the user presses `N`
- **THEN** the log has the focus, and PgUp scrolls it

#### Scenario: The log on the whole screen

- **WHEN** the log has the focus and the user presses `N`
- **THEN** the log takes the whole screen and keeps it while the AI plays turns; `N` or Esc brings the panes back with
  the actions focused, and `x`, `F` or `m` bring them back and do what they do

#### Scenario: The big log over the big map

- **WHEN** the map is big, its strip has the focus and the user presses `N` twice
- **THEN** the log takes the whole screen, then the big map is back with the focus on the map

#### Scenario: A click does not focus the log

- **WHEN** the user drags the mouse across three log lines while the action list has the focus
- **THEN** the lines are selected and the action list still has the focus

#### Scenario: The strip under the big map

- **WHEN** the map is big (`M`), the strip is showing and the user presses `N`
- **THEN** the log strip has the focus and its top border reads "Log (N)"

#### Scenario: A hidden pane

- **WHEN** the map is big and the user presses `D`
- **THEN** the focus does not move and a toast says the details aren't shown now

### Requirement: Esc returns to the action list

The fight screen SHALL return the focus to the action list on Esc while the fighters, the details, the log or a
one-line choice (target, object, compel target) has the focus. Esc SHALL keep its own meaning on the map ("Stay"), the
log strip (back to the map) and the dialogs, and SHALL do nothing else on the action list.

#### Scenario: Back from the details

- **WHEN** the details have the focus (`D`) and the user presses Esc
- **THEN** the action list has the focus

#### Scenario: The map keeps Esc

- **WHEN** the map has the focus with a destination picked and the user presses Esc
- **THEN** the destination is dropped and the map keeps the focus

### Requirement: Panel keys on the fight's other screens

Every screen of the fight program with two or more panels SHALL give each a key, shown at the end of its border title,
and no key SHALL be bound twice on a screen or collide with a binding of the screen, the app or a widget on it. A
panel keys SHALL be plain letters, active whenever no text field has the focus. On a screen with a text field, Esc in the
field SHALL first leave it (the focus goes to the screen's first panel) and only the next Esc SHALL close the screen. The keys SHALL be: scenario picker `s` Scenarios, `b` Briefing; new-fight picker `f` Fighters, `c`
Creatures, `s` Fighter; tournament picker `t` Tournaments, `s` Summary; start menu lists `m` the list, `d` Details;
bracket screen `b` Bracket, `s` Still in; roster dialog `l` Roster, `d` Summary. A screen with one panel (the
slot screen's slots, the placement screen's map, the map picker, the target, scene-tag, add-object, sides and keys
dialogs) SHALL need none.

#### Scenario: The scenario picker

- **WHEN** the scenario picker is open and the user presses `b`
- **THEN** the pane titled "Briefing (b)" has the focus

#### Scenario: The bracket

- **WHEN** the bracket screen is open with its fighter list focused and the user presses `b`
- **THEN** the pane titled with the tournament's name and "(b)" has the focus

#### Scenario: The roster dialog while typing

- **WHEN** the roster dialog's path field holds "data/fi" and has the focus, and the user presses Esc, then `d`
- **THEN** after Esc the dialog is still open with the roster list focused and the path unchanged, and after `d` the
  summary pane has the focus; a further Esc closes the dialog

#### Scenario: Typing in the path field

- **WHEN** the path field has the focus and the user types "data/d"
- **THEN** the field holds "data/d" and the summary pane did not take the focus

#### Scenario: A new screen without keys

- **WHEN** a screen with two focusable panels and no key for one of them is added
- **THEN** the panel-key test fails naming the screen and the panel

### Requirement: Quit is ctrl+q on every screen

Every app of the fight program SHALL quit with `ctrl+q` (the fight screen and a tournament match, the start menu, the
scenario screens, the bracket screen), a priority binding shown in the footer as `^q` "Quit", and no screen or app
SHALL bind a plain `q` to quit. `q` SHALL stay free (the keys screen still closes on it). Quitting SHALL do what it did:
a fight is saved after every turn, a bracket is saved, a tournament match goes back to its bracket.

#### Scenario: The start menu

- **WHEN** the start menu is open and the user presses `q`
- **THEN** nothing happens; `ctrl+q` quits, and the footer reads `^q Quit`

#### Scenario: The bracket

- **WHEN** the bracket screen is open and the user presses `ctrl+q`
- **THEN** the tournament is saved and the program ends, and `--resume` goes on with it

### Requirement: Burning and poisoned fighters on the map

A fighter's map cell SHALL carry a background marker by the first that applies: held (pinned or in a submission hold),
burning (`BURN_BG`), bleeding (`BLEED_BG`), poisoned (`POISON_BG`).

#### Scenario: Burning wins over bleeding

- **WHEN** a fighter is bleeding and burning
- **THEN** their cell has the burning background

#### Scenario: Held wins over burning

- **WHEN** a fighter is pinned and burning
- **THEN** their cell has the held background

### Requirement: Consumables on the fight screen

The fight screen SHALL show a held consumable with the uses it has left when more than one ("bandage ×2") wherever it
shows what a fighter holds, and the details of `use_item` and `use_item_on` SHALL say what the held object does
("heals 2d4", "ends bleeding", "3 stamina", "hastens", "slows", "costs 2 HP"), a downside with a check with what
avoids it ("poisons, END 9 avoids"), and how many uses it has left.

#### Scenario: A bandage in hand

- **WHEN** the fighter whose turn it is holds a bandage with 2 uses and `use_item` is highlighted
- **THEN** the fighter's line shows "bandage ×2" and the details say it ends bleeding, with 2 uses left

#### Scenario: Moonshine's details

- **WHEN** the fighter whose turn it is holds moonshine and `use_item` is highlighted
- **THEN** the details say "6 stamina" and "poisons, END 9 avoids"

#### Scenario: The last one

- **WHEN** they use the bandage twice
- **THEN** after the first use the line shows "bandage" with no count, and after the second they hold nothing

### Requirement: The pack on the fight screen

The fight screen SHALL show a fighter's pack, when it isn't empty, wherever it shows what they hold: the items by
name (a consumable with its uses left as "×N") and the load against capacity ("pack: bandage ×2, kitchen knife ·
3/10"). Highlighting an action whose step takes a pack item (`draw`, `use_packed`, `use_packed_on`) SHALL list the
pack to choose from, as a pick-up lists the ground, with items the action can't take dimmed (a draw whose swap
wouldn't fit, an item without a `use`), and pass the chosen index as the command's `item`.

#### Scenario: Supplies on the line

- **WHEN** the fighter whose turn it is, STR 4, holds a bat and has a bandage with 2 uses and a kitchen knife in the
  pack
- **THEN** their line shows "holding baseball bat" and "pack: bandage ×2, kitchen knife · 3/10"

#### Scenario: Choosing what to draw

- **WHEN** `draw` is highlighted for that fighter and the kitchen knife is chosen
- **THEN** the command has `item` 1, and after the turn the line shows "holding kitchen knife" and the pack has the
  bandage and the bat

### Requirement: Campaigns from the start menu

The start menu's New list SHALL have "New campaign" after "New tournament": a list of the campaigns folder's campaigns
(`--campaigns`, default `data/campaigns/`), an unusable one dimmed with its first lint error and not startable, beside
a summary of the highlighted one (its briefing, party size and roster, and how many steps and endings it has). Enter
SHALL start it as `--campaign` with its file does. The Resume list SHALL hold campaign folders too (kind "campaign",
the campaign's name, when it started, and the next step's scenario or its ending), and Enter SHALL go on with one as
`--resume <folder>` does. When a campaign started from the menu is quit or reaches an ending and its screen is left,
the start menu SHALL come back.

#### Scenario: Starting a campaign

- **WHEN** the player picks "New campaign", highlights a campaign and presses Enter
- **THEN** the party screen of a new run of it opens

#### Scenario: A campaign to resume

- **WHEN** the logs folder holds a campaign folder whose next step is the warehouse
- **THEN** the Resume list shows it as a campaign with its name and "next: Warehouse Brawl"

### Requirement: Big fighters on the map

The fight map SHALL draw a big fighter on every cell of its footprint in its side's colour, with its label on the
top-left cell, and the cursor on any of its cells SHALL select it as a target. The placement screen SHALL place a big
fighter by its top-left cell, showing the whole footprint under the cursor and refusing a cell with
`place_problem()`'s reason. The move preview SHALL shade the top-left cells a big fighter can reach, and the map's
cursor, the turn's destination and the away cell SHALL light the mover's whole footprint where it would land (an aim
for a throw or a shot stays one cell).

#### Scenario: The cyclops on the map

- **WHEN** a large cyclops stands at 5,5 in a fight
- **THEN** the map draws cells 5,5 to 6,6 in its side's colour with its label at 5,5, and the cursor on 6,6 targets it

#### Scenario: Placing the cyclops

- **WHEN** the placement screen's cursor is on 7,2 for a cyclops and 8,3 is a wall
- **THEN** the footprint is shown refused, and Enter says "cell 8,3 blocks (the wall)"

#### Scenario: Where a big mover lands

- **WHEN** a huge fighter at 4,3 picks where to move and the cursor is on 5,3
- **THEN** cells 5,3 to 7,5 are lit as the cursor (7,3 to 7,5 beyond their own footprint), and 8,4 isn't

### Requirement: Gear on the fight screen

The fight screen SHALL show, wherever it shows what a fighter holds and carries, what they wear ("wearing: motorcycle
helmet, leather jacket"), and the roll parts in the details and the log SHALL name the pieces that changed a roll.
Highlighting `wear` SHALL list the equipment in the pack (pieces whose slot is taken dimmed) and `take_off` the worn
pieces, passing the chosen index as the command's `item`.

#### Scenario: Dressed on the line

- **WHEN** the fighter whose turn it is wears a motorcycle helmet and a leather jacket
- **THEN** their line shows "wearing: motorcycle helmet, leather jacket"

#### Scenario: Knuckles in the odds

- **WHEN** the fighter wears brass knuckles and a jab is highlighted
- **THEN** the details' attack parts include "brass knuckles +1"

### Requirement: Aiming an area

When the highlighted action is an area action, the fight screen SHALL use the map cursor as its aim (an `around` needs
none), shade the area's cells, mark the fighters it would catch (allies and fixtures in a warning colour) and list
them in the details with each one's chance to be hit; acting SHALL send the cursor's cell as the command's `aim`. An aim
the rules refuse SHALL show the reason and not act.

#### Scenario: Aiming the firebomb

- **WHEN** `lob_firebomb` is highlighted and the cursor is put on 5,5 with a foe on 5,5 and an ally on 6,6
- **THEN** the nine cells around 5,5 are shaded, the ally is marked as caught in the warning colour, and the details
  list both with their chances

#### Scenario: Out of reach on the map

- **WHEN** the cursor is 8 cells away for a burst with `aim_range` 6
- **THEN** the details say "too far to aim" and the act button does nothing

### Requirement: Attitude per fight

The system SHALL let the user set, per fight, each fighter's attitude in the sides screen (`g`, a column next to
lethality) and with `uv run fight --attitude NAME=ATTITUDE` (the name must be in the fight, the attitude one of
aggressive, defensive, passive, avoiding, follow; anything else is a usage error). The overrides SHALL be saved in
`fight.settings` as `attitude` (by fighter id), read back on resume, and overridden by `--attitude` given with
`--resume`. A `fight.settings` without `attitude` SHALL read as no override.

#### Scenario: Setting an attitude

- **WHEN** B's attitude is set to `passive` in the sides screen and the fight is resumed
- **THEN** the sides screen shows B as passive and the AI plays B as passive

#### Scenario: A bad attitude on the command line

- **WHEN** `uv run fight --attitude "B=timid"` is run
- **THEN** it stops with a usage error naming the five attitudes

### Requirement: Worlds from the start menu

The start menu's New list SHALL have "New world" after "New campaign": a list of the worlds folder's worlds
(`--worlds`, default the setting's `worlds/`), an unusable one dimmed with its first lint error and not startable,
beside a summary of the highlighted one (its briefing, party size and roster, how many maps and places it has, and its
start map). Enter SHALL start it as `--world` with its file does. The Resume list SHALL hold chronicle folders too
(kind "chronicle", the world's name, when it started, the party's map and the clock, or "over"), and Enter SHALL go on
with one as `--resume <folder>` does. When a chronicle started from the menu is quit, the start menu SHALL come back.

#### Scenario: Starting a world

- **WHEN** the player picks "New world", highlights Ashford and presses Enter
- **THEN** the party screen of a new chronicle of Ashford opens

#### Scenario: A chronicle to resume

- **WHEN** the logs folder holds a chronicle of Ashford with the party on `town` at clock 5
- **THEN** the Resume list shows it as a chronicle with "Ashford" and "Ashford Town, day 3, night"

### Requirement: The peace state

The fight screen SHALL have a peace state, saved with the fight and restored by a resume: the turn panel shows the
highlighted party fighter's peace options (move, talk, pick up, tend), the roster has no initiative order, and the keys
`F` (pick a fight, on a party fighter) and `L` (leave, when a party fighter stands on an exit cell) are shown in the
footer. Starting a fight SHALL leave the peace state on the same screen, everyone where they stood; the calm SHALL
return to it.

#### Scenario: Quit in peace

- **WHEN** the player quits the tavern in peace with Aida moved to the bar and resumes the chronicle
- **THEN** the tavern reopens in peace with Aida at the bar

#### Scenario: Quit mid-brawl

- **WHEN** the player quits during the tavern's fight in round 2 and resumes
- **THEN** the tavern's fight reopens in round 2, not in peace

### Requirement: Saves from the start menu

On the start menu's Resume list, `l` on a chronicle's row SHALL open that chronicle's Load screen; loading a save
there SHALL open the chronicle at the save. Enter on the row SHALL resume the chronicle where it is, as before. On any
other kind of row `l` SHALL do nothing.

#### Scenario: From the start menu

- **WHEN** the player highlights a chronicle in Resume, presses `l`, picks the day-3 autosave and confirms
- **THEN** the chronicle opens at day 3, with its backup holding where it was

#### Scenario: A campaign row

- **WHEN** the highlighted row in Resume is a campaign and the player presses `l`
- **THEN** nothing happens

### Requirement: The fight's screens run on presenters, as before

The fight's screens SHALL run on presenters through the Textual adapter (the fight screen, its dialogs: the map
picker, placement, the roster dialog, the sides screen, the add-object screen, the target list, the scene tags and the
keys screen; the scenario picker and the slot screen), with every key, message, toast, log line, file written and result of the fight-screen
requirements unchanged. `FightApp` and `ScenarioApp` SHALL keep their constructors, `run()` and `ready`; the fight's
state SHALL be read and written on the presenter a `FightApp` draws (`app.fight`), never forwarded from the app, and
`FightApp` SHALL open the fight's dialogs as the web host does, through the presenter's context. A tournament's match and a campaign's step SHALL be presenters of their own
(`MatchFight` and `StepFight`, built on the fight's presenter) run by `MatchApp` and `StepApp`; the apps the world
builds on `StepApp` (a world's place and peaceful place) SHALL keep their keys and behaviour, their overrides being
their own presenters' (`PlaceFight`, `PeaceFight`). The sides screen SHALL take the sides it locks and what a changed AI tick reports to as
arguments. The manual's fight screenshots (`scenario-picker`, `slot-screen`, `map-picker`, `placement`, `fight`,
`move-preview`, `then-preview`, `ai-suggestion`, `big-map`, `overview`, `levels`, `threat-overlay`, `keys`), shot
again, SHALL be the same as before the change, their generated ids aside.

#### Scenario: A jab as before

- **WHEN** the fight of A and B (A first) runs under the adapter, `jab` is highlighted with B the target, and `x` is
  pressed with the dice scripted `{"attack": 9, "defense": 5, "damage": 1}`
- **THEN** the log holds the jab's lines as before, B is up, and the fight's state and log files are what `FightApp`
  wrote before the change

#### Scenario: The fight's pictures

- **WHEN** `docs/manual/screenshots.py --only scenario-picker slot-screen map-picker placement fight move-preview
  then-preview ai-suggestion big-map overview levels threat-overlay keys` runs after the change
- **THEN** every SVG equals the committed one once their generated ids are normalised

#### Scenario: A tournament match's undo is still refused

- **WHEN** a match of the Back Alley Cup whose winner is recorded is open in its match app and `u` is pressed
- **THEN** the turn isn't taken back and a warning says "The match is recorded: it can't be taken back", as before

#### Scenario: The slot screen from a campaign

- **WHEN** a campaign's step opens the slot screen for its living party
- **THEN** it is the slot presenter pushed by the campaign's presenter, with the party's sheets offered, and Enter with
  every slot filled gives the campaign the scenario and the sheets as before

#### Scenario: A match is its own presenter

- **WHEN** a match of the Back Alley Cup is opened in its match app
- **THEN** the app's presenter is a `MatchFight`, and `MatchApp` defines no method of `FightLogic`'s or
  `FightPresenter`'s but Textual's own (`action_keys`, `check_action`)

### Requirement: Aiming a jump

When the highlighted action is a jump, the fight screen SHALL use the map cursor as its aim, as for an area action:
shade the cells the jump can reach from the take-off cell (the destination of the move before it when one is set,
else where the actor stands), and show for the cell under the cursor the distance chance and the precision chance in
the details; acting SHALL send the cursor's cell as the command's `aim`. An aim the rules refuse SHALL show the reason
and not act. The web front end SHALL show the same through the shared presenter.

#### Scenario: Aiming across the gap

- **WHEN** jump is highlighted for a fighter with AGI 6 and speed 4 at the edge of a two-cell gap and the cursor is on
  the cell beyond it (a jump of length 3)
- **THEN** the cells in jumping reach are shaded and the details show a distance chance of 40% and a precision chance
  of 90%

#### Scenario: Out of reach

- **WHEN** the cursor is 5 cells away for that fighter
- **THEN** the details give the refusal ("too far") and the act button does nothing

### Requirement: Aiming shows the precision

While an area aimed at a cell is being aimed, the fight screen SHALL show the precision chance and the spread radius
for the cell under the cursor, from the rules' own figures.

#### Scenario: A long shot

- **WHEN** an actor (TEC 9) aims a burst at a cell 40 cells away
- **THEN** the aiming line says "precision 40%, spread 5"

### Requirement: Aiming a drop

When a jump is highlighted, the fight screen SHALL also shade the open-air cells a drop can reach from the take-off
cell. For an open-air cell under the cursor, the details SHALL say it is a drop and give the fall: the levels fallen,
the damage dice and the prone check ("drop: falls one level, 1d6, prone unless AGI against 8"), instead of the two
jump chances. Acting SHALL send that cell as the `aim`. The web front end SHALL show the same through the shared
presenter.

#### Scenario: Looking down

- **WHEN** jump is highlighted for a fighter on level 1 next to open air, and the cursor is put on the open air
- **THEN** the cell is shaded, and the details say "drop: falls one level, 1d6, prone unless AGI against 8"

### Requirement: Motion speed

The fight screen SHALL keep a motion speed per fight (default 1), a multiplier that divides every duration of a
turn's animation (its frames and the effects a host draws with them; not `CALLOUT_HOLD`), applied from the next
motion. `}` SHALL step it to the next rung of `MOTION_SPEEDS` (0.5, 0.75, 1, 1.5, 2, 3) above it and `{` to the next
one below (from an off-ladder value, the nearest rung in that direction); at either end of the ladder it SHALL leave
the speed as it is and say so in a warning. Every change SHALL be logged (`Motion speed: ×1.5`), notified, and shown
in the sub-title (`motion ×1.5`) while the speed is not 1. `--motion-speed X` SHALL set it at the start (a positive
finite number; anything else is a usage error). The saved fight settings (`fight.settings`) SHALL include
`motion_speed`, `--resume` SHALL restore it (`--motion-speed` given with `--resume` wins), and a settings file without
it SHALL load with 1. The keys and the speed SHALL work in the terminal and in the browser.

#### Scenario: Faster

- **WHEN** the motion speed is 1 and the user presses `}` twice
- **THEN** the speed is 1.5, then 2, each change logged, and the sub-title says `motion ×2`

#### Scenario: Slower at the end of the ladder

- **WHEN** the motion speed is 0.5 and the user presses `{`
- **THEN** the speed stays 0.5 and a warning says it is already as slow as it goes

#### Scenario: Off the ladder

- **WHEN** the fight starts with `--motion-speed 1.2` and the user presses `}`
- **THEN** the speed is 1.5

#### Scenario: Twice as fast

- **WHEN** the motion speed is 2 and a fighter walks 4 cells
- **THEN** each step of the move lasts `MOVE_STEP` / 2 (25 ms)

#### Scenario: A bad value

- **WHEN** `fight` is started with `--motion-speed 0`
- **THEN** it exits with a usage error naming `--motion-speed`

#### Scenario: Resume keeps it

- **WHEN** a fight is played at motion speed 1.5, closed, and resumed without `--motion-speed`
- **THEN** its motion speed is 1.5; a `fight.settings` without `motion_speed` resumes at 1

