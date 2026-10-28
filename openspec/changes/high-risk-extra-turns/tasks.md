## 1. File format and lint

- [ ] 1.1 `schema.py`: `TournamentRound.high_risk: int = 0`, 0..`HIGH_RISK_MAX` (10), a before-validator reading `true`/`false` as 1/0; `S.round_high_risk(item)` returns the int (0 for a string). Errors stay prefixed "rounds N: " / "playoff_rounds N: ".
- [ ] 1.2 `tournament.FIELD_HELP["rounds"]` / `["playoff_rounds"]`: `high_risk` is a number of extra turns per fighter (0 to 10; `true` is 1); rerun `uv run python docs/manual/generate.py`.
- [ ] 1.3 Tests (`tests/test_tournaments.py`, `TestHighRiskFiles`): `2` read as 2; `true` as 1, `false` and `0` as a normal round; `11` and `-1` refused with "rounds 1: ..."; `{"high_risk": 1}` without a scenario refused.

## 2. Tournament state

- [ ] 2.1 `load_tournament()`: `high_risk_rounds` / `high_risk_playoff_rounds` hold ints; `normalized()` turns saved bools into 1/0 (and fills 0 for older records).
- [ ] 2.2 Stages record the int at the draw; `round_high_risk(si)` / `stage_high_risk(si)` return `int(...)` (a stage saved with `true` reads 1). `open_match()`'s `high_risk` is the int; `lethal` and `killed` keep working on its truthiness.
- [ ] 2.3 Tests (`TestHighRiskState`): a stage drawn from a round with 2 keeps 2 through a save and load; an old state with `"high_risk": true` on a stage reads 1.

## 3. The match

- [ ] 3.1 `objectives.ScenarioState`: `aftermath_cycle` (`list[str] | None`) and `aftermath_left` (int, default 0), in `to_json()` / `from_json()` (missing: None / 0).
- [ ] 3.2 `fight_tournament.py`: number words up to `HIGH_RISK_MAX`, `turns_words(n)`; `HIGH_RISK_INTRO` and `AFTERMATH_START` take N in words; `AFTERMATH_END` singular for 1, "The extra rounds are over." for more.
- [ ] 3.3 `MatchApp.start_aftermath()`: sets `aftermath` and `aftermath_cycle` to the rotation and `aftermath_left` to N - 1, the start line with N; when the list runs out with rounds left, refill it from `aftermath_cycle` (dead and gone dropped), decrement `aftermath_left`, log the start line with the rounds left (this one included), go on; else `end_aftermath()`. Keep functions at pyscn complexity 19 or less (a refill helper) and `FightApp` coupling as it is.
- [ ] 3.4 Tests (`tests/test_tournament_screens.py`, `tui_fight`, `ScriptedRNG`, waiting through `tests/tui.py`): a duel with two extra turns → intro wording, both start lines, blue skipped / red plays twice, "The extra rounds are over.", recorded after; quit in the first extra round and resume → the same fighters left, then the second round; blue dies in the first extra round → the match ends at once; an unattended match with two extra turns goes back to the bracket after the second; the existing one-extra-turn tests still pass unchanged (an old fight folder without `aftermath_cycle` / `aftermath_left` ends after its current extra round).

## 4. Editor and start menu

- [ ] 4.1 `editor_tournaments.py`: the round row's "high risk" `Tick` becomes a compact integer `Input` "extra turns" (0..10, named `risk<kind>:<i>`, disabled on a row with no scenario); a valid change writes `{"scenario", "high_risk": N}` or the plain string for 0; an invalid value isn't written; `pick_round()` keeps N; `true` in the file shows 1. The tournament preview in the editor says "(high risk, N extra turns)" for N > 1.
- [ ] 4.2 `fight_start.py`: the start menu's summary says "(high risk)" for 1 and "(high risk, N extra turns)" for more.
- [ ] 4.3 Tests (`tests/test_editor_tournaments.py`, `tui_editor`): type 2 and save → `"high_risk": 2`; 0 and save → the plain string; a file with `true` opens showing 1 and saves `1`; changing the scenario keeps the number; `12` isn't written. Rename/adapt `test_the_high_risk_switch`.

## 5. Data, docs and checks

- [ ] 5.1 Shipped data: the Back Alley Cup's final (`data/tournaments/9dbe5c5f-312e-457a-b7af-6e812a1f314c.json`) written `"high_risk": 1`. Fixtures that use `true` stay (they cover the coercion).
- [ ] 5.2 Manual: `docs/manual/tournaments.md` (High-risk rounds: the number, N extra rounds, the log lines, `true` = 1; the field reference; "In the editor": the extra turns field); rerun `uv run python docs/manual/generate.py` and `uv run python docs/manual/screenshots.py --only editor-tournament`.
- [ ] 5.3 `docs/dev/scenarios.md`, "High-risk rounds": the int, `HIGH_RISK_MAX`, the coercion, `aftermath_cycle` / `aftermath_left` and the refill.
- [ ] 5.4 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better), then `uv run python tests/select.py --run`. No AI decision changes: no snapshot refreeze, no rating rerun.
