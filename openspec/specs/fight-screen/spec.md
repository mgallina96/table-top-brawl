# fight-screen Specification

## Purpose

The fight screen (`fight.py`, Textual) runs a fight turn by turn on top of the engine: it rolls initiative, lets the
user pick a target, action, object and compel target for whoever's turn it is, resolves or dry-runs it, saves the
sheets and logs everything. It manages who is in the fight (leaving, joining, spawning creatures, fleeing), per-fight
sides and lethality, the AI's suggestion, and saves its settings so a fight can be resumed.

## Requirements

### Requirement: Starting a fight

The system SHALL start from sheet files and common creatures (`--creature ID`, repeatable, spawned into the fight's
folder), with optional scene tags (`--env`), seed, alternative common actions, creatures and pool paths. It SHALL
refuse to start with fewer than two characters, with two characters of the same name, or when fewer than two are
alive or nobody is standing; `--reset` SHALL first reset every sheet to its starting status and empty the ground
pool.

#### Scenario: Needs two

- **WHEN** only one sheet is given
- **THEN** it exits with "need at least two characters" and no app runs

#### Scenario: A finished fight is refused

- **WHEN** one of two sheets is dead
- **THEN** it exits saying the fight is already over (use --reset)

#### Scenario: Reset first

- **WHEN** `--reset` is given with a sheet that is down
- **THEN** that sheet's current status equals its starting status before the fight starts

### Requirement: Initiative and turn order

The system SHALL roll d10 plus initiative for every fighter at the start, log the rolls and order them highest
first, and cycle through that order.

#### Scenario: Higher initiative goes first

- **WHEN** A has initiative 5 and B 1, and both roll the same d10
- **THEN** A acts first

### Requirement: Turns that can't be played are skipped

The system SHALL skip the turn of a fighter who is down, unconscious, or compelled with no way to comply, running
upkeep for them (timers and bleeding still tick), saving their sheet, logging why with the turn number and the
narrator line, and moving on; the dead are skipped without upkeep.

#### Scenario: A downed fighter skips

- **WHEN** it is the turn of a fighter at 0 HP
- **THEN** the log says they are down and skip the turn, and the next fighter is up

### Requirement: Acting and dry runs

The system SHALL check legality for the selected action, target, object and compel target and report why it is
blocked. Act SHALL resolve it, save every sheet and the ground pool, clean up, log the beat, rolls, checks, flags and
narrator line, and start the next turn. Dry run SHALL resolve it on copies of the whole scene and restore the pool,
changing nothing.

#### Scenario: Dry run changes nothing

- **WHEN** a dry run of a pick-up is made
- **THEN** the sheets and the ground pool are unchanged and the log is tagged DRY RUN

#### Scenario: Blocked action

- **WHEN** the selected action is not legal
- **THEN** Act notifies the reason and nothing is resolved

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

The system SHALL append every log line to `logs/<date>_<time>.txt` unless `--no-log`, show the narrator line of
every played or skipped turn in a colour nothing else uses, copy the mouse selection with ctrl+c (which never
quits; ctrl+q quits), and copy with `s` the last played turn's narrator line plus those of the turns skipped after it.

#### Scenario: ctrl+c without a selection

- **WHEN** ctrl+c is pressed with nothing selected
- **THEN** nothing is copied, the app keeps running and a hint is shown

### Requirement: Leaving the fight

The system SHALL let a fighter leave only while the fight isn't over, when they are standing, not clinched with
anyone alive, and at least two others stay alive. Leaving SHALL set their range to everyone to apart, drop any
compulsion aimed at them, and remove them from the scene and the order (the next fighter is up if it was their
turn).

#### Scenario: Clinched can't leave

- **WHEN** a fighter in a clinch with a living opponent tries to leave
- **THEN** it is refused with "can't leave: clinched with <name>"

### Requirement: Joining and spawning

The system SHALL offer as join candidates the sheets in every folder a fighter of this fight came from and in the
fight's folder, plus a typed path, optionally reset to their starting status, and a spawn row per common creature.
A joiner SHALL be standing and not already in the fight, roll initiative, be inserted into the order without
changing whose turn it is, and be placed on a free cell through the placement screen (the cursor starting by an
exit), arriving apart from everyone who isn't adjacent. Joining a finished fight SHALL restart it with the fighter
after the last actor.

#### Scenario: Spawning two wolves

- **WHEN** a wolf is spawned twice from the roster
- **THEN** "Wolf" and "Wolf 2" join, both in the wolf pack, with their sheets in the fight's folder, each on its own
  cell

#### Scenario: Rejoin after the end

- **WHEN** the fight is over and a sheet joins
- **THEN** the fight resumes and the buttons are enabled again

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

