## MODIFIED Requirements

### Requirement: Auto turns play themselves

When an auto fighter's turn begins and auto-play isn't paused, the fight screen SHALL pick the AI's suggested move (the
same pick as the suggest key, including the object to pick up and the compel target) in a background worker so the
screen stays responsive (in a presenter host, the AI turn stream's pick for the turn when it matches, `ai-turn-stream`), log the AI's explanation, and act it as a real turn after a short delay. A scheduled or
computing auto turn SHALL do nothing if, by the time it lands, the fight is over, auto-play is paused, the turn has
changed or the app is closing. While the current turn's AI pick is missing Act and Dry run SHALL stay disabled (picks
computed ahead for later turns SHALL NOT disable them), and for an auto
fighter the panes SHALL show no selection (the selection is still the last turn's): the map shades no reach, the
action list highlights no action and the details say the AI is choosing; the pick shows, all of it, once it lands, and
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

#### Scenario: Work ahead leaves the controls alone

- **WHEN** the stream is computing picks for later turns and the current turn's pick has landed
- **THEN** Act and Dry run are enabled and `u` takes the last turn back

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
