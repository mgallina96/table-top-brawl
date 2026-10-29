## 0. Before starting

- [x] 0.1 `v2-fighter-ids` and `v2-fight-state-value` are merged into `v2`; branch `changes/v2-typed-events` from
  `origin/v2`, PR against `v2`

## 1. The golden reference (before any code moves)

- [x] 1.1 `tests/test_narration_golden.py`: seeded fights through `tests/invariants.py`'s `fight()` on the fixture
  arena, warehouse, bar and pit maps, with the grapple-heavy (`GRAPPLE`) and compel-heavy (`COMPELS`) pools and moves
  after the action; per turn record `summary`, `beat`, `flags` and `narration_line`, plus the CLI's JSON of a few
  `act` / `upkeep` runs (`--seed`, `--force`, a missing `--with` holder for the warning); a syrupy JSON snapshot under
  `tests/__snapshots__/`. Under 5 s (no `slow`). Commit it on the untouched code
- [x] 1.2 Rule for the rest of the change: this snapshot is never updated; `tests/test_frozen_ai.py` passes untouched

## 2. Narration moves out of the engine's rules

- [x] 2.1 `src/fights/engine/narration.py`: move `summary()`, `beat()`, `narration_line()`, `move_sentence()` and its
  helpers, `positions_prose()`, `names_list()`, `Namer`, `where()`, `severity()`, `still_matters()`,
  `terrain_sentences()`, the `_summary_*`, `_beat_*`, `_closing_sentences()` helpers and `SEVERITY`, `FLAG_TEXT`,
  `REMOVED_TEXT`, `DOWN_KEEPS`, `PROSE_SMALL`, `WAIT` from `resolve.py`, unchanged (still reading dicts); callers use
  `from fights.engine import narration as N` (`fight.py`, `ui/fight/log.py`, the tests)
- [x] 2.2 Golden snapshot and the selection green; commit (a pure move)

## 3. Events and the outcome

- [x] 3.1 `src/fights/engine/events.py`: `Event`, `RollTotal`, the 45 types of design Decision 2, the subclass
  registry, `to_json()` (`frm` written as `from`), `event_from_json()`, `Outcome` with `of()`, `has()`, `first()`,
  `to_json()`, `outcome_from_json()`, and `names` collected from every `FighterId` field
- [x] 3.2 `src/fights/engine/resolve.py`: replace the `flags` parameter (45 helpers) and the `ev` parameter (33) with
  one `emit`; each of the 30 `flags.append` sites and each `ev[...] =` / `ev.setdefault` / `ev.update` site emits its
  event (design Decision 2's table); `Knockdown` where `"knockdown"` is appended; `Damaged` from `hurt()` (cause
  passed in) and `_tick_bleeding()`; `ConditionApplied.cause` `action` exactly where today's code appends to
  `target_conditions` / `actor_conditions`; `_new_event()` becomes the `Outcome` header; `close_turn()` emits
  `Moved` (both phases) and `Fled.path`; `resolve()` and `upkeep()` return an `Outcome` and no longer build
  `summary` or `beat`; the scratch keys `_path`, `_mid`, `_crossed_after` stay in the trail
- [x] 3.3 `narration.py`: `Tell` and `TELL` for every event type; `summary()`, `beat(out, grid)`, `narration_line()`
  and `flags()` read the `Outcome` (sections as today, each selecting events by type; the "said elsewhere" rules on
  events); `record(out, grid)` rebuilds every key the CLI printed, plus `events` and `names`
- [x] 3.4 Delete `summary_flag()`, `_flag_said_elsewhere()`, `_tagged_flag_words()`, `_plain_flag_words()`,
  `_HP_FLAGS`, `_HOLD_FLAGS`, `_suffix_flag()`, `_beat_flag_hp()`, `_beat_flag_hold()`, `_beat_flag_will()`,
  `_beat_flag()`, `_new_event()`; nothing in `src/` reads `["flags"]` or splits a flag on `:`
- [x] 3.5 `cmd_act`: `Note(kind="warning")` from `_warn_unseen_holds()`, `Note(kind="forced")` for `--force`; `cmd_act`
  and `cmd_upkeep` print `N.record(out, grid)`

## 4. The readers

- [x] 4.1 `src/fights/fight.py`: `_log_action()` (`N.beat()`, `Moved`, `Contested`, `Attacked`, `ThenBlocked`, the
  `   ! ` lines from `N.flags()`), the skipped turn, `after_turn()` (`out.has(Fled)`); `src/fights/ui/fight/log.py`:
  `log_summary()` (`N.summary()`, `N.narration_line()`), `log_checks()` (`Checked`)
