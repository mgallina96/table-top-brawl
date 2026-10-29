## 0. Before starting

- [x] 0.1 `v2-fight-state-value` is merged into `v2` and archived (it is); branch `changes/v2-fight-screen-undo` from
  `origin/v2`, PR against `v2`
- [x] 0.2 (nothing to do: neither had landed in `v2`) If `v2-typed-events` or `v2-grid-relations` landed first: re-copy the MODIFIED requirement blocks in `specs/`
  from `openspec/specs/`, take the next `STATE_VERSION` if #5 used 4 (design Decision 3), and put the `session.say()`
  call beside whatever now builds the narrator line (design Decision 9)
- [x] 0.3 Read `docs/dev/fight-screen.md`, `engine.md` (Fight state) and `testing.md` (TUI helpers, `ManualTimers`)

## 1. Tests first (from the delta specs)

- [x] 1.1 New `tests/test_session_undo.py` (core tier, `make_char`, `ScriptedDice`, no app): `Session.turn()` writes
  only the fields that changed and nothing when none did; `begin` entries; `act` / `upkeep` set `turns.acted`, a
  `turn` entry clears it; `say` leaves the state equal; `undo_turn()` keeps up to the last `begin` before the last
  `act` (entries, `seq`, `fight.state`, `fight.commands` all agree), twice, down to the floor ("nothing to undo"), over
  skipped turns (`upkeep` entries dropped with the turn), a join / leave / ground / sides entry after the `begin`
  dropped, the scenario JSON restored; the state from `history` and from replay (session reopened from disk) are
  equal; a log with acts and no `begin` ("nothing to undo", files unchanged); `ReplayError` changes nothing;
  `Session.undo()` unchanged
- [x] 1.2 `tests/test_fight_state.py` (or the file holding the version-3 tests): `fight.state` version 4 round trip
  with `turns` and `scenario`; version 3 migrates (scenario from the settings' `scenario_state`, else its `round`;
  name-keyed settings translated; `turns` None); version 5 is "newer than this program"; `replay()` equals the folder's
  `fight.state` for a log with `turn` and `say` entries; `reset` clears both; `fights-uuid-names` rewrites `turn`
  entries' `order`, `keys` and `scenario` ids (as it does the other ops)
- [x] 1.3 `tests/test_narration_log.py`: `NarrationLog.take_back()` from the held lines, from the file's last
  paragraph, across both, an emptied paragraph taking its heading, a line not found (file untouched, returns it),
  other paragraphs byte-identical, lines played after a take-back written under a repeated heading
- [x] 1.4 New `tests/test_fight_undo.py` (`tui_fight`; `start`, `press(pilot, "u")`, `until`, `settled`): `u` and
  `ctrl+z` after a jab (hp, actor, `turn_no`, order, log line, toast); down to turn 1 and "Nothing to undo"; the round
  comes back; a wave taken back (`waves_done`, present) and arriving again; a finished fight reopened (buttons
  enabled, `over` False); a fighter who fled and a roster join taken back; the AI thinking refuses; a dry run isn't
  what is taken back; `log.txt` keeps its lines and gains the `# Undone` line; `narration.txt` and the held lines;
  the strip drops the summary line (`strip_texts`); `s` says "No summary yet"; auto-play paused when a fighter is
  AI-played and not otherwise, and `A` state kept (`ManualTimers`: no timer fires, assert on `session.entries`);
  a quit and `--resume` after an undo (same actor, same turn number)
- [x] 1.5 `tests/test_fight.py` (resume tests): a resume keeps the saved order and actor and rolls nothing; `acted`
  advances to the next fighter; a state without `turns` rolls as before; `--reset` rolls again; update the tests that
  expected a re-roll
- [x] 1.6 `tests/test_tournament_screen.py`: undo inside a match restores the extra round (`sc.aftermath`); refused
  once recorded; control marks stay
- [x] 1.7 `tests/test_fight.py` keys tests: the Turn group lists `u` and `ctrl+z` on one row, the footer still shows
  exactly x, d, i, m, f, ? and ^q; the grouping test passes
- [x] 1.8 `tests/test_layout.py` passes unchanged (engine has no Textual, `FightApp` CBO <= 15, no function above
  complexity 19); `tests/test_shipped_data.py` unaffected

## 2. Engine: the state, the ops, the undo

- [x] 2.1 `src/fights/engine/state.py`: `Turns` (frozen: `order`, `keys`, `at`, `no`, `due`, `acted`); `FightState.turns`
  and `.scenario` in `_fields()`, `__eq__`, `snapshot()`, `replace()`; AI and rating states leave them None
- [x] 2.2 `src/fights/engine/resolve.py`: `STATE_VERSION = 4`
- [x] 2.3 `src/fights/engine/session.py`: `state_record()` / `state_from_record()` with `turns` and `scenario`;
  `_migrated_record()` and `_old_settings()` for a version-3 record (scenario from `fight.settings`, names translated
  with `objectives.migrate_state`); `read_state()`'s message for version 5
- [x] 2.4 `Session.turn(...)`, `Session.say(text)`, the ops `turn` (merge, clear `acted`; `begin` kept in the entry) and
  `say` (no-op) in `OPS`; `_acted(state)` applied by `_play()` / `upkeep()` and by `_op_act` / the `upkeep` op;
  `_reset()` clears `turns` and `scenario`
