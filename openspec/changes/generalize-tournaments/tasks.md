## 1. Engine: files, entrants and eligibility

- [ ] 1.1 `schema.Tournament`: `format` (`knockout` default, `round_robin`), `full_recovery` (default false),
  `playoff` (2, 4, 8; round robin only: "playoff: only a round robin has a playoff"), `playoff_rounds`, `teams`
  (`TournamentTeam`: `name`, `members` of `TournamentParticipant`, at least 2) beside `participants` (exactly one);
  member messages prefixed "teams N: members M: "; `S.TOURNAMENT_FIELDS` and the team fields for the manual
- [ ] 1.2 `T.load_tournament()`: `record["entrants"]` ([{name, members}]; a participant is an entrant of one) and the
  fighters numbered across the whole tournament; old files load as a knockout of participants
- [ ] 1.3 `balance.tournament_errors()`: entrant counts per format (knockout: power of 2, 2 to 32; round robin: 3 to
  16), rounds per format ("rounds: 5 participants need 5 matchdays, got 4"), playoff size and rounds, equal team sizes
  ("teams: every team needs the same number of members (2, 3)"), team names unique and not a fighter's name, every
  member's sheet / creature; `scenario_tournament_problems(..., team_size=)` ("needs 2 slots on each of two sides")
  for `rounds` and `playoff_rounds`
- [ ] 1.4 Fixtures in `tests/fixtures/data/`: a team-sized scenario (two slots per side on the default arena), a
  round-robin tournament of participants, a team tournament; tests for every spec scenario of "Tournament files",
  "Eligible scenarios" and "Tournament files are validated"

## 2. Engine: schedule, table, playoffs

- [ ] 2.1 Stages get `kind` (`knockout`, `matchday`, `playoff`; "knockout" on load when missing); a match's `slots`
  are entrants, plus `fighters` ({entrant: [fielded fighters]}) when it opens
- [ ] 2.2 The round-robin schedule: entrants shuffled once by `rng()`, the circle method, a bye for an odd count,
  stored in the state (`schedule`); each matchday drawn into a stage (side order by coin) when the previous one ends;
  tests: everyone meets everyone once, one bye each, replayed with the same seed
- [ ] 2.3 `T.table(state)`: played / won / lost / points, head-to-head among the tied, then a coin drawn once when
  the table is final (stored as `tiebreak`), by name while matchdays remain; tests for the two table scenarios and a
  reload
- [ ] 2.4 Playoffs: the top `playoff` seeded in bracket order (1 v 4, 2 v 3; 1 v 8, 4 v 5, 2 v 7, 3 v 6), the better
  seed on the first slot side, winners of consecutive matches paired after; the winner of the final wins; without a
  playoff the table's top wins; `stage_label()` for matchdays and playoff rounds

## 3. Engine: recovery, walkovers, team matches

- [ ] 3.1 `full_recovery`: `open_match()` starts every fighter fresh (`R.fresh_status()`); `status` still records how
  they left each match
- [ ] 3.2 Partial recovery: `T.recover(status, downed=)` keeps `wounded` and `knockdowns` when downed; each match
  records the fielded fighters' knockdowns at its start (`start_knockdowns`); every fighter of every entrant still in
  recovers when a stage ends (the bye included); tests for "A hurt winner", "A winner below zero", "A wound for one
  match", "Out cold is not a wound", "Fresh every match"
- [ ] 3.3 Dead fighters: a team fields its living members on its side's first slots; an entrant with nobody to field
  forfeits by walkover (no fight folder, `how` "walkover", the text without digits; both empty: the coin), resolved as
  soon as the stage is drawn or the last fighter dies; tests for the two "Dead fighters forfeit" scenarios and a
  knockout's dead winner
- [ ] 3.4 Team matches: `open_match()` returns every fielded fighter's file, name and side in slot order;
  `winner_of()` to the entrant; `T.tiebreak()` on the mean share of max HP per side (dead `DEAD_SHARE`), then the
  coin; control per fighter (`set_control()` unchanged, keyed by fighter)
- [ ] 3.5 An engine-level test (no TUI) playing a round robin of four with a playoff of 2, and a team knockout of four
  teams of two, with the AI to their winners, checking `tests/invariants.py` in every match and the recovery rules
  between stages; old-state load test (a state without `kind` / `schedule`)

## 4. Fight screen

- [ ] 4.1 `MatchApp` / `Match`: entrants and their fighters, several fighters per side through `scenario_setup()`
  (fewer files than slots: the side's first slots), sub-title with the matchday or playoff stage, the intro naming
  the entrants, `note_control()` over every fielded fighter, the referee over the two sides' fighters
- [ ] 4.2 `TournamentApp`: a round robin's table (`#table`, the playoff line) beside the current matchday's matches
  and bye; playoff columns as for a knockout; walkovers shown as such; `#people` lists fighters, "<team> · <fighter>"
  for teams; sub-titles; `play()` never opens a walkover
- [ ] 4.3 TUI tests (`tui_fight`) in `tests/test_tournament_screens.py`: "A round robin's table", "Teams in the list",
  "A team match", an all-AI round robin with a playoff running to its winner (`p` on the first bracket), quit and
  resume mid round robin; `tests/stress.sh 3`
- [ ] 4.4 `FightApp` and `TournamentApp` within the CBO bounds (`test_class_coupling_bound`)

## 5. Editor

- [ ] 5.1 `TournamentForm`: format (`Select`), full recovery (`Tick`), playoff (`Select`: none, 2, 4, 8; round robin
  only) and playoff rounds, the rounds-needed line per format; participants or teams (add / rename / remove a team,
  its members like participants), switching mode with entrants present asks first; the scenario picker checks
  eligibility with the team size
- [ ] 5.2 TUI tests (`tui_editor`) in `tests/test_editor_tournaments.py` for the editor spec's scenarios ("Matchdays
  follow the format", "Teams pick team-sized scenarios", the existing three still passing); `EditorApp` at CBO 15 or
  less; `tests/stress.sh 3`

## 6. Data and docs

- [ ] 6.1 Shipped data: two team-sized scenarios in `data/scenarios/` (two slots per side), a round robin with a
  playoff and a team tournament in `data/tournaments/`, lint clean (`tests/test_shipped_data.py`)
- [ ] 6.2 `docs/manual/tournaments.md`: formats, the table and playoffs, teams and team-sized scenarios, recovery
  with and without `full_recovery`, dead fighters forfeiting; rerun `uv run python docs/manual/generate.py` (the
  tournament fields: `format`, `full_recovery`, `teams`, `playoff`, `playoff_rounds`); screenshots: rerun `bracket`
  and `editor-tournament`, add a `bracket-round-robin` recipe to `docs/manual/screenshots.py` and run it
- [ ] 6.3 `docs/dev/scenarios.md` (tournaments: entrants, the schedule, the table, playoffs, recovery modes,
  walkovers, the state's new keys), `docs/dev/fight-screen.md` (`MatchApp` with teams, the bracket's table),
  `docs/dev/editor.md` (the form's new fields and teams)
- [ ] 6.4 `uv run python tests/select.py --run`; `ruff format --check .` and `ruff check .` clean; pyscn B or better,
  every function at complexity 19 or less
