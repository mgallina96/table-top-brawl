# Narration

From events to words. Behaviour: the `narration-output` spec; the model is in [architecture.md](architecture.md).

## Events, the record, the words

- **The rules emit facts, never prose.** `resolve()`, `step()` and `upkeep()` return an `Outcome` (`events.py`): the
  header, `events` in the order they happened (frozen dataclasses, fighters by id), the two actors' bands, `names`
  (every id the outcome mentions) and `cleanup`. Rules emit into an `Events` list with `emit()`, which also carries
  two non-facts: `.result` (the action's result so far) and `.scratch` (the cells walked, where the move after the
  action began). Each fact is emitted where it happens (`knock_down()` emits `Dropped` then `Down`).
- **`narration.py` says the outcome and the rules never import it.** `TELL` maps each event type to a `Tell` (its flag,
  its summary notice, its beat words, the record keys it fills).
- **The summary's sections read a record derived from the events, not one template per event.** `_core(out)` derives
  the record (the header, the states, each event's `record` hook) and the sections (`_summary_head()`,
  `_condition_effects()`, `terrain_sentences()`, ...) read it unchanged through `said()`, a view that replaces every
  fighter id by its name. This kept the words identical to V1 by construction. Only the notices and the beat's flag
  part read events directly. Nothing parses a string anywhere.
- `record(out, grid)` is the JSON the command line prints: every key it always printed, plus `flags`, `summary`,
  `beat`, `events` and `names`. Nothing inside the program reads it but the command line and the tests; the readers
  (the AI, the screens) read events. Most tests assert on `conftest.rec(out)`.
- The AI's playouts, ratings and `balance.simulate()` never pay for prose.

## The no-digits invariant

`summary()` has no digits and never says "turn" (it is for a narrator who knows nothing of the engine): bleeding says
"keeps bleeding", a hold "is hurt by the hold" (`TICK_WORDS` has one row per damage cause). A plain notice whose text still has a digit once the actor's and
defender's names are out says nothing (`_plain()`), so a third fighter named "C0" isn't told. The simulation asserts
the rule with `narrator_text()` on every turn (the warehouse too), `tests/test_events.py` on every `Tell`. A new
notice is worded without a number. The words are the contract: `tests/test_narration_golden.py` pins the summary,
beat, flags and narration line of seeded fights on four maps and the CLI's JSON, and is never updated by a change
that doesn't mean to change the words.

## Adding an event type

1. A frozen `Event` subclass in `events.py` (fighter fields typed `FighterId`; `to_json()` writes `{"type": ...}`).
2. Emit it where the fact happens.
3. Its `Tell` in `narration.py`: flag, notice (omit what another sentence already says: `PassedOut` has none when the
   action gave `unconscious`), beat words, record keys.
4. Where no sentence says it today, the notice or a section sentence; update the manual's `event-types` block with
   `docs/manual/generate.py` (it refuses an event with no description or a field with no help).

`tests/test_events.py` fails for a type without a `Tell`, whose JSON doesn't round-trip, or whose notice has a digit.
A fact nobody reports yet gets its event from the change that needs it.

## Spills (acid-splash)

- `SpillLaid` has no sentence of its own: the area's line gains ", and the floor hisses with it" through the record's
  `area.spill`. `SpillDried` has a notice and a beat ("the acid fizzles away").
- A spill's check is a `TerrainEffect` with `when` "start" (and `during` "start"): its sentence is said first in the
  summary (`terrain_sentences(e, say, "start")`), before the turn's action, since it happened first.

## Pitfalls

- The summary is built before `cleanup()` buries the dead, so the range would still say clinch: `still_matters()` and
  `DOWN_KEEPS` decide what isn't said.
- Cells for the map's animation (`Moved.path`, `Pushed.frm`, `Flew.cells`, ...) are read by neither `summary()` nor
  `beat()`; `tests/test_motion.py` checks both are the same without them.
- Every d10 total carries the terms that made it (`RollTotal`, built by `R.Roll`): if you add a modifier, add its
  label, and `check_parts()` in `tests/invariants.py` checks the parts sum to the total.
