## Context

The fight screen's logic (`FightLogic`, `src/fights/present/fight/logic.py`) runs one turn at a time. A real turn is
resolved and saved at once (`do_action()` → `Session.act()`), then animated; only when the motion ends does
`after_turn()` call `next_turn()` / `begin_turn()`, which plays the skipped turns (`_skip_turns()`: upkeep, the
scenario tick), starts a round when due (`start_round()`: waves, objectives) and calls `AutoPlay.start_auto()`. That
starts `think()`: `AI.suggest()` in a worker thread on copies of the scene; `thought()` lands the ranking on the main
thread, `take_pick()` puts it through the repeat penalty, the variety draw (`pick_varied()` on `fight.ai_rng`) and
the recency, `select_pick()` shows it, and a timer of `fight.delay` seconds then plays it (`auto_fire()` →
`play_auto()`).

What a pick depends on: the scene (fighters, ground, grapples, through `R.copy_fighters()`), `env`, `sides`,
`lethal`, `grid`, `order`, `stall.quiet`, the repeat penalty (`memory.penalty(actor, fingerprint)`), `attitudes`,
`goals`; then, on the main thread, `ai_rng`, `recent`, `varied`, `variety`. The dice of the fight
(`fight.dice`, a `D.Dice` on `random.Random(seed)`, or on the `random` module when unseeded) are drawn only by the
rules (acts, upkeep, initiative); the AI never draws them (`docs/dev/ai.md`). `suggest()` is deterministic for its
inputs, and the playout pool (`playpool`) doesn't change that.

`v3-cutover` will delete Textual. The user has declared the Textual fight screen frozen (tag `tui-last`); only the
web counts from here.

## Goals / Non-Goals

**Goals:**

- In a fight the AI plays alone, the next turns' picks are computed while the current turn animates and waits.
- The fight is identical with the stream and without it, for a given seed: the same `fight.commands`, rolls,
  narration and log.
- Nothing the user does is slowed or blocked by work done ahead: pause, taking a fighter, undo, edits.
- The auto-play delay overlaps the thinking.

**Non-Goals:**

- Committing or saving turns ahead of the screen. Turns are still resolved and saved one by one when they play.
- Streaming past what the screen must do itself (waves, objectives, joins, fleeing, the end).
- The Textual fight screen.
- Changing any AI decision (no refreeze of `tests/test_frozen_ai.py`).
- A faster `suggest()`.

## Decisions

### 1. Stream the picks, not the turns

The user's first idea was to queue whole precomputed turns for the screen to confirm and save. The stream keeps only
the AI's ranking per turn, with the inputs it was computed from. The screen goes on resolving each turn live.

- Why: the expensive part is `suggest()` (0.25 to 6 s); `resolve()`, upkeep and the save take milliseconds. Turns
  committed from a queue would need the screen's whole turn loop (skips, rounds, scenario ticks, narration, logs,
  notifications, settings saves) to run in two places and agree. Keying the picks on their inputs means the stream
  can only cost speed if it gets something wrong: a wrong guess is a cache miss.
- The same dice give the same rolls because the stream plays on a copy of the dice's generator, taken at the same
  point and drawn in the same order. The screen's own draws are untouched, so the fight doesn't depend on whether
  the stream ran.
- Alternative: commit precomputed entries (`Session._apply()` with the recorded rolls). Rejected for the reasons
  above. It stays possible later if resolving live ever shows up as a cost.

### 2. What the stream holds and how it plays ahead

`src/fights/present/fight/stream.py` (no Textual, no `fights.ui`, no `fights.web`: `tests/test_layout.py`'s rule
for `present/`):

- `Head`: what the stream starts from, taken on the main thread when it starts. It holds:
  - the `FightState` (a value, no copy needed);
  - a copy of the dice's generator state (`random.Random.getstate()`), `ai_rng`'s state, `memory`, `recent`,
    `stall`, `varied`, `turn`, `turn_no`, `round`, `round_due` and `order`;
  - the AI's inputs (`env`, `sides`, `lethal`, `attitudes`, `goals`, `auto`, `variety`, `grid`, the objectives and
    waves);
  - the stream's key: `(session.seq, fight.ai_version)`.
