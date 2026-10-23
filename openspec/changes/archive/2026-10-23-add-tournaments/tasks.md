## 1. Engine: files and eligibility

- [x] 1.1 `paths.TOURNAMENTS`; `schema.Tournament` and `TournamentParticipant` (one of `sheet`/`creature`, `auto`,
  `seed`, `round_limit`); `tournament_errors()` wrapper like `scenario_errors()`
- [x] 1.2 `src/fights/engine/tournament.py`: `load_tournament(path)` (sheets resolved like presets, scenarios like
  `--scenario`, names numbered), `tournament_catalog(folder)`; `balance.scenario_tournament_problems(sc)` and
  `balance.tournament_errors(data, ...)`
- [x] 1.3 Fixtures under `tests/fixtures/data/tournaments/` (and an eligible two-slot scenario fixture if none fits);
  tests from the specs: files, power of 2, rounds count, eligibility (each rule), lint messages

## 2. Engine: draw, matches, recovery, state

- [x] 2.1 `draw()` and the slot coin from one seeded generator in a fixed order; replay test
- [x] 2.2 `winner_of(outcome, sides)` (win / lose), `stalled(chars)`, `tiebreak(chars, rng)` with the referee's text
  (no digits: the summary check)
- [x] 2.3 `recover(status)` per the spec (the two spec scenarios as tests, plus every key cleared)
- [x] 2.4 `TournamentState`: to/from JSON, the generator position replayed on load, saved at match start, outcome and
  between rounds; the tournament folder and per-match fight folders under `paths.LOGS`
- [x] 2.5 `control` in the state ({name: "ai" | "player"}, from `auto` and `--auto`), `set_control(name, who)`
  saving at once; tests: starting control, a change carried to the next match, kept across save and load
- [x] 2.6 An engine-level test that plays a 4-participant tournament with the AI to its winner (no TUI), checking the
  invariants of `tests/invariants.py` in every match and the recovery between rounds

## 3. Fight screen

- [x] 3.1 `FightApp(match=...)`: sub-title stage and match, outcome recorded in the tournament state, "Enter: back to
  the bracket", `K` refused, the tiebreak as an outcome (stall check after each turn, `round_limit` at a round's start)
- [x] 3.2 In a match: `A` and the sides screen keep working and write each participant's change to the tournament
  state at once; the sides screen refuses a participant's side change ("sides are set by the match")
- [x] 3.3 `src/fights/ui/fight_tournament.py`: `TournamentApp` (bracket columns, the next match, HP, who controls each
  participant), Enter / `a` (selected participant) / `A` (everyone) / `q`,
  the match loop (bracket app, then match app, then bracket), auto start after `--delay` when both are auto and
  return after the outcome, any key pauses
- [x] 3.4 `fight.py`: `--tournament NAME|PATH`, `--tournaments DIR`, `--seed`, `--auto` for participants; `--resume`
  on a tournament folder (bracket or the unfinished match)
- [x] 3.5 TUI tests (`tui_fight`): an all-auto 2-participant tournament runs to its winner; `K` refused in a match;
  taking control mid-match (carried to the next match); `a` at the bracket stops the automatic start; the side lock;
  quit and resume at the bracket and mid-match; `tests/stress.sh 3`
- [x] 3.6 Keep `FightApp` at CBO 15 or less (`test_class_coupling_bound`)

## 4. Editor

- [x] 4.1 `TournamentDoc` in `editor_docs.py`, `load_tournaments()`, `--tournaments DIR`
- [x] 4.2 `src/fights/ui/editor_tournaments.py`: `TournamentForm` (name, seed, round limit, participants with add /
  remove / move / starting control, rounds with the scenario picker: eligible first, ineligible with their problem, not pickable),
  the rounds-needed line, lint on save; New / Copy / Delete through `dispatch()`
- [x] 4.3 TUI tests (`tui_editor`) for the three editor scenarios; `EditorApp` at CBO 15 or less; `tests/stress.sh 3`

## 5. Data, docs

- [x] 5.1 A shipped tournament in `data/tournaments/` (four roster fighters, death match then the bridge, if the bridge
  is eligible; else death match twice), lint clean (`tests/test_shipped_data.py` loads and lints tournaments)
- [x] 5.2 `docs/manual/tournaments.md` (playing, writing, the editor), linked from `docs/manual/README.md`;
  `docs/manual/generate.py` gains the tournament fields and the bracket keys; screenshots of the bracket and the
  tournament form (`docs/manual/screenshots.py`); rerun both scripts
- [x] 5.3 `docs/dev/scenarios.md` (tournaments section: module, state, eligibility), `docs/dev/fight-screen.md` (match
  mode, `TournamentApp`), `docs/dev/editor.md` (the form); `CLAUDE.md` commands block gets the `--tournament` line
- [x] 5.4 `uv run python tests/select.py --run`; ruff format/check clean; pyscn B or better, every function at
  complexity 19 or less
