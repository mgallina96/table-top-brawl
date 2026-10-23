## Context

- **Scenarios** (`docs/dev/scenarios.md`, scenarios spec): `schema.Scenario` (name, map, tags, `fighters` presets,
  `objects`, `slots`, `objectives`, `waves`); `R.load_scenario()`, `R.scenario_catalog()`; `balance.lint_scenario()`.
  A `Slot` has a `label`, an optional `side`, `auto`, `lethality`, `at` or `zone`. `OB.defaults(sc)` gives the
  objectives, else `last_side` for every side of the presets and slots. `OB.check_outcome()` returns the first
  objective met: `{side, result: win|lose, type, text}` (`protect` gives `lose`). `OB.able(c)`: not dead, can act,
  not fixed.
- **The fight screen** (`docs/dev/fight-screen.md`): `run_scenario()` opens the slot screen or the picker, then a
  `FightApp(..., objectives=, waves=, scenario_state=)`; `scenario_tick()` checks the objectives after every turn,
  skipped turn, flight, leave and round start; `finish_scenario(outcome)` logs the outcome and offers `K`
  (`action_keep_going()`). Each fight lives in a folder `data/logs/<date>_<time>/` (`fight.state`, `log.txt`,
  `settings` with `scenario_state`), and `--resume` goes on with it. Auto fighters are played by the AI (`--auto`).
- **The editor** (`docs/dev/editor.md`): areas in `src/fights/ui/editor_*.py` (`ScenarioForm` in
  `editor_scenarios.py`), `ScenarioDoc` / `Source` in `editor_docs.py`, New / Copy / Delete through `dispatch()`.
  `EditorApp` and `FightApp` must stay at pyscn CBO 15 or less: new code goes in its own area module.
- **House rules**: engine modules stay free of Textual; a new default location goes in `paths.py`; the narrator's
  summary carries no digits and no "turn"; results deterministic for a seed; tests never read `data/`.

## Goals / Non-Goals

**Goals:**

- Tournament files validated like scenarios, editable in the editor, played in the fight screen.
- Fair matches (one scenario per round, random pairing and slot), reproducible from the seed.
- Every match ends with exactly one winner.
- Unattended AI-only tournaments.
- Resume at any point.

**Non-Goals:**

- Teams as participants (a participant is one fighter; matches are 1 v 1 in the slots, presets and waves aside).
- Byes, seeding by strength, double elimination, round robin, points.
- A headless simulation CLI (the fight screen with every participant on auto covers it; a `fights-tournament` CLI
  could come later on top of `tournament.py`).
- Changing scenarios, objectives or the AI.

## Decisions

### 1. The file

```json
{
  "name": "Back Alley Cup",
  "seed": 7,
  "participants": [
    {"sheet": "fighters/aida_grassi.json"},
    {"sheet": "fighters/zoie_ross.json", "auto": true},
    {"creature": "wolf", "auto": true},
    {"sheet": "fighters/pete_rammer.json"}
  ],
  "rounds": ["death_match", "the_bridge"]
}
```

`TournamentParticipant`: exactly one of `sheet` (resolved like a scenario preset's sheet) or `creature` (a common
creature id; spawned as in a scenario, numbered when two share an id), optional `auto` (default false). `rounds`:
scenario file names or paths, resolved like `--scenario` (a file, else a scenario under `R.SCENARIOS_PATH` by stem or
name). Participants: 2, 4, 8, 16, 32 (a cap of 32 keeps the bracket screen readable); `len(rounds) == log2(n)`. Two
participants with the same display name are numbered ("Wolf", "Wolf 2"), since sides and logs go by name.

Why `rounds` as a list of scenario names rather than scenarios inline: scenarios are already authored and linted in
their own files, and a round reuses one.

### 2. Eligibility

`balance.scenario_tournament_problems(sc) -> list[str]` (empty: eligible), on top of `lint_scenario()` being clean:

