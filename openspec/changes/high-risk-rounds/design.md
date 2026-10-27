## Context

Tournaments (`src/fights/engine/tournament.py`, `src/fights/ui/fight_tournament.py`, spec `tournaments`) play each
round's scenario with the entrants in its slots. A match ends at the scenario's outcome (`MatchApp.finish_scenario()`
records it at once; `K` is refused). The AI stops at an enemy as far gone as its lethality (`ai.lethality_of()`: the
fight's override `app.lethal`, else the sheet's, else `down`; `DONE_PENALTY`). Death is HP below -(max HP / 2)
(`R.dead()`); nothing else kills. Without full recovery the dead never play again (`fielded()`, `walkovers()`); with
it everyone comes back fresh, the dead included.

Decisions taken with the user while drafting:
- "one more round" = one more turn each after the outcome, not a second match;
- no new death die: today's HP rule only, any action counts (a stomp, a bottle, a slam), and missing the downed enemy
  in the extra turn is fine;
- lethality `dead` for everyone at the start of the match, still adjustable in the sides screen;
- a death in a high-risk round sticks even with full recovery;
- the bracket, the match's sub-title and intro, and the log all show it.

## Goals / Non-Goals

**Goals:** a per-round switch in the file and the editor; lethal AI and the extra turn in those matches; deaths that
carry into the bracket in every tournament; old files and saved states unchanged.

**Non-Goals:** a new death mechanic in `resolve.py`; changing how the AI scores anything; high risk for plain
scenario fights or a per-tournament switch (a round-level switch covers it).

## Decisions

### The file: a round entry is a string or an object

`rounds` and `playoff_rounds` items become `Text | TournamentRound`, `TournamentRound(Strict)` = `{scenario: Text,
high_risk: bool = False}` (unknown keys refused as for every record). Alternatives: a parallel list
`high_risk_rounds: [3]` (indices drift when rounds are reordered, and a playoff needs its own list) or a
tournament-wide flag (not what was asked). The object keeps the switch next to the scenario it applies to.
`S.round_scenario(item)` and `S.round_high_risk(item)` read either form, so `balance.tournament_errors()` (messages
still "rounds 2: no scenario 'x'"), the migration in `filenames.py` (round stems are rewritten inside the object too)
and the editor share one reading. `FIELD_HELP["rounds"]` says it.

`load_tournament()` keeps `rounds` / `playoff_rounds` as absolute scenario paths and adds `high_risk_rounds` and
`high_risk_playoff_rounds` (lists of bools, one per round); `normalized()` fills them with False for records saved
before.

### The state: the stage carries it, the tournament keeps the killed

A stage records `high_risk` when it is drawn (`_knockout_stage()`, `_matchday_stage()`, `_playoff_stage()`), as it
already records its scenario at the draw; `stage_high_risk(si)` reads it with `.get()`. `TournamentState.killed`
(list of fighter names, saved, default empty) gets every fighter whose recorded status is dead (`is_dead()`) when
`record_result()` closes a high-risk match. `fielded(e)` with full recovery is then every member not in `killed`
(without it, unchanged: not `is_dead()`), and `walkovers()` no longer returns early with full recovery: it runs on
`fielded()` like the rest. `fighters_in()` follows `fielded()`, so the bracket's list drops the killed.

### Lethality: from the match, into the fight's overrides

`open_match()` returns `high_risk` and `lethal` (`{fighter: "dead"}` for every fielded fighter in a high-risk match,
else `{}`). `MatchApp` puts `lethal` into `app.lethal` after the scenario's slot lethality is applied, only for a
fight that starts (a resumed match keeps its saved settings, so a change made in the sides screen survives a quit).
The AI needs nothing new: `lethality_of()` reads `app.lethal`.

### The extra round: an aftermath list in the scenario state

`ScenarioState` gets `aftermath: list[str] | None` (saved; None by default and for older states). In a high-risk
match, `MatchApp.finish_scenario(outcome)` with no aftermath yet:
- keeps `sc.outcome` (the winner is decided here) and sets `sc.done` (no objective is checked, as after `K`);
- sets `sc.aftermath` to the turn order from the next fighter round to the one who just acted (everyone in the
  order, the downed and fixtures included: their turns are skipped or played as usual);
- logs "High risk: one more turn each before the match ends." and plays on.
Each turn taken or skipped (`begin_turn()` / the skip path) pops its fighter from the head; a fighter who left the
order (dead and buried) is dropped. Every turn of the extra round, played or skipped, runs its end-of-turn effects as usual (`end_turn()` / `upkeep()`: bleeding, timers, holds), so bleeding can kill a downed fighter there. When the list is empty the match ends: `over`, Act and Dry run disabled, the log
"The extra round is over.", the outcome recorded in the tournament (`record_result()`) with the statuses as they are
now, "Enter: back to the bracket", and the unattended return timer. No wave comes in and the round limit doesn't
apply during the aftermath (`scenario_tick()` returns early while `sc.aftermath` is a list). A referee call because
`T.stalled()` skips the aftermath (nobody can act); a call at the round limit plays it. Alternatives: reusing `K`
with a round counter (it checks "nobody left to keep going with" and runs waves, both wrong here), or ending at the
next round start (the fighters before the one who met the outcome would get no turn).

The tournament's `current` stays set until the aftermath ends, so a quit mid-aftermath resumes into the match, and
`sc.aftermath` carries on from the saved list.

### Showing it

`stage_label()` stays as it is; the bracket's stage title and the match's `title()` add " · high risk" via
`stage_high_risk()`. The match's intro gets a line "High risk: everyone fights to the death, and each fighter has
one more turn after the outcome." (no digits). The editor's round row gets a `Checkbox` "high risk" between the pick
button and the x; toggling writes the object form, clearing it writes the plain string back (so a file the author
never touched keeps its strings).

## Risks / Trade-offs

- [The extra turn can let a losing team's standing fighter kill the winner] → accepted: the result stands, and the
  dead winner forfeits later by the usual walkover rule.
- [A fighter killed with full recovery used to come back] → only in high-risk rounds; normal rounds with full
  recovery keep bringing the dead back, as the spec says today.
- [Player-controlled fighters must play the extra turn by hand] → as any turn; `w` (wait) passes it.

## Migration Plan

None: plain strings stay valid, saved states without `high_risk`, `killed` or `aftermath` load as normal rounds.

## What changed in practice

- `Tournament.rounds` / `playoff_rounds` are typed `list[Text | TournamentRound]`, but `S.tournament_errors()` checks
  each object with `TournamentRound` itself ("rounds 1: missing 'scenario'") and hands `Tournament` the entries as
  strings, so pydantic's union messages never reach the author; an entry that is neither a string nor an object is
  "rounds N: must be a scenario reference or an object".
- The aftermath list is kept robust to a resume (which rolls the initiative order again): `MatchApp.begin_turn()`
  points the turn at the list's next fighter, and after each turn of the extra round the turn is set just before that
  fighter, so the order on screen can differ from the list's without anyone playing twice.
- When only one fighter is left alive (the other dead) the extra round ends at once (`MatchApp.finish()`): there is
  no turn left to play against anyone.
- The tournament form lives in `docs/manual/tournaments.md` ("In the editor"), not `docs/manual/editor.md`, so the
  switch is documented there. The start menu's tournament summary also marks a high-risk round "(high risk)".
