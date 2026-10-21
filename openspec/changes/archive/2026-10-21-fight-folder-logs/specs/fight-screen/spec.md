## MODIFIED Requirements

### Requirement: Log, narrator lines and copying

The system SHALL append every log line to the fight folder's `log.txt` (`data/logs/<date>_<time>/log.txt`, or
`DIR/log.txt` with `--resume DIR`) unless `--no-log`, show the narrator line of every played or skipped turn in a
colour nothing else uses, copy the mouse selection with ctrl+c (which never quits; ctrl+q quits), and copy with `s`
the last played turn's narrator line plus those of the turns skipped after it. While the "with positions" toggle is
on, `s` SHALL copy the positions line (`R.positions_prose()` of the fighters in the fight, with the last played turn's
actor as the actor) first, then those narrator lines, one per line.

#### Scenario: The log is in the fight's folder

- **WHEN** a new fight starts at 2026-10-21 14:49:43 with logging on
- **THEN** its log is `data/logs/2026-10-21_144943/log.txt`, and no `data/logs/2026-10-21_144943.txt` is written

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

## ADDED Requirements

### Requirement: An old log moves into its fight's folder on resume

The system SHALL move an old fight's log, `DIR.txt` beside the folder, to `DIR/log.txt` when `--resume DIR` finds it
there and no `DIR/log.txt`, before appending to it. When both exist, it SHALL leave `DIR.txt` where it is,
append to `DIR/log.txt`, and say so once in the log.

#### Scenario: Resuming an old fight

- **WHEN** `fight --resume data/logs/2026-10-15_140442` runs, and only `data/logs/2026-10-15_140442.txt` exists
- **THEN** that file is now `data/logs/2026-10-15_140442/log.txt`, with its old lines first, and the resumed fight's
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
go on with that round's number. A round with nothing kept SHALL write nothing, not even its heading.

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
