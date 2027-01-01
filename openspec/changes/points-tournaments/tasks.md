## 1. Room for other matches

- [ ] 1.1 `tournament.py`, `present/tournament.py`: `decided(match)` instead of the reads of `winner`; `members()` and `fielded()` by stage; `entrant_sides()`, `line_up()`, the titles and the bracket's text for any number of entrants. No behaviour change: `tests/test_tournaments.py` and `tests/test_tournament_screens.py` pass as they are
- [ ] 1.2 `objectives.py`: `ScenarioState.fallen` and its update in the scenario tick, only when the match asks for it; saved, resumed, undone. Tests for "The order of falling"

- [ ] 1.3 `recover()` drops the soil; a match with full recovery starts from a fresh status with the fighter's rips. Update the two old tests in `tests/test_soil.py` that expect soil left after a recovery; tests for the `fighter-soil`, `torn-clothes` and "Recovery between rounds" deltas

## 2. Files and lint

- [ ] 2.1 `schema.py`: the formats, `type` and `team_size` of a round, sizes and round counts, the messages; `FIELD_HELP`; rerun `schemas/generate.py`
- [ ] 2.2 `balance.py`: eligibility by round type (`scenario_tournament_problems()` and its callers take the type, the entrants and the team size)
- [ ] 2.3 Fixtures: `tests/fixtures/data/scenarios/tournament_free_for_all.json` (six sides), `tournament_course.json` (on `course.json`), and a tournament of each format in `tests/fixtures/data/tournaments/`
- [ ] 2.4 Tests for "The points formats", "Scenarios for each type" and the `tournaments` delta

## 3. The engine

- [ ] 3.1 The ladder, the pot and the shares as plain functions; tests for "The ladder and the pot"
- [ ] 3.2 Drawing a stage by type: the free for all's sides, the runs' order, duels with byes, random teams; skipped rounds
- [ ] 3.3 Recording a match of any type (`places`, a run's turns or not finished, `done`), a stage's `points` at its end; the points table, its coin, the winner; recovery and the dead as in a round robin
- [ ] 3.4 Tests for "A free for all", "An agility round", "Duels and random teams in a mixed tournament" and "The points table", the seeds and a save and load halfway included

## 4. The screens

- [ ] 4.1 `MatchFight`: setup, intro, title, the referee for many sides, a run's limit, the record, the places logged at the outcome; the extra rounds of a high-risk free for all
- [ ] 4.2 `Bracket`: the points table, the round shown, left and right, the sub-title
- [ ] 4.3 `start/runs.py`: the summaries of New tournament and Resume
- [ ] 4.4 Tests on the harness for "The bracket of a points tournament" and "A match of a points tournament", an all-AI mixed tournament to its winner included (small fixtures, a fixed seed, a `round_limit`)

## 5. The editor

- [ ] 5.1 `editor/tournaments.py`, `editor/tnform.py`: the formats, free rounds, type and team size per round, the picker by type, the switches between formats
- [ ] 5.2 Tests for "Points tournaments in the editor and the start menu"

## 6. Content

- [ ] 6.1 Slot versions of the free-for-all scenarios on four maps (Park Square, Iron Gym, Rec Court, Rooftop): twelve slots, a side each, on the cells of the women's versions; one scenario with four sides of two slots for teams
- [ ] 6.2 Four tournaments in `data/settings/modern-city/tournaments/`: a free for all, a teams free for all, an agility one on Rooftop Run and The Gauntlet, a mixed one of six with a round of each type and full recovery; each with a `round_limit`
- [ ] 6.3 Each played once on the AI to its winner; `tests/test_shipped_data.py` green

## 7. Docs

- [ ] 7.1 The manual: `tournaments.md` (the formats, the ladder and the pot with a worked table, which scenarios fit, the editor), `editor.md` and `playing.md` where they name the formats; `map.md` where it says how long dirt and tears last; `docs/manual/generate.py`; new shots `bracket-points` and `editor-tournament-mixed` in `docs/manual/screenshots.py`, and `editor-tournament` rerun if the form moved
- [ ] 7.2 `docs/dev/scenarios.md`, "Tournaments": type not format, why `decided()`, downed as `able()` sees it, the one pot formula
- [ ] 7.3 `uv run ruff format . && uv run ruff check --fix .`, `uv run python tests/select.py --touched --run`
