## Why

Every tournament match is one entrant against another, so a cast can only meet in duels. Free-for-alls and obstacle courses are already in
the game but can't be part of a tournament.

## What Changes

- **Free for all** (`format: free_for_all`): everyone fights in every match, each on a side of their own. Points by who went down when, on
  the ladder 0, 1, 2, 3, 5, 8, 13, 21...: the first down gets 0. A points table over the rounds decides the tournament.
- **Teams free for all:** the same format with `teams`, all at once. A team is placed when its last member falls.
- **Agility** (`format: agility`): each participant runs the round's course alone; the fewest turns places first, on the same ladder.
  Who doesn't finish gets 0.
- **Mixed** (`format: mixed`): each round says its `type`: `duel`, `free_for_all`, `agility` or `random_teams` (teams drawn for that round
  alone, of the round's `team_size`). One individual table. The winners of a duel or random-teams round share what a free for all would
  have paid in total, so every round weighs about the same.
- **The bracket, the match, the editor and the start menu** show and edit the new formats.
- **Clean but torn:** between rounds a fighter's gore marks (blood, burns, acid, poison) go and the tears in their clothes stay, adding up to
  the end of the tournament. In every format, knockouts and round robins included, with full recovery or without.
- **Shipped content:** slot versions of some free-for-all scenarios, and a tournament of each new kind.

Otherwise knockouts and round robins don't change, nor do their files or saves.

Not in this change: teams in agility or mixed tournaments, a playoff after a points table, heats for casts bigger than a scenario holds.

## Capabilities

### New Capabilities
- `points-tournaments`: the three formats, the ladder and the pot, the order of falling, the points table, and how the screens and the
  editor show them.

### Modified Capabilities
- `tournaments`: the file takes the new formats and a round's `type` and `team_size`; eligibility depends on the round's type; recovery cleans the soil and keeps the tears.
- `fighter-soil`: a tournament's recovery leaves no soil (it took off only as much as the HP it gave back).
- `torn-clothes`: tears last a whole tournament, with full recovery too (which dropped them).

## Impact

- Engine: `schema.py`, `balance.py` (the lint), `tournament.py` (stages, matches of any number of entrants, the table), `objectives.py`
  (`ScenarioState.fallen`).
- Presenters: `present/tournament.py`, `present/start/runs.py`, `present/editor/tnform.py`, `present/editor/tournaments.py`. No client change.
- `schemas/tournament.json`, `data/settings/modern-city/` (scenarios, tournaments), the manual, `docs/dev/scenarios.md`.
- Saves: additions only; `STATE_VERSION` stays 2.
