## Context

`TournamentState` plays stages of matches. A match has two `slots` (entrant names) and a `winner`, and that `winner` is also what says
"decided" everywhere (`next_match()`, `advance()`, `walkovers()`, the bracket, undo's refusal). `entrant_sides()`, `winner_of()`,
`tiebreak()` and the bracket's text all assume two entrants. The fight itself doesn't: many sides, a lone runner (`finish`, where a round is
one turn of theirs) and `last_side` for a dozen sides already play, by hand and on the AI.

Nothing records the order in which fighters go down.

## Goals / Non-Goals

**Goals:** the three formats on the existing stage, match, recovery and resume machinery; the same seed and results give the same draws; old
files and saves untouched.

**Non-Goals:** teams in agility or mixed, a playoff after the table, heats, AI changes (it plays free-for-alls and courses as it does now).

## Decisions

- **Three values of `format`, one points machinery.** Free for all and agility are a points tournament whose rounds all have one type; mixed
  says the type round by round. `round_type(si)` answers for all three, and drawing, scoring and eligibility branch on the type, never on the
  format. *Instead of* only `mixed` with the others as sugar: the file should say what it is, and a teams free for all is not a mixed one.
- **The ladder skips the second 1** (0, 1, 2, 3, 5, 8...): the user's choice, so that each place is worth more than the one below.
- **One formula for rounds with winners.** The pot is the sum of the ladder over the round's fighters. Teams split it in proportion to the
  ladder over the teams, members split their team's share, rounded down. With two sides the ladder is 0, 1, so the winners take it all: a
  duel round and a two-team round are the same case. *Instead of* paying three random teams 0, 1, 2 straight from the ladder: next to a free
  for all's 21 such a round would count for nothing.
- **The pot counts who plays the round,** not the cast: a bye or a dead fighter doesn't raise it.
- **Downed means out, as the objectives see it** (`able()`): down, out cold, dead or gone. Someone who gets back up is in again and is placed
  by their last fall. *Instead of* the first fall: a fighter helped up who goes on to win can't be last.
- **`ScenarioState.fallen`, a list kept by the scenario tick.** It is saved and undone with the scenario state, as `finished` is. *Instead of*
  reading the events log at the end: getting up, waking and fleeing each have their own events, while `able()` already sums them up.
  Written only for a match that needs it, so other fights' states don't change.
- **`decided(match)` replaces the reads of `winner`.** True with a `winner` or `done`. A run that isn't finished has no winner and is over all
  the same. `winner` stays for the two-entrant matches, so the old code paths and states read as before.
- **A match keeps its `places`** (lists of entrants, best first, ties together) and a stage its `points` when it ends. The table sums the
  stages' `points`: nothing is worked out twice, and a later change to the ladder can't rewrite an old tournament.
- **Random teams belong to their stage** (`stage["teams"]`): `members()` and `fielded()` take the stage when a match is concerned. The entrants
  of the tournament stay the fighters. They are named "Team One", "Team Two"...: the narrator's text has no digits.
- **A scenario may have more sides than entrants.** The entrants get a random choice of its sides. So one twelve-slot scenario serves any cast
  up to twelve, and a team takes the first slots of a side.
- **Agility is one match per runner,** each with its own fight folder, so a run resumes, undoes and replays like any fight. The result is the
  round `finished` recorded, which for a lone runner is their number of turns.
- **A run always has a limit:** 40 rounds when the tournament has no `round_limit`. An AI that never finds the way would otherwise hang an
  unattended tournament.
- **Marks go, tears stay, in one place each.** `recover()` drops `soil` whole. With full recovery nothing is carried today (`open_match()`
  passes `{}`), which loses the tears: it now joins each fighter with a fresh status plus their lifted `rips`, and nothing else. The dead who
  come back with full recovery keep theirs too.
- **Ties:** equal runs share the better place (no one can say who was faster); two sides falling in the same turn are told apart by
  HP share, then the coin, as the referee does.

## Risks / Trade-offs

- [The many reads of `winner` and of `a, b = slots`] → the first task moves them to helpers with the old tests green, before any format exists.
- [A free for all of twelve is long, and each round has everyone] → `round_limit` cuts it; the shipped ones have one.
- [Points explode with the cast: 144 for twelve] → that is the ladder asked for; the early rounds still matter since the pot rule keeps all
  types on the same scale.
- [Without full recovery an early round's wounds weigh on the next] → wanted, as in a round robin; the shipped mixed tournament has full
  recovery.
- [Two fighters who never meet leave a free for all without an end] → as in any fight today: `round_limit`, or the player.

## Migration Plan

None: new values and new keys only. A state without `done`, `places` or `points` is a knockout's or round robin's.

## What changed in practice

- **Campaigns keep their soil.** `campaign.carry()` calls `recover()`, which now drops soil whole. Only a tournament's
  rounds reset it, so `carry()` puts back the soil the HP given back didn't clean, as before. One old test of
  `tests/test_soil.py` changed, not two.
- **The HP share is noted at the fall**, in `fallen`, and not read at the end of the match: bleeding, or a beating after the
  fall, would otherwise reorder two who fell in the same turn.
- **A lone runner on the AI** used to pause auto-play ("nobody left to fight"), and so would a run longer than the
  auto-play's cap of rounds. `lone_run` on the fight screen, copied by the AI turn stream, turns both stops off for a
  tournament's run, which its limit ends.
- **An all-AI high-risk match won by the last one standing** paused in its extra round for the same reason (in the old
  formats too): auto-play now has no stop while extra rounds are played.
- **No walkovers in a points round**: it is drawn among those who can field anyone, and each plays one match of it at most.
- **A run over its limit** is an outcome of its own type (`time`), lost by the runner's side.
- **A skipped round** shows "-" in the table, for everyone; a round someone sat out (dead, or on a bye) shows 0.
- **`ROUND_FIELDS`** has the two new keys, so the old test that lists them was updated, and so were the editor's two that
  list the fixtures' scenarios and tournaments.
