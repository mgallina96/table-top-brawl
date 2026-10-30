# Scenarios, objectives, waves and tournaments

Behaviour: the `scenarios` and `tournaments` specs (the editor's forms: `editor`). Files and fields:
`docs/manual/scenarios.md`, `docs/manual/tournaments.md`. Code: `src/fights/engine/objectives.py` and
`src/fights/engine/tournament.py` (engine, no Textual), `src/fights/ui/fight/tournament.py` (the screens). The
module docstrings say what each function does; this file keeps the reasons and traps.

## Scenarios

- **Files name things by id and file name.** A preset's `sheet` is `fighters/<uuid>.json` against `data/`, a map is a
  file name; both resolve through `fights.engine.filenames`, and a link follows a file moved to a subfolder of its
  kind's folder (`find_moved()`). `_`-prefixed keys are notes, kept.
- **The map is found by name beside the maps folder, never in the scenario's folder**, so a scenario named like its
  map can't stand in for it (`scenario_map_bases()`).
- **Lint is the balance module's** (`balance.scenario_errors()` and `tournament_errors()`, run by the loaders and the
  editor): two slots on two different sides, no preset or wave fighter on a side no slot has, objectives and waves
  that refer to existing sides and zones. Add a check there, with the message the editor shows, when a new field can
  be inconsistent.
- **A scenario fight is a normal fight** plus a `ScenarioState`; presets come in through the same `join` /
  `spawn_creature` as any fighter, with their side, lethality and auto-play set by the entry.

## Objectives and waves

- `able()` is who counts: in the fight, alive, able to act, not fixed. A fighter who fled is not able but is in
  `seen`; `defeat` and `escape` need `seen` and `fled`, which is why `note()` runs on every join, not once at the
  start.
- `check_outcome()` runs after every played or skipped turn and at each round start (`survive` and `round` triggers
  depend on the round beginning). `protect` is the one objective that **loses** for its side.
- `due_waves()` returns each wave once (`waves_done` holds indexes); a wave arrives in `bring_wave()`, placed at its
  `at`, else the nearest free cell (Chebyshev, then nearest the map's centre), else its `zone`.
- **State is saved with the fight.** `ScenarioState` is the `scenario` record of `fight.state` (version 4 and up):
  everything is keyed by fighter id, with `names` (id to name) so an outcome can still name someone gone from the
  scene. `migrate_state()` rewrites an old name-keyed state through the fight's name index; a name it can't map is
  dropped. A resume keeps the saved turn order and actor and the scenario state; it never re-rolls initiative or
  restarts the waves. `undo` takes the scenario state back with the turn (the `turns` and `scenario` records are part
  of the state, `docs/dev/ui.md`).
- `done` means play went on after an outcome: no objective is checked again (the player chose to continue). A
  tournament's high-risk match uses `aftermath*` for the extra turns after the outcome; the cycle is fixed at the
  outcome so each extra round starts from the same order.
- The summary line of an outcome follows the narration rule: words, no digits (`docs/dev/narration.md`).

## Tournaments

- **Entrants versus fighters.** The schedule, draw, table and bracket speak entrants (a participant is an entrant of
  one, a team of its members); statuses, control, sheets and recovery speak fighters, by id. Names are numbered across
  the whole tournament ("Wolf", "Wolf 2") and unique, which the state relies on for display only.
- **One seed, counted draws.** Draw number k uses `random.Random(f"{seed}:{k}")`; the state stores `draws`, so a
  loaded state continues exactly as one that never stopped. Never share a generator across draws, and make a new draw
  only through `draw_stage()`. A tournament without a seed gets a random one, recorded in the state.
- **The state file** is `tournament.json` in the tournament's folder beside each match's fight folder;
  `TournamentState.current` names the match under way. `--resume` on the folder shows the bracket, or reopens the
  match through `resumed_match_app()`, which keeps the saved settings (the high-risk lethality is laid over a fresh
  match's settings by `match_app()`, never on a resume). A recorded match is not undoable past its start
  (`saved_match()` reads the tournament record).
- **Recovery between rounds** (`recover()`): half max HP back, knockdowns heal one a round, the dead forfeit; with
  `full_recovery` everyone starts fresh, except a death in a high-risk round, which sticks (`killed`).
- **A match with no outcome** by `round_limit` is decided by the referee: the larger share of max HP (`side_share()`,
  a dead fighter is below anyone alive), then a coin (`tiebreak()` on the state's seeded generator). A side that can't
  field anyone loses by walkover.
- **Eligibility.** Knockouts take 2, 4, 8, 16 or 32 entrants, round robins 3 to 16; every team the same size, at
  least 2; each round's scenario needs slots for both sides at the team size; one scenario per round (log2 of the
  entrants, one per matchday, one per playoff round). The editor's help text is `FIELD_HELP`, which the manual's
  generated reference reads: a new field needs its entry, or `generate.py` refuses.
- **Old states load.** `migrate_state()` (no `version`: fighters by name) rekeys status, control, killed and each
  match's fighters through the record's ids. `STATE_VERSION` moves only with a format change and a migration.
- **Unattended AI tournaments** run the same loop with every entrant on auto; the pause switch is one flag carried
  from the bracket into each match and back, so a test that sets it never needs the clock (`ManualTimers`,
  `docs/dev/testing.md`).

## Tests

`tests/test_objectives.py`, `tests/test_scenarios.py` (the lint, and every shipped scenario legal), `tests/test_tournaments.py`
(no Textual), `tests/test_tournament_screens.py`, `tests/test_editor_tournaments.py`, `tests/test_moved_links.py`.