The system SHALL keep `fight.settings` in the fight's folder (sheets in the fight as absolute paths, sides,
lethality, scene tags, the map as an absolute path), written atomically and only when something changed: at every
turn start, at the end, after the sides screen and when the scene tags change. `--resume DIR` SHALL bring back the
listed sheets (one moved is looked for next to the settings, one gone is skipped with a message), the settings, the
map (a missing map file falls back to the default arena with a message) and the same log file, with `--side`,
`--lethality`, `--env` and `--map` given too winning and extra sheet files joining; initiative is rolled again.
Positions SHALL come from the sheets.

#### Scenario: Resume a fight

- **WHEN** `--resume` points at a fight folder with two sheets, a wolf, sides, scene tags and a map saved
- **THEN** the app starts with those three fighters, sides, lethality, scene tags and map, everyone where they stood,
  logging to the same file

#### Scenario: Not rewritten without a change

- **WHEN** a turn changes none of the settings
- **THEN** `fight.settings` is not rewritten

### Requirement: Objects on the ground

The system SHALL show the ground pool when the highlighted action picks something up (objects the actor can't lift
dimmed) and pass the highlighted entry itself so the engine takes it off the ground, and SHALL let the user add an
instance of a common object to the ground with `n`.

#### Scenario: Adding an object

- **WHEN** a baseball bat is added with `n`
- **THEN** it appears in the ground pool and the pool file is saved

### Requirement: AI-played fighters

The fight screen SHALL keep a per-fight set of AI-played (auto) fighters, by name. The user SHALL be able to toggle the
fighter whose turn it is with a key, set any fighter in the sides screen, and name fighters with `--auto NAME` (
repeatable) on the command line; a name that isn't in the fight SHALL be rejected on the command line.

#### Scenario: Marked on the command line

- **WHEN** the fight starts with `--auto Wolf`
- **THEN** Wolf is an auto fighter and the others are played by the user

#### Scenario: Unknown name refused

- **WHEN** `--auto Nobody` names no fighter in the fight
- **THEN** the program exits with an error naming the argument

#### Scenario: Toggled during the fight

- **WHEN** it is Luz's turn and the user presses the auto toggle key
- **THEN** Luz becomes an auto fighter, and pressing it again on a later turn of hers gives her back to the user

### Requirement: Auto turns play themselves

When an auto fighter's turn begins and auto-play isn't paused, the fight screen SHALL pick the AI's suggested move (the
same pick as the suggest key, including the object to pick up and the compel target) in a background worker so the
screen stays responsive, log the AI's explanation, and act it as a real turn after a short delay. A scheduled or
computing auto turn SHALL do nothing if, by the time it lands, the fight is over, auto-play is paused, the turn has
changed or the app is closing. While an AI pick is being computed Act and Dry run SHALL stay disabled.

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
(30) of auto turns with no user turn in between, a round being one pass through the turn order. The fight's own end
SHALL work as for user-played fights.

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
old delay. A delay of 0 SHALL play the next auto turn as soon as the screen can.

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
situation is the names, HP, range map, cells and condition names of the fighter and their neighbourhood, ignoring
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

The fight screen SHALL show the map with 2 characters per cell: features with their legend glyph, fighters as
2-letter labels colored by side, the actor highlighted, down and unconscious fighters dimmed, and a legend naming the
features and the sides' colors. Under 100 columns the pane SHALL start hidden; `m` SHALL show and focus it, and hide it again when it
has the focus.

#### Scenario: Fighters on the map

- **WHEN** Marco (side bar) stands at 2,3 and Dario (side street) at 5,3
- **THEN** the pane shows "Ma" and "Da" at those cells in two different colors

### Requirement: Choosing where to move

On each turn the destination SHALL start at the actor's cell. With the map focused, arrow keys and hjkl SHALL move a
cursor among the reachable cells (shaded), Enter SHALL set the destination and Esc reset it to the actor's cell; a
click on a reachable cell SHALL set it too. The action list SHALL be rebuilt for the destination, every action
judged as if the actor stood there. A dash or disengage action SHALL shade its own reach. Act and Dry run SHALL pass
the destination, and the away cell picked with `w` for a slipping-away action.

#### Scenario: Move then jab

- **WHEN** the user sets the destination next to the target, selects jab and presses Act
- **THEN** the actor's sheet is saved at the destination and the jab is logged

#### Scenario: Unreachable cell

- **WHEN** the cursor is moved toward a cell outside the reachable area
- **THEN** it stays on the last reachable cell

#### Scenario: Actions follow the destination

- **WHEN** the destination is 3 cells from every opponent
- **THEN** jab is listed as blocked with "wrong range"

### Requirement: Placing fighters

When a fighter isn't placed at the start, the screen SHALL open a placement screen where each unplaced fighter is put
on a free cell by cursor, `a` auto-places the rest (sides on opposite halves) and `u` undoes the last one.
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
