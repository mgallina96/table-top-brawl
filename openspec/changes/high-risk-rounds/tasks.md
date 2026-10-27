## 1. File format and lint

- [ ] 1.1 `schema.py`: `TournamentRound(Strict)` (`scenario: Text`, `high_risk: bool = False`); `Tournament.rounds` and `playoff_rounds` items `Text | TournamentRound`; helpers `S.round_scenario(item)` and `S.round_high_risk(item)` for either form; errors on an object prefixed "rounds N: " / "playoff_rounds N: ".
- [ ] 1.2 `balance.tournament_errors()`: resolve and check each round's scenario through `S.round_scenario()` (same messages as for a string).
- [ ] 1.3 `filenames.py` migration: rewrite a stem-named round inside an object entry too.
- [ ] 1.4 `tournament.FIELD_HELP["rounds"]` / `["playoff_rounds"]`: say an entry may be `{"scenario", "high_risk"}`; rerun `uv run python docs/manual/generate.py`.
- [ ] 1.5 Tests (`tests/test_tournaments.py`): a string round and an object round load the same scenario; `high_risk` read per round and playoff round; `{"high_risk": true}` refused with "rounds 1: ..."; an unknown key refused; the migration rewrites an object round's stem (`tests/test_filenames.py`).

## 2. Tournament state

- [ ] 2.1 `load_tournament()`: `high_risk_rounds` and `high_risk_playoff_rounds` (bools); `normalized()` fills them for old records.
- [ ] 2.2 Stages record `high_risk` at the draw (`_knockout_stage()`, `_matchday_stage()`, `_playoff_stage()`); `stage_high_risk(si)` reads it with `.get()`.
- [ ] 2.3 `TournamentState.killed` (saved, default empty); `record_result()` adds every fighter of a high-risk match whose status is dead; `fielded()` with full recovery leaves out `killed`; `walkovers()` runs with full recovery too.
- [ ] 2.4 `open_match()` returns `high_risk` and `lethal` (`{fighter: "dead"}` for every fielded fighter of a high-risk match, else `{}`).
- [ ] 2.5 Tests (`tests/test_tournaments.py`, no Textual, `tournaments/back_alley_cup.json`-style tmp records with a high-risk round of `tournament_duel`): the stage's `high_risk` survives a save and load; `open_match()`'s `lethal`; with full recovery a fighter recorded dead in a high-risk match is not fielded and their match is a walkover (participants), or their team plays short (teams, `crew_cup.json`); the same death in a normal round with full recovery comes back fresh; an old state (no `high_risk`, no `killed`) loads and plays.

## 3. The match

- [ ] 3.1 `objectives.ScenarioState.aftermath` (`list[str] | None`, in `to_json()` / `from_json()`).
- [ ] 3.2 `MatchApp` (`src/fights/ui/fight_tournament.py`): on a fresh match put `lethal` into `app.lethal` after the slot lethality (not on resume); the sub-title's " · high risk" and the intro line.
- [ ] 3.3 `MatchApp.finish_scenario()` in a high-risk match: keep the outcome, set `sc.done`, fill `sc.aftermath` (the order from the next fighter round to the one who just acted), log "High risk: one more turn each before the match ends.", play on; each turn taken or skipped pops its fighter (the dead and buried dropped); when empty log "The extra round is over.", end the match, `record_result()` with the statuses now, the outcome hint and the unattended return. `scenario_tick()` does nothing during the aftermath; a referee call on `T.stalled()` skips it, one at the round limit plays it. Keep functions at pyscn complexity 19 or less and `FightApp` coupling as it is (the code lives in `fight_tournament.py`).
- [ ] 3.4 Bracket: " · high risk" after a high-risk stage's title (knockout column, matchday header, playoff column).
- [ ] 3.5 Tests (`tests/test_tournament_screens.py`, `tui_fight`, `ScriptedRNG`, waiting through `tests/tui.py`): a high-risk duel's AI attacker hits a downed defender (no "already down" penalty) during the match; the outcome on red's turn → the log line, blue skipped, red's extra turn, "The extra round is over.", then the match recorded with blue's status after it; a death in the extra turn recorded and the dead fighter out of the bracket list; quit during the aftermath and resume → the same fighters left to play; a bleeding downed fighter loses HP on their skipped extra turn (and dies when it takes them below -max/2); a stalled referee call ends with no extra round; an unattended high-risk match goes back to the bracket after the extra round; the bracket's "Final · high risk"; a normal round unchanged (no extra round).

## 4. Editor

- [ ] 4.1 `editor_tournaments.py`: a "high risk" `Checkbox` per round and playoff round row; writes the object form when on, the plain string when off; picking another scenario keeps it; `doc.rounds()` reads either form.
- [ ] 4.2 Tests (`tests/test_editor_tournaments.py`, `tui_editor`): switch on and save → object entry; off and save → string; a file with an object round opens with the switch on; changing its scenario keeps the switch.

## 5. Data, docs and checks

- [ ] 5.1 Shipped data: make the Back Alley Cup's final (`data/tournaments/9dbe5c5f-312e-457a-b7af-6e812a1f314c.json`, its last round) high risk. Don't touch `data/tournaments/0b0aa9d0-fac9-49a9-ada5-f5110516c1af.json` (the user's own edits). Add a fixture tournament with a high-risk round under `tests/fixtures/data/tournaments/` (e.g. `high_risk_cup.json`) if the tests want one.
- [ ] 5.2 Manual: `docs/manual/tournaments.md` (high-risk rounds: the file entry, lethality, the extra round, deaths that stick) and `docs/manual/editor.md` (the switch); rerun `uv run python docs/manual/generate.py` and `uv run python docs/manual/screenshots.py --only bracket` and `--only editor-tournament`.
- [ ] 5.3 `docs/dev/scenarios.md` tournaments section: `TournamentRound`, `round_scenario()` / `round_high_risk()`, the stage's `high_risk`, `killed`, `open_match()`'s `lethal`, `ScenarioState.aftermath` and the `MatchApp` flow.
- [ ] 5.4 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better), then `uv run python tests/select.py --run`. No AI decision changes: no snapshot refreeze, no rating rerun.