- `Pick`: one turn's entry. It holds the turn number, the actor's id, the `inputs` it was computed from (an
  `Inputs` value: the scene as `suggest()` was given it, and every other argument above, compared with `==`) and
  the `ranked` list `suggest()` returned.
- The loop (`play_ahead()`) runs in the worker. It uses an in-memory `Session(state, None)` and the dice copy, and
  plays turns as the screen would:
  - skips for those who can't act (`R.upkeep()` through the session);
  - a round's start when due;
  - for an AI-played actor, `suggest()`, then the same pick pipeline as the screen (decision 3), then
    `Session.act()`;
  - the memory, recency and stall updates the screen makes in `_finish_action()` and `after_turn()`.
  
  It publishes each `Pick` as soon as its `suggest()` returns, before playing the turn on, so the screen can take it
  while the stream works on the next.
- It stops at:
  - `STREAM_AHEAD` (8) picks ahead of the screen's turn;
  - a user-played actor;
  - the fight's end (`too_few()`, `nobody_left_to_act()`);
  - a wave due or an objective met (`OB.due_waves()`, `OB.check_outcome()`: pure, so it can ask);
  - a fighter who fled (`Fled`);
  - the auto-round cap (`AUTO_ROUNDS`);
  - a pick that would pause auto-play (no legal move, blocked, an error);
  - a fixture passing its turn.
  
  The screen then does that part itself and the stream starts again from the next AI turn.
- `STREAM_AHEAD` bounds the work wasted when the user takes over, and the memory held. Eight turns cover a 4-on-4
  round.

### 3. One pick pipeline, two callers

`take_pick()`'s steps after `suggest()` (`rank_with_repeats()`, `vary_pick()`, `rank_recent()`, `pick_varied()` and
the `varied` memory) move into a function that takes its state explicitly (`memory`, `recent`, `varied`, `ai_rng`,
`variety`, the turn) and returns the pick and the new `varied`. `AutoPlay.take_pick()` calls it with the fight's own
state. The stream calls it with its copies. The two can't drift, and a prediction can go wrong only through an input
the stream didn't model, which the match check catches.

### 4. Taken on an exact match

`AutoPlay.start_auto()` builds the current turn's `Inputs` exactly as `think()` builds `suggest()`'s arguments today
(one helper for both). Then:

- If the stream's key equals the fight's and it has a `Pick` for this turn number and actor with equal inputs, its
  ranking goes to `thought()` as if a worker had just returned it.
- If the stream is still computing this turn's pick with equal inputs, the screen waits for it, as it waits for a
  worker today.
- Otherwise the stream is dropped and started from the current turn: its first `Pick` is this turn's.

`think()` is that restart. There's one worker and one user of `fight.potentials`.

- The key: `session.seq` moves with every logged entry, so anything that changes the state (an act, an edit, a join,
  a leave, an undo, a scenario tick) stales the stream. `fight.ai_version` is a counter bumped by every change of an
  AI input kept beside the state: `sides`, `lethal`, `attitudes`, `goals`, `auto`, `variety`, the env, the map. The
  inputs check alone would be enough for correctness. The key makes "drop it all" cheap and immediate instead of a
  deep comparison per turn.
- Equality of `Inputs` is exact (`==` on the copied scene and the arguments). It costs a scene comparison per turn,
  far below a `suggest()`.

### 5. Dropping and cancelling

`AI.suggest(..., cancel=None)` takes a `threading.Event`. It is checked, and `Cancelled` raised, where `_WORK` is
counted (the heuristic phase) and between the lookahead jobs in `_lookaheads()` (nothing reads `_WORK` once
`play_out()` starts, `docs/dev/ai.md`). Nothing else in `suggest()` changes, so the decisions don't either. A dropped
stream sets its event and the screen forgets it at once (a generation number, as `thought()` ignores stale results
today). The thread ends within one counting step or one lookahead. A batch already handed to the pool finishes there
and is ignored.

The stream is dropped on:

- an undo;
- pause (`p`);
- a fighter's auto toggle;
- the sides screen;
- joins, leaves and edits;
- a new map;
- the end of the fight;
- the screen closing.

