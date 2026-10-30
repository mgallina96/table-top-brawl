## Context

What #3 left (`src/fights/engine/session.py`, `state.py`):

- `Session` keeps `entries` (the log), `history` (the state before each entry, in memory only), `seq`; `undo()` drops
  the last entry (the state from `history`, else `_replayed(session, entries)` from the log's `opening`). The CLI's
  `fights-resolve undo` uses it. `R.STATE_VERSION` is 3.
- `FightState` has `fighters`, `present`, `ground`, `traps`, `sides`, `env`. Nothing about whose turn it is.

What the fight screen keeps outside the state (`src/fights/fight.py`, `src/fights/ui/fight/*.py`):

| Where | What | Saved in |
|---|---|---|
| `FightApp.order` | turn order, by id | nowhere: `start()` rolls initiative again on every resume |
| `FightApp.init_keys` | each fighter's sort key `(d10 + bonus, bonus, tiebreak)`, used to slot a joiner | nowhere |
| `FightApp.turn` | index of the actor in `order` | nowhere |
| `FightApp.turn_no` | turns taken, skipped ones included (the log's `--- Turn N ---`) | nowhere |
| `FightApp.round_due` | the order wrapped; the next `begin_turn()` starts a round | nowhere |
| `FightApp.sc` | `ScenarioState`: `round`, `refs`, `fled`, `started`, `seen`, `names`, `waves_done`, `outcome`, `done`, `aftermath*` | `fight.settings` (`scenario_state` for a scenario fight, `round` for every fight) |
| `NarrationLog.lines` | the current round's narrator lines, written at the round's end, on the finish, on quit | `narration.txt` once written |
| `LogStrip.strip_buf` | the big map's strip lines | nowhere |

One played turn is several log entries: an `act` (the move and the action, then the cleanup), maybe `join` and
`place` entries (a wave, `fled` fighters leave: `leave`), `ground` entries, and the next turn's `upkeep` entries for
fighters who can't act (`_skip_turns()`). Waves and objectives are checked after the act (`scenario_tick()`) and at a
round's start (`start_round()`).

## Goals / Non-Goals

**Goals**

- One key takes the last turn back, as often as asked, down to the fight's first turn. What shows afterwards is what
  showed at that turn's start: the actor, the round, the order, the roster, the map, the waves and the objectives.
- `fight.state`, `fight.commands`, `log.txt` and `narration.txt` stay consistent with what the player now sees, and a
  resume after an undo goes on from there.
- The narrator's words don't change: an undo removes lines, it doesn't reword any.

**Non-Goals**

- Redo. Undoing edits that aren't turns (roster, sides, tags, `A`) on their own. Undoing a recorded tournament match.
  A history list or "undo to turn N". Rewinding the dice generator (an act repeated after an undo rolls new dice).
- Making the engine read turn order. It only carries the fields.

## Decisions

### 1. Turn order, the actor and the scenario's progress are part of the state

```python
@dataclass(frozen=True)
class Turns:  # src/fights/engine/state.py
    order: tuple[str, ...]  # fighter ids, highest initiative first
    keys: Mapping[str, tuple]  # id -> (total, bonus, tiebreak), the sort key a joiner is slotted by
    at: int = 0  # index in `order` of the fighter whose turn it is
    no: int = 0  # turns taken so far, skipped ones included (the log's "Turn N")
    due: bool = False  # the order wrapped: the next turn starts a round
    acted: bool = False  # the fighter at `at` has played (an act or an upkeep) since it began


FightState.turns: Turns | None = None  # None: no turn order (the CLI's fights, a fight not started)
FightState.scenario: Mapping | None = None  # ScenarioState.to_json(); None: not a fight screen's
```

- `scenario` is the app's `ScenarioState.to_json()` for every fight, not only scenario fights (`sc` exists for all of
  them: it carries the round). The round therefore lives in `scenario["round"]` and nowhere else; `FightApp.round_no`
  stays `self.sc.round`. `objectives` and `waves` (the scenario's definition) stay in `fight.settings`: they never
  change during a fight.
- Both are in `__eq__`, `snapshot()` and `replace()`; `Defs` don't hold them. The AI's and the rating's states have
  `turns` None. The rules never read them (`balance`, `rating`, `ai` are untouched).
- **Rejected: the round and the order as app state rebuilt from the log.** The log has `act` and `upkeep` entries, from
  which the turn could be counted, but the order is rolled once (its result is the only record of it), joins re-slot it,
  and fleeing removes from it. A recorded result is simpler and is what a resume needs anyway.
- **Rejected: a `turn` field per fighter** (`status["turn"]`). The order is a property of the fight; statuses are
  per fighter and `reset` / `leave` / `_moved` all copy them.
- **`acted`** is set by the session itself: `Session._play()` (act) and `upkeep()` commit `turns` with `acted=True`
  in the same entry as the act, and `_op_act` / the `upkeep` op do the same on replay (one helper, `_acted(state)`).
  A `turn` op sets it back. Without it, quitting during a turn's animation (after the act is saved, before the next
  `begin` entry) and resuming would give that fighter a second turn, now that a resume keeps the order.

### 2. Two new ops, and what writes them

```json
{"n": 41, "op": "turn", "begin": true, "at": 3, "no": 12, "scenario": {...}}
{"n": 42, "op": "act", "command": {...}, "dice": [...]}
{"n": 43, "op": "say", "text": "Aida Grassi hits Zoya Mitchell."}
{"n": 44, "op": "turn", "at": 4, "due": false}
```

(`n` is the entry's number, as today; the turn's number is `no`.)

- `turn` carries only the fields that differ from the state's `turns` (`order`, `keys`, `at`, `no`, `due`) and from its
  `scenario` (the whole JSON when it differs), plus `begin: true` for the start of a playable turn. Replay merges
  them (`Turns` `replace`, `scenario` replaced), then clears `acted`. A big fight's order is written once, not per
  turn. `Session.turn(*, order=None, keys=None, at=None, no=None, due=None, scenario=None, begin=False)` commits
  nothing when nothing differs (and `begin=False`), so calling it often is cheap.
- `say` is `Session.say(text)`: an entry with no state change (replay: a no-op). It is what lets an undo know which
  narrator lines a turn added.
- **Who calls them** (`FightApp`, in `ui/fight/undo.py`):
  - `start()`: after the initiative rolls, `session.turn(order=..., keys=..., at=0, no=0, scenario=...)`.
  - `save_settings()`: calls `sync_turns()` first (`session.turn(...)` with the app's current fields). Every place
    that changes the order, the actor, the round or `sc` already ends in `save_settings()` (`begin_turn()`,
    `start_round()`, `bring_wave()`, `finish()`, `finish_scenario()`, `remove_fighter()`'s callers, `join()`'s callers,
    `action_keep_going()`), so no call site is added for them.
  - `begin_turn()`: after `turn_no += 1` for a turn the actor can play, `session.turn(..., begin=True)`. Skipped turns
    (`_skip_turn()`) write only their `upkeep` entry; their `at` and `no` ride on the next `begin` entry.
  - `LogStrip.log_summary()` and `log_news()`: `session.say(line)` when a narrator line was kept
    (`R.narration_line(ev)` is not None; news always).
- `fight.commands` keeps `format` 1: ops were added in #3 without a format bump, an unknown op already stops with
  "unknown operation"; a log with `turn` entries read by an older program says so by name.

### 3. `fight.state` version 4 and the migration

The shipped number is `R.STATE_VERSION = 3`; this change makes it **4**:

```json
{"version": 4, "seq": 14, "fighters": {...}, "present": [...], "ground": [...], "terrain": {...}, "sides": {...},
 "env": [...], "turns": {"order": ["<id>", ...], "keys": {"<id>": [14, 6, 0.31]}, "at": 0, "no": 12, "due": false,
 "acted": false}, "scenario": {"round": 3, "refs": {...}, "waves_done": [0], ...}}
```

`turns` and `scenario` are left out when None. The chain in `session.py` gets one step, from version 3: the record as
it is, plus `scenario` from the folder's `fight.settings` (`scenario_state`, else `{"round": settings["round"]}`; a
name-keyed settings file goes through `objectives.migrate_state` first), and no `turns` (a resume rolls initiative
again, once, as before). A version-2 or name-keyed record goes through the existing steps first, then this one. A
file with a newer version still stops ("version 5 is newer than this program"). The next save writes version 4.
`fight.settings` stops writing `round` and `scenario_state`; `load_settings()` still reads them (the migration, and a
fight screen opened on a fight whose `fight.state` has no `scenario`).

**Version numbers and `v2-grid-relations` (#5).** Its design writes version 4 for `grapples`. Whichever of the two lands
second takes the next number (5) and adds its own migration function to the chain; each step is a function of the record
(this change's adds two optional keys and reads settings, #5's moves `range` and `pinned_by` into relations), so
neither depends on the other's. The plan's version list (`docs/v2/plan.md`, "Shared formats") is updated by the one that
lands second. A fight written by this change before #5 lands loads in #5's chain as version 4 or 5 by whichever number
it was given: the spec scenarios say "the current version" where the number doesn't matter.

### 4. Undoing a turn: which entries go

`Session.undo_turn()`:

1. Let `a` be the last `act` entry. Let `b` be the last `turn` entry with `begin: true` before `a`. If either is missing
   (no turn played; or the act is from before this change or from the CLI, with no `begin` before it): nothing is changed
   and the result says so ("nothing to undo").
2. Keep the entries up to and including `b`; drop the rest. The state is the one after `b`: `history[k]` while the
   session has it (`k` = entries kept), else `_replayed(session, entries[:k])`. `seq`, `fight.commands` (rewritten) and
   `fight.state` follow, as in `undo()`.
3. Return `Undone(turn, actor, entries)`: the turn number and the actor id from `b` and the state, the dropped entries.

Why the start of the turn that acted, not "the last begin":

- After a played turn the app has already written the next turn's `begin` entry (`after_turn()` -> `begin_turn()`), so
  "the last `begin`" is the turn the player is looking at, not the one to take back. The last `act` is the played turn
  and its `begin` is where it started.
- Everything between `b` and the end goes: the act and its cleanup, the `say` and `turn` syncs, waves that joined,
  fighters who fled (`leave`), objects spawned, the `upkeep` entries of fighters who skipped on the way to the next
  actor, the next turn's `begin`. Skipped turns are re-rolled when play gets there again (their dice are new): they are
  not choices, and their undoing as a unit with the turn before them avoids stopping on a fighter who can't act.
- An edit made at the start of the current turn before acting (`r`, `g`, `e`, `f`) is after the current `begin`, so
  an undo from there takes back the previous turn (the last `act`), and the edit goes with the current turn's `begin`,
  which is dropped too. Accepted: the key is "take the last turn back", not "the last change".
- The floor is the first `begin` entry (start of turn 1, after initiative and placement). Initiative, placement and
  the start of a scenario aren't undone: they aren't turns.
- A fight resumed from before this change has acts with no `begin` before them: its first new `begin` entry is the
  floor ("nothing to undo": the earlier turns predate undo).
- `Session.undo()` (the CLI's, one entry) is unchanged. It can take a `turn` or `say` entry back like any other; the
  state follows.
- A replay that can't be made (`ReplayError`: a sheet edited since, no `history`) leaves everything as it was, and the
  fight screen says why.

**Alternative rejected: checkpoints.** Keeping every state per turn on disk (`fight.states/`) would avoid replay but
doubles what a fight writes. The in-memory `history` serves the live session; a resumed session replays once, at the
first undo (a 300-entry log replays in well under a second: `ReplayDice` hands the dice back, nothing is rolled).

**Redo, not now.** The undone entries could be kept in `fight.undone` and replayed forward, but the dice generator has
moved on, the narrator's file was trimmed, and a redo of a turn whose successors changed (a different act after the
undo) needs the stack cleared by any new entry. Not nearly free; left out.

### 5. The fight screen: key, flow, what is restored

`u` and `ctrl+z` (both, `action_undo`, in the Turn group; `show=False`: the footer keeps its seven keys). `u` is the
placement screen's own undo key (`PlacementScreen`) and is free on the fight screen and in `MapView`; `ctrl+z` is the
editor's undo and is not bound by Textual's `App` (`TextArea` has it, and no text area is on this screen). Both are
refused while a modal is up (the screens' own keys apply).

`action_undo()`, in `ui/fight/undo.py` (`Undo`, a controller built by `LogStrip`, see Risks), in this order:

1. Refuse with a toast, changing nothing: the AI is thinking (`self.thinking`, as `do_action()` does); a tournament
   match already recorded ("The match is recorded: it can't be taken back"); nothing to undo.
2. `board.finish_motion()` (an animation in progress is finished first), `autoplay.cancel_auto()`.
3. `session.undo_turn()`. A `ReplayError` is a toast and nothing changes.
4. `restore()`: read `state.turns` and `state.scenario` back into the app: `order`, `init_keys`, `turn`, `turn_no`,
   `round_due`, `sc = ScenarioState.from_json(state.scenario)`; `over = False` and Act / Dry run enabled again (an
   undo of the finishing turn reopens the fight; the fight's end is recomputed by `begin_turn()`); `dest`, `away`,
   `then`, the modes, `summaries`, `summary_actor`, `ai_note`, `auto_best`, `varied`, `stall_before` cleared; the
   next-actor logic of `begin_turn()` is not run again (nobody is skipped: the state is the start of a playable turn):
   `_turn_target()`, `_turn_action()`, `rebuild_targets()`, `rebuild_actions()`, `board.follow_actor()`,
   `refresh_status()`, `update_subtitle()` and the map's held callouts cleared. A tournament's `OUTCOME_HINT`
   override is dropped (`sc.aftermath` decides it).
5. Auto-play: `auto_streak = 0`, and when any fighter is AI-played (`self.auto`), `autoplay.pause_auto("undo: p resumes,
   . plays one turn")`. The AI is deterministic enough that it would replay the same move before the player could take
   the fighter over (`A`); the pause leaves the choice. Nothing is paused when nobody is on the AI.
6. The log: `# Undone: back to the start of turn 12 (Aida Grassi's turn)`, written to the pane and `log.txt`; a toast
   with the same words; `save_settings()` (the `sheets` list may have changed: wave fighters are gone).

What the undo leaves alone, on purpose: who is AI-played (`A`), the delay, lethality and zones (`fight.settings`: how
the fight is played, not what happened), the AI's memory of its own moves (`memory`, `recent`, `stall`: soft, not
saved), `last_action` / `last_target` (selections), the log strip's size and mode, the overlays, `dice` (the next act
rolls new dice) and the creature sheet files a wave spawned into the fight's folder (the roster may offer them).
`sides` and `env` are state and go with the turn when changed after its start.

**Why not undo "joins and leaves" separately:** entries from the keys `f`, `g`, `e` and `n` after the turn's `begin` go with the
turn, since the order in `turns` is the order of that moment; keeping a fighter who joined mid-turn while restoring an
order without them would be inconsistent.

### 6. `log.txt`, the strip and `narration.txt`

- **`log.txt` is a transcript and stays append-only** (users may tail it, and the narrator never reads it). The undo
  line is the marker; the turn numbers of the retaken turn repeat afterwards. The pane keeps its lines too. The lines
  start with `#` like `# Fight started` and `# An older log of this fight is at ...`.
- **The log strip** (`LogStrip.strip_buf`): each buffered line is stamped with `session.seq` when added; an undo drops the
  `summary` lines stamped after the kept entries and redraws the strip (`redraw_strip()`), because the strip in the
  narrator's mode is "what the narrator is told". Detail lines stay with the marker, like the pane. `s` copies nothing
  until the next played turn ("No summary yet").
- **`narration.txt` is read by the external narrator**, so an undone line must not stay. `NarrationLog.take_back(
  says)` takes the texts of the undone `say` entries, last first:
  1. If the current round's held `lines` end with the text, pop it.
  2. Else the text is in the file. Read the file; its last paragraph is `Round N\n<line> <line> ...\n\n`. If the
     paragraph's text ends with the line, cut the line (and the space before it); an emptied paragraph goes with its
     heading. Rewrite the file atomically (temporary file, then replace).
  3. If neither matches (the file was edited by hand, or the line was never kept), the file is left as it is and the
     log says "# narration.txt: could not take back: <text>".
  Nothing else in the file is touched, so the narrator's words and every other paragraph stay byte-identical. The
  held lines are flushed to the file first when the undo reaches into the file, so the order is right.
  After an undo into an already written round, the lines played next are held and written as a new paragraph under
  `Round N` again, which is what a resume already does ("a round resumed partway gets its heading again"); the
  contract in the fight-screen spec ("A narration-only log") says so already.
- **Rejected: regenerate `narration.txt` from the log.** It would rewrite paragraphs the narrator may have already
  read and would drop what older turns (no `say` entries) wrote. Removing the tail keeps the file append-only in spirit.
- **Rejected: record the line in the `act` entry** (`"say"` field). It would put `R.narration_line()` into
  `Session._play()` (engine, and `v2-typed-events` rewrites that function and its call). A `say` entry written by the
  one UI call site that already adds the line to `NarrationLog` keeps the engine out of it.

### 7. Resume

`start()` today rolls initiative for everyone present and begins at `order[0]`. With `state.turns` present (a fight
saved by this change) it instead logs `Order: ...` from the saved order (no rolls, no `Rolling initiative...`), sets
`turn`, `turn_no`, `round_due` from the state, `advance_turn()` first when `acted` is true (the actor had played and
the app quit before the next turn began), and `sc` from `state.scenario`. A fighter in `present` and not in the saved
order (a state edited by hand) is slotted in by a roll, as a joiner is. A fight with no `turns` (saved before this
change, or by the CLI, or after `--reset`) rolls as today. `reset` clears `turns` and `scenario` (`_reset()` in
`session.py`), so `--reset` starts the fight over.
`main()` reads `scenario` from the opened session's state (settings only as a fallback for a state without one); the
tournament's `saved_match()` the same.

This changes what a player sees on resume (the same order and the same actor, not a new roll), on purpose; the
fight-screen spec's "initiative is rolled again" is the sentence that changes. It is also what makes an undo and a
resume agree: after a resume the log's `turn` entries and the order the app plays by are the same thing.

### 8. Tournaments

A tournament match is a scenario fight on its own folder, with its own session; undo works inside it. The match's
record is written at the outcome (`record_match()`, or at the end of the extra round for a high-risk match), into
`tournament.json`, and later matches read it (carried statuses). So:

- Before the match is recorded, undo works as in any fight, including a high-risk match's extra round: `sc.aftermath`
  and `aftermath_cycle` are in `scenario`, so the extra round's list comes back.
- Once recorded (`m.state.match(...)["winner"]` is set), undo is refused ("The match is recorded: it can't be taken
  back"). Un-recording would have to reopen later matches. A match whose outcome is the last blow therefore can't be taken
  back past it; the player undoes before striking it.
- Control (`A`, the sides screen's AI marks) is saved in the tournament as it is changed and isn't undone.
- The unattended AI tournament (`uv run fight --tournament ... --auto`) has no key press to undo with; nothing changes.

### 9. How it composes with `v2-typed-events` (#4)

#4 rewrites how `resolve()` reports outcomes and how the log strip, `_log_action()`, callouts and the summary are
produced (`narration.py`: `summary()`, `beat()`, `narration_line()` from events). This change touches that code in
two places only: `LogStrip.log_summary()` and `log_news()` gain one line, `session.say(line)`, next to the existing
`self.narration.add(round_no, line)`, and `LogStrip.strip_add()` stamps the buffered line. `line` is whatever
`narration_line()` / `narration.line()` returns; `say` stores the string, never an event, so it doesn't care how the line
is made. Whichever lands first:

- #3 + this, then #4: #4 changes the function that makes `line`; the `session.say(line)` call stays. The golden
  narration test keeps checking that the text is unchanged, so `say` entries stay equal.
- #4, then this: this change adds the `say` call beside the new `narration.line(...)` call; no engine file of #4 is
  touched.
- The `fight.commands` log stores no outcomes (#3) and `say` is text, so #4's event types don't enter it.
- Both change `log.py` and `fight.py`'s turn flow: the conflicts are textual (adjacent lines), no semantic overlap.

And with `v2-grid-relations` (#5): both edit `state_record()` / `state_from_record()` and `STATE_VERSION` (Decision 3).

### 10. Tests

- Engine, core tier: `tests/test_session_undo.py` (undo_turn's entries, floor, replay fallback, `acted`, `say`,
  migration of version 3, replay equality) on `make_char` fights with `ScriptedDice`; no app.
- The app: `tests/test_fight_undo.py` with `tui_fight`, through `tests/tui.py` (`start`, `press`, `until`, `settled`);
  auto-play cases with `ManualTimers` (`pilot.pause()` with a time is refused by `test_layout.py`; "no turn was played"
  is asserted on `session.entries` and the state, not on waiting). Scripted dice through the app's `dice` as the
  existing fight tests do.
- The narration trim is a plain unit test on `NarrationLog` with a `tmp_path` file.

## Risks / Trade-offs

- **`FightApp` is at the CBO bound (15).** A new controller imported by `fight.py` could make it 16
  (`test_class_coupling_bound`). Mitigation: `Undo` is built by `LogStrip` (which already owns the narration log and
  the strip buffers the undo trims) and the app keeps one `action_undo()` that calls it through `self.log_strip.undo`;
  if the test still fails the implementer moves another construction behind an existing controller rather than raising
  the bound.
- **A replay that diverges** (a sheet edited since the fight was played) makes the first undo of a resumed session
  fail. In-memory `history` covers a session that played the turns itself. The refusal names the entry, as `replay`
  does.
- **`save_settings()` now can write a log entry.** It was a settings-only write, called at turn starts and after the
  sides screen. `Session.turn()` commits nothing when nothing differs, so a quiet call writes nothing. An in-memory
  session (no folder) keeps its entries too, so undo works in library use and in tests.
- **Log growth.** A `turn` entry is small after the first (changed fields only); a `say` entry is one sentence. About
  four extra lines per played turn.
- **Undo that crosses a quit.** After resume the session's `history` is empty; the first undo replays the whole log
  from its `opening`. A fight whose log was started by an older version has an opening from the middle of the fight:
  it replays fine from there, and the floor stops it from going further.
- **Surprise: the previous turn goes, not the range edit.** See Decision 4; the key's description says "Take the last
  turn back".
- **Hand-edited `narration.txt`.** `take_back()` leaves a file it can't match alone and says so in the log.
- **A wave's creature sheets stay in the fight's folder** after the undo that removed them, and a later spawn names
  the next free instance ("Guard dog 5"). Harmless; the roster can still offer the leftover file.
- **The version number collision with #5** is a merge-time rename, covered in Decision 3.

## Migration Plan

- `fight.state` version 3 files load through the new step and are written as version 4 at the next save. A fight
  saved by this version and opened by `main` or by a program of #3 stops at "version 4 is newer than this program"
  (`v2` is a branch; `main` keeps reading what it wrote).
- A `fight.commands` without `turn` entries is read as before. Its first `begin_turn()` after this change adds the
  first `turn` entry; the undo floor is there.
- `fight.settings` with `round` and `scenario_state` is read once into the state's `scenario` and loses them at its next
  write.
- A resumed old fight (no `turns`) rolls initiative once more, then keeps its order.
- Rollback: revert the change; version-4 files are not read by #3's program (message above); the logs' `turn` and
  `say` entries stop an older replay at the entry named.

## Open Questions

None left. Decided here (2026-10-29), each with its alternative above:

- The key is `u`, with `ctrl+z` as the editor's alias; not in the footer.
- Undo goes to the start of the last played turn, including everything logged after it.
- `log.txt` keeps its lines and gets a `# Undone` marker; `narration.txt` loses exactly the undone lines from its tail.
- Auto-play pauses on undo when anyone is AI-played.
- A finished fight can be undone; a recorded tournament match can't.
- Resume keeps the saved order and actor; the dice generator is not rewound; no redo.

## What changed in practice

- **One `turn` entry per turn start, not two.** `begin_turn()` opens with `save_settings(sync=False)` (a new keyword),
  so the `at` / `due` / `no` and scenario changes of the turn about to begin go into its `begin` entry, as the "Only
  what changed" scenario has it (`{"op": "turn", "begin": true, "at": 1, "no": 2}`). A `save_settings()` anywhere
  else syncs first, as designed. The paths of `begin_turn()` that end the fight write no `begin` entry.
- **`acted` through `"acted": true`.** `turn` always clears `acted` on replay, as the spec says, but a sync that only
  changes the scenario (a wave arrives after the actor played, before `advance_turn()`) would clear it before the next
  fighter is up, and a quit then would give the actor a second turn. `Session.turn()` therefore writes `"acted": true`
  into an entry that neither begins a turn nor moves `at` while the state's `turns.acted` is set; `_turned()` honours it.
- **`Session.can_undo_turn()`, `Undone.says()`, `FightApp.show_turn_start()`, `FightApp.undo_refusal()`.** The
  controller needed to ask "is there a turn to take back" before cancelling auto-play, to read the narrator lines of the
  dropped entries, to share the turn-start code with `begin_turn()` (no private access from `Undo`), and a hook the
  tournament's `MatchApp` overrides for the recorded-match refusal (`saved_match()` reads the tournament record, not
  the scenario, so only `resumed_match_app()` changed there). `FightApp.slot_in_order()` is `join()`'s insertion,
  shared with a resume that finds a fighter missing from the saved order.
- **A version-3 `fight.state` keeps its command log** (`read_state()` returns "not old" for it): only the record
  changes (`_v3_record()`), so a fight saved before this change can still be undone from its first new turn on.
- **`--reset` and the settings' fallback.** After `--reset` the state has no `scenario`, and `_scenario_state()` then
  gives a fresh round 1 instead of reading an older `fight.settings`' `scenario_state` back.
- **`narration.txt` is written in text mode, so its newlines are the platform's.** `NarrationLog.cut_from_file()`
  reads the file's own newline style and writes it back (`\r\n` on Windows). A line is cut only when the file ends
  with it; one that is the tail of a longer sentence preceded by a space is not told apart (a hand-written
  `narration.txt` is outside the contract).
- **Tests that start the same fight twice.** `test_same_seed_same_fight`, `test_the_dice_dont_move` and
  `test_not_saved_a_resume_starts_fresh` reused conftest's fight folder for a second app, which is now a resume with a
  saved order; the first two start it over with `session.reset()`, the third no longer scripts initiative.
  `test_quit_then_resume_appends` resumes at the saved actor (B) instead of re-rolling. `tests/select.py` lists
  `tests/test_fight_undo.py` among the `tui_fight` files.
