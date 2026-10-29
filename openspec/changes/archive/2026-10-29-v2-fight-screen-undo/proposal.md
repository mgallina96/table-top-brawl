> **Part of V2**, a follow-up of `v2-fight-state-value` (see `docs/v2/plan.md`, "Follow-ups"): based on and merged into
> the branch `v2`, not `main`. Needs `v2-fight-state-value` (#3) merged into `v2` first (it is, and archived).

## Why

#3 made a fight a value with a command log, and gave the CLI `fights-resolve undo`. The fight screen can't use it yet:
a turn on the screen is more than one log entry (the act and its cleanup, a wave joining, fighters skipped on the way),
and the state the screen plays from is only half in `fight.state`. What decides whose turn it is lives in the app:
`order`, `init_keys`, `turn`, `turn_no`, `round_due`, and the round and the scenario's progress (`sc`, a
`ScenarioState`: waves arrived, who fled, the outcome) in `fight.settings`. An undo that only put the fighters back
would leave the wrong actor up, the wrong round, a wave that already arrived and an objective already met.

Two files also keep what the narrator reads, and neither is a state: `log.txt` is the transcript, `narration.txt`
holds the narrator's lines by round. A turn taken back must not stay in `narration.txt` as if it happened.

## What Changes

- **Turn order and the scenario's progress move into the fight state** (`fight.state` version 4): `turns` (the order
  by id with each fighter's initiative key, whose turn it is, the running turn number, whether the order wrapped, and
  whether the actor already acted) and `scenario` (`ScenarioState.to_json()`, the round included). The engine only
  carries them (it reads none); the fight screen writes them through a new `Session.turn(...)` and reads them back.
  Version-3 files and the old `fight.settings` keys (`round`, `scenario_state`) migrate on read.
- **The log learns two ops**: `turn` (the turn bookkeeping that changed, `begin: true` at the start of a playable
  turn) and `say` (a narrator line, no state change). An `act` or `upkeep` entry also marks the state's `turns` as
  acted. Replay stays equal to `fight.state`.
- **`Session.undo_turn()`**: takes back everything since the start of the last played turn: the state is the one
  just after that turn's `begin` entry, the entries after it are dropped from `fight.commands`, `fight.state` is
  rewritten, and it returns the entries it dropped (their narrator lines included). Repeatable, down to the first
  turn of the fight.
- **The key `u` (and `ctrl+z`, as in the editor) on the fight screen**: takes the last turn back and shows the
  start of that turn again: the same actor, round, order, waves, objectives, map, roster, turn panel. It works on a
  finished fight (the outcome goes), refuses while the AI is thinking, and pauses auto-play when anyone is
  AI-played (`p` resumes). In a tournament it works inside a match until the match is recorded.
- **`log.txt` stays append-only**: an undo adds a line, `# Undone: back to the start of turn 12 (Aida Grassi's turn)`.
  **`narration.txt`** loses exactly the narrator lines of the undone turns, taken off its tail (the words of every
  other line are unchanged; a round that was already written and is then played on gets its heading again, as after a
  resume). The log strip drops the undone narrator lines; the log pane keeps the transcript.
- **A resume goes on with the saved order and actor** instead of rolling initiative again (a fight saved before this
  change has no `turns` and rolls as today). Needed so a resumed fight's undo and the order agree.
- **Not in this change**: redo (the undone entries are dropped, see design), undoing the roster, side and scene-tag
  edits on their own, undoing a recorded tournament match, a visible history list.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-state`: `fight.state` version 4 with `turns` and `scenario`; the `turn` and `say` ops; undoing a turn.
- `fight-screen`: the undo key, what it restores and what it leaves alone, `log.txt` and `narration.txt` after an
  undo, the keys screen, resume with the saved order.
- `scenarios`: the round and the scenario state are kept in `fight.state`, not `fight.settings`.

## Impact

- `src/fights/engine/state.py`: `Turns`, `FightState.turns` and `.scenario` (equality, snapshot, `replace`).
- `src/fights/engine/session.py`: `state_record()` / `state_from_record()` (version 4), `_migrated_record()` (a
  version-3 record and the settings' `round` / `scenario_state`), `Session.turn()`, `Session.say()`,
  `Session.undo_turn()` (the rewind shared with `undo()`), the ops `turn` and `say`, `acted` on `act` / `upkeep`,
  `reset` clearing both. `R.STATE_VERSION` 3 -> 4 in `resolve.py`.
- `src/fights/fight.py`: `KEY_GROUPS` (Turn: `u`, `ctrl+z`), `action_undo()`, `save_settings()` syncs the turns first
  and stops writing `round` and `scenario_state`, `begin_turn()` writes the `begin` entry, `start()` and `main()` read
  the state's `turns` and `scenario`; `src/fights/ui/fight/undo.py` (new controller), `ui/fight/log.py`
  (`NarrationLog.take_back()`, strip stamps, `log_summary()` / `log_news()` call `session.say()`),
  `ui/fight/tournament.py` (refusal once recorded; `saved_match()` reads the state's scenario).
- Tests: `tests/test_session_undo.py` (new, core), `tests/test_fight_undo.py` (new, `tui_fight`), `tests/test_fight_state.py`,
  `tests/test_fight.py` (resume no longer re-rolls), `tests/test_narration_log.py`, `tests/test_tournament_screen.py`.
- Docs: `docs/dev/fight-screen.md`, `engine.md`, `scenarios.md`, `testing.md`; manual `playing.md`, `fight-screen.md`,
  `tournaments.md`, `command-line.md`, `keys.md` (generated) and the `keys` screenshot; `docs/v2/plan.md` (follow-up
  done, version list).
- Files: `fight.state` version 4 (older ones migrate), `fight.commands` with `turn` and `say` entries (format stays 1),
  `fight.settings` without `round` and `scenario_state`. `data/` stays loadable; nothing in `data/` is read by tests.
- Seeded results, the AI, the ratings and the narrator's words don't change; no refreeze, no rating rerun.