Auto-play resuming or stepping starts it again from the current turn.

### 6. Held controls only for the current turn

Today `thinking` disables Act and Dry run and refuses undo and `i`. It now means "the current turn's pick is
missing". Work ahead sets nothing: undo during an AI turn's animation works as before, and drops the stream. `i` (the
suggest key) takes the stream's `Pick` for the current turn when it matches. Otherwise it runs `suggest()` as today,
but with its own throwaway `PotentialCache`, because the stream's thread owns `fight.potentials`.

### 7. The delay counted from the turn's start

`start_auto()` notes the clock when the turn begins (`fight.turn_began`). When the pick lands, the timer is set for
`max(MIN_DELAY, delay - (now - turn_began))`: a pick slower than the delay plays as soon as it lands. A delay change
still applies from the next turn scheduled. The pick stays on screen for the delay's remainder. With the stream it is
usually there at once, so it shows for the whole delay as now.

### 8. On in presenter hosts only

`FightLogic.streams` (False by default) is set True by `FightPresenter`, so the web and the presenter harness get the
stream; `FightApp` (Textual) keeps today's `think()`. The delay change (decision 7) applies to both: it is one line
and harmless in Textual.

### 9. The dice's generator copyable

An unseeded fight's dice are `D.Dice(random.Random())` instead of `D.Dice(None)` (the `random` module), so the
stream can copy their state. Seeded fights are unchanged, and so is the log format.

## Risks / Trade-offs

- [The worker competes with the server for the GIL] Most of `suggest()` is pure Python, and the web host draws a
  motion's frames on the server (`motion_frames()`) before sending them, so a turn's frames could take longer to
  start. → The browser plays the frames itself once sent, so the motion stays smooth. Measure the time from act to
  `play` with the stream on and off on the Battlefield. If it grows noticeably, give the stream's thread a pause
  between turns, or move it to a spawned process (open question 1).
- [Wasted work] When the user takes over, up to `STREAM_AHEAD` picks are thrown away, and the CPU runs hot while
  auto-play runs. → The bound, the cancel flag, and a stream that runs only while auto-play is on and unpaused.
- [A divergence the inputs don't capture] If something outside `Inputs` influences `suggest()` (a module global, a
  cache that changes results), the stream could hand over a ranking a live call wouldn't give. → `suggest()` is
  documented deterministic for its arguments, and the caches are keyed by content. The main test plays the same
  seeded fight with the stream on and off and compares `fight.commands` byte for byte.
- [Mispredictions] A bleeding fighter's upkeep, a death mid-round or a wave make a prediction wrong if the stream
  models them differently. → A miss costs only the pick's time. Tests cover the common ones (upkeep, a death, a new
  round) as hits.
- [Concurrency on shared objects] The stream reads the fight's definitions (`state.defs`, the library, the grid)
  while the main thread works. → These are read-only by the architecture's rule. Mutable things (`memory`, `recent`,
  `stall`, `potentials`) are copied or owned by the stream. `docs/dev/ai.md` records the rule.

## Migration Plan

None. No file format changes. A resumed fight starts the stream from where it is. Rollback is `streams = False`.

## Open Questions

1. Thread or process? The design starts with a thread, as `think()` uses today. If the measurement in the risks shows
   the server slowed, a long-lived spawned process (holding its own `PotentialCache`, fed a `Head`, returning `Pick`s
   through a queue) is the fallback; the `Head`/`Pick` split is chosen so it can move without changing the screen's
   side. The implementer decides from the measurement and records it in `docs/dev/ai.md`.
