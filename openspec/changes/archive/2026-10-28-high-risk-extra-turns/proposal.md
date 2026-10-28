## Why

A high-risk round gives every fighter exactly one more turn after the outcome. The author wants to set how long the
blood round runs on: one turn each for a quick finishing blow, more for a round where the loser really is at the
winner's mercy. A number of extra turns covers both, and today's switch is the case 1.

## What Changes

- A round entry's `high_risk` becomes a number of extra turns per fighter, 0 to 10: `{"scenario": "...",
  "high_risk": 2}`. 0 (or absent, or a plain string) is a normal round; 1 or more is a high-risk round (lethality
  `dead` for everyone, deaths that stick) whose fighters each get that many more turns after the outcome, i.e. that
  many extra rounds of the turn order. `true` is still read as 1 and `false` as 0, so existing files keep working
  (not **BREAKING**).
- The extra rounds play one after the other, each in the same order as today's single extra round (from the next
  fighter up to the one whose turn produced the outcome); the log says how many turns each are left at the start of
  each one, and when the last is over the match ends.
- The match's intro and log lines say the number in words ("two more turns each"). The bracket's " · high risk" mark
  is unchanged.
- A quit during the extra rounds resumes in the same extra round, with the same fighters still to play and the same
  number of rounds left.
- The editor's "high risk" switch on each round row becomes an "extra turns" number field (0 to 10); 0 writes the plain
  scenario reference, N writes `{"scenario": ..., "high_risk": N}`.
- Shipped data: the Back Alley Cup's final is rewritten `"high_risk": 1` (same behaviour).

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `tournaments`: a round entry's `high_risk` is a number of extra turns (true/false read as 1/0); a high-risk match
  plays that many extra rounds after its outcome.
- `fight-screen`: the match's intro and the extra rounds' log lines carry the number; resume mid-way; the unattended
  return comes after the last extra round.
- `editor`: the round row's number field replaces the switch.

## Impact

- `src/fights/engine/schema.py` (`TournamentRound.high_risk` an int 0..10 with true/false coerced,
  `S.round_high_risk()` returns the int), `src/fights/engine/tournament.py` (`high_risk_rounds` /
  `high_risk_playoff_rounds` and the stage's `high_risk` hold ints; old bools read as 1/0; `FIELD_HELP`),
  `src/fights/engine/objectives.py` (`ScenarioState` keeps the extra rounds left), `src/fights/ui/fight_tournament.py`
  (`MatchApp`'s aftermath, the intro and log lines), `src/fights/ui/editor_tournaments.py` (the number field),
  `src/fights/ui/fight_start.py` (the start menu's summary).
- No change to `resolve.py`'s rules or the AI's decisions: no snapshot refreeze, no rating rerun.
- Saved tournament states and fight folders from before load as before (a bool is 1/0, an aftermath with no count has
  no rounds left after the current one).
- Manual: `docs/manual/tournaments.md` (high-risk rounds, the field reference, the editor form); shot
  `editor-tournament`.
