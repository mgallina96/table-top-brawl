## MODIFIED Requirements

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

- **WHEN** Marco is down in the fight in `data/logs/a/` and a new fight with Marco is started
- **THEN** Marco is fresh in the new fight, and resuming `data/logs/a/` still finds him down

#### Scenario: A fight recorded before the move

- **WHEN** a fight whose settings list `.../Fights/fighters/zoie_ross.json` (no longer there) is resumed
- **THEN** it goes on with `data/fighters/zoie_ross.json`, with no "is gone" message

### Requirement: The keys screen

The fight screen SHALL open, on `?`, a keys screen listing every key of the fight screen in groups, in this order:
General (`?`, `ctrl+c`, `ctrl+q`, and `ctrl+p` for the command palette), Turn (`x`, `d`, `w`, `r`, `h`, `u` and
`ctrl+z`), Panes (`t`, `T`, `a`, `o`, `c`), AI (`i`, `A`, `p`, `.`, `+` and `=`, `-`), Map (`m`, `M`, `v`, `O`, `R`, `b`,
`B`, `Z`, then the keys of the focused map: arrows and `h j k l`, `H J K L` and shift+arrows, PgUp and PgDn, Enter, Esc,
`c`, `[` and `]`, `z`) and Fight (`f`, `g`, `e`, `n`, `s`, `P`, `K`), one row per description with every key bound to it.
Opened over a modal screen, it SHALL list that screen's keys first. Esc, `?` or `q` SHALL close it, and opening or
closing it SHALL change nothing in the fight (selection, destination, turn, auto-play timers).

#### Scenario: Every key listed

- **WHEN** the user presses `?` on the fight screen
- **THEN** the keys screen shows the groups General, Turn, Panes, AI, Map and Fight in that order, with `w` under
  Turn, `u ctrl+z` on one row under Turn, `+ =` on one row under AI and `shift+←` under Map

#### Scenario: Closing changes nothing

- **WHEN** jab and target B are selected, the destination is 4,4, and the user presses `?` and then Esc
- **THEN** jab, B and 4,4 are still selected and no turn was played

#### Scenario: Over the roster

- **WHEN** the roster screen is open and the user presses `?`
- **THEN** the keys screen lists the roster's keys (Esc close, `r` and `ctrl+r` toggle reset) before the General group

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

## ADDED Requirements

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
"Auto-play paused: undo: p resumes, . plays one turn"), cancel a scheduled auto turn and reset the count of auto turns in
a row; with nobody AI-played it SHALL change nothing about auto-play. It SHALL NOT change who is AI-played.

#### Scenario: The AI turn taken back

- **WHEN** Zoya Mitchell is AI-played, auto-play runs, her turn 12 is played, and the user presses `u`
- **THEN** Zoya Mitchell is up again in turn 12, auto-play is paused, no turn is played until `p` or `.` is pressed, and
  she is still AI-played

#### Scenario: No AI

- **WHEN** nobody is AI-played and the user presses `u`
- **THEN** the log has no "Auto-play paused" line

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