- `narration_line()` is what `narration.txt` keeps: built from the outcome, a `wait` or "does nothing" skip keeps only
  its move, terrain and notices.

## The narrator in prose (llm-narration)

`l` on the fight screen asks a language model for a passage about the turns since its last one. The pieces:
`llm.py` (the client: one request, every failure a reason, the SDK imported at the first call so the engine loads
without it), `narrator.py` (the window, the request, the checks, the providers) `present/fight/narrate.py` (the
key's flow), `narratepanel.py` (what `L` asks), `askpanel.py` (a question on an autopsy), `keypanel.py` (the prompt for an API key when there is none: a `no_key`
`Answer` opens it, `llm.store_key()` saves the key and the request is sent again) and `narrationpane.py` (the panel the passages are read in, `V`). Behaviour: the `llm-narration` spec.

- **The model only ever sees facts the engine already says.** Each turn of the window is re-derived from its log
  entry (`session.entry_outcome()`, shared with the replay viewer): its `summary()` and its events with names for
  ids. Nothing is stored per turn for the narrator; the rules the model follows are `narrator.SYSTEM` (the same for
  every setting, so it is cached), the voice is the setting's `narrator.md` (`settings.narrator_style()`).
- **A line is a `tell` entry, bookkeeping like `say`** (`session.BOOKKEEPING`): replay applies it as a no-op, so a
  resume, a fork and the replay viewer show the recorded text and never call the model. Its `through` is the
  number of the last entry its window covers; the next window starts after it, since the line itself is appended
  later than the turns it tells (play goes on while the model writes).
- **A line about one turn (`L`) is a side note**: its `tell` has `first`, so `narrator.untold()` skips that turn and
  leaves the window where it was. `Undone.tail` is for it: it may be written after the narrator line of a turn that is
  taken back, so the undo takes both off narration.txt and writes it again.
- **Nothing written is lost.** A passage rewritten (`Session.retell()`) or taken back (`Session.undo_turn()`) becomes a
  `shelved` entry, bookkeeping that every undo leaves in the log; only `narrator.passages()` reads it. It carries its
  turns' numbers because the turns themselves may be gone. Since an undo writes entries again after the rewind,
  `Undone.seq`, not the session's count, says which strip lines to drop.
- **The passages aren't in the log**: the panel draws `narrator.passages()` at every view, so a resume or an undo has
  nothing to keep in step. The panel's columns go out as the panes' `beside`, which the page takes off the window before it lays
  the fight out; with no room for both it covers the fight only while it has the focus (`covered()`).
- **Hidden is a key of the entry** (`Session.hide()`, read by `is_hidden()`): a `tell` is in sight and a `shelved` one is not, unless
  its `hidden` says otherwise. It moves no window (a hidden `tell` still covers its turns), but `narrator.remembered()`,
  what the request and `deeds()` read, skips the hidden ones and takes in a restored rewritten one, by its `through`.
  One taken back is never remembered: its turns didn't happen. The entry is changed in place, since a retry on its way
  checks that its line is the same object.
- **An autopsy is found by a mark.** The request gives the line `[close look: NAME]` to write before it (the model is
  never told "autopsy": it then writes as a coroner, hours later); `split_autopsies()` takes it out and keeps each autopsy by fighter id in the `tell`. With no mark (or an older log) the last paragraphs are
  taken, unless that would be a whole passage that was asked for more.
- **A question on an autopsy** (`askpanel.py`, `narrator.question_request()`) is a `Request` whose `question` replaces the
  whole message, with the autopsy worked out again as of the passage's `through`, not as of now. The answer goes in the
  entry's `questions` (`Session.add_answer()`, in place as `hide()`), and `told_text()` gives it back with the passage.
  It is found again by its text when it comes: an undo may have logged the passage again meanwhile.
