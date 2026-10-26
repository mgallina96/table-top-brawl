## Context

- **Tournaments today** (`docs/dev/scenarios.md` "Tournaments", tournaments spec): `schema.Tournament` (`name`, `seed`,
  `round_limit`, `participants` of `TournamentParticipant` (one of `sheet` / `creature`, `auto`), `rounds`);
  `T.load_tournament()` numbers clashing names ("Wolf", "Wolf 2"); `balance.tournament_errors()` and
  `balance.scenario_tournament_problems()` (exactly two slots on two sides, objectives and presets on those sides).
  `T.TournamentState` keeps `stages` ({scenario, matches: [{slots: [a, b], winner, how, text, folder}]}), `status`
  (name -> status going into the next match), `control`, `current`, `winner`; `draw_stage()` pairs `remaining()` at
  random each round; `record_result()` recovers the winners (`T.recover()`: half max HP, everything else cleared)
  when a stage ends, then draws the next. `rng()` is draw number `draws` of the seed.
- **The screens** (`docs/dev/fight-screen.md`): `fight_tournament.py`: `TournamentApp` (bracket columns, `#people`,
  `p` / `a` / `A`), `MatchApp(F.FightApp)` (a scenario fight; `Match(state, stage, index, names, sides)`;
  `referee()` uses `T.tiebreak(a, b)`), `play()` loops the two. `F.scenario_setup(sc, slot_files, ...)` fills the
  scenario's slots in order with the given sheets.
- **The editor** (`docs/dev/editor.md`): `editor_tournaments.py`, a form of name, seed, round limit, participants,
  rounds; lint on save.
- **Conditions**: `knock_down()` sets `down` and `wounded` and adds 1 to `knockdowns` (each stack -1 in `mods()`);
  `unconscious` is a separate state with no knockdown. `R.fresh_status(sheet)` is a sheet's fresh status.

## Goals / Non-Goals

**Goals:**

- Round robin with an optional knockout playoff; teams in either format; one recovery switch for both.
- Reproducible from the seed; every match has one winner; resume anywhere.
- Today's files keep loading and play the same apart from the recovery change the proposal marks breaking.

**Non-Goals:**

- Draws or points other than one per win; Swiss, double elimination, groups then knockout with several groups.
- Teams of different sizes, substitutes, picking the line-up per match (every living member plays).
- Mixed tournaments (some entrants teams, some single fighters).
- A headless tournament CLI.

## Decisions

### 1. Entrants: participants or teams, one code path

```json
{"name": "Crew Cup", "format": "round_robin", "full_recovery": false, "playoff": 2,
 "teams": [
   {"name": "Night Shift", "members": [{"sheet": "fighters/aida_grassi.json", "auto": true},
                                       {"sheet": "fighters/zoie_ross.json"}]},
   {"name": "The Pack", "members": [{"creature": "wolf", "auto": true}, {"creature": "wolf", "auto": true}]},
   {"name": "Regulars", "members": [{"sheet": "fighters/pete_rammer.json"}, {"sheet": "fighters/luz_avalos.json"}]}
 ],
 "rounds": ["crew_yard", "crew_yard", "crew_dock"],
 "playoff_rounds": ["crew_dock"]}
```

`schema.Tournament` gets `format: Literal["knockout", "round_robin"] = "knockout"`, `full_recovery: bool = False`,
`playoff: int | None` (2, 4 or 8; round robin only), `playoff_rounds: list[str] = []`, and `teams:
list[TournamentTeam] | None` beside `participants` (exactly one of the two). `TournamentTeam`: `name`, `members`
(`TournamentParticipant`s, at least 2). Every team the same size (`team_size`, derived; 1 for participants).

Internally an **entrant** is a name with a list of fighter names: a participant is an entrant of one (its own name),
a team an entrant of its members. `load_tournament()` builds `record["entrants"]` ([{name, members: [names]}]) and
`record["fighters"]` (the flattened participant records, numbered across the whole tournament as today, so two teams'
wolves are "Wolf" and "Wolf 2"). Matches, the table and the bracket speak entrants; statuses, control, sheets and
recovery speak fighters. Team names must be unique and must not clash with a fighter's name (the bracket and logs mix
both). Why not keep two code paths: a knockout of single fighters is just entrants of one, so the schedule, results and
recovery are written once.

Counts: a knockout needs a power of 2 from 2 to 32 entrants (as today); a round robin 3 to 16 entrants (16 means 15
matchdays: enough). Rounds: knockout log2(n); round robin n - 1 when n is even, n when odd (one bye per matchday);
`playoff_rounds` log2(playoff); `playoff` at most the entrant count.

