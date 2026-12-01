## Why

An AI-played turn today costs its animation, then the AI's thinking, then the auto-play delay, one after the other:
the next pick starts only once the last turn's motion has ended (`after_turn()` → `begin_turn()` →
`AutoPlay.start_auto()` → `think()`), although the state it needs was known before that motion began. A pick takes
0.25 to 2.5 s in an ordinary fight and about 6 s in the 80-fighter one (`tests/bench_grid.py`'s targets), an
animation 0.3 to 1.5 s, the delay 0.8 s by default. In a fight the AI plays alone most of that time is waiting that
could overlap. The turns ahead are predictable: the rules are deterministic for a given dice state, the AI draws no
dice of the fight, and `suggest()` gives the same ranking for the same inputs.

## What Changes

- **The AI turn stream.** While auto-play runs, a background worker plays the fight ahead on a private copy (the
  state, the dice's generator, the AI's own generator, the repeat memory, the recent actions, the stall clock, the
  variety draw), turn after turn, up to `STREAM_AHEAD` (8) turns ahead, and keeps for each AI-played turn the
  ranking `suggest()` gave and the exact inputs it was given. Skipped turns (upkeep: bleeding, burning, waking up)
  and new rounds are played ahead too. It stops at the first turn of a user-played fighter, at the fight's end, and
  at anything the screen must do itself (a wave due, an objective met, a fighter who fled, the auto-round cap, a pick
  that would pause auto-play).
- **Taken only on an exact match.** When an AI-played turn begins, the screen builds the AI's inputs as today and
  takes the stream's ranking for that turn only if they are equal; it then plays the turn live exactly as now
  (resolve, save, animate), which is milliseconds. A mismatch (the user changed something, an undo, a prediction the
  stream got wrong) drops the stream and starts it again from the current turn, whose first entry is the pick the
  turn needs. A fight therefore plays and saves exactly the same with the stream as without it, for a given seed.
- **One way to think.** `AutoPlay.think()` becomes the stream started from the current turn: one worker, one user
  of the fight's lasting `PotentialCache`. The stream works ahead without blocking anything: Act, Dry run and undo
  are held only while the current turn's own pick is missing, as today.
- **Cancellable suggestions.** `ai.suggest()` takes a cancel flag, checked where it counts its work, so a dropped
  stream stops within a fraction of a second instead of running its pick to the end. Picks themselves don't change
  (the frozen AI snapshots stay as they are).
- **The delay overlaps the thinking.** The auto-play delay is counted from the turn's start, not from the pick's
  arrival: an auto turn plays once its pick is in and the delay has passed since its turn began. With the stream
  the pick is usually there at once, so an AI turn costs its animation and the delay; without it, a 1 s pick and a
  0.8 s delay play after about 1 s instead of 1.8 s.
- **The web only.** The stream runs where the fight is played through `FightPresenter` (the web, the presenter
  harness). The Textual fight screen keeps today's behaviour: it is frozen at the tag `tui-last` and leaves with
  `v3-cutover`; it gets no new behaviour from this change.

## Capabilities

### New Capabilities

- `ai-turn-stream`: the AI's picks computed ahead while turns animate and wait, kept per turn with their inputs,
  taken on an exact match, dropped and restarted otherwise, bounded and cancellable; the fight identical with it and
  without it.

### Modified Capabilities

- `fight-screen`: "Auto turns play themselves" (the pick comes from the stream in a presenter host; held controls only
  while the current turn's pick is missing), "Auto-play delay" (counted from the turn's start, overlapping the
  pick), "Undo and auto-play" (an undo drops the stream).

## Impact

- `src/fights/present/fight/auto.py` (`AutoPlay`: think, thought, start_auto, the delay's timer), a new
  `src/fights/present/fight/stream.py` (the stream: its private copy, its turn loop, its queue), `logic.py` (where
  the stream is dropped: undo, settings that feed the AI, joins and leaves, pause, the auto toggle), and the
  presenter host flag that turns it on (`FightPresenter`; `FightApp` leaves it off).
- `src/fights/engine/ai.py`: `suggest()`'s cancel flag (no change of decisions).
- `src/fights/engine/dice.py` / `logic.py`: an unseeded fight's dice on their own `random.Random` (today the
  `random` module), so their state can be copied.
- Tests: `tests/test_fight.py`'s autoplay tests and a new `tests/test_ai_stream.py` (harness, scripted clock and
  workers); `tests/select.py`'s rules for the new files.
- Docs: `docs/dev/ai.md` (the stream, its invariants), `docs/dev/presenters.md` (the stream's worker in a host),
  the manual's auto-play page for the delay's new meaning.
