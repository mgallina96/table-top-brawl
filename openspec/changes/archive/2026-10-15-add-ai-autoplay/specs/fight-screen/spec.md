## ADDED Requirements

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
same pick as the suggest key, including the object to pick up and the compel target), log the AI's explanation, and act
it as a real turn after a short delay. A scheduled auto turn SHALL do nothing if, by then, the fight is over, auto-play
is paused, the turn has changed or the app is closing.

#### Scenario: The auto fighter answers

- **WHEN** A (user-played) acts and B (auto) is next
- **THEN** B's turn is played without input, its sheet is saved and the log shows the AI's reason before the outcome

#### Scenario: Stale timer

- **WHEN** an auto turn is scheduled and the user pauses auto-play before it fires
- **THEN** no action is played when the timer fires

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
all allies; when the suggested move is blocked or there is no legal move; and after a fixed cap of consecutive auto
turns with no user turn in between. The fight's own end SHALL work as for user-played fights.

#### Scenario: Fight to the end

- **WHEN** two enemy auto fighters fight
- **THEN** the fight reaches its end (someone down, dead or out cold) within the cap of auto turns

#### Scenario: Only allies left

- **WHEN** the only fighters left able to act are auto fighters on the same side
- **THEN** auto-play pauses and the log says there is nobody left to fight

#### Scenario: Nothing but waiting

- **WHEN** the auto fighters' best moves are only waiting
- **THEN** auto-play pauses at the cap instead of running forever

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
