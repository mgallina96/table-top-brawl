## Why

Tournaments are knockout only, one fighter against one: half the field plays a single match, and a cast can't fight
as crews. A round robin (everyone meets everyone, a table, optionally playoffs) and team tournaments (crews fighting
together in one scenario) make tournaments a fuller game mode on the same pieces: scenarios, the fight screen, the AI.

## What Changes

- **Formats**: a tournament's `format` is `knockout` (today's, the default) or `round_robin`. A round robin schedules
  every entrant against every other one over matchdays (a bye each matchday when the count is odd), one scenario per
  matchday in `rounds`; a win is a point (a match always has a winner), and the table ranks entrants by points, then
  head-to-head among those tied, then a seeded coin. Without playoffs the top of the table wins.
- **Playoffs**: a round robin's optional `playoff` (2, 4 or 8) sends the top of the table into a knockout with its
  own `playoff_rounds` (one scenario per playoff round), seeded by the table (1 v 4, 2 v 3; 1 v 8, 4 v 5, 2 v 7,
  3 v 6), the bracket fixed by those seeds.
- **Teams**: a tournament lists either `participants` (one fighter each, as today) or `teams` (each a `name` and
  `members`, every team the same size, at least 2). A team match is one scenario with both teams in it: its slots
  hold the two teams (as many slots per side as a team has members), the side the outcome names wins for its team.
  Teams work in both formats. Control stays per fighter, never locked.
- **Recovery**: `full_recovery` (default false) for every format.
  - On: every match starts everyone fresh (full HP and stamina, no condition); a death doesn't carry over.
  - Off (today's knockout recovery, generalized): between rounds or matchdays each fighter still in gets half their
    max HP back (from 0 if below), full stamina and loses every condition, with two exceptions. A fighter knocked
    down in the match they just played keeps `wounded` and their knockdowns into their next match only: if they are
    not knocked down in it (they win, or lose without going down, unconscious for instance), the wound is cleared
    after it. A dead fighter forfeits: each of their later matches is a walkover for the other side (a team plays on
    without its dead members, and forfeits when none is left).
  - **BREAKING** (behaviour): a knockout winner knocked down in their match now keeps `wounded` into the next round
    (today every condition is cleared), and a dead knockout winner (won by an objective) forfeits the next round.
- **The bracket screen** shows a round robin as its table (played, won, lost, points) and the current matchday's
  matches, then the playoff bracket; a team tournament lists the fighters still in grouped by team. Keys are
  unchanged (Enter, `a`, `A`, `p`, `q`).
- **The editor's tournament form** gains the format, full recovery, the playoff size and its rounds, and teams (add,
  rename, remove a team; add, remove, reorder its members); the round count it asks for follows the format (log2 of
  the entrants for a knockout, a matchday per round of the schedule for a round robin), and the scenario picker
  checks eligibility for the team size.
- **The manual**: the tournaments page covers the formats, playoffs, teams and recovery; the generated fields and the
  screenshots are redone.

## Capabilities

### New Capabilities

(none: everything extends `tournaments`)

### Modified Capabilities

- `tournaments`: files (format, teams, full recovery, playoff), eligibility for teams, the round-robin schedule and
  table, playoffs, team matches, recovery (full or partial, wounds for one match, dead fighters forfeiting), the state.
- `fight-screen`: the bracket screen for a round robin (table, matchday, playoff bracket) and for teams; a team match
  (the sub-title, the slots filled by a team).
- `editor`: the tournament form's new fields and teams.
- `data-validation`: the new fields' schema and lint (entrant counts per format, team sizes, playoff size and rounds,
  team-sized eligibility).
- `user-docs`: the tournaments page and its generated fields.

## Impact

- Changed: `src/fights/engine/schema.py` (`Tournament`: `format`, `full_recovery`, `playoff`, `playoff_rounds`,
  `teams`; `TournamentTeam`), `src/fights/engine/tournament.py` (entrants, the schedule, the table, playoffs, recovery
  modes, walkovers, team matches, the state), `src/fights/engine/balance.py` (`tournament_errors()`,
  `scenario_tournament_problems()` with a team size), `src/fights/ui/fight_tournament.py` (the bracket screen's table
  and teams, `MatchApp` with several fighters per side), `src/fights/ui/editor_tournaments.py` (the form),
  `src/fights/fight.py` (only if `scenario_setup()` needs to take several sheets per side: it already fills slots in
  order).
- Data: shipped tournaments keep loading (knockout of participants is the default); a round-robin and a team example
  are added to `data/tournaments/`, with team-sized scenarios (two slots per side) in `data/scenarios/`; fixtures in
  `tests/fixtures/data/`.
- Docs: `docs/manual/tournaments.md` (and generated fields, the `bracket` and `editor-tournament` shots, a new
  round-robin bracket shot), `docs/dev/scenarios.md`, `docs/dev/fight-screen.md`, `docs/dev/editor.md`.
- No AI change (`tests/test_frozen_ai.py` unchanged), no change to single fights or scenarios.