- exactly two slots, both with a `side`, the sides different ("needs exactly two slots on two different sides");
- every objective of `OB.defaults(sc)` names one of the two sides ("objective 3: side 'dogs' isn't a slot side");
- each side can win: a winning objective of its own, or a `protect` of the other side ("side 'red' can never win");
- every preset and wave fighter is on one of the two sides, or fixed ("preset 'Guard dog' is on side 'dogs'": a third
  side could stand in the way of `last_side` forever).

Two slots on the same side, or a slot without a side, can't make a match. The death-match scenarios pass; dogs in the
alley and wolves in the park don't (one slot side).

### 3. The draw and the slots

`tournament.draw(names, rng) -> list[tuple[a, b]]`: shuffle, pair in order. Each pair is then put in the scenario's
two slots in a random order (`rng.random() < 0.5`). One `random.Random(seed)` drives every draw of the tournament,
drawn in a fixed order (round 1's shuffle, its slot coins, round 2's shuffle, ...), so a seed replays the whole
bracket; the seed used is stored in the state (a file without one gets `random.randrange(2**31)` at the start).
Re-drawing every round (rather than a fixed bracket tree) is what was asked: opponents are random each round.

### 4. A match

A match is a scenario fight built from the round's scenario with the two participants filling its slots (the slot's
`at`/`zone`, `lethality` apply; who the AI plays comes from the tournament, not the slot: see 4b), started from the participant's
tournament status (see 5), in a fight folder of its own inside the tournament folder. `FightApp` gains a
`match=` argument (a small record: tournament folder, round, match index, the two names): with it,

- the sub-title starts "Round 2 of 3 · Match 1 of 2" (bracket rounds, not the scenario's turn rounds, which keep
  their own "Round N" in the log: the bracket's is called "stage" in code to avoid the clash, the screen says
  "Semifinal"/"Final" for the last two, else "Round K of N");
- `finish_scenario()` records the outcome and offers "Enter: back to the bracket" instead of `K`; `K` is refused with
  "A tournament match ends at its outcome";
- the match's result is written to the tournament state when the outcome comes (so a crash after it loses nothing).

The winner is the outcome's side when `result` is `win`, the other side when it is `lose`.

**A match that can't end.** Objectives end most matches, but both participants can end up unable to act for good
(both dead; both out with nothing left to wake them), or two AIs can stall. `tournament.stalled(chars, state)` is
true when no able fighter of either side is left and none can become able (no one down who can get up, nobody
unconscious, nobody compelled with a timer) — then the tiebreak decides at once. A tournament may also set
`round_limit` (scenario turn rounds per match, optional, default none): at the start of that round without an
outcome, the tiebreak decides. Tiebreak: the larger `hp / max_hp` (a dead participant counts lowest), then a coin from
the tournament's RNG. The outcome text says so ("Red win: the referee calls it for them"; no digits).

### 4b. Control is never locked

The tournament state keeps `control` {participant name: "ai" | "player"}, started from each participant's `auto`
(and `--auto NAME`, which sets "ai"). A match's `FightApp` starts with `auto` = the AI-controlled participants of
that match (presets and wave fighters keep their scenario setting), and everything the fight screen already offers
stays available in a match: `A` toggles the fighter whose turn it is, the sides screen (`g`) toggles anyone's AI,
`p` pauses auto-play, `.` steps. In a match the sides screen locks each participant's side (the slots decide them:
changing one would break the match's objectives), with "sides are set by the match" when one is tried; lethality and
AI stay editable. Every toggle of a participant in a match is written to the tournament state at once (not only at
the outcome), so it carries into the bracket and the next match, and survives a quit and resume. The bracket screen's
`a` / `A` (see 7) change the same `control`. A match whose two participants are both on "ai" plays itself; taking
one back mid-match hands the turn to the player when it comes, as in any fight.

Why keep the file's `auto` at all: it is the starting point for a tournament played unattended or mostly by the AI;
it locks nothing.

