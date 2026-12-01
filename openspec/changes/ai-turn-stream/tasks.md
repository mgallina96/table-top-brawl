## 1. Groundwork

- [ ] 1.1 `logic.py`'s `new_dice()`: an unseeded fight's dice on their own `random.Random()` instead of the `random`
      module (design 9); a seeded fight unchanged
- [ ] 1.2 `ai.py`: `suggest(..., cancel=None)` (a `threading.Event`) and `Cancelled`; checked where `_WORK` is counted
      and between the jobs of `_lookaheads()`; nothing else changes (the frozen AI snapshots pass untouched)
- [ ] 1.3 Test (Cancelled suggestion): `suggest()` with a set flag raises `Cancelled`; with a flag never set it equals
      the call without one
- [ ] 1.4 `auto.py`: the pick pipeline after `suggest()` (`rank_with_repeats()`, `vary_pick()`, `rank_recent()`,
      `pick_varied()`, the `varied` memory) as one function taking its state explicitly (design 3);
      `AutoPlay.take_pick()` calls it with the fight's state
- [ ] 1.5 `auto.py`: one helper builds `suggest()`'s arguments for the current turn (the `Inputs` value, compared with
      `==`); `think()` and `action_ai_suggest()` use it
- [ ] 1.6 `logic.py`: `ai_version`, bumped by every change of `sides`, `lethal`, `attitudes`, `goals`, `auto`,
      `variety`, the env and the map (design 4)

## 2. The stream

- [ ] 2.1 `src/fights/present/fight/stream.py`: `Head` (taken on the main thread), `Pick`, the stream object (its
      worker, generation, cancel event, the published picks) and `play_ahead()`: skips, a round's start, AI turns
      through `suggest()` + the shared pick pipeline + `Session.act()` on an in-memory session and the copied dice;
      the memory, recency and stall updates as `_finish_action()` and `after_turn()` make them; the stops of design 2;
      `STREAM_AHEAD = 8`
- [ ] 2.2 `AutoPlay`: `start_auto()` takes the stream's pick on a match (key, turn, actor, inputs), waits for it when
      it is being computed with equal inputs, else drops the stream and starts it from the current turn; `think()` is
      that restart when `fight.streams`; `thinking` only while the current turn's pick is missing (design 6)
- [ ] 2.3 Dropped on: undo, pause, the auto toggle, the sides screen, joins, leaves, edits, a new map, the fight's end,
      the screen closing (design 5); started again on resume and step
- [ ] 2.4 `action_ai_suggest()`: the stream's pick for the current turn when it matches, else `suggest()` with a
      throwaway `PotentialCache`
- [ ] 2.5 `FightPresenter` sets `streams = True`; `FightApp` leaves it False (design 8)
- [ ] 2.6 Measure act → `play` on the Battlefield in the web host with the stream on and off (a `.scratch/` script);
      record the result and the thread-or-process decision (open question 1) in `docs/dev/ai.md`

## 3. The delay from the turn's start

- [ ] 3.1 `AutoPlay`: `turn_began` noted when an auto turn begins; the timer set for
      `max(MIN_DELAY, delay - (now - turn_began))` when the pick lands (design 7); `ManualTimers` / the harness clock
      in tests
- [ ] 3.2 Tests: The pick counts toward the delay; A slow pick plays at once (the harness's clock, a stubbed
      `suggest()` that lands when the test says)

## 4. Tests per scenario (`tests/test_ai_stream.py`, the presenter harness)

- [ ] 4.1 The next pick is ready when its turn begins (count `suggest()` calls)
- [ ] 4.2 It stops at a user-played fighter
- [ ] 4.3 Bounded
- [ ] 4.4 A skipped turn played ahead
- [ ] 4.5 Not in the Textual screen (a `tui_fight` test, or a check that `FightApp`'s `streams` is False and `think()`
      runs as before)
- [ ] 4.6 Identical with and without (seeded, four AI fighters, 40 turns, `fight.commands` compared)
- [ ] 4.7 A change of setting drops it
- [ ] 4.8 A misprediction costs only time
- [ ] 4.9 Undo during an AI animation
- [ ] 4.10 Pause cancels the work
- [ ] 4.11 Work ahead leaves the controls alone (`fight-screen`)
- [ ] 4.12 The picks ahead are dropped (`fight-screen`, undo)
- [ ] 4.13 The existing autoplay tests (`tests/test_fight.py`'s `TestAutoplay`, the web fight's) pass; a stale-result
      test that relied on `think()`'s old worker is updated, not dropped
- [ ] 4.14 `tests/select.py`: `src/fights/present/fight/stream.py` and `tests/test_ai_stream.py` in RULES; the
      selection within the five-minute budget

## 5. Docs

- [ ] 5.1 `docs/dev/ai.md`: the stream (why picks and not turns, the exact-match rule, who owns `potentials`, the
      cancel points, the thread-or-process decision and its measurement); `docs/dev/presenters.md`: the stream's
      worker in a host
- [ ] 5.2 `docs/manual/ai.md`: the delay is counted from the turn's start (line "With motion on, the delay starts after
      the turn's animation" and the delay section); the AI works ahead while auto-play runs, in the browser.
      `uv run python docs/manual/generate.py`; no screenshot changes
- [ ] 5.3 ruff; `uv run python tests/select.py --run` green within the budget
