## Why

A tournament today is a sport: fighters stop at a downed enemy (the default lethality is `down`) and the match ends
the moment its objective is met, so nobody dies unless a sheet says `lethality: dead`. The author wants some rounds
to be blood rounds: a final in the pit where the winner may finish the loser off. A per-round "high risk" switch gives
that without touching the rules of a hit: death stays HP below -(max HP / 2), and the risk comes from fighters who
keep hitting a downed enemy and from one more turn each once the match is won.

## What Changes

- A `rounds` or `playoff_rounds` entry of a tournament file MAY be an object `{"scenario": "<ref>", "high_risk": true}`
  instead of a plain scenario reference (a plain string stays a normal round; old files load unchanged).
- In a high-risk match every fighter starts on lethality `dead`, over their sheet and the scenario slot. The sides
  screen can still change it per fighter during the match, as in any fight.
- After a high-risk match's outcome (an objective met, or the referee's call at the round limit) every fighter in it
  gets one more turn, in initiative order from the next one up to the fighter who just acted; downed and unconscious
  fighters skip theirs as usual (upkeep, bleeding). No objective is checked and no wave comes in that extra round.
  The winner is the one the outcome named; the statuses recorded in the tournament are those after the extra round.
  A match the referee calls because nobody can act has no extra round. Whether a fighter manages to reach or hit the
  downed enemy in that turn is up to the fight.
- No new death rule: a hit on a downed fighter kills them when it takes them below -(max HP / 2), as today.
- A fighter killed in a high-risk match stays dead for the rest of the tournament even with `full_recovery` (their
  entrant plays short or forfeits by walkover, as without full recovery); the living still come back fresh.
- The bracket marks a high-risk round or matchday ("Final · high risk"), the match's sub-title and intro say so, and
  the log says when the extra round starts and when the match ends after it.
- The editor's tournament form gets a "high risk" switch on each round and playoff round row.
- Shipped data: the Back Alley Cup's final (Death Match (no waves)) becomes high risk.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `tournaments`: round entries may be high risk; lethality and the extra round in a high-risk match; deaths in a
  high-risk round stick through full recovery.
- `fight-screen`: the bracket's high-risk mark; the match's extra round, its log lines, and going back to the bracket
  after it.
- `editor`: the high-risk switch on each round row.

## Impact

- `src/fights/engine/schema.py` (`Tournament.rounds` / `playoff_rounds` items, a `TournamentRound` model),
  `src/fights/engine/balance.py` (`tournament_errors()` reads both forms), `src/fights/engine/tournament.py`
  (`load_tournament()`, stages, `open_match()`, `record_result()`, `fielded()`, `walkovers()`, `FIELD_HELP`),
  `src/fights/engine/objectives.py` (`ScenarioState.aftermath`), `src/fights/ui/fight_tournament.py` (`MatchApp`,
  the bracket), `src/fights/ui/editor_tournaments.py`.
- No change to `resolve.py`'s rules or to the AI's decisions (lethality is an input it already reads): no snapshot
  refreeze, no rating rerun.
- Saved tournament states load as before (stages without `high_risk` are normal; no `killed` list is an empty one).
- Manual: `docs/manual/tournaments.md`, `docs/manual/editor.md` (tournament form); shots `bracket`,
  `editor-tournament`.