### 2. Eligibility takes a team size

`scenario_tournament_problems(..., team_size=1)`: exactly two slot sides, each with exactly `team_size` slots (the
message: "needs exactly two slots on two different sides" for 1, "needs 2 slots on each of two sides" otherwise);
the objective and preset rules unchanged. The lint checks every `rounds` and `playoff_rounds` scenario with the
tournament's team size. Team-sized scenarios ship as new files (a yard and a dock with two slots per side); the
existing duels stay 1 v 1.

### 3. The schedule: stages as today, generated per format

The state keeps `stages` as the unit everything else uses (`next_match()`, `match()`, `match_folder()`, the bracket
columns). A stage gets a `kind`: `"knockout"`, `"matchday"` or `"playoff"`, and a match's `slots` becomes its two
**entrants** (names), plus `fighters` ({entrant: [fighter names in slot order]}) filled when the match opens.

- **Knockout**: unchanged: `draw_stage()` pairs `remaining()` at random, slot order by coin.
- **Round robin**: at the start, the entrants are shuffled once (`rng()`) and the circle method fixes every matchday
  (entrant 0 fixed, the others rotate; with an odd count a `None` entrant makes the bye). The whole schedule is stored
  in the state (`schedule`: matchdays of pairs, the bye named) so a resume doesn't depend on the code's rotation; each
  matchday becomes a stage when the previous one is done, its pairs' slot order by coin, the bye recorded on the
  stage (`bye`).
- **Playoff**: when the last matchday ends and `playoff` is set, the top `playoff` of the table are seeded and the
  first playoff stage pairs them 1 v n, 2 v n-1, ... in bracket order (for 8: 1 v 8, 4 v 5, 2 v 7, 3 v 6, so 1 and 2
  can only meet in the final); later playoff stages pair the winners of matches 1-2, 3-4, ... (no redraw). Slot
  order: the better seed takes the first slot (no coin: nothing to be fair about, both slots are symmetric anyway in
  an eligible scenario).

`stage_label()` gives "Matchday 3 of 5", then the playoff's "Semifinal" / "Final" (`stage_name()` over the playoff's
rounds), and the knockout's names as today.

### 4. The table

`T.table(state)` -> rows in rank order: {entrant, played, won, lost, points}. Points = wins (walkovers count). Ties:
first the head-to-head wins among the tied group (a mini-table of their matches between them), then a coin from the
tournament's generator drawn once when the table is final (the coin's order is recorded in the state as `tiebreak`,
so the table doesn't change on reload). While matchdays remain the tie order is head-to-head, then name (no coin
spent on a provisional table). Without a playoff the top row is the tournament's winner.

### 5. Recovery: one function, two modes

`T.recover(status, *, downed: bool)` (partial) and `T.fresh(sheet)` (full = `R.fresh_status()`):

