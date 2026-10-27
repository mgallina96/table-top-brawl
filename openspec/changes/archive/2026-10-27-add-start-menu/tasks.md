## 1. Saved runs

- [x] 1.1 `fight_start.saved_runs(logs)`: the top-level fight (`fight.settings`) and tournament (`T.STATE_FILE`)
  folders, newest first, `cli` skipped; {path, kind, name, started, progress, error}; a folder that can't be read
  listed with its reason
- [x] 1.2 Tests (no TUI) on folders built in `tmp_path` (a free fight, a scenario fight at round 4, a tournament with
  a next match, a finished tournament, a broken `fight.settings`, a `cli` folder, a loose `.txt` log): kinds, names,
  order, progress text, the broken one's reason

## 2. The menu app

- [x] 2.1 `src/fights/ui/fight_start.py`: `StartApp` (header "Brawl" / "start", `#menu` with New fight / New
  scenario / New tournament then the saved runs, `#detail`, Enter / `q` / ctrl+q / `?`, `HELP_GROUP` "Start"),
  `run()` returning a `Choice` or None
- [x] 2.2 `FighterPickScreen`: sheets (`sheet_options()`) ticked once each, creatures with a count, Enter with at
  least two ("pick at least two fighters"), Esc back
- [x] 2.3 `TournamentPickScreen`: `T.tournament_catalog()` with `balance.tournament_errors()` (unusable dimmed with
  the first error), the summary pane, Enter starts, Esc back
- [x] 2.4 `fight.main()`: the menu when nothing on the command line says what to play; each `Choice` run through the
  existing paths (`--resume`, the free fight with `--maps`, `run_scenario()` with the picker, `FT.run_tournament()`),
  then the menu again; no usable scenario: the menu says so; the command line unchanged
- [x] 2.5 TUI tests (`tui_fight`) in `tests/test_start_menu.py` for every scenario of the fight-screen delta (bare
  fight, the command line skipping it, newest first, going on with a fight, a broken folder, two sheets and a wolf,
  not enough fighters, starting a cup, a fight then the menu), plus two fights in a row from the menu (no state
  leaking) and the scenarios delta's "Picking and filling" through "New scenario"; `tests/stress.sh 3`
- [x] 2.6 `FightApp` still at CBO 15 or less; `StartApp` and its screens under CBO 20

## 3. Docs

- [x] 3.1 The manual: getting started and playing pages start from the menu (resume, new fight / scenario /
  tournament; the options as shortcuts), the tournaments page's "playing one" from the menu; `README.md`'s "uv run
  fight" line; rerun `uv run python docs/manual/generate.py` (the "Start" keys); a `start-menu` recipe in
  `docs/manual/screenshots.py` (a logs folder built for the shot) and run it
- [x] 3.2 `docs/dev/fight-screen.md`: `fight_start.py` (`StartApp`, `saved_runs()`, `Choice`, the loop in `main()`)
- [x] 3.3 `uv run python tests/select.py --run`; `ruff format --check .` and `ruff check .` clean; pyscn B or
  better, every function at complexity 19 or less