- [x] 2.5 `Session.undo_turn() -> Undone | None` (dataclass: `no`, `actor`, `entries`), the rewind shared with
  `undo()` (`_rewind(k)`: state from `history[k]` else `_replayed()`, `seq`, `_rewrite_log()`, `_write_state()`); on a
  `ReplayError` nothing changes and the error propagates for the screen to report
- [x] 2.6 Keep pyscn complexity <= 19 and ruff clean (Google docstrings, annotations)

## 3. The fight screen

- [x] 3.1 `src/fights/ui/fight/undo.py`: `Undo` controller built by `LogStrip` (`app.log_strip.undo`): `sync_turns(begin=False)`
  (`session.turn(...)` from `order`, `init_keys`, `turn`, `turn_no`, `round_due`, `sc.to_json()`), `restore()`,
  `undo()` in the order of design Decision 5, the refusals (thinking, recorded match, nothing, replay error)
- [x] 3.2 `src/fights/fight.py`: `KEY_GROUPS` Turn gets `u` and `ctrl+z` -> `undo` ("Undo", `show=False`),
  `action_undo()` calling the controller; `save_settings()` calls `sync_turns()` first and `settings()` stops writing
  `round` and `scenario_state`; `start()` rolls initiative only without a saved order, otherwise logs the saved
  `Order:`, sets `turn`, `turn_no`, `round_due`, `advance_turn()` when `acted`; `start()` commits the first `turn`
  entry; `begin_turn()` commits the `begin` entry after `turn_no += 1`; `main()` and `_resume_settings()` take
  `scenario_state` from the opened session's state (settings only as fallback)
- [x] 3.3 `src/fights/ui/fight/log.py`: `NarrationLog.take_back(says)` (held lines, then the file's last paragraph,
  atomic rewrite, returns what it could not find); `LogStrip.strip_add()` stamps each buffered line with
  `session.seq`; `log_summary()` and `log_news()` call `session.say(line)` when a line was kept; the strip drops
  summary lines stamped after the kept entries (`redraw_strip()`)
- [x] 3.4 `src/fights/ui/fight/tournament.py`: the refusal once `m.state.match(...)["winner"]` is set; `saved_match()`
  and the match's `scenario_state` from the state; `OUTCOME_HINT` derived again after a restore
- [x] 3.5 `restore()` clears what a turn start clears (`dest`, `away`, `then`, modes, `summaries`, `ai_note`,
  `auto_best`, `varied`, `stall_before`, held callouts) and leaves `auto`, `lethal`, `delay`, `memory`, `recent`,
  `stall`, `last_action`, `last_target` as they are; auto-play paused when `self.auto` is not empty
- [x] 3.6 Check `FightApp`'s CBO with `test_class_coupling_bound`; if it reached 16, move the construction as in design
  Risks; no new `fights.ui.editor` imports (`test_layout.py`)

## 4. Docs, manual and screenshots

- [x] 4.1 `docs/dev/fight-screen.md`: the undo (key, `Undo` controller, `sync_turns()`, `restore()`, the `# Undone`
  line, `NarrationLog.take_back()`, the strip stamps, auto-play and tournament rules), resume with the saved order;
  the "Where each part lives" list gets `fight/undo.py`
- [x] 4.2 `docs/dev/engine.md` (Fight state: version 4, `turns`, `scenario`, the ops `turn` and `say`, `acted`,
  `undo_turn()`), `docs/dev/scenarios.md` (the scenario state lives in `fight.state`), `docs/dev/testing.md` (the new
  test files and what they cover)
- [x] 4.3 Manual `docs/manual/playing.md` (a section "Taking a turn back": the key, what returns, what doesn't, the
  logs, the AI pause; the resume paragraph: the saved order and actor, no re-roll; the narrator-lines paragraph),
  `fight-screen.md` (the log file paragraph: `# Undone`), `tournaments.md` (undo until the match is recorded),
  `command-line.md` (the fight folder's files: `turn` and `say` entries; `fights-resolve undo` takes one entry)
- [x] 4.4 `uv run python docs/manual/generate.py` (keys.md: `u ctrl+z` under Turn) and `uv run python
  docs/manual/screenshots.py --only keys`; no new recipe
- [x] 4.5 `docs/v2/plan.md`: the follow-up "Undo on the fight screen" becomes a change in the table (or is struck),
  "Shared formats" gets the `fight.state` version 4 line (renumbered if #5 took 4), the Decisions list notes that
  the resume keeps the order
- [x] 4.6 No CLAUDE.md change beyond a pointer if `fight/undo.py` needs a mention in the package map

## 5. Checks

- [x] 5.1 `uv run python tests/select.py --run` (core plus the fight-screen UI groups); the AI snapshots, the ratings and
  the benchmarks are untouched (no refreeze, no rating rerun)
- [x] 5.2 `uv run ruff format --check .` and `uv run ruff check .`; `pyscn analyze src` grade B or better
- [ ] 5.3 (not played by hand: no interactive session; the same path is covered headless by `tests/test_fight_undo.py`) Play one scenario fight by hand: jab, undo, undo to turn 1, a wave taken back, quit after an undo and
  resume, look at `narration.txt` and `log.txt` (record in the PR)