- **Where a blow is aimed** (`Command.spot`, an action's `hit_spot`) reaches the narrator through `N.summary()` alone, so
  the turns told and an autopsy's list of wounds both have it, re-derived from the log. The rules never read it but to
  refuse it (`R.spot_problem()`): the words go into the summary, which has no digits and never says "turn".
- **The model** is `llm.model_name()`, looked up at every request: the environment's, else `narrator_model` of
  `data/settings.json`, else `DEFAULT_MODEL`. `L` overrides it on the fight's provider alone.
- **What the player picked is in the `tell` entry** (`narrator.Choices.record()`, read back by `choices_of()`): a retry asks
  for the same, and `deeds()` finds every aftermath told on a body, however many passages ago. An aftermath changes no
  state. A passage about no turn has `still` and, like one with `first`, leaves the window where it was; its `through` can
  be an `edited` entry, so a body set up with `E` has one before any turn is played.
- **An autopsy looks past the window**: `NR.autopsies()` re-derives every turn since the last edit by hand, not only the
  ones narrated, so a wound told three passages ago is on the body. That is a replay of the whole log, done only when
  `L` asks for one.
- **The overkill isn't a `Finisher` field** (`narrator.Ruin`): `Choices.record()` writes the finishers into the `tell`
  field by field, so one more would be in the log and an older entry would lack it. `replayed()` works it out with every
  request, from the state before each entry, with the marks' own arithmetic (`marks.overkills()` and the lumps share one
  tally), so the prose and the floor can't disagree. The words are in `BANDS`; the model never gets the share.
- **A `kill` step's death is a `Whole`, not a `Ruin`**: found by its `Damaged` of cause `EV.KILL` (`narrator.slain()`), it
  gives the model the action's description as all the blow does. No finisher is rolled for it; a picked one replaces it.
- **How a death is told is dealt, not asked for** (`deaths.py`): a prompt that lists what a dying body does gets the
  whole list back every time, from every model, and "be creative" gets the model's one favourite answer. So
  `narrator.SYSTEM` and `narrator.md` hold principles, no stock reactions and no sample that shows one, and `deaths.deal()`
  draws a `Treatment`, always about the victim. Before adding an example of a reaction to either, expect to read it in
  every death. What was dealt is in the `tell` entry (`deaths`) and `deaths.recent()` reads it from the saves' logs: the
  keys alone, since old prose in the request is copied.
- **Common finishers aren't in the `Library`** (`R.common_finishers()`): no rule reads them and they are read on every
  press, so a text is tuned with the fight open (`l` again is a retry). Their tag keys are an action's
  `self_tags*` ones, matched by the same `tags_problem()`.
- **An edit by hand cuts the story** (`E`, `Session.arrange()`): its `status` entries are followed by an `edited` one,
  a no-op like `tell`, and `narrator.edited_at()` drops the turns and the passages from before it. Without the cut the
  model is told of a death and then of the dead one standing, and tries to reconcile them. A passage whose `through` is
  before the edit is still retried with its own window, whenever it arrived.
- **Undo** keeps a `tell` whose `through` is still in the log: the screen records it after the next turn's `begin`
  entry, so a plain rewind to that entry would take back the line of a turn that stays (`Session.undo_turn()` writes
  it again). A reply that arrives after its turns were undone is dropped: the presenter keeps the entry object its
  window ended at and checks it is still at `through`.
- **The checks refuse, they don't fix** (`narrator.check()`): empty only (the game's numbers and turns are kept out by the prompt, not refused: "she turns around" and a
  height in centimetres are prose; a slip is for a retry) (no length limit: the request's `MAX_TOKENS` bounds a reply, and one cut off there is dropped). A
  refusal or a reply cut off at the token limit is `unfit` too; the notice is the same, the reason goes to the
  program's log.
- **Tests never reach the network**: conftest's `_no_real_narrator` fails a test that makes `default_provider()` or
  `llm.sdk_client()`; the fight harness gives every fight a `ScriptedProvider` (a test sets its answers, reads its
  `requests`); the Anthropic provider is tested over a stub SDK client (`llm.Client(make=...)`). A test that holds
  a reply back takes the `narrate` worker off the harness's queue and puts it back later.
- The SDK's HTTP layer is `httpx2`, not `httpx`: a test building an SDK error builds its request and response with it.