2. Should `STREAM_AHEAD` grow with the number of AI fighters (a round's worth)? 8 for now, a constant to tune.

## What changed in practice

- **The key is a generation, not `session.seq`.** The screen logs bookkeeping of its own every turn (`turn` entries,
  `say` lines, cleanups), so a key of `(session.seq, ai_version)` taken when the stream starts would stale it after
  its first pick. `Stream` keeps a generation instead (bumped by every start and drop; a post or an end of an older
  one is ignored) and the version of `ai_version` it started from; the drops of decision 5 are explicit
  (`AutoPlay.drop_stream()`, `FightLogic.ai_changed()`). Correctness rests on `Inputs` alone, as decision 4 says:
  the scene is the state compared field by field (`same_scene()`: fighters in join order, ground, grapples, traps,
  sides, tags, marks; the definitions by identity), without `turns` and `scenario`, which the AI doesn't read.
- **`Head` is `Ahead`.** The stream's copy is one object (`Ahead`) taken on the main thread (`Ahead.of()`), with the
  methods of the screen's turn flow it mirrors. It writes the turn bookkeeping too (`Ahead.sync()`, as
  `Undo.sync_turns()`): a ground mark is stamped with the state's turn number and round, so without the `turn` entries
  every turn after the first blood mark was a misprediction (seen in the identity test: 7 restarts in 40 turns, none
  after).
- **Bounded by a tail, not by waiting.** A worker that blocked until the screen caught up would hang the presenter
  harness, which runs a worker to its end in one `run_workers()`. A stream computes its pick for the turn now and up
  to `STREAM_AHEAD` more, then ends with its `Tail` (the `Ahead` it stopped at); each time the screen takes a pick it
  starts a continuation from the tail for what is missing to `STREAM_AHEAD` beyond the turn now (`Stream.top_up()`).
- **Waiting for a pick being computed** needs to know which one: the stream posts a `Computing` (turn, actor, inputs)
  before each suggest(), and `Stream.verdict()` answers TAKE, WAIT or RESTART from the picks, the one in progress
  and the latest turn posted. A stream started from the turn waiting for it always posts that turn's pick first (with
  the screen's own inputs), so a wait always ends.
- **The worker** is the context's progress worker `stream` (`FightLogic.in_stream()`, `STREAM_WORKER`), not `ai`:
  `FightPresenter` keeps its sinks across streams instead of popping them per job. `Stream.lock` (an RLock) keeps a
  dropped worker and its successor off `potentials` together; reentrant because a host without a running loop runs a
  worker inline, from inside a post.
- **What the stream won't guess.** Where the screen's panes choose for the pick (a loot's content, a container, a pack
  item or a compel target the pick doesn't name) the stream stops (`Ahead.command_of()` returns None). A fight on
  scripted dice (`D.Scripted`, the tests') can't be copied: `think()` uses the old worker there.
- **The delay's timer starts with the turn.** The contexts have no clock, so `turn_began` arithmetic became a timer:
  `start_auto()` starts the delay's timer when the turn begins; if it runs out before the pick (`delay_over`), the pick
  plays after `MIN_DELAY` when it lands, else the timer plays it. This is the presenter hosts' only (`streams`): the
  Textual app is frozen (`tui-last`) and its tests time the delay from the pick, so it keeps the old delay. Two
  harness tests that waited for `auto_timer` as "the pick is in" wait for `auto_best` now, and the web fight's test
  of a result after a pause names the worker `stream`.
- **`FightApp` is a `PresenterApp` over a `FightPresenter`**, so "FightApp leaves it False" is `FightApp.streams`
  (False) set on the presenter it adopts.
- **The pick pipeline** is `pick_order()` (the repeat penalty, then `varied_order()`: recency and the varied draw);
  `AutoPlay.rank_with_repeats()` and `vary_pick()` stay as the tests' entry points to its halves. `move_key()` and the
  auto-play stop rule (`stop_reason()`) moved to module functions the stream shares.
- **Thread or process** (open question 1): a thread. Act to `play` on the Battlefield in a web Session: median 954 ms
  without the stream, 1035 ms with it (+8%; the worst, 1574 ms, on the first act while the stream computed its first
  eight picks); numbers and the script in `docs/dev/ai.md`.
- **Tests and the budget.** In the harness a stream computes all its picks at once, which made an all-AI tournament
  test three times slower (17 s to 49 s); conftest sets `STREAM_AHEAD` to 1 for every test but
  `tests/test_ai_stream.py`, which sets 8 back. Its identity test plays out with a cheaper `AI.FIGHT` (2 runs of the
  2 best) to stay near 10 s, and checks that no turn after the first had to restart the stream.
- `STREAM_AHEAD` stays 8 (open question 2): nothing measured asked for more.