### 5. Between rounds

`tournament.recover(status) -> status` on each winner's `current_status` as the match left it:
`hp = min(max_hp, max(hp, 0) + max_hp // 2)`, `stamina = max_stamina`, `conditions = {}` (so `down`, `wounded`,
bleeding, `compelled` and stances go), `knockdowns = 0`, `holding = None` (objects belong to the match's scenario),
`pinned_by = None`, `submission_progress = 0`, `submission_hold` removed, `low_hp_checked = False`, `range = {}`,
position and `died_at` removed (the next scenario places them). Counting a negative HP from 0 means a winner always
starts the next round with at least half their HP. Sheets on disk are never written: the statuses live in the
tournament state.

### 6. State and folders

`data/logs/<date>_<time>_tournament/` holds `tournament.json`: the tournament file's record (as loaded, with absolute
paths), the seed, the RNG's position (the count of draws made, replayed on load), each stage's pairs, slots and
results (winner, how: objective type or tiebreak), each participant's status between rounds, the current match and
its fight folder. Each match's fight folder (`stage1_match2/`) is an ordinary fight folder, so `--resume` on it alone
also works (as a plain scenario fight). `uv run fight --resume <tournament folder>` goes back to the bracket, or into
the unfinished match. `tournament.py` owns reading and writing the state (engine, no Textual); `paths.TOURNAMENTS =
DATA / "tournaments"`.

### 7. The bracket screen

`src/fights/ui/fight_tournament.py`: `TournamentApp` (a Textual app, its own CBO budget) shows the name, each stage as
a column of matches (names, the winner marked, how it was won), the next match highlighted, and the participants'
HP going into it. Keys: Enter plays the next match, `q` quits (the state is saved; resume later). The match runs as a
`FightApp` (one app at a time: `TournamentApp.run()` returns the next match to play, the match app runs, then the
bracket app runs again; Textual apps can be run one after another in one process). When both participants of the next
match are on "ai", the bracket starts it by itself after `--delay` (and the match app returns by itself after its
outcome, unless the player took control of either participant during the match), so an all-AI tournament runs
unattended; any key pauses that.

The bracket screen also lists every remaining participant with who controls them ("you" / "AI"); `a` toggles the
selected participant (up/down selects), and `A` toggles everyone (all to the AI, else all back to you). Toggling stops
or allows the automatic start at once.

Why separate apps rather than a screen inside `FightApp`: `FightApp` is at its coupling bound, and a match must start
from a clean `FightApp` (scenario setup, placement, log) exactly as a scenario fight does.

### 8. The editor

`src/fights/ui/editor_tournaments.py`: `TournamentDoc` (in `editor_docs.py` like `ScenarioDoc`), a
`TournamentForm` (name, seed, round limit, participants list with add/remove/move and the starting control (AI or player), rounds list with
a scenario picker per round), `--tournaments DIR`. The scenario picker lists every scenario with eligible ones first;
an ineligible one shows its first problem and can't be picked. Adding or removing participants updates how many
rounds are needed ("4 participants: 2 rounds"). The lint (`balance.tournament_errors()`) runs on save; errors block it
like the other forms. New / Copy / Delete go through `dispatch()`.

## Risks / Trade-offs

- [Two AIs stall forever without an outcome] → the stall check and the optional `round_limit` end it by tiebreak.
- [A scenario edited after a tournament started becomes ineligible] → the state keeps the scenario record as loaded
  at the start of each stage; a resume replays with what was recorded.
- [Running apps one after another in one process] → covered by a TUI test that plays a 2-participant tournament with
  both on auto from start to the winner.
- [Coupling bounds] → new code lives in its own modules; `FightApp` only gains the `match` hooks (outcome, `K`,
  sub-title), kept small.
- [Big change] → task groups are ordered so the engine part (file, eligibility, draw, recovery, state) lands and is
  tested before the screens.

## Open Questions

None.