- **Full recovery**: `open_match()` puts no carried status in the fight: every fighter starts fresh. `status` still
  records how each fighter left their last match (the bracket's HP column and the referee need it), but it is never
  carried. Dead fighters play on (fresh).
- **Partial** (the default): when a stage ends, every fighter of every entrant still in (the knockout's winners; in a
  round robin every entrant, the bye included) gets `recover(status, downed=...)`: half max HP from 0, full stamina,
  every condition cleared except, when `downed`, `wounded` and `knockdowns` are kept. `downed` = the fighter's
  knockdowns went up in the match they just played (the knockdowns at the match's start are recorded with it in the
  state: `start_knockdowns`). A fighter whose last stage was a bye isn't downed, so their wound clears. Knockdowns
  carried and then added to in the next match stack (two matches in a row knocked down: knockdowns 2), as they would
  in one long fight.
- **Dead** (partial only; a dead fighter's status has `dead`): they never play again. A team fields its living
  members only (the side's slots in order; the rest stay empty). An entrant with no living fighter forfeits: their
  match is a **walkover**, recorded without a fight folder: `winner` the other entrant, `how` "walkover", `text`
  "<winner> win: the other side can't field anyone" (no digits). Both sides empty: the coin picks the winner, still a
  walkover. `next_match()` skips walkovers by resolving them as soon as their stage is drawn (or, for a team losing
  its last member mid-stage, when its match comes up), so the bracket never waits on one.

The knockout under partial recovery changes in two ways only (the proposal's BREAKING note): wounds carry for one
match, and a dead winner forfeits the next round.

### 6. Team matches on the fight screen

`open_match()` returns `files` and `names` for every fighter fielded, in slot order (entrant A's members on its
side's slots, then entrant B's), and `sides` per fighter; `scenario_setup()` already fills slots in order, and a slot
left unfilled (a dead member) is simply not placed (`scenario_setup()` gets fewer files than slots: the side's first
slots are used). `Match` gets `entrants` ([a, b]) and `fighters` ({entrant: [names]}); `winner_of(outcome, sides)` maps
the outcome's side to the entrant. `T.tiebreak()` takes the two entrants' fighters: the mean share of max HP across a
side's fighters (a dead one `DEAD_SHARE`), then the coin. `stalled()` is unchanged (no fighter of either side can act
again). The sub-title: "Matchday 2 of 3 · Match 1 of 2" (stage label as above); the intro names the teams ("Night
Shift vs The Pack").

### 7. The bracket screen

`TournamentApp` keeps its keys. Its left pane draws by stage kind: knockout and playoff stages as today's columns;
a round robin shows the table (`#table`: rank, entrant, P, W, L, Pts; the playoff line drawn under the last seed that
goes through) beside the current matchday's matches (and the bye). The `#people` pane lists fighters still in; for
teams, each line is prefixed with the team ("Night Shift · Aida Grassi"), and `A` still toggles everyone. The
sub-title for a round robin: "Next: Night Shift vs The Pack  (Matchday 2 of 3)"; when the table decides,
"<entrant> wins the tournament" as today.

### 8. The editor

`TournamentForm` gains: format (`Select`), full recovery (`Tick`), playoff (`Select`: none, 2, 4, 8; shown for a
round robin), playoff rounds (a scenario row per playoff round, the same picker), and an entrants mode: participants
(today's list) or teams (a team list: add / rename / remove a team; per team its members, added from the fighters
and creatures, removed, reordered, each with `auto`). Switching mode with entrants present asks first (they are
dropped). The rounds count follows the format; the scenario picker checks eligibility with the team size.

## Risks / Trade-offs

- [The table's coin on ties makes standings move on reload if drawn lazily] → drawn once when the table is final and
  stored (`tiebreak`).
- [Odd teams per match: a team down to one member against a full team is lopsided] → accepted: that is what
  partial recovery means; full recovery avoids it.
- [`stages` shape changes (`slots` become entrants, new `kind`)] → for participant tournaments the entrant name is
  the fighter's name, so an old state reads the same; `kind` defaults to "knockout" on load.
- [Eligibility for teams relies on slot counts per side; scenarios with zones fill any number] → the rule counts
  slots, not cells; the scenario lint already checks a zone has room for its slots.
- [The bracket screen with 16 entrants' table and 4-member teams gets crowded] → the table is one line per entrant;
  `#people` scrolls.

## Migration Plan

- Old tournament files have no `format`, `teams`, `full_recovery`: they load as a knockout of participants with
  partial recovery (now with the wound carry). Old states load with `kind` "knockout" and match `slots` as entrants
  of one.
- Rollback: revert the commit; states written by the new code with round robins or teams don't load in the old code
  (acceptable: logs are per-run).

## Open Questions

- Should the knockout keep today's "clear every condition" recovery instead of the wound carry? The design applies
  the same partial rule everywhere (playoffs follow the tournament's setting and are knockouts); say so if the plain
  knockout should differ.

## What changed in practice

- The loaded record keeps the fighters under `fighters` (each with its `team`) and the entrants under `entrants`; there
  is no `participants` key in it any more. `normalized()` turns a record saved before into that shape, so old states load.
- `T.tiebreak(a, b, rng)` takes a fighter or a list of fighters per side and returns the side given (`side_share()` is
  the mean share); single-fighter callers are unchanged.
- The lint's eligibility hook is `problems(path, team_size)` (was `problems(path)`), and `B.slots_problem()` holds the
  slot rule. A team named like a fighter is a lint error ("teams: 'Wolf' is also a fighter's name"): fighter names need
  the sheets, so it can't be a schema rule.
- The open question is settled as the user decided: the same partial recovery everywhere (plain knockouts too), and the
  bye entrant of a round robin recovers with everyone (a wound carried into a bye clears).
- An entrant with nobody to field is resolved when its stage is drawn and after every result of the stage
  (`walkovers()` then `advance()`, which ends every stage walkovers decide entirely).
- A playoff of 8's first round is "Round 1 of 3" (`stage_name()` over the playoff rounds), as a knockout's would be.
- The editor shows teams and their members in the one entrants list (team rows, members indented), with `+ team` and
  `rename` beside the participant buttons (`+ participant` reads `+ member` with teams).
- Shipped examples: `roster_round_robin.json` (six, a playoff of 4) and `crew_clash.json` (four crews of two, a
  knockout), with the crew scenarios `alley_court_crews.json` and `park_square_crews.json` (two slots a side).
