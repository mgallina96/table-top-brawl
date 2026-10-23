## Why

Scenarios give one fight with its own winning conditions, but there is no way to chain fights: a cast of fighters
meeting each other until one is left. A knockout tournament is the natural next game mode: it reuses the scenarios
(map, objects, objectives, waves) as the rounds' settings, the fight screen to play each match, and the AI to play
whoever the player doesn't.

## What Changes

- **Tournament files** (`data/tournaments/*.json`, `schema.Tournament`): a `name`, the `participants` (a power of 2,
  at least 2: each a fighter sheet or a common creature, optionally played by the AI), one `rounds` entry per
  knockout round (a scenario: `log2(participants)` entries, first round first), an optional `seed` and
  an optional `round_limit` (scenario rounds per match before the tiebreak).
- **Eligible scenarios**: exactly two slots, on two different sides; every objective (or the default `last_side` ones)
  names one of those two sides, and each side has a way to win (its own winning objective, or a `protect` the other
  side can lose); every preset and wave fighter is on one of the two sides or is fixed (a trap). A scenario that
  breaks a rule can't be a round, and the lint says which rule.
- **The draw**: before each round, the remaining participants are paired at random, and in each match which one
  takes which slot is random too; all matches of a round use that round's scenario. The draw is seeded (the file's
  `seed`, else a random one recorded in the tournament's state), so a tournament can be replayed.
- **A match** is that round's scenario with the two participants in its slots. Its winner is the side the scenario's
  objectives pick; "K keeps going" doesn't exist in a tournament match: the outcome ends the match. A match that
  can't end any more (nobody on either side can act again, or a round limit is reached) is decided by a tiebreak: the
  bigger share of max HP left, then a seeded coin.
- **Between rounds**: the losers are out. Each winner recovers half of their max HP (counting from 0 if below it,
  never above the max), all their stamina, and loses every condition (also `down`, `wounded`, bleeding, a
  compulsion), their knockdowns, any hold and whatever they hold. Then the next round is drawn, until one winner is
  left.
- **Playing it**: `uv run fight --tournament NAME|PATH [--seed N] [--auto NAME ...]` opens a bracket screen (the
  rounds so far, this round's matches, who plays whom); each match opens in the fight screen as a scenario fight;
  after its outcome, back to the bracket. Who is played by the AI is never locked: a participant's `auto` (and
  `--auto`) is only how they start; in a match, `A` and the sides screen hand any fighter to the AI or take them back
  at any moment (as in any fight), the bracket screen does the same for any participant between matches, and the
  tournament remembers the latest choice for the next match. Sides, which the slots decide, stay locked in a match.
  A match between two AI-played participants plays itself and a tournament of only AI participants runs unattended (the bracket moves on by itself after a
  delay). A tournament lives in its own folder under `data/logs/` (the tournament state plus each match's fight
  folder) and `--resume` goes on with it, mid-match included.
- **The editor** gets a Tournaments section: list, new, copy, delete; a form for the name, the seed, the participants
  (picked from the fighters and creatures) and one scenario per round (picked from the eligible scenarios, with the
  reason an ineligible one can't be picked), with the lint on save.
- **The manual** gets a tournaments page (playing one, writing one) and the generated references gain the tournament
  fields and keys.

## Capabilities

### New Capabilities

- `tournaments`: tournament files, eligible scenarios, the draw, matches and their outcome, recovery between rounds,
  the tournament's state and resume.

### Modified Capabilities

- `fight-screen`: `--tournament`, the bracket screen, a match as a scenario fight that ends at its outcome (no "keep
  going"), unattended AI tournaments.
- `editor`: the Tournaments section.
- `data-validation`: the tournament schema and its lint (participants a power of 2, one eligible scenario per round,
  files found).
- `user-docs`: the tournaments page and the generated references.

## Impact

- New: `src/fights/engine/tournament.py` (engine, no Textual: the schema-level checks beyond pydantic, eligibility,
  draw, recovery, state, the tiebreak), `src/fights/ui/fight_tournament.py` (the bracket screen and the match loop),
  `src/fights/ui/editor_tournaments.py` (the form), `data/tournaments/` (a shipped example), `paths.TOURNAMENTS`,
  `tests/fixtures/data/tournaments/`, tests.
- Changed: `schema.py` (`Tournament`, `TournamentParticipant`), `balance.py` (`tournament_errors()`,
  `scenario_tournament_problems()`), `fight.py` (`--tournament`, a match mode in `FightApp`), `editor.py` (the
  section), `resolve.py` (loading tournaments, a catalog like `scenario_catalog()`), `docs/manual/`, `docs/dev/`
  (scenarios, fight-screen, editor).
- No change to how a single fight or scenario plays; no AI change (`tests/test_frozen_ai.py` unchanged).
