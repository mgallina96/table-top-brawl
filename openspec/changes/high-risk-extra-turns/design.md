## Context

high-risk-rounds (archived 2026-10-28) made a round entry `{"scenario", "high_risk": true}`: lethality `dead` for
everyone, deaths that stick through full recovery, and one extra round after the outcome. The flag travels as a bool
through `S.TournamentRound.high_risk`, `S.round_high_risk()`, the record's `high_risk_rounds` /
`high_risk_playoff_rounds`, each drawn stage's `high_risk`, `open_match()` and `Match.high_risk`. The extra round is
`ScenarioState.aftermath` (the fighters still to play, saved) driven by `MatchApp.start_aftermath()`,
`aftermath_tick()`, `aftermath_head()`, `begin_turn()` and `end_aftermath()` in `src/fights/ui/fight_tournament.py`
(details: `docs/dev/scenarios.md`, "High-risk rounds").

Decisions taken with the user: keep the `high_risk` key, its value a number; the number counts turns per fighter (N
extra rounds of the turn order), not turns in total; 0 means a normal round (one knob, no "lethal but no extra
turns").

## Goals / Non-Goals

**Goals:** `high_risk: N` in the file, the state and the editor; N extra rounds after the outcome; old files, saved
tournaments and fight folders unchanged in behaviour.

**Non-Goals:** separating lethality from the extra turns; showing N on the bracket (the intro and the log say it);
changing the AI or `resolve.py`.

## Decisions

### The number: an int 0..10, bools coerced

`TournamentRound.high_risk: int = 0` with `ge=0, le=10` (`HIGH_RISK_MAX = 10` in `schema.py`) and a `mode="before"`
validator turning `True`/`False` into 1/0 (pydantic in strict mode would refuse a bool for an int, and in lax mode
would accept it already: the validator makes it explicit either way). `S.round_high_risk(item)` returns the int (a
string or a non-dict: 0; `True` → 1; anything not a valid int: 0, the lint reports it). Truthiness keeps every
existing `if ...high_risk...` check right, so most call sites need no change; the ones that compare `is True` or
build lists of bools are the ones to touch. The cap keeps the words table small and a typo (100) from making a match
that never ends in practice.

### The state: ints where bools were

`load_tournament()` fills `high_risk_rounds` / `high_risk_playoff_rounds` with ints; the stages record the int at the
draw; `round_high_risk(si)` / `stage_high_risk(si)` return `int(...)` so a bool saved by the older version reads as
1/0. `Match.high_risk` becomes an int (`extra_turns` would be clearer, but the name is used in the docs and tests;
keep it and document it as the count).

### The extra rounds: a count left beside the list

`ScenarioState` gets `aftermath_cycle: list[str] | None` (the full rotation set at the outcome, from the next fighter
to the one who produced it) and `aftermath_left: int` (extra rounds still to start after the current one), both saved,
`None` / 0 when missing (an older fight folder: the current list plays out, then the match ends). `start_aftermath()`
sets `aftermath` and `aftermath_cycle` to the rotation and `aftermath_left` to N - 1. When `aftermath_head()` finds the
list empty and `aftermath_left` > 0, the list is refilled from `aftermath_cycle` (the dead and those gone filtered as
the head does), `aftermath_left` drops by one, the start line is logged with the rounds left, and play goes on;
otherwise `end_aftermath()`. The one-fighter-alive end (`finish()`) and the stalled-referee rule are unchanged. One
refill helper keeps `aftermath_head()` and `aftermath_tick()` under the complexity limit.

Alternative: keep only a counter and rebuild the rotation from `self.order` at each refill. A resume re-rolls the
initiative order, so the rotation would change mid-match; the saved cycle keeps it.

### The words

`ui/fight_tournament.py` gets a small number-words table (`one` … `ten`, `HIGH_RISK_MAX` entries) and two helpers:
`turns_words(n)` ("one more turn", "two more turns"). `HIGH_RISK_INTRO` and `AFTERMATH_START` become format strings;
`AFTERMATH_END` picks "The extra round is over." for 1 and "The extra rounds are over." for more. No digits in these
lines, as before (they are log lines, not the narrator's `summary`, but they read better in words).

### The editor: a number field

The round row's `Tick` becomes a compact `Input` (`type="integer"`, width for two digits, placeholder "0", tooltip
"Extra turns each after the outcome: everyone fights to the death (0: a normal round)"), named `risk<kind>:<i>` as the
tick was. On a valid change (0..10) `set_high_risk(i, key, n)` writes `{"scenario", "high_risk": n}` or the plain
string for 0; an invalid value is not written and the field shows Textual's invalid style. `pick_round()` keeps the
number. The start menu's tournament summary keeps "(high risk)" for N = 1 and says "(high risk, N extra turns)" for
more (it already has digits: it's a summary of the file).

### Shipped data

The Back Alley Cup's final becomes `"high_risk": 1` (the loader would read `true` the same; this just shows the new
form). The fixtures that use `true` stay (they test the coercion); a new fixture or tmp record with 2 covers the
multi-round path.

## Risks / Trade-offs

- [A large N on a team match is long to play by hand] → the cap of 10 and the one-fighter-alive end; `w` passes a
  turn.
- [An older version can't read `high_risk: 2`] → accepted: personal project, one version in use.

## Migration Plan

None needed: bools read as 1/0 everywhere (file, record, stage); fight folders without the new `ScenarioState`
fields finish the extra round they are in.

## What changed in practice

- **The validator** is a `PlainValidator` (`S.ExtraTurns`, `_extra_turns()`) rather than a `mode="before"` one: it
  reads `true` / `false` as 1 / 0 and refuses anything else that isn't a whole number from 0 to 10 (a float
  included), with "must be a whole number from 0 to 10 (extra turns per fighter; true is 1)". Same behaviour.
- **The refill needs two fighters alive.** `aftermath_head()` starts the next extra round only while more than one
  fighter is alive, so a death in an extra round ends the match without first logging the next round's start line
  (the turn hook runs before the one-fighter-left check).
- **The editor's field keeps its focus.** The round rows are remounted on every edit; typing in the field would lose
  the focus after the first digit. `set_high_risk()` edits with `rounds=False` (no remount); undo, redo and every
  other edit still redraw the rows. A "extra turns" label sits beside the field.
- **An old `true` is written as 1 at the next edit**, not at opening: every `edit()` runs `numbered_high_risk()`, so
  opening a file doesn't make it dirty, and the first save after any edit writes `"high_risk": 1`.
- **One summary mark for both screens**: `S.high_risk_note(n)` ("(high risk)", "(high risk, N extra turns)") is used
  by the start menu and the editor's preview.
