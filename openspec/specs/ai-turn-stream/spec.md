# ai-turn-stream Specification

## Purpose
TBD - created by archiving change ai-turn-stream. Update Purpose after archive.
## Requirements
### Requirement: The AI's picks are computed ahead

In a fight played through a presenter host (`FightPresenter`: the web, the presenter harness), the fight screen SHALL,
while auto-play runs and is not paused, compute the AI's ranking (`ai.suggest()`) for the AI-played turns ahead of
the current one in a background worker, playing the fight on a private copy (its state, the dice's generator, the AI's
generator, the repeat memory, the recent actions, the stall clock and the variety draw), and keep, for each such turn,
the ranking and the exact inputs it was computed from. It SHALL play skipped turns (upkeep) and the start of a round
ahead as the screen would. It SHALL keep at most `STREAM_AHEAD` (8) picks beyond the screen's current turn (counted
as the screen moves on: a screen close behind never stops it), and SHALL stop at
the first turn of a user-played fighter, at the fight's end, at a wave due, at an objective met, at a fighter who
fled, at the auto-round cap, at a fixture passing its turn and at a pick that would pause auto-play. Nothing SHALL be
saved or logged by the work done ahead. The Textual fight screen SHALL NOT compute ahead.

#### Scenario: The next pick is ready when its turn begins

- **WHEN** Wolf 1 and Wolf 2, enemies, are both AI-played in the presenter harness and Wolf 1's turn is being
  animated
- **THEN** the stream holds Wolf 2's pick for the next turn, and when that turn begins no new `suggest()` is called
  for it

#### Scenario: It stops at a user-played fighter

- **WHEN** the turn order is Wolf 1 (AI), Wolf 2 (AI), Luz (user), Wolf 3 (AI) and Wolf 1's turn begins
- **THEN** the stream holds picks for Wolf 1 and Wolf 2 only

#### Scenario: Bounded

- **WHEN** ten AI-played fighters fight and auto-play runs
- **THEN** the stream never holds more than `STREAM_AHEAD` picks beyond the current turn

#### Scenario: A screen close behind never stops it

- **WHEN** with `STREAM_AHEAD` at 2, three AI-played wolves fight and the screen plays each turn while the stream
  computes the next pick
- **THEN** one stream computes all eight picks, and auto-play doesn't pause

#### Scenario: A skipped turn played ahead

- **WHEN** Wolf 2 is out cold between two AI-played turns of Wolf 1 and Wolf 3
- **THEN** Wolf 3's turn takes the stream's pick (its upkeep was played ahead as the screen plays it)

#### Scenario: Not in the Textual screen

- **WHEN** two AI-played fighters fight in `FightApp`
- **THEN** each pick is computed when its turn begins, as before

### Requirement: A pick is taken only on an exact match

When an AI-played turn begins, the fight screen SHALL build the AI's inputs for it as it would to compute the pick
itself, and SHALL take the stream's ranking for that turn only when the stream started from the fight as it is now
(the session's last entry and the AI settings kept beside the state unchanged) and the turn number, the actor and the
inputs are all equal; it SHALL then put that ranking through the same pick, explanation and checks as a ranking it
computed. Otherwise it SHALL drop the stream and start it again from the current turn, whose first pick is the one
the turn needs. A turn waiting for the stream when the stream ends without its pick SHALL start it again from that
turn, unless the stream had started from that very turn: only then SHALL auto-play pause (the stream broke, its error
named when it has one). A fight SHALL be the same with the stream as without it: for a given seed, the same
`fight.commands` (commands and rolls) and the same log lines.

#### Scenario: A stop ahead while the next turn waits restarts it

- **WHEN** the stream, started from Wolf 1's turn, stops after Wolf 1's pick (as at a loot or a wave) just as Wolf
  2's turn has begun waiting for it
- **THEN** auto-play doesn't pause: the stream starts again from Wolf 2's turn and Wolf 2 plays

#### Scenario: A stream broken on its own turn pauses

- **WHEN** the stream started from Wolf 1's turn ends without Wolf 1's pick
- **THEN** auto-play pauses, saying the stream stopped before Wolf 1's pick

#### Scenario: Identical with and without

- **WHEN** a seeded fight of four AI-played fighters is played for 40 turns in the presenter harness, once with the
  stream and once without
- **THEN** the two fights' `fight.commands` files are equal

#### Scenario: A change of setting drops it

- **WHEN** the stream holds Wolf 2's next pick and the user sets Wolf 2's lethality to lethal before that turn begins
- **THEN** the stream's pick isn't taken, and Wolf 2's turn plays the pick computed with lethal

#### Scenario: A misprediction costs only time

- **WHEN** the stream's prediction of the fight differs from what was played (the test edits Wolf 2's HP on the
  state after the stream has played ahead)
- **THEN** the next AI turn's pick is computed again from the real fight, and the fight goes on as it would have
  without the stream

### Requirement: Work ahead blocks nothing and stops when dropped

Work done ahead SHALL NOT disable Act or Dry run, refuse undo or the suggest key, or delay any key. Only a missing pick
for the current turn SHALL hold them, as before. Pausing auto-play, an undo, a change of who is AI-played, the sides
screen, a join, a leave, an edit of a fighter, a new map, the fight's end and the screen closing SHALL drop the stream.
A dropped stream's work SHALL be cancelled (`ai.suggest()` takes a cancel flag) and any result it still delivers
ignored. Resuming or stepping auto-play SHALL start it again from the current turn. The suggest key SHALL use the
stream's pick for the current turn when it matches.

#### Scenario: Undo during an AI animation

- **WHEN** the stream has played ahead and the user presses `u` while an AI turn is being animated
- **THEN** the turn is taken back at once, the stream is dropped and its worker's result, when it arrives, changes
  nothing

#### Scenario: Pause cancels the work

- **WHEN** the stream is computing a pick and the user pauses auto-play
- **THEN** the cancel flag of that computation is set and no pick it returns is used

#### Scenario: Cancelled suggestion

- **WHEN** `ai.suggest()` is called with a cancel flag that is already set
- **THEN** it raises `Cancelled` without returning a ranking