- [x] 4.2 `src/fights/ui/mapview.py`: `callout_specs()` (`OUT_FLAGS` becomes `((Died, "dead"), (Down, "down!"),
  (PassedOut, "out cold"))` matched on the target's id; the one condition from `ConditionApplied` with cause `action`;
  `Fell`; `TerrainEffect`), `build_animation()` and its helpers (`Moved.path` by phase, `Fled.path`, `Flew.cells`,
  `Pushed`, `Landed`, `Fell`, `TerrainEffect.at`), `pure_move()`
- [x] 4.3 `src/fights/engine/ai.py` (`roll_on()`, `lookahead()`) and `src/fights/engine/rating.py` (`duel()`):
  `out.has(Fled)`; `src/fights/engine/balance.py` (`simulate()`): tallies from events, the report's keys unchanged
  ("defender down", "defender compelled", "knockdown", ...: the role from the id, the tag from the event's legacy flag)
- [x] 4.4 `tests/invariants.py`: `record()` counts event type names (the coverage tests in `tests/test_simulation.py`
  ask for `Locked`, `Compelled`, ... instead of flag tags), `check_parts()` reads `Attacked`, `Contested`, `Checked`
  and `TerrainEffect.check`, `narrator_text()` takes the `Outcome`
- [x] 4.5 The tests' flag assertions (`test_resolve.py`, `test_submission.py`, `test_yield.py`, `test_callouts.py`,
  `test_fight.py`, `test_features.py`, `test_conditions.py`, `test_creatures.py`, `test_compel.py`,
  `test_narration.py`, `test_terrain.py`, `test_summary.py`, `test_grid.py`, `test_scramble.py`, `test_reclinch.py`)
  become event assertions (`out.has(Down, who=R.fid(b))`); key reads become event reads; `test_cli.py` keeps asserting
  on the JSON (`flags`, `summary`, plus `events`); key reads go through `conftest.rec()` (design, "What changed in practice")

## 5. New tests

- [x] 5.1 `tests/test_events.py`: every `Event` subclass has a `Tell` with a `beat` and a `record`; every type
  round-trips `to_json()` / `event_from_json()` (one built instance each); an unknown `type` raises; over seeded fights,
  every `Outcome` round-trips and every id in its events is in `names`
- [x] 5.2 Narration from events (in `tests/test_narration.py`): `Damaged(cause="bleeding", amount=2)` gives the flag
  "B loses 2 HP to bleeding" and the summary "B keeps bleeding"; a knockout blow says "is out cold" once and no
  "passes out"; a push `against` "a stack of crates" says "drives Dario back against a stack of crates" and no
  driven-back sentence; `Note(kind="forced")` is in `flags()` and in neither summary nor beat
- [x] 5.3 No digits: every `notice` of every type, rendered for one built instance each, passes `narrator_text()`'s
  check
- [x] 5.4 `resolve()` builds no prose: a monkeypatched `N.summary` / `N.beat` that raises is never called by
  `ai.lookahead()` or `balance.simulate()`

## 6. Quality and docs

- [x] 6.1 `ruff format --check .`, `ruff check .`, `pyscn analyze src` (complexity 19 or less: `summary()`'s sections
  and `record()` stay split per section); `tests/test_layout.py` (no Textual in `events.py` / `narration.py`)
- [x] 6.2 `docs/dev/narration.md`: rewritten around events, `Outcome`, `TELL`, the sections, `record()`, the golden
  snapshot; `docs/dev/cli.md` (library use: `resolve()` returns an `Outcome`, `N.record()` is the JSON);
  `docs/dev/engine.md` (the Unconscious paragraph's `summary_flag()`; `emit`); `docs/dev/fight-screen.md` (the log
  reads `N.flags()`, `N.summary()`); `docs/dev/map-drawing.md` (callouts and animation from events);
  `docs/dev/testing.md` (`out.has()`, `tests/test_events.py`, the golden snapshot); `docs/dev/ai.md` (`Fled`)
- [x] 6.3 CLAUDE.md: the rule "a new flag or field that carries a number must be reworded in `summary()`" becomes "a
  new event type needs its `Tell` in `narration.py` (`tests/test_events.py` checks)"; the module list adds `events`
  and `narration`
- [x] 6.4 `docs/manual/command-line.md`, "The outcome": add `events` (each `{"type": ...}`, fighters by id) and `names`;
  the flags table stays; `uv run pytest tests/test_manual.py`. No screenshot changes (nothing on screen changes)
- [x] 6.5 `uv run python tests/select.py --run` green, golden snapshot unchanged, `tests/test_frozen_ai.py` unchanged
  (no refreeze, no rating rerun: the draw order is the same)
